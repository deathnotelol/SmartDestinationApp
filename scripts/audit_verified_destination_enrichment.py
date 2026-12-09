#!/usr/bin/env python3
"""Validate the source-backed research overlay against the 1,007-row catalogue."""
from __future__ import annotations
import csv, json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "data/myanmar_1000_tourist_destinations_enriched.csv"
PILOT = ROOT / "data/research/destination_source_verified_pilot.csv"
REPORT = ROOT / "reports/verified_destination_enrichment_audit.json"
REQUIRED = {
    "destination_id", "destination_name", "verified_description",
    "history_and_significance", "distinctive_features", "activities",
    "verified_activity_tags", "visitor_interests", "category_tags",
    "travel_style_tags", "location_scope", "source_1",
    "verification_status", "verified_on", "notes",
}

def read(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def main() -> None:
    catalogue = read(CATALOGUE)
    pilot = read(PILOT)
    ids = [r.get("destination_id", "").strip() for r in catalogue]
    if len(ids) != len(set(ids)):
        raise SystemExit("Catalogue contains duplicate destination IDs")
    lookup = {r["destination_id"]: r for r in catalogue}
    missing_columns = sorted(REQUIRED - set(pilot[0] if pilot else []))
    if missing_columns:
        raise SystemExit(f"Research pilot missing columns: {missing_columns}")
    pilot_ids = [r.get("destination_id", "").strip() for r in pilot]
    if len(pilot_ids) != len(set(pilot_ids)):
        raise SystemExit("Research pilot contains duplicate destination IDs")
    unknown = sorted(set(pilot_ids) - set(lookup))
    if unknown:
        raise SystemExit(f"Research pilot IDs absent from catalogue: {unknown}")
    verified, pending, problems = [], [], []
    city_counts = Counter()
    for row in pilot:
        did = row["destination_id"].strip()
        status = row.get("verification_status", "").strip()
        city_counts[row.get("location_scope", "").strip() or "unspecified"] += 1
        if status.startswith("source-backed"):
            if not row.get("verified_description", "").strip():
                problems.append(f"{did}: source-backed row has no verified_description")
            if not row.get("source_1", "").startswith("https://"):
                problems.append(f"{did}: source-backed row has no HTTPS source_1")
            if not row.get("verified_on", "").strip():
                problems.append(f"{did}: source-backed row has no verified_on date")
            if not row.get("notes", "").strip():
                problems.append(f"{did}: source-backed row has no scope/limitation notes")
            verified.append(did)
        else:
            pending.append(did)
    if problems:
        raise SystemExit("\n".join(problems))
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "catalogue_records": len(catalogue),
        "catalogue_unique_ids": len(set(ids)),
        "research_pilot_records": len(pilot),
        "source_backed_records": len(verified),
        "pending_review_records": len(pending),
        "source_backed_destination_ids": verified,
        "pending_destination_ids": pending,
        "pilot_records_by_location": dict(city_counts),
        "unknown_catalogue_ids": unknown,
        "validation": "PASS",
        "limitations": [
            "This audit validates structure, identity links and provenance fields, not the truth of every claim.",
            "Coordinates are not updated by the overlay unless a future record explicitly supplies independently verified attraction-level coordinates.",
            "Dynamic fees, opening hours, access and safety are not inferred from general descriptions."
        ],
    }
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("VERIFIED DESTINATION ENRICHMENT AUDIT: PASS")
    for key, value in report.items():
        print(f"{key}: {value}")
    print(f"Report: {REPORT.relative_to(ROOT)}")

if __name__ == "__main__":
    main()
