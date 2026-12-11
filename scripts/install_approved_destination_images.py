"""Install visually approved photographs into the live local catalogue.

Inputs are the two review batches produced on 2026-12-11:

* ``reports/blocked_manifest_index.csv``  (Commons thumbnails converted to files)
* ``reports/destination_image_downloads_2026-12-11.csv`` (name-match candidates)

Only destination IDs listed in ``APPROVED`` below are installed. Everything
else stays in the review folders and is reported as ``needs_review``. Existing
files are never overwritten; collisions are skipped and logged.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import sys
import time
from pathlib import Path

import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DB_PATH = ROOT / "database" / "travel_project.db"
IMAGES = ROOT / "data" / "images"
STAGING_BLOCKED = IMAGES / "_review_2026-12-11" / "manifest"
STAGING_CANDIDATE = IMAGES / "_review_2026-12-11"
MANIFEST = ROOT / "data" / "supporting" / "destination_images.csv"
BLOCKED_INDEX = ROOT / "reports" / "blocked_manifest_index.csv"
CANDIDATE_INDEX = ROOT / "reports" / "destination_image_downloads_2026-12-11.csv"
REVIEW_ALL = ROOT / "data" / "supporting" / "destination_image_review.csv"
LOG_CSV = ROOT / "data" / "supporting" / "collected_images_log_2026-12-11.csv"
SUMMARY_JSON = ROOT / "reports" / "image_installation_summary_2026-12-11.json"

# Visually inspected and rejected as a wrong place or an unusable crop.
REJECTED = {
    "MM042", "MM068", "MM079", "MM103", "MM104", "MM111", "MM160", "MM174",
    "MM211", "MM212", "MM214", "MM216", "MM217", "MM231", "MM237", "MM296",
    "MM326", "MM375", "MM471", "MM573", "MM576", "MM794", "MM881", "MM882",
    "MM883", "MM884",
}

# Name-match candidates that were visually confirmed and are still missing.
CANDIDATE_APPROVED = {
    "MM1004", "MM410", "MM425", "MM137", "MM179", "MM285", "MM286",
    "MM293", "MM089", "MM353", "MM084", "MM251", "MM395",
}

# MM395 was replaced by a better manually selected photograph.
SOURCE_OVERRIDE = {
    "MM395": {
        "commons_file_title": "Kinpun",
        "file_page_url": "https://www.flickr.com/photos/38102495@N00/8432674543",
        "author": "jasoneppink",
        "license": "CC BY 2.0",
        "original_image_url": "https://live.staticflickr.com/8216/8432674543_2973b79340_b.jpg",
        "source_website": "Flickr",
    }
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest_note(original: str, file_title: str) -> str:
    return (
        " Photograph downloaded from a blocked thumb.wikimedia.org link via "
        "upload.wikimedia.org, converted to a local JPEG and visually reviewed "
        f"2026-12-11. Original file reference: {file_title}. "
        f"Original thumbnail URL: {original}"
    )


def main() -> int:
    blocked = pd.read_csv(BLOCKED_INDEX, encoding="utf-8-sig")
    blocked["destination_id"] = blocked["destination_id"].astype(str)
    candidates = pd.read_csv(CANDIDATE_INDEX, encoding="utf-8-sig")
    candidates["destination_id"] = candidates["destination_id"].astype(str)
    review = pd.read_csv(REVIEW_ALL, encoding="utf-8-sig")
    review["destination_id"] = review["destination_id"].astype(str)
    manifest = pd.read_csv(MANIFEST, encoding="utf-8-sig")

    if LOG_CSV.exists():
        log = pd.read_csv(LOG_CSV, encoding="utf-8-sig")
    else:
        log = pd.DataFrame()

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    existing_ids = {
        row["source_destination_id"]: row["id"]
        for row in conn.execute("SELECT id, source_destination_id FROM destinations")
    }
    current_images = {
        row["source_destination_id"]: str(row["image_path"] or "").strip()
        for row in conn.execute("SELECT source_destination_id, image_path FROM destinations")
    }

    def already_usable(value: str) -> bool:
        if not value:
            return False
        for token in value.replace("\\", "/").split(","):
            token = token.strip()
            if token.startswith(("http://", "https://", "data:image/")):
                if "thumb.wikimedia.org" in token:
                    continue
                return True
            if token.startswith("/media/images/"):
                token = "data/images/" + token.split("/media/images/", 1)[1]
            if token.startswith("data/images/") and (ROOT / token).is_file():
                return True
        return False

    installed: list[dict] = []
    skipped: list[dict] = []
    failed: list[dict] = []

    def install(record: dict, staged: Path) -> None:
        destination_id = record["destination_id"]
        if already_usable(current_images.get(destination_id, "")):
            skipped.append({
                "destination_id": destination_id,
                "destination_name": record["destination_name"],
                "reason": "destination already has a usable image; not replaced",
                "path": current_images.get(destination_id, ""),
            })
            return
        target = IMAGES / f"{destination_id}.jpg"
        if target.exists():
            skipped.append({
                "destination_id": destination_id,
                "destination_name": record["destination_name"],
                "reason": "target file already exists; not overwritten",
                "path": str(target),
            })
            return
        try:
            with Image.open(staged) as image:
                width, height = image.size
                image.verify()
            shutil.copy2(staged, target)
            digest = sha256(target)
            conn.execute(
                "UPDATE destinations SET image_path=? WHERE source_destination_id=?",
                (f"data/images/{destination_id}.jpg", destination_id),
            )
            row = {
                "destination_id": destination_id,
                "destination_name": record["destination_name"],
                "local_filename": target.name,
                "local_path": f"data/images/{destination_id}.jpg",
                "original_url": record.get("original_image_url", record.get("download_url", "")),
                "source_page": record.get("source_page", record.get("file_page_url", "")),
                "source_website": record.get("source_website", ""),
                "author": record.get("author", record.get("photographer", "")),
                "license": record.get("license", ""),
                "file_title": record.get("commons_file_title", record.get("file_title", "")),
                "width": width,
                "height": height,
                "bytes": target.stat().st_size,
                "sha256": digest,
                "collection_status": "installed_visual_match_checked_2026-12-11",
                "notes": record.get("notes", ""),
            }
            installed.append(row)
        except Exception as exc:
            failed.append({
                "destination_id": destination_id,
                "destination_name": record["destination_name"],
                "error": f"{type(exc).__name__}: {exc}",
            })

    # 1. Manifest thumbnails that were converted to local files.
    for _, row in blocked.iterrows():
        destination_id = str(row["destination_id"])
        if destination_id in REJECTED:
            continue
        staged = STAGING_BLOCKED / f"{destination_id}.jpg"
        if not staged.exists():
            failed.append({"destination_id": destination_id, "destination_name": row["destination_name"], "error": "staged file missing"})
            continue
        record = {
            "destination_id": destination_id,
            "destination_name": row["destination_name"],
            "original_image_url": row.get("original_thumb_url", ""),
            "download_url": row.get("download_url", ""),
            "source_page": row.get("source_page", ""),
            "source_website": "Wikimedia Commons",
            "author": row.get("photographer", ""),
            "license": row.get("license", ""),
            "file_title": row.get("file_title", ""),
            "notes": "",
        }
        install(record, staged)

    # 2. Additional visually confirmed name-match candidates.
    for destination_id in sorted(CANDIDATE_APPROVED):
        staged = STAGING_CANDIDATE / f"{destination_id}.jpg"
        if not staged.exists():
            failed.append({"destination_id": destination_id, "destination_name": "", "error": "staged candidate file missing"})
            continue
        if destination_id in SOURCE_OVERRIDE:
            meta = SOURCE_OVERRIDE[destination_id]
            record = {
                "destination_id": destination_id,
                "destination_name": candidates.loc[candidates.destination_id.eq(destination_id), "destination_name"].iloc[0],
                "original_image_url": meta["original_image_url"],
                "source_page": meta["file_page_url"],
                "source_website": meta["source_website"],
                "author": meta["author"],
                "license": meta["license"],
                "file_title": meta["commons_file_title"],
                "notes": "Manually selected and visually checked.",
            }
        else:
            matches = candidates[candidates.destination_id.eq(destination_id)]
            if matches.empty:
                failed.append({"destination_id": destination_id, "destination_name": "", "error": "candidate metadata missing"})
                continue
            row = matches.iloc[0]
            host = "Flickr" if "flickr" in str(row["original_image_url"]) else "Wikimedia Commons"
            record = {
                "destination_id": destination_id,
                "destination_name": row["destination_name"],
                "original_image_url": row["original_image_url"],
                "source_page": row.get("file_page_url", ""),
                "source_website": host,
                "author": row.get("author", ""),
                "license": row.get("license", ""),
                "file_title": row.get("commons_file_title", ""),
                "notes": "Name-match candidate; visually checked 2026-12-11.",
            }
        install(record, staged)

    conn.commit()
    conn.close()

    # 3. Update the manifest so Streamlit and the API agree with the DB.
    manifest["destination_id"] = manifest["destination_id"].astype(str)
    manifest_by_id = manifest.set_index("destination_id")
    new_rows = []
    for row in installed:
        destination_id = row["destination_id"]
        note = manifest_note(row["original_url"], row["file_title"])
        if destination_id in manifest_by_id.index:
            index = manifest_by_id.index.get_loc(destination_id)
            if isinstance(index, int):
                index = [index]
            for position in index:
                manifest.iloc[position, manifest.columns.get_loc("image_path")] = row["local_path"]
                manifest.iloc[position, manifest.columns.get_loc("image_status")] = "manual_upload"
                manifest.iloc[position, manifest.columns.get_loc("verification_status")] = "visual_and_license_checked_2026-12-11"
                manifest.iloc[position, manifest.columns.get_loc("is_primary")] = 1
                if not str(manifest.iloc[position, manifest.columns.get_loc("photographer")] or "").strip():
                    manifest.iloc[position, manifest.columns.get_loc("photographer")] = row["author"]
                if not str(manifest.iloc[position, manifest.columns.get_loc("license")] or "").strip():
                    manifest.iloc[position, manifest.columns.get_loc("license")] = row["license"]
                manifest.iloc[position, manifest.columns.get_loc("notes")] = (
                    str(manifest.iloc[position, manifest.columns.get_loc("notes")] or "") + note
                )
        else:
            new_rows.append({
                "destination_id": destination_id,
                "destination_name": row["destination_name"],
                "state_region": "",
                "town_or_area": "",
                "image_path": row["local_path"],
                "source_url": row["source_page"],
                "photographer": row["author"],
                "license": row["license"],
                "attribution": f'{row["author"]} ({row["license"]}), via {row["source_website"]}',
                "is_primary": 1,
                "image_status": "manual_upload",
                "verification_status": "visual_and_license_checked_2026-12-11",
                "notes": note.strip(),
            })
    if new_rows:
        manifest = pd.concat([manifest, pd.DataFrame(new_rows)], ignore_index=True)
    manifest.to_csv(MANIFEST, index=False, encoding="utf-8-sig")

    log_frame = pd.DataFrame(installed)
    if not log.empty:
        log_frame = pd.concat([log, log_frame], ignore_index=True)
    log_frame.to_csv(LOG_CSV, index=False, encoding="utf-8-sig")

    summary = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "installed": len(installed),
        "skipped": skipped,
        "failed": failed,
        "rejected_needs_review": sorted(REJECTED),
        "installed_ids": [row["destination_id"] for row in installed],
        "log": str(LOG_CSV),
    }
    SUMMARY_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in {"installed_ids"}}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
