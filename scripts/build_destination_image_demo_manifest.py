#!/usr/bin/env python3
"""Build a conservative demo image manifest from audited Wikimedia candidates.

Only strong text-triage matches with no detected location conflict and complete
source/license metadata are eligible. This does not inspect image pixels or
legally approve a license. The default mode is a preview; pass --apply to write.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "data" / "supporting" / "destination_image_review.csv"
MANIFEST = ROOT / "data" / "supporting" / "destination_images.csv"
SELECTION = ROOT / "data" / "supporting" / "destination_image_demo_selection.csv"

# These candidates are textually matched but clearly unsuitable as destination hero images.
# Keep them excluded until a better, manually checked photograph is available.
EXCLUDED_DESTINATIONS = {
    "MM007": "candidate shows a museum exhibit object, not the National Museum destination",
    "MM010": "candidate depicts Mawlamyine Prison, not Kyaik Than Lan Pagoda",
    "MM029": "candidate title identifies a stray cat rather than a Mandalay Hill view",
    "MM187": "candidate depicts Shittaung Temple rather than Dukkanthein Temple",
    "MM272": "candidate is an azurite mineral specimen, not Mindat Central Market",
    "MM326": "candidate depicts a food donation plate rather than Manuha Temple",
    "MM794": "candidate depicts the Monastery of Saint Thaddeus, not Ye Heritage Monastery",
}

MANIFEST_FIELDS = [
    "destination_id", "destination_name", "state_region", "town_or_area",
    "image_path", "source_url", "photographer", "license", "attribution",
    "is_primary", "image_status", "verification_status", "notes",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(f"Required file not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def clean(row: dict[str, str], key: str) -> str:
    return (row.get(key) or "").strip()


def score(row: dict[str, str]) -> float:
    try:
        return float(clean(row, "destination_name_match_score") or 0)
    except ValueError:
        return 0.0


def eligible(row: dict[str, str]) -> bool:
    # Keep only strong destination-name matches. A broad township/region result
    # can easily depict a different attraction, so it must not be auto-attached.
    title = clean(row, "commons_file_title")
    extension = Path(title.split(":", 1)[-1]).suffix.casefold()
    return (
        clean(row, "relevance_triage_status") == "likely_relevant_visual_check_still_required"
        and score(row) >= 0.80
        and not clean(row, "conflicting_catalogue_areas")
        and extension in {".jpg", ".jpeg", ".png", ".webp"}
        and bool(clean(row, "image_url"))
        and bool(clean(row, "file_page_url"))
        and bool(clean(row, "license"))
        and bool(clean(row, "license_url"))
        and clean(row, "license_status") == "candidate_license_check_passed"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Select one openly licensed image candidate per destination for an illustrative demo."
    )
    parser.add_argument(
        "--start-index", type=int, default=1,
        help="1-based destination row to start from (default: 1).",
    )
    parser.add_argument(
        "--limit", type=int, default=30,
        help="Number of destinations in this batch; 0 means all remaining destinations (default: 30).",
    )
    parser.add_argument(
        "--apply", action="store_true",
        help="Write selected candidates into destination_images.csv and save a selection audit CSV.",
    )
    parser.add_argument(
        "--replace-existing", action="store_true",
        help="Also rebuild destinations that already have an image_path (default: preserve existing images).",
    )
    args = parser.parse_args()
    if args.start_index < 1:
        parser.error("--start-index must be at least 1")
    if args.limit < 0:
        parser.error("--limit must be 0 or greater")

    manifest = read_csv(MANIFEST)
    candidates = read_csv(REVIEW)
    if not manifest:
        raise ValueError("Destination image manifest is empty.")

    # Keep manifest order and process only the requested 1-based batch.
    start = args.start_index - 1
    target_rows = manifest[start:] if args.limit == 0 else manifest[start : start + args.limit]
    if not args.replace_existing:
        target_rows = [row for row in target_rows if not clean(row, "image_path")]
    if not target_rows:
        print("No destinations need an image in the requested range; existing images were preserved.")
        return
    target_ids = {clean(row, "destination_id") for row in target_rows}
    grouped: dict[str, list[dict[str, str]]] = {}
    for candidate in candidates:
        did = clean(candidate, "destination_id")
        if did in target_ids and did not in EXCLUDED_DESTINATIONS and eligible(candidate):
            grouped.setdefault(did, []).append(candidate)

    updated = [dict(row) for row in manifest]
    updated_by_id = {clean(row, "destination_id"): row for row in updated}
    selections: list[dict[str, str]] = []
    missing: list[str] = []

    for destination in target_rows:
        did = clean(destination, "destination_id")
        target = updated_by_id[did]
        # Clear any previous selection first so a newly excluded or missing candidate
        # cannot leave a stale, unsuitable image in the manifest.
        target.update({
            "image_path": "", "source_url": "", "photographer": "",
            "license": "", "attribution": "", "is_primary": "0",
            "image_status": "missing_needs_real_image",
            "verification_status": "not_collected",
            "notes": "No suitable candidate selected. Add a destination-specific image only after checking the actual image and source license.",
        })
        options = grouped.get(did, [])
        if not options:
            reason = EXCLUDED_DESTINATIONS.get(did, "no eligible candidate passed the text and metadata checks")
            missing.append(f"{did} — {clean(destination, 'destination_name')} ({reason})")
            continue

        # Stable deterministic tie-break: score first, then original CSV order.
        best = max(options, key=score)
        author = clean(best, "photographer_or_author")
        credit = clean(best, "credit")
        target.update({
            # The app image helper accepts HTTP(S) URLs in image_path.
            "image_path": clean(best, "image_url"),
            "source_url": clean(best, "file_page_url"),
            "photographer": author,
            "license": clean(best, "license"),
            "attribution": credit or author,
            "is_primary": "1",
            "image_status": "candidate_selected",
            "verification_status": "strong_text_match_visual_check_still_required",
            "notes": (
                "Selected only after a strong destination-name text match, "
                "without a detected catalogue-area conflict. Image pixels and "
                "exact landmark are still not visually verified. Check the "
                "source page and license terms before public redistribution."
            ),
        })
        selections.append({
            "destination_id": did,
            "destination_name": clean(destination, "destination_name"),
            "commons_file_title": clean(best, "commons_file_title"),
            "image_url": clean(best, "image_url"),
            "file_page_url": clean(best, "file_page_url"),
            "license": clean(best, "license"),
            "license_url": clean(best, "license_url"),
            "photographer_or_author": author,
            "credit": credit,
            "destination_name_match_score": clean(best, "destination_name_match_score"),
            "relevance_triage_status": clean(best, "relevance_triage_status"),
            "verification_note": "Strong destination-name text match; image pixels and exact landmark still require visual verification.",
        })

    print("DESTINATION IMAGE DEMO MANIFEST")
    print(f"Destinations in requested range: {len(target_rows)}")
    print(f"Eligible candidates selected: {len(selections)}")
    print(f"Still missing eligible candidates: {len(missing)}")
    for item in selections:
        print(
            f"- {item['destination_id']} {item['destination_name']}: "
            f"{item['commons_file_title']} "
            f"(match={item['destination_name_match_score']})"
        )
    if missing:
        print("NO ELIGIBLE CANDIDATE:")
        for item in missing:
            print(f"- {item}")

    if args.apply:
        write_csv(MANIFEST, MANIFEST_FIELDS, updated)
        selection_fields = [
            "destination_id", "destination_name", "commons_file_title", "image_url",
            "file_page_url", "license", "license_url", "photographer_or_author",
            "credit", "destination_name_match_score", "relevance_triage_status",
            "verification_note",
        ]
        # Keep audit selections from earlier batches and refresh only this batch.
        previous = read_csv(SELECTION) if SELECTION.exists() else []
        target_ids_for_refresh = {clean(row, "destination_id") for row in target_rows}
        combined = [
            row for row in previous
            if clean(row, "destination_id") not in target_ids_for_refresh
        ]
        combined.extend(selections)
        write_csv(SELECTION, selection_fields, combined)
        print(f"Updated manifest: {MANIFEST.relative_to(ROOT)}")
        print(f"Selection audit rows (all batches): {len(combined)}")
        print(f"Selection audit: {SELECTION.relative_to(ROOT)}")
    else:
        print("Preview only. Re-run with --apply to write the manifest.")


if __name__ == "__main__":
    main()
