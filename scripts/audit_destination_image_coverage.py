#!/usr/bin/env python3
"""Audit image coverage and attribution for every destination in the catalogue."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESTINATIONS = ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
MANIFEST = ROOT / "data" / "supporting" / "destination_images.csv"
REPORT = ROOT / "reports" / "destination_image_coverage.json"
MISSING = ROOT / "reports" / "destination_image_missing.csv"


def read(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if any destination lacks a usable image or attribution.")
    args = parser.parse_args()

    destinations = read(DESTINATIONS)
    manifest = read(MANIFEST)
    by_id = {str(row.get("destination_id", "")).strip(): row for row in manifest}
    missing = []
    image_count = source_count = author_count = license_count = 0
    status_counts: dict[str, int] = {}

    for destination in destinations:
        did = str(destination.get("destination_id", "")).strip()
        row = by_id.get(did, {})
        image = str(row.get("image_path", "")).strip()
        source = str(row.get("source_url", "")).strip()
        author = str(row.get("photographer", "")).strip()
        license_name = str(row.get("license", "")).strip()
        status = str(row.get("image_status", "")).strip() or "missing"
        status_counts[status] = status_counts.get(status, 0) + 1

        if image:
            image_count += 1
        if source:
            source_count += 1
        if author:
            author_count += 1
        if license_name:
            license_count += 1
        if not (image and source and author and license_name):
            missing.append({
                "destination_id": did,
                "destination_name": destination.get("destination_name", ""),
                "state_region": destination.get("state_region", ""),
                "town_or_area": destination.get("town_or_area", ""),
                "missing_fields": ";".join(
                    field for field, value in (
                        ("image_path", image), ("source_url", source),
                        ("photographer", author), ("license", license_name),
                    ) if not value
                ),
            })

    total = len(destinations)
    summary = {
        "catalogue_destinations": total,
        "manifest_rows": len(manifest),
        "destinations_with_image": image_count,
        "destinations_missing_image": total - image_count,
        "image_coverage_percent": round(image_count * 100 / total, 2) if total else 0,
        "with_source_page": source_count,
        "with_photographer_or_author": author_count,
        "with_license": license_count,
        "complete_image_attribution_records": total - len(missing),
        "incomplete_image_records": len(missing),
        "image_status_counts": status_counts,
    }

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with MISSING.open("w", encoding="utf-8-sig", newline="") as handle:
        fields = ["destination_id", "destination_name", "state_region", "town_or_area", "missing_fields"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(missing)

    print("DESTINATION IMAGE COVERAGE AUDIT")
    for key, value in summary.items():
        print(f"{key}: {value}")
    print(f"Summary JSON: {REPORT.relative_to(ROOT)}")
    print(f"Missing/incomplete CSV: {MISSING.relative_to(ROOT)}")

    if args.strict and missing:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
