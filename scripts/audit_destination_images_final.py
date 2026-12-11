"""Final, display-oriented destination image audit (2026-12-11).

Unlike the earlier DB-only audit, this script uses the same catalogue the API
serves: ``get_all_destinations`` applies the image manifest overlay. A
destination is counted as usable only when the resolved path points at a local
file that exists, or at an HTTP host other than the known-blocked
``thumb.wikimedia.org`` / ``commons.wikimedia.org`` API host.

Writes:
  reports/destination_image_final_audit_2026-12-11.json
  reports/destination_image_final_audit_2026-12-11.csv
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.database import BASE_DIR, get_all_destinations, parse_image_list

REPORTS = ROOT / "reports"
OUT_JSON = REPORTS / "destination_image_final_audit_2026-12-11.json"
OUT_CSV = REPORTS / "destination_image_final_audit_2026-12-11.csv"
INSTALL_SUMMARY = REPORTS / "image_installation_summary_2026-12-11.json"
CANDIDATE_SUMMARY = REPORTS / "destination_image_download_summary_2026-12-11.json"
BLOCKED_SUMMARY = REPORTS / "blocked_manifest_summary.json"
LOG_CSV = ROOT / "data" / "supporting" / "collected_images_log_2026-12-11.csv"


def local_path(value: str) -> str | None:
    value = value.strip().replace("\\", "/")
    if value.startswith("/media/images/"):
        value = "data/images/" + value.split("/media/images/", 1)[1]
    if value.startswith("data/images/") and (ROOT / value).is_file():
        return value
    return None


def classify(images: list[str]) -> tuple[str, list[str]]:
    kinds: list[str] = []
    for value in images:
        if value.startswith(("http://", "https://", "data:image/")):
            host = urlparse(value).netloc if value.startswith("http") else ""
            if host == "raw.githubusercontent.com":
                local = value.split("/main/", 1)[-1]
                kinds.append("repo_file" if (ROOT / local).is_file() else "repo_missing")
            elif host in {"thumb.wikimedia.org", "commons.wikimedia.org"}:
                kinds.append("blocked_thumb")
            else:
                kinds.append("external_http")
        elif local_path(value):
            kinds.append("local_file")
        else:
            kinds.append("local_missing")
    if not kinds:
        return "no_image", kinds
    if "local_file" in kinds:
        return "local_file", kinds
    if "repo_file" in kinds:
        return "repo_file", kinds
    if "external_http" in kinds:
        return "external_http", kinds
    if "blocked_thumb" in kinds:
        return "blocked_thumb", kinds
    return "broken", kinds


def main() -> int:
    catalogue = get_all_destinations()
    rows = []
    counts: Counter[str] = Counter()
    for _, record in catalogue.iterrows():
        images = parse_image_list(record.get("image_path"))
        status, kinds = classify(images)
        counts[status] += 1
        rows.append({
            "internal_id": int(record["id"]),
            "destination_id": str(record.get("source_destination_id") or ""),
            "destination_name": record.get("name") or record.get("destination_name") or "",
            "state_region": record.get("state_region") or record.get("region") or "",
            "town_or_area": record.get("town_or_area") or "",
            "resolved_image_path": str(record.get("image_path") or ""),
            "status": status,
            "sources": ";".join(kinds),
        })

    frame = pd.DataFrame(rows)
    frame.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

    manifest = pd.read_csv(ROOT / "data" / "supporting" / "destination_images.csv", encoding="utf-8-sig")
    installed_log = pd.read_csv(LOG_CSV, encoding="utf-8-sig") if LOG_CSV.exists() else pd.DataFrame()
    install_summary = json.loads(INSTALL_SUMMARY.read_text(encoding="utf-8")) if INSTALL_SUMMARY.exists() else {}
    candidate_summary = json.loads(CANDIDATE_SUMMARY.read_text(encoding="utf-8")) if CANDIDATE_SUMMARY.exists() else {}
    blocked_summary = json.loads(BLOCKED_SUMMARY.read_text(encoding="utf-8")) if BLOCKED_SUMMARY.exists() else {}

    integrity = []
    if not installed_log.empty:
        for _, item in installed_log.iterrows():
            path = ROOT / str(item["local_path"])
            try:
                with Image.open(path) as image:
                    image.verify()
                with Image.open(path) as image:
                    width, height = image.size
                integrity.append({
                    "destination_id": item["destination_id"],
                    "file": item["local_filename"],
                    "valid": width >= 160 and height >= 120,
                    "width": width,
                    "height": height,
                    "bytes": path.stat().st_size,
                })
            except Exception as exc:
                integrity.append({
                    "destination_id": item["destination_id"],
                    "file": item["local_filename"],
                    "valid": False,
                    "error": f"{type(exc).__name__}: {exc}",
                })

    total = len(frame)
    usable = counts["local_file"] + counts["repo_file"] + counts["external_http"]
    summary = {
        "generated_at": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_destinations": total,
        "status_counts": dict(counts),
        "usable_images": usable,
        "usable_percent": round(usable * 100 / total, 2) if total else 0,
        "local_displayable_images": counts["local_file"],
        "external_http_images": counts["external_http"],
        "unavailable_or_blocked": counts["blocked_thumb"] + counts["broken"] + counts["local_missing"] + counts["repo_missing"],
        "no_image": counts["no_image"],
        "manifest_rows": len(manifest),
        "installed_this_run": int(install_summary.get("installed", 0)),
        "installed_ids": install_summary.get("installed_ids", []),
        "rejected_after_visual_review": install_summary.get("rejected_needs_review", []),
        "candidate_downloads": {
            "downloaded": candidate_summary.get("downloaded", 0),
            "failed": candidate_summary.get("failed", 0),
            "duplicates_avoided": candidate_summary.get("duplicates_avoided", 0),
        },
        "manifest_conversions": {
            "downloaded": blocked_summary.get("downloaded", 0),
            "failed": blocked_summary.get("failed", 0),
            "duplicates_avoided": blocked_summary.get("duplicates_avoided", 0),
        },
        "installed_file_integrity": {
            "checked": len(integrity),
            "valid": sum(1 for item in integrity if item["valid"]),
            "invalid": [item for item in integrity if not item["valid"]],
        },
    }
    OUT_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
