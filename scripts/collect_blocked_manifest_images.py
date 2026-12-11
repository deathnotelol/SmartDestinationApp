"""Convert blocked Wikimedia thumbnails into local, displayable image files.

The image manifest stores many ``thumb.wikimedia.org`` URLs that some networks
cannot reach. The same thumbnails are served by ``upload.wikimedia.org``. This
script downloads them into a review directory, validates the bytes with PIL,
skips duplicates, and builds contact sheets so every photograph can be checked
before it is installed.

Run from the repository root:

    .venv\\Scripts\\python.exe scripts\\collect_blocked_manifest_images.py
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

IMAGES_DIR = ROOT / "data" / "images"
MANIFEST = ROOT / "data" / "supporting" / "destination_images.csv"
STAGING = IMAGES_DIR / "_review_2026-12-11" / "manifest"
REPORTS = ROOT / "reports"
SHEETS = REPORTS / "manifest_review_sheets_2026-12-11"
INDEX_CSV = REPORTS / "blocked_manifest_index.csv"
SUMMARY_JSON = REPORTS / "blocked_manifest_summary.json"
UA = (
    "SmartDestinationApp/1.0 "
    "(https://smart-destination-app.vercel.app; smartdestinationapp@example.org)"
)
MIN_BYTES = 12_000
MIN_WIDTH = 480
MIN_HEIGHT = 300


def font(size: int):
    for candidate in ("C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf"):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def normalised_hash(image: Image.Image) -> str:
    thumb = image.convert("RGB").resize((64, 64))
    return hashlib.sha256(thumb.tobytes()).hexdigest()


def existing_hashes() -> tuple[set[str], set[str]]:
    raw: set[str] = set()
    perceptual: set[str] = set()
    for path in IMAGES_DIR.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
            continue
        if STAGING.parent == path.parent:
            continue
        try:
            raw.add(hashlib.sha256(path.read_bytes()).hexdigest())
            with Image.open(path) as image:
                perceptual.add(normalised_hash(image))
        except Exception:
            continue
    return raw, perceptual


def fetch(url: str) -> tuple[bytes, str]:
    last_error: Exception | None = None
    for attempt in range(5):
        request = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read(), response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code != 429:
                raise
            time.sleep(4 + attempt * 4)
    raise last_error  # type: ignore[misc]


def contact_sheets(records: list[dict]) -> list[str]:
    SHEETS.mkdir(parents=True, exist_ok=True)
    cols, rows = 4, 5
    cell_w, cell_h = 330, 300
    area = (310, 220)
    per_sheet = cols * rows
    title_font, small_font = font(13), font(11)
    paths: list[str] = []
    for start in range(0, len(records), per_sheet):
        batch = records[start:start + per_sheet]
        sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), (20, 26, 23))
        draw = ImageDraw.Draw(sheet)
        for offset, record in enumerate(batch):
            col, row = offset % cols, offset // cols
            x, y = col * cell_w + 8, row * cell_h + 5
            try:
                with Image.open(record["staged_path"]) as image:
                    preview = image.convert("RGB")
                    preview.thumbnail(area)
            except Exception:
                preview = Image.new("RGB", (160, 120), (90, 30, 30))
            sheet.paste(preview, (x + (area[0] - preview.width) // 2, y + (area[1] - preview.height) // 2))
            draw.text((x, y + area[1] + 2), f"#{record['seq']} {record['destination_id']}"[:44], fill=(255, 235, 120), font=title_font)
            draw.text((x, y + area[1] + 17), str(record["destination_name"])[:44], fill=(245, 245, 235), font=small_font)
            draw.text((x, y + area[1] + 31), str(record["file_title"])[:50], fill=(170, 190, 170), font=small_font)
        path = SHEETS / f"m_{start // per_sheet + 1:02d}.jpg"
        sheet.save(path, "JPEG", quality=88)
        paths.append(str(path))
    return paths


def main() -> int:
    STAGING.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    manifest = pd.read_csv(MANIFEST, encoding="utf-8-sig")
    manifest["destination_id"] = manifest["destination_id"].astype(str)
    paths = manifest["image_path"].fillna("").astype(str)
    blocked = manifest[
        paths.str.contains("thumb.wikimedia.org")
        & ~paths.str.contains("raw.githubusercontent")
    ].copy()

    raw_hashes, perceptual_hashes = existing_hashes()
    records: list[dict] = []
    failures: list[dict] = []
    duplicates: list[dict] = []
    seen_perceptual: set[str] = set()

    for _, row in blocked.iterrows():
        destination_id = row["destination_id"]
        original = str(row["image_path"]).strip().split(",")[0].strip()
        url = (
            original.replace("https://thumb.wikimedia.org/", "https://upload.wikimedia.org/")
            .split("?")[0]
        )
        file_title = original.rsplit("/", 1)[-1].split("?")[0]
        staged = STAGING / f"{destination_id}.jpg"
        if staged.exists():
            try:
                with Image.open(staged) as image:
                    width, height = image.size
                    rgb = image.convert("RGB")
                    perceptual = normalised_hash(rgb)
                records.append({
                    "seq": len(records) + 1,
                    "destination_id": destination_id,
                    "destination_name": row["destination_name"],
                    "state_region": row.get("state_region", ""),
                    "town_or_area": row.get("town_or_area", ""),
                    "file_title": file_title,
                    "original_thumb_url": original,
                    "download_url": url,
                    "source_page": row.get("source_url", ""),
                    "photographer": row.get("photographer", ""),
                    "license": row.get("license", ""),
                    "attribution": row.get("attribution", ""),
                    "image_status": row.get("image_status", ""),
                    "verification_status": row.get("verification_status", ""),
                    "staged_path": str(staged),
                    "width": width,
                    "height": height,
                    "bytes": staged.stat().st_size,
                    "perceptual_hash": perceptual,
                })
                seen_perceptual.add(perceptual)
                continue
            except Exception:
                pass
        try:
            content, content_type = fetch(url)
            time.sleep(1.2)
            if not content_type.startswith("image/"):
                raise ValueError(f"unexpected content type {content_type}")
            if len(content) < MIN_BYTES:
                raise ValueError(f"file too small ({len(content)} bytes)")
            with Image.open(io.BytesIO(content)) as probe:
                probe.verify()
            with Image.open(io.BytesIO(content)) as image:
                width, height = image.size
                if width < MIN_WIDTH or height < MIN_HEIGHT:
                    raise ValueError(f"image too small ({width}x{height})")
                rgb = image.convert("RGB")
                perceptual = normalised_hash(rgb)
                raw_hash = hashlib.sha256(content).hexdigest()
                if raw_hash in raw_hashes or perceptual in perceptual_hashes:
                    duplicates.append({
                        "destination_id": destination_id,
                        "destination_name": row["destination_name"],
                        "reason": "duplicate of an existing local image",
                        "url": url,
                    })
                    continue
                if perceptual in seen_perceptual:
                    duplicates.append({
                        "destination_id": destination_id,
                        "destination_name": row["destination_name"],
                        "reason": "duplicate within the download batch",
                        "url": url,
                    })
                    continue
                seen_perceptual.add(perceptual)
                staged = STAGING / f"{destination_id}.jpg"
                rgb.save(staged, "JPEG", quality=90, optimize=True)
            records.append({
                "seq": len(records) + 1,
                "destination_id": destination_id,
                "destination_name": row["destination_name"],
                "state_region": row.get("state_region", ""),
                "town_or_area": row.get("town_or_area", ""),
                "file_title": file_title,
                "original_thumb_url": original,
                "download_url": url,
                "source_page": row.get("source_url", ""),
                "photographer": row.get("photographer", ""),
                "license": row.get("license", ""),
                "attribution": row.get("attribution", ""),
                "image_status": row.get("image_status", ""),
                "verification_status": row.get("verification_status", ""),
                "staged_path": str(staged),
                "width": width,
                "height": height,
                "bytes": staged.stat().st_size,
                "perceptual_hash": perceptual,
            })
        except Exception as exc:
            failures.append({
                "destination_id": destination_id,
                "destination_name": row["destination_name"],
                "url": url,
                "error": f"{type(exc).__name__}: {exc}",
            })

    frame = pd.DataFrame(records)
    if not frame.empty:
        frame.drop(columns=["staged_path", "perceptual_hash"]).to_csv(
            INDEX_CSV, index=False, encoding="utf-8-sig"
        )
        sheets = contact_sheets(records)
    else:
        sheets = []

    summary = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "manifest_blocked_rows": len(blocked),
        "downloaded": len(records),
        "failed": len(failures),
        "duplicates_avoided": len(duplicates),
        "contact_sheets": sheets,
        "failures": failures,
        "duplicates": duplicates,
        "by_status": frame["image_status"].value_counts().to_dict() if not frame.empty else {},
    }
    SUMMARY_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in {"failures", "duplicates", "contact_sheets"}}, ensure_ascii=False, indent=2))
    print(f"{len(sheets)} contact sheets in {SHEETS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
