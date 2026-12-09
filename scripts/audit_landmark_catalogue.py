"""Validate pilot landmark links against the destination catalogue.

Name aliases are explicit in destination_match_name. Matching does not verify
prominence and never makes a candidate eligible for ranking by itself.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DESTINATIONS = ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
LANDMARKS = ROOT / "data" / "geography" / "landmark_master_catalogue.csv"
REPORTS = ROOT / "reports"


def norm(value: object) -> str:
    text = unicodedata.normalize("NFC", str(value or "")).casefold().strip()
    return re.sub(r"\s+", " ", text)


def main() -> int:
    destinations = pd.read_csv(DESTINATIONS, dtype=str).fillna("")
    landmarks = pd.read_csv(LANDMARKS, dtype=str).fillna("")
    required_dest = {"destination_id", "destination_name"}
    required_landmark = {
        "landmark_id", "destination_id", "destination_name",
        "destination_match_name", "geo_id", "verification_status",
    }
    if not required_dest.issubset(destinations.columns):
        raise SystemExit("Destination CSV is missing destination_id or destination_name")
    if not required_landmark.issubset(landmarks.columns):
        raise SystemExit("Landmark catalogue is missing required columns")

    lookup = {}
    for _, row in destinations.iterrows():
        key = norm(row["destination_name"])
        if key:
            lookup.setdefault(key, []).append(row["destination_id"])

    rows = []
    for _, row in landmarks.iterrows():
        match_name = row["destination_match_name"].strip() or row["destination_name"]
        matches = lookup.get(norm(match_name), [])
        stored_id = row["destination_id"].strip()
        if stored_id and matches and stored_id not in matches:
            raise SystemExit(
                "Landmark destination_id mismatch for "
                + row["landmark_id"] + ": stored " + stored_id
                + ", catalogue match " + ", ".join(matches)
            )
        rows.append({
            "landmark_id": row["landmark_id"],
            "destination_name": row["destination_name"],
            "destination_match_name": match_name,
            "stored_destination_id": stored_id,
            "matched_destination_ids": ";".join(matches),
            "match_count": len(matches),
            "mapping_status": "linked_exact_or_alias" if len(matches) == 1 else (
                "ambiguous_match" if len(matches) > 1 else "not_in_destination_catalogue"
            ),
            "verification_status": row["verification_status"],
            "eligible_for_ranking": row["verification_status"] == "verified" and len(matches) == 1,
        })

    report = pd.DataFrame(rows)
    REPORTS.mkdir(parents=True, exist_ok=True)
    report.to_csv(REPORTS / "landmark_candidate_mapping.csv", index=False, encoding="utf-8-sig")
    summary = {
        "candidate_count": int(len(report)),
        "exact_matches_or_aliases": int((report["mapping_status"] == "linked_exact_or_alias").sum()),
        "ambiguous_matches": int((report["mapping_status"] == "ambiguous_match").sum()),
        "not_in_catalogue": int((report["mapping_status"] == "not_in_destination_catalogue").sum()),
        "verified_ranking_eligible": int(report["eligible_for_ranking"].sum()),
        "policy": "Candidates are never promoted to verified by name matching alone",
    }
    (REPORTS / "landmark_candidate_mapping.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("LANDMARK CANDIDATE MAPPING AUDIT")
    for key, value in summary.items():
        print(key + ": " + str(value))
    for row in rows:
        print(
            row["mapping_status"] + ": " + row["landmark_id"] + " | "
            + row["destination_name"] + " | " + row["matched_destination_ids"]
        )
    print("CSV: " + str(REPORTS / "landmark_candidate_mapping.csv"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
