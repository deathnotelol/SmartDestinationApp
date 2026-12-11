"""GitHub-backed permanent image storage for admin uploads.

Binaries live in the GitHub repository under ``data/images/``; SQLite only
stores the resulting raw.githubusercontent.com URLs. Credentials come from
backend environment variables and are never logged or returned.

Environment:
    GITHUB_REPOSITORY    owner/repo
    GITHUB_TOKEN         token with Contents read/write
    GITHUB_IMAGE_BRANCH  branch that receives image commits (default: GITHUB_BRANCH,
                         then "main"). Use a branch other than the one Railway
                         deploys so uploads do not trigger redeployments.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Optional

from PIL import Image, ImageOps

API_ROOT = "https://api.github.com"
IMAGE_DIR = "data/images/uploads"
MANIFEST_PATH = "data/supporting/destination_images.csv"
MANIFEST_FIELDS = [
    "destination_id", "destination_name", "state_region", "town_or_area",
    "image_path", "source_url", "photographer", "license", "attribution",
    "is_primary", "image_status", "verification_status", "notes",
]
MAX_SIDE = 1600
JPEG_QUALITY = 82
_commit_lock = threading.Lock()


class GitHubStorageError(RuntimeError):
    pass


def settings() -> tuple[str, str, str]:
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    token = os.getenv("GITHUB_TOKEN", "").strip()
    # Fail closed: never silently fall back to the Railway deployment branch.
    # An explicit, separate branch prevents each admin image upload from
    # triggering a production redeploy.
    branch = os.getenv("GITHUB_IMAGE_BRANCH", "").strip()
    return repo, token, branch


def is_configured() -> bool:
    repo, token, image_branch = settings()
    deployment_branch = os.getenv("GITHUB_BRANCH", "main").strip() or "main"
    return bool(
        repo and token and image_branch
        and image_branch != deployment_branch
    )


def raw_url(repo: str, branch: str, path: str) -> str:
    return f"https://raw.githubusercontent.com/{repo}/{urllib.parse.quote(branch, safe='/')}/{path}"


def optimize_image(content: bytes) -> tuple[bytes, str]:
    """Return (bytes, extension): EXIF-rotated, metadata-free, <=1600px JPEG.

    The original bytes are kept only when they are already smaller than the
    optimised result and need no resizing.
    """
    with Image.open(io.BytesIO(content)) as img:
        original_format = img.format
        img = ImageOps.exif_transpose(img)
        resized = max(img.size) > MAX_SIDE
        if resized:
            img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
        if img.mode in ("RGBA", "LA", "P"):
            rgba = img.convert("RGBA")
            background = Image.new("RGB", rgba.size, (255, 255, 255))
            background.paste(rgba, mask=rgba.split()[-1])
            img = background
        else:
            img = img.convert("RGB")
        out = io.BytesIO()
        img.save(out, "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)
    optimized = out.getvalue()
    if not resized and original_format == "JPEG" and len(content) <= len(optimized):
        return content, ".jpg"
    return optimized, ".jpg"


def content_name(data: bytes, ext: str) -> str:
    return hashlib.sha256(data).hexdigest()[:16] + ext


def _request(method: str, path: str, payload: Optional[dict] = None, *, ok_404: bool = False) -> Any:
    repo, token, _ = settings()
    url = API_ROOT + "/repos/" + repo + path
    body = json.dumps(payload).encode() if payload is not None else None
    last: Optional[Exception] = None
    for attempt in range(5):
        req = urllib.request.Request(url, data=body, method=method, headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "smartdestination-backend",
        })
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            if exc.code == 404 and ok_404:
                return None
            last = exc
            retryable = exc.code in (409, 429, 500, 502, 503, 504) or (
                exc.code == 403 and (exc.headers.get("Retry-After")
                                     or exc.headers.get("X-RateLimit-Remaining") == "0"))
            if not retryable:
                break
            delay = 1.5 * (attempt + 1)
            retry_after = exc.headers.get("Retry-After")
            if retry_after and retry_after.isdigit():
                delay = int(retry_after)
            elif exc.headers.get("X-RateLimit-Remaining") == "0":
                reset = exc.headers.get("X-RateLimit-Reset", "")
                if reset.isdigit():
                    delay = max(1, int(reset) - int(time.time()))
            if delay > 30:
                raise GitHubStorageError("GitHub rate limit reached; retry in %ds." % delay)
            time.sleep(delay)
        except (urllib.error.URLError, TimeoutError) as exc:
            last = exc
            time.sleep(1.5 * (attempt + 1))
    # Do not include headers or the token in the message.
    code = getattr(last, "code", "network")
    raise GitHubStorageError("GitHub storage request failed (%s)." % code)


def _ensure_branch(branch: str) -> str:
    """Return the branch head SHA, creating the branch from the default branch."""
    ref = _request("GET", "/git/ref/heads/" + urllib.parse.quote(branch, safe="/"), ok_404=True)
    if ref:
        return ref["object"]["sha"]
    default = _request("GET", "")["default_branch"]
    base = _request("GET", "/git/ref/heads/" + urllib.parse.quote(default, safe="/"))["object"]["sha"]
    _request("POST", "/git/refs", {"ref": "refs/heads/" + branch, "sha": base})
    return base


def _exists(path: str, branch: str) -> bool:
    found = _request("GET", "/contents/%s?ref=%s" % (urllib.parse.quote(path), urllib.parse.quote(branch)), ok_404=True)
    return found is not None


def commit_files(files: dict[str, bytes], message: str) -> list[str]:
    """Commit ``{repo_path: bytes}`` in ONE commit; skip files that already exist.

    Returns the paths that exist on the branch afterwards.
    """
    repo, token, branch = settings()
    if not is_configured():
        raise GitHubStorageError(
            "GitHub image storage requires GITHUB_REPOSITORY, GITHUB_TOKEN, "
            "and GITHUB_IMAGE_BRANCH set to a branch different from the deployment branch."
        )
    with _commit_lock:
        head = _ensure_branch(branch)
        new = {p: b for p, b in files.items() if not _exists(p, branch)}
        if new:
            tree_items = []
            for path, data in new.items():
                blob = _request("POST", "/git/blobs", {
                    "content": base64.b64encode(data).decode(), "encoding": "base64"})
                tree_items.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
            base_tree = _request("GET", "/git/commits/" + head)["tree"]["sha"]
            tree = _request("POST", "/git/trees", {"base_tree": base_tree, "tree": tree_items})
            commit = _request("POST", "/git/commits", {
                "message": message, "tree": tree["sha"], "parents": [head]})
            _request("PATCH", "/git/refs/heads/" + urllib.parse.quote(branch, safe="/"),
                     {"sha": commit["sha"], "force": False})
    return list(files)


def upload_images(items: list[tuple[str, bytes]]) -> list[dict[str, str]]:
    """Store optimised image bytes; ``items`` is ``[(filename, bytes)]``."""
    repo, _, branch = settings()
    paths = {IMAGE_DIR + "/" + name: data for name, data in items}
    commit_files(paths, "Upload %d destination image(s)" % len(paths))
    return [{"name": name, "path": IMAGE_DIR + "/" + name,
             "url": raw_url(repo, branch, IMAGE_DIR + "/" + name)} for name, _ in items]


def sync_manifest(destination_id: str, name: str, region: str, town: str, image_urls: list[str]) -> bool:
    """Upsert this destination's row in destination_images.csv on the image branch.

    Only raw GitHub URLs for this repository are mirrored. Returns True when a
    commit was made; no commit happens when the row already matches.
    """
    repo, token, branch = settings()
    prefix = "https://raw.githubusercontent.com/" + repo + "/"
    urls = [u for u in image_urls if u.startswith(prefix)]
    if not (repo and token and urls and destination_id):
        return False
    with _commit_lock:
        head = _ensure_branch(branch)
        current = _request("GET", "/contents/%s?ref=%s" % (MANIFEST_PATH, urllib.parse.quote(branch)), ok_404=True)
        text = base64.b64decode(current["content"]).decode("utf-8-sig") if current else ""
        reader = csv.DictReader(io.StringIO(text)) if text else None
        fields = list(reader.fieldnames or MANIFEST_FIELDS) if reader else list(MANIFEST_FIELDS)
        rows = list(reader) if reader else []
        for f in MANIFEST_FIELDS:
            if f not in fields:
                fields.append(f)
        joined = ", ".join(dict.fromkeys(urls))
        row = next((r for r in rows if r.get("destination_id") == destination_id), None)
        if row and row.get("image_path") == joined:
            return False
        if row is None:
            row = {f: "" for f in fields}
            rows.append(row)
        row.update({
            "destination_id": destination_id, "destination_name": name,
            "state_region": region, "town_or_area": town, "image_path": joined,
            "is_primary": "1", "image_status": "manual_upload",
            "verification_status": "manually_uploaded_by_project_team",
            "notes": "Admin upload; stored in repository data/images/uploads.",
        })
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        blob = _request("POST", "/git/blobs", {
            "content": base64.b64encode(("\ufeff" + out.getvalue()).encode("utf-8")).decode(),
            "encoding": "base64"})
        base_tree = _request("GET", "/git/commits/" + head)["tree"]["sha"]
        tree = _request("POST", "/git/trees", {"base_tree": base_tree, "tree": [
            {"path": MANIFEST_PATH, "mode": "100644", "type": "blob", "sha": blob["sha"]}]})
        commit = _request("POST", "/git/commits", {
            "message": "Sync image manifest for %s" % destination_id,
            "tree": tree["sha"], "parents": [head]})
        _request("PATCH", "/git/refs/heads/" + urllib.parse.quote(branch, safe="/"),
                 {"sha": commit["sha"], "force": False})
    return True
