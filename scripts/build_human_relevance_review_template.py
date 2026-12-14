#!/usr/bin/env python3
"""Build a human-review worksheet from the latest recommendation ablation queue.

Preliminary AI-assisted grades are shown only as context. Human grades are blank
and must be entered independently after reviewing each query/candidate pair.
"""
from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/processed/evaluation/recommender_feature_ablation_review.csv"
OUTPUT = ROOT / "data/processed/evaluation/relevance_judgments_human_review_template.csv"

FIELDS = [
    "query_destination_id",
    "query_destination",
    "relevant_destination_id",
    "candidate_destination",
    "candidate_region",
    "candidate_category",
    "preliminary_relevance_grade",
    "human_relevance_grade",
    "review_status",
    "reviewer_notes",
]


def main() -> None:
    if not SOURCE.exists():
        raise SystemExit(f"Missing {SOURCE}; run scripts/audit_recommender_feature_ablation.py first.")

    unique: dict[tuple[str, str], dict[str, str]] = {}
    with SOURCE.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            key = (row["query_destination_id"].strip(), row["candidate_destination_id"].strip())
            if not all(key):
                continue
            item = unique.setdefault(key, {
                "query_destination_id": key[0],
                "query_destination": row.get("query_destination", ""),
                "relevant_destination_id": key[1],
                "candidate_destination": row.get("candidate_destination", ""),
                "candidate_region": row.get("candidate_region", ""),
                "candidate_category": row.get("candidate_category", ""),
                "preliminary_relevance_grade": row.get("preliminary_relevance_grade", ""),
                "human_relevance_grade": "",
                "review_status": "pending",
                "reviewer_notes": "",
            })
            # Preserve a preliminary grade if one ranking variant has a label
            # and the other does not. Never copy it into the human-grade field.
            if not item["preliminary_relevance_grade"] and row.get("preliminary_relevance_grade"):
                item["preliminary_relevance_grade"] = row["preliminary_relevance_grade"]

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(unique.values())

    print(f"Review worksheet: {OUTPUT.relative_to(ROOT)}")
    print(f"Unique query/candidate pairs: {len(unique)}")
    print("Human grades are blank; enter 0-3 only after independent review.")


if __name__ == "__main__":
    main()
