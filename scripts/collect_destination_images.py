"""Download, validate and stage candidate photographs for missing destinations.

Run from the repository root:

    .venv\\Scripts\\python.exe scripts\\collect_destination_images.py

The script is read-only with respect to the database and the existing image
directory. Downloads are written to data/images/_review_2026-12-11/ and a
contact sheet is generated so each photograph can be checked visually before
anything is installed into the live catalogue.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.database import parse_image_list
DB_PATH = ROOT / "database" / "travel_project.db"
IMAGES_DIR = ROOT / "data" / "images"
STAGING_DIR = IMAGES_DIR / "_review_2026-12-11"
REPORTS_DIR = ROOT / "reports"
SHEETS_DIR = REPORTS_DIR / "image_contact_sheets_2026-12-11"
CANDIDATE_CSV = ROOT / "data" / "supporting" / "destination_image_review.csv"
OUT_CSV = REPORTS_DIR / "destination_image_downloads_2026-12-11.csv"
UA = (
    "SmartDestinationApp/1.0 "
    "(https://smart-destination-app.vercel.app; smartdestinationapp@example.org)"
)
MAX_PER_DESTINATION = 1
MIN_BYTES = 15_000
MIN_WIDTH = 500
MIN_HEIGHT = 300


def safe_key(destination_id: str, internal_id: int) -> str:
    value = str(destination_id or "").strip()
    if value and re.fullmatch(r"[A-Za-z0-9_-]{1,40}", value):
        return value
    return f"CUSTOM-{internal_id}"


def upload_url(value: str) -> str:
    """Use the accessible upload host instead of the blocked thumb host."""
    return (
        str(value)
        .replace("https://thumb.wikimedia.org/", "https://upload.wikimedia.org/")
        .split("?")[0]
    )


def fetch(url: str) -> tuple[bytes, str]:
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read(), response.headers.get("Content-Type", "")


def hash_existing_images() -> set[str]:
    hashes: set[str] = set()
    for path in IMAGES_DIR.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
            continue
        try:
            hashes.add(hashlib.sha256(path.read_bytes()).hexdigest())
        except OSError:
            continue
        # Also hash a normalised image so re-encoded duplicates are caught.
        try:
            with Image.open(path) as image:
                hashes.add(hashlib.sha256(image.convert("RGB").resize((64, 64)).tobytes()).hexdigest())
        except Exception:
            continue
    return hashes


def normalised_hash(image: Image.Image) -> str:
    thumb = image.convert("RGB").resize((64, 64))
    return hashlib.sha256(thumb.tobytes()).hexdigest()


def font(size: int = 16):
    for candidate in ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf"):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def contact_sheets(records: list[dict], columns: int = 3, rows: int = 4) -> list[str]:
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    cell_w, cell_h = 440, 340
    image_area = (cell_w - 20, 260)
    sheet_paths: list[str] = []
    per_sheet = columns * rows
    label_font = font(14)
    small_font = font(12)
    for sheet_index in range(0, len(records), per_sheet):
        batch = records[sheet_index:sheet_index + per_sheet]
        sheet = Image.new("RGB", (columns * cell_w, rows * cell_h), (24, 30, 27))
        draw = ImageDraw.Draw(sheet)
        for offset, record in enumerate(batch):
            col = offset % columns
            row = offset // columns
            x = col * cell_w + 10
            y = row * cell_h + 8
            try:
                with Image.open(record["staged_path"]) as image:
                    preview = image.convert("RGB")
                    preview.thumbnail(image_area)
            except Exception:
                preview = Image.new("RGB", (200, 150), (90, 30, 30))
            px = x + (image_area[0] - preview.width) // 2
            py = y + (image_area[1] - preview.height) // 2
            sheet.paste(preview, (px, py))
            label = f'{record["destination_id"]} · {record["destination_name"]}'
            title = record["commons_file_title"].replace("File:", "")
            for line_index, text in enumerate((label[:58], title[:64])):
                draw.text(
                    (x, y + image_area[1] + 4 + line_index * 18),
                    text,
                    fill=(240, 240, 230),
                    font=label_font if line_index == 0 else small_font,
                )
        path = SHEETS_DIR / f"sheet_{sheet_index // per_sheet + 1:02d}.jpg"
        sheet.save(path, "JPEG", quality=88)
        sheet_paths.append(str(path))
    return sheet_paths


def main() -> int:
    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    SHEETS_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    destinations = [dict(row) for row in conn.execute(
        """
        SELECT id, source_destination_id, name, destination_name,
               state_region, town_or_area, image_path, popularity_level, category
        FROM destinations ORDER BY id
        """
    )]
    conn.close()

    missing = [row for row in destinations if not parse_image_list(row.get("image_path"))]
    missing_by_id = {str(row["source_destination_id"]): row for row in missing}

    candidates = pd.read_csv(CANDIDATE_CSV, encoding="utf-8-sig")
    candidates["destination_id"] = candidates["destination_id"].astype(str)
    candidates = candidates[
        candidates["destination_id"].isin(missing_by_id)
        & candidates["relevance_triage_status"].eq("name_match")
        & candidates["license_status"].eq("candidate_license_check_passed")
    ].copy()
    candidates["town_ok"] = candidates["town_or_area_text_match"].fillna(False).astype(bool)
    candidates = candidates.sort_values(
        ["town_ok", "destination_name_match_score"],
        ascending=[False, False],
    )

    existing_hashes = hash_existing_images()
    seen_files: set[str] = set()
    seen_urls: set[str] = set()
    records: list[dict] = []
    failures: list[dict] = []
    duplicates: list[dict] = []

    for destination_id, group in candidates.groupby("destination_id", sort=False):
        destination = missing_by_id[destination_id]
        selected = 0
        for _, candidate in group.iterrows():
            if selected >= MAX_PER_DESTINATION:
                break
            file_title = str(candidate["commons_file_title"]).strip()
            url = upload_url(candidate["image_url"])
            if file_title in seen_files or url in seen_urls:
                duplicates.append({
                    "destination_id": destination_id,
                    "destination_name": destination["name"],
                    "commons_file_title": file_title,
                    "reason": "same source image already used for another destination",
                })
                continue
            key = safe_key(destination_id, destination["id"])
            try:
                content, content_type = fetch(url)
                if not content_type.startswith("image/"):
                    raise ValueError(f"unexpected content type {content_type}")
                if len(content) < MIN_BYTES:
                    raise ValueError(f"file too small ({len(content)} bytes)")
                with Image.open(io.BytesIO(content)) as probe:
                    probe.verify()
                with Image.open(io.BytesIO(content)) as image:
                    if image.width < MIN_WIDTH or image.height < MIN_HEIGHT:
                        raise ValueError(f"image too small ({image.width}x{image.height})")
                    if image.width / image.height > 5 or image.height / image.width > 5:
                        raise ValueError(f"unsuitable aspect ratio ({image.width}x{image.height})")
                    rgb = image.convert("RGB")
                    perceptual = normalised_hash(rgb)
                    raw_hash = hashlib.sha256(content).hexdigest()
                    if perceptual in existing_hashes or raw_hash in existing_hashes:
                        raise ValueError("duplicate of an existing local image")
                    if perceptual in {row["perceptual_hash"] for row in records}:
                        raise ValueError("duplicate of another newly downloaded image")
                    staged_path = STAGING_DIR / f"{key}.jpg"
                    rgb.save(staged_path, "JPEG", quality=90, optimize=True)
                    size = staged_path.stat().st_size
                    records.append({
                        "destination_id": destination_id,
                        "destination_name": destination["name"],
                        "destination_db_id": destination["id"],
                        "state_region": destination.get("state_region") or "",
                        "town_or_area": destination.get("town_or_area") or "",
                        "local_filename": staged_path.name,
                        "staged_path": str(staged_path),
                        "final_filename": f"{key}.jpg",
                        "original_image_url": candidate["image_url"],
                        "download_url": url,
                        "file_page_url": candidate["file_page_url"],
                        "source_website": "Wikimedia Commons (via Openverse metadata)",
                        "commons_file_title": file_title,
                        "author": candidate["photographer_or_author"],
                        "license": candidate["license"],
                        "license_url": candidate["license_url"],
                        "credit": candidate.get("credit", ""),
                        "width": rgb.width,
                        "height": rgb.height,
                        "bytes": size,
                        "sha256": hashlib.sha256(staged_path.read_bytes()).hexdigest(),
                        "perceptual_hash": perceptual,
                        "collection_status": "downloaded_pending_visual_review",
                        "notes": "",
                    })
                    seen_files.add(file_title)
                    seen_urls.add(url)
                    selected += 1
            except Exception as exc:
                failures.append({
                    "destination_id": destination_id,
                    "destination_name": destination["name"],
                    "commons_file_title": file_title,
                    "download_url": url,
                    "error": f"{type(exc).__name__}: {exc}",
                })

    frame = pd.DataFrame(records)
    if not frame.empty:
        frame.drop(columns=["staged_path", "perceptual_hash"]).to_csv(
            OUT_CSV, index=False, encoding="utf-8-sig"
        )
    sheets = contact_sheets(records) if records else []

    summary = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_destinations": len(destinations),
        "missing_destinations": len(missing),
        "missing_with_name_match_candidate": int(
            candidates["destination_id"].nunique()
        ),
        "downloaded": len(records),
        "failed": len(failures),
        "duplicates_avoided": len(duplicates),
        "contact_sheets": sheets,
        "staging_dir": str(STAGING_DIR),
        "failures": failures,
        "duplicates": duplicates,
    }
    (REPORTS_DIR / "destination_image_download_summary_2026-12-11.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({key: value for key, value in summary.items() if key not in {"failures", "duplicates"}}, ensure_ascii=False, indent=2))
    if failures:
        print(f"{len(failures)} download failures (see JSON report)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
