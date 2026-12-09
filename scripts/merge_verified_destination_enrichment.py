#!/usr/bin/env python3
"""Apply only source-backed research fields to the main destination catalogue.

Safe by default: --dry-run is the default. Use --apply to write the CSV.
Coordinates and dynamic operating fields are intentionally never overwritten.
"""
from __future__ import annotations
import argparse, csv, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "data/myanmar_1000_tourist_destinations_enriched.csv"
PILOT = ROOT / "data/research/destination_source_verified_pilot.csv"
REPORT = ROOT / "reports/verified_destination_enrichment_merge.json"

def read(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Write the enriched main CSV")
    parser.add_argument("--dry-run", action="store_true", help="Report changes without writing (default)")
    args = parser.parse_args()
    rows = read(CATALOGUE)
    pilot = read(PILOT)
    lookup = {r["destination_id"].strip(): r for r in rows}
    updates = []
    changed = 0
    considered = 0
    for research in pilot:
        status = research.get("verification_status", "").strip()
        if not status.startswith("source-backed"):
            continue
        considered += 1
        did = research.get("destination_id", "").strip()
        target = lookup.get(did)
        if target is None:
            raise SystemExit(f"Unknown destination_id in research pilot: {did}")
        fields = {
            "description": research.get("verified_description", "").strip(),
            "experience_profile": " ".join(x for x in [
                research.get("history_and_significance", "").strip(),
                research.get("distinctive_features", "").strip(),
            ] if x),
            "activity_details": research.get("activities", "").strip(),
            "visitor_fit": research.get("visitor_interests", "").strip(),
            "travel_style_tags": research.get("travel_style_tags", "").strip(),
            "activity_tags": research.get("verified_activity_tags", "").strip(),
            "source_group": "source_verified_research_pilot",
            "enrichment_method": "source-backed research overlay",
            "enrichment_confidence": status,
            "data_confidence": "Source-backed description; coordinates and dynamic operational details may remain unverified",
            "source_note": "; ".join(x for x in [
                research.get("source_1", "").strip(),
                research.get("source_2", "").strip(),
            ] if x),
            "last_verified_date": research.get("verified_on", "").strip(),
            "data_quality_note": " ".join(x for x in [
                research.get("notes", "").strip(),
                research.get("coordinate_type", "").strip(),
            ] if x),
        }
        fields = {k: v for k, v in fields.items() if v}
        if any(target.get(k, "") != v for k, v in fields.items()):
            changed += 1
            updates.append({"destination_id": did, "destination_name": target.get("destination_name", ""),
                            "fields_to_update": sorted(fields)})
            target.update(fields)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "mode": "apply" if args.apply else "dry_run",
        "catalogue_rows": len(rows),
        "source_backed_rows_considered": considered,
        "rows_with_changes": changed,
        "updated_destination_ids": updates,
        "protected_fields": ["latitude", "longitude", "best_season", "ideal_months",
                             "entrance_fee_status", "opening_hours", "current_access_status", "safety_status"],
        "note": "Only source-backed research rows are applied. Pending rows remain unchanged. Coordinate and dynamic operational fields are never overwritten.",
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.apply:
        with CATALOGUE.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"Mode: {'APPLIED' if args.apply else 'DRY RUN — no catalogue changes written'}")

if __name__ == "__main__":
    main()
