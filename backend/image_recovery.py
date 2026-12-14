"""Restore image links from the image manifest into EMPTY database rows only.

The image files live in GitHub; ``data/supporting/destination_images.csv`` records
which destination they belong to. After a database reset, a destination whose
``image_path`` is empty can be re-linked from that manifest. A row that already
has an image value is never modified, and no row is ever deleted.

Files that are not listed in the manifest (for example the admin uploads whose
destination is unknown) are never linked automatically.
"""
from __future__ import annotations

import csv
import io
import json
import logging
import os
import sqlite3
import urllib.request
from pathlib import Path
from typing import Any

log = logging.getLogger("smartdestination")
MANIFEST_RELATIVE = "data/supporting/destination_images.csv"
BLOCKED_HOSTS = ("thumb.wikimedia.org", "commons.wikimedia.org")


def _is_empty(value: Any) -> bool:
    text = "" if value is None else str(value).strip()
    return text in {"", "[]", "null", "None", "nan"}


def _split(raw: str) -> list[str]:
    raw = (raw or "").strip()
    if raw.startswith("["):
        try:
            return [str(x).strip() for x in json.loads(raw) if str(x).strip()]
        except json.JSONDecodeError:
            pass
    return [part.strip() for part in raw.split(",") if part.strip()]


def _usable(path: str, root: Path) -> bool:
    if path.startswith(("http://", "https://")):
        return not any(host in path for host in BLOCKED_HOSTS)
    image_root = Path(
        os.environ.get("SMARTDESTINATION_IMAGE_DIR", "").strip()
        or (root / "data" / "images")
    ).expanduser()
    if path.startswith("data/images/"):
        return (image_root / path.split("/", 2)[-1]).is_file()
    if os.path.isabs(path):
        candidate = Path(path)
        legacy_root = os.environ.get("SMARTDESTINATION_LEGACY_IMAGE_DIR", "").strip()
        if legacy_root:
            try:
                relative = candidate.resolve().relative_to(Path(legacy_root).expanduser().resolve())
                return (image_root / relative).is_file()
            except (OSError, ValueError):
                pass
        try:
            candidate.resolve().relative_to(image_root.resolve())
            return candidate.is_file()
        except (OSError, ValueError):
            return False
    return False


def _manifest_path(root: Path) -> Path:
    configured = os.environ.get("SMARTDESTINATION_IMAGE_MANIFEST", "").strip()
    return Path(configured).expanduser() if configured else root / MANIFEST_RELATIVE


def _read_rows(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text.lstrip("\ufeff"))))


def _remote_manifest(timeout: float = 5.0) -> str:
    """Manifest from the image branch (where admin uploads are synced), best effort."""
    # Production deployments keep image metadata on the server. Remote
    # manifest fetching is opt-in for hosted environments that explicitly use it.
    if os.getenv("SMARTDESTINATION_ALLOW_REMOTE_IMAGE_MANIFEST", "").strip().lower() not in {"1", "true", "yes"}:
        return ""
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    branch = os.getenv("GITHUB_IMAGE_BRANCH", "").strip()
    if not (repo and branch):
        return ""
    url = f"https://raw.githubusercontent.com/{repo}/{branch}/{MANIFEST_RELATIVE}"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310 - fixed https host
            return resp.read().decode("utf-8-sig")
    except Exception:
        return ""


def manifest_links(root: Path, remote_text: str = "") -> dict[str, list[str]]:
    """``{destination_id: [image paths]}``; the image-branch manifest wins per destination."""
    links: dict[str, list[str]] = {}
    sources = []
    local = _manifest_path(root)
    if local.is_file():
        sources.append(local.read_text(encoding="utf-8-sig"))
    if remote_text:
        sources.append(remote_text)
    for text in sources:
        for row in _read_rows(text):
            dest = (row.get("destination_id") or "").strip()
            paths = [p for p in _split(row.get("image_path", "")) if _usable(p, root)]
            if dest and paths:
                links[dest] = paths
    return links


def recover_image_links(db_path: str, root: Path, *, dry_run: bool = False,
                        remote_text: str | None = None) -> dict[str, Any]:
    """Fill empty ``destinations.image_path`` values from the manifest."""
    if remote_text is None:
        remote_text = _remote_manifest()
    links = manifest_links(root, remote_text)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    plan: list[dict[str, Any]] = []
    skipped_filled = 0
    try:
        for dest, paths in links.items():
            if dest.startswith("CUSTOM-") and dest[7:].isdigit():
                row = conn.execute("SELECT id,image_path FROM destinations WHERE id=?",
                                   (int(dest[7:]),)).fetchone()
            else:
                row = conn.execute("SELECT id,image_path FROM destinations WHERE source_destination_id=?",
                                   (dest,)).fetchone()
            if row is None:
                continue
            if not _is_empty(row["image_path"]):
                skipped_filled += 1
                continue
            plan.append({"id": row["id"], "destination_id": dest, "images": paths})
        if plan and not dry_run:
            with conn:
                for item in plan:
                    # The WHERE clause re-checks emptiness so a concurrent edit is never overwritten.
                    conn.execute(
                        "UPDATE destinations SET image_path=? WHERE id=? "
                        "AND (image_path IS NULL OR TRIM(image_path) IN ('','[]'))",
                        (json.dumps(item["images"], ensure_ascii=False), item["id"]),
                    )
    finally:
        conn.close()
    result = {"manifest_destinations": len(links), "relinked": len(plan),
              "left_untouched_already_has_image": skipped_filled, "dry_run": dry_run}
    if plan and not dry_run:
        log.warning("Image recovery re-linked %d destination(s) from the manifest.", len(plan))
    return result
