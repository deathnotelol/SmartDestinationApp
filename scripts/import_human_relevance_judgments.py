#!/usr/bin/env python3
"""Convert independently reviewed relevance rows into the evaluator input."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "data/processed/evaluation/relevance_judgments_human_review_template.csv"
DEFAULT_OUTPUT = ROOT / "data/processed/evaluation/relevance_judgments_human.csv"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    with args.input.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    if not rows:
        raise SystemExit("Human review worksheet is empty.")
    missing = [
        f"{r.get('query_destination_id')} -> {r.get('relevant_destination_id')}"
        for r in rows
        if r.get("review_status", "").strip().casefold() != "reviewed"
        or not r.get("human_relevance_grade", "").strip()
    ]
    if missing:
        raise SystemExit(
            f"{len(missing)} query/candidate pairs are not independently reviewed. "
            "Complete human_relevance_grade (0-3) and set review_status=reviewed. "
            f"Examples: {', '.join(missing[:8])}"
        )

    output_rows = []
    seen = set()
    for row in rows:
        query_id = row["query_destination_id"].strip()
        candidate_id = row["relevant_destination_id"].strip()
        if query_id == candidate_id:
            raise SystemExit(f"Query {query_id} cannot be judged against itself.")
        key = (query_id, candidate_id)
        if key in seen:
            raise SystemExit(f"Duplicate judgment pair: {query_id} -> {candidate_id}")
        seen.add(key)
        try:
            grade = int(row["human_relevance_grade"])
        except ValueError as exc:
            raise SystemExit(f"Invalid human grade for {query_id} -> {candidate_id}") from exc
        if grade not in range(4):
            raise SystemExit(f"Human grade must be 0, 1, 2 or 3: {query_id} -> {candidate_id}")
        output_rows.append({
            "query_destination_id": query_id,
            "relevant_destination_id": candidate_id,
            "relevance_grade": grade,
        })

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["query_destination_id", "relevant_destination_id", "relevance_grade"],
        )
        writer.writeheader()
        writer.writerows(output_rows)
    print(f"Imported {len(output_rows)} independently reviewed judgments to {args.output}")


if __name__ == "__main__":
    main()
