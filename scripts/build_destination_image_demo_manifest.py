#!/usr/bin/env python3
"""Build a destination image manifest from source-attributed image candidates.

Exact landmark matches rank highest. If an exact image is unavailable, a
same-type representative image may be used when candidate text supports the
destination and does not conflict with another catalogue locality. Candidate
selection is automated text triage, not a claim of visual verification.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESTINATIONS = ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
REVIEW = ROOT / "data" / "supporting" / "destination_image_review.csv"
MANIFEST = ROOT / "data" / "supporting" / "destination_images.csv"
SELECTION = ROOT / "data" / "supporting" / "destination_image_demo_selection.csv"
FIELDS = [
    "destination_id", "destination_name", "state_region", "town_or_area",
    "image_path", "source_url", "photographer", "license", "attribution",
    "is_primary", "image_status", "verification_status", "notes",
]
FOREIGN_CONTEXT = {
    "antarctica", "antarctic", "penguin", "deception island",
    "havelock island", "andaman islands", "andaman", "ellis island",
    "hospital", "mural", "stray cat",
}
INCIDENTAL_CONTEXT = {
    "prison", "hospital", "mural", "stray cat", "penguin", "resort",
}


def read(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(path)
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def val(row: dict[str, str], key: str) -> str:
    return (row.get(key) or "").strip()


def sync_manifest_to_catalogue(
    destinations: list[dict[str, str]],
    manifest: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Ensure the manifest has one row for every current catalogue destination."""
    existing = {val(row, "destination_id"): dict(row) for row in manifest}
    synced = []
    for destination in destinations:
        did = val(destination, "destination_id")
        row = existing.get(did, {})
        row.update({
            "destination_id": did,
            "destination_name": val(destination, "destination_name"),
            "state_region": val(destination, "state_region"),
            "town_or_area": val(destination, "town_or_area"),
        })
        for field in FIELDS:
            row.setdefault(field, "")
        synced.append(row)
    return synced


def rank(row: dict[str, str]) -> tuple[int, float, int, int]:
    try:
        name_score = float(val(row, "destination_name_match_score") or 0)
    except ValueError:
        name_score = 0.0
    type_match = val(row, "attraction_type_match") == "1"
    area_match = val(row, "town_or_area_text_match") == "1"
    title = val(row, "commons_file_title").casefold()
    destination = val(row, "destination_name").casefold()
    exact_name = int(bool(destination) and destination in title)
    return (exact_name, name_score, int(type_match), int(area_match))


def eligible(row: dict[str, str]) -> bool:
    title = val(row, "commons_file_title")
    filename = title.split(":", 1)[-1]
    ext = Path(filename).suffix.casefold()
    try:
        name_score = float(val(row, "destination_name_match_score") or 0)
    except ValueError:
        name_score = 0.0

    evidence = (title + " " + val(row, "image_description")).casefold()
    title_lower = title.casefold()
    foreign_context = any(term in evidence for term in FOREIGN_CONTEXT)
    incidental_context = any(term in title_lower for term in INCIDENTAL_CONTEXT)
    location_conflict = (
        val(row, "relevance_triage_status") == "location_conflict_manual_review"
        or bool(val(row, "conflicting_catalogue_areas"))
    )
    license_ok = val(row, "license_status") == "candidate_license_check_passed"

    return (
        not foreign_context
        and not incidental_context
        and not location_conflict
        and ext in {".jpg", ".jpeg", ".png", ".webp"}
        and bool(val(row, "image_url"))
        and bool(val(row, "file_page_url"))
        and bool(val(row, "license"))
        and bool(val(row, "license_url"))
        and license_ok
        and (
            val(row, "attraction_type_match") == "1"
            or name_score >= 0.35
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-index", type=int, default=1)
    parser.add_argument("--limit", type=int, default=0, help="0 means all remaining destinations")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--replace-existing", action="store_true")
    args = parser.parse_args()
    if args.start_index < 1 or args.limit < 0:
        parser.error("Invalid start-index or limit")

    destinations = read(DESTINATIONS)
    manifest = sync_manifest_to_catalogue(destinations, read(MANIFEST))
    candidates = read(REVIEW)

    start = args.start_index - 1
    targets = manifest[start:] if args.limit == 0 else manifest[start:start + args.limit]
    if not args.replace_existing:
        targets = [row for row in targets if not val(row, "image_path")]

    target_ids = {val(row, "destination_id") for row in targets}
    grouped: dict[str, list[dict[str, str]]] = {}
    for candidate in candidates:
        did = val(candidate, "destination_id")
        if did in target_ids and eligible(candidate):
            grouped.setdefault(did, []).append(candidate)

    by_id = {val(row, "destination_id"): row for row in manifest}
    selected: list[dict[str, str]] = []
    missing: list[str] = []

    for destination in targets:
        did = val(destination, "destination_id")
        target = by_id[did]
        options = grouped.get(did, [])
        if not options:
            missing.append(f"{did} — {val(destination, 'destination_name')}")
            continue

        best = max(options, key=rank)
        author = val(best, "photographer_or_author")
        credit = val(best, "credit")
        target.update({
            "image_path": val(best, "image_url"),
            "source_url": val(best, "file_page_url"),
            "photographer": author,
            "license": val(best, "license"),
            "attribution": credit or author,
            "is_primary": "1",
            "image_status": "candidate_selected",
            "verification_status": "automated_text_match_not_visual_verified",
            "notes": (
                "Selected from an openly licensed image candidate using destination-name/"
                "attraction-type text and locality-conflict checks. Exact landmark identity "
                "is not guaranteed; image has not been manually visually verified. "
                "Retain source page, creator and license attribution."
            ),
        })
        selected.append({
            "destination_id": did,
            "destination_name": val(destination, "destination_name"),
            "commons_file_title": val(best, "commons_file_title"),
            "image_url": val(best, "image_url"),
            "file_page_url": val(best, "file_page_url"),
            "license": val(best, "license"),
            "license_url": val(best, "license_url"),
            "photographer_or_author": author,
            "credit": credit,
            "attraction_type_match": val(best, "attraction_type_match"),
            "town_or_area_text_match": val(best, "town_or_area_text_match"),
            "destination_name_match_score": val(best, "destination_name_match_score"),
            "verification_note": (
                "Automated text triage only; exact landmark identity is not guaranteed "
                "and the image pixels have not been manually visually verified."
            ),
        })

    print("DESTINATION IMAGE MANIFEST")
    print(f"Catalogue destinations: {len(destinations)}")
    print(f"Manifest rows after catalogue sync: {len(manifest)}")
    print(f"Destinations processed in this range: {len(targets)}")
    print(f"Images selected: {len(selected)}")
    print(f"Still missing in this range: {len(missing)}")
    for item in selected[:30]:
        print(f"- {item['destination_id']} {item['destination_name']}: {item['commons_file_title']}")
    if len(selected) > 30:
        print(f"... plus {len(selected) - 30} more")
    if missing:
        print("First missing destinations:")
        for item in missing[:20]:
            print(f"- {item}")

    if args.apply:
        write(MANIFEST, FIELDS, manifest)
        selection_fields = [
            "destination_id", "destination_name", "commons_file_title", "image_url",
            "file_page_url", "license", "license_url", "photographer_or_author",
            "credit", "attraction_type_match", "town_or_area_text_match",
            "destination_name_match_score", "verification_note",
        ]
        previous = read(SELECTION) if SELECTION.exists() else []
        combined = [row for row in previous if val(row, "destination_id") not in target_ids]
        combined.extend(selected)
        write(SELECTION, selection_fields, combined)
        print(f"Updated manifest: {MANIFEST.relative_to(ROOT)}")
        print(f"Selection audit: {SELECTION.relative_to(ROOT)}")
    else:
        print("Preview only. Add --apply to write the manifest.")


if __name__ == "__main__":
    main()
