#!/usr/bin/env python3
"""Triage Wikimedia image candidates against destination names and locations.

This is a text-based shortlist only. It cannot inspect image pixels or certify
license terms, so it never marks a candidate approved for app use.
"""
from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESTINATIONS = ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
CANDIDATES = ROOT / "data" / "supporting" / "destination_image_candidates.csv"
OUTPUT = ROOT / "data" / "supporting" / "destination_image_review.csv"
STOP = {"the", "of", "and", "in", "at", "myanmar", "yangon", "temple", "pagoda", "buddha"}


def tokens(value: str) -> set[str]:
    return {
        token for token in re.findall(r"[a-z0-9]+", (value or "").casefold())
        if len(token) > 2 and token not in STOP
    }


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(CANDIDATES))
    parser.add_argument("--output", default=str(OUTPUT))
    args = parser.parse_args()

    destinations = read_csv(DESTINATIONS)
    candidates = read_csv(Path(args.input))
    known_areas = {
        (row.get("town_or_area") or "").strip()
        for row in destinations
        if (row.get("town_or_area") or "").strip()
    }

    audited = []
    for row in candidates:
        target_name = row.get("destination_name", "")
        target_area = row.get("town_or_area", "")
        title = row.get("commons_file_title", "")
        description = row.get("image_description", "")
        searchable = f"{title} {description}".casefold()

        name_terms = tokens(target_name)
        found_terms = name_terms & tokens(searchable)
        name_score = len(found_terms) / max(len(name_terms), 1)

        area_terms = tokens(target_area)
        area_match = bool(area_terms and area_terms & tokens(searchable))

        def has_whole_word(term: str) -> bool:
            # Match complete words only: "Chauk" must not match
            # the middle of "Chaukhtatgyi".
            return bool(re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", searchable))

        conflicting_areas = sorted(
            area for area in known_areas
            if area.casefold() != target_area.casefold()
            and len(tokens(area)) > 0
            and all(has_whole_word(term) for term in tokens(area))
        )

        if name_score >= 0.6 and not conflicting_areas:
            status = "likely_relevant_visual_check_still_required"
            reason = "Destination-name text match; image pixels and file page still need a quick check."
        elif name_score >= 0.4 or area_match:
            status = "manual_relevance_review"
            reason = "Partial destination or area text match; inspect the image and Commons file page."
        else:
            status = "low_text_match_do_not_auto_use"
            reason = "Weak destination-name/area text match; do not attach automatically."

        if conflicting_areas:
            status = "location_conflict_manual_review"
            reason = "Other catalogue area name(s) appear in title/description: " + "; ".join(conflicting_areas)

        row["destination_name_match_score"] = f"{name_score:.2f}"
        row["town_or_area_text_match"] = "1" if area_match else "0"
        row["conflicting_catalogue_areas"] = "; ".join(conflicting_areas)
        row["relevance_triage_status"] = status
        row["relevance_triage_reason"] = reason
        row["approved_for_app"] = "0"
        audited.append(row)

    fields = list(audited[0].keys()) if audited else []
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(audited)

    counts: dict[str, int] = {}
    for row in audited:
        key = row["relevance_triage_status"]
        counts[key] = counts.get(key, 0) + 1

    print("DESTINATION IMAGE RELEVANCE TRIAGE COMPLETE")
    print(f"Candidates checked: {len(audited)}")
    for status, count in sorted(counts.items()):
        print(f"{status}: {count}")
    print(f"Review CSV: {output.relative_to(ROOT) if output.is_relative_to(ROOT) else output}")
    print("No candidate was approved automatically. This is text matching, not visual verification.")
    

if __name__ == "__main__":
    main()
