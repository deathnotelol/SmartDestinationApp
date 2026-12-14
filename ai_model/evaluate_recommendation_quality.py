"""
Evaluate recommendation relevance using explicit destination relevance judgments.

The source dataset has no observed user-preference or visit-history labels.
This script therefore requires an explicit relevance-judgment CSV and never
creates ground-truth labels from category/region matches automatically.
"""

import argparse
import json
import sys
from pathlib import Path

# Ensure the repository root is importable when this file is run directly.
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import numpy as np
import pandas as pd

from src.recommender import rank_destinations


ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT_DIR / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
JUDGMENTS_PATH = (
    ROOT_DIR / "data" / "processed" / "evaluation" / "relevance_judgments.csv"
)
REPORT_DIR = ROOT_DIR / "data" / "processed" / "evaluation"


def _clean_id(value):
    return str(value).strip()


def load_inputs(judgments_path=JUDGMENTS_PATH):
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"Destination dataset not found: {DATA_PATH}")
    if not judgments_path.exists():
        raise FileNotFoundError(
            f"Relevance judgments not found: {judgments_path}\n"
            "Copy relevance_judgments_template.csv to relevance_judgments.csv "
            "and add and verify relevance labels. Do not invent labels."
        )

    destinations = pd.read_csv(DATA_PATH, dtype={"destination_id": str})
    judgments = pd.read_csv(
        judgments_path,
        dtype={
            "query_destination_id": str,
            "relevant_destination_id": str,
        },
    )

    required = {
        "query_destination_id",
        "relevant_destination_id",
        "relevance_grade",
    }
    missing = required - set(judgments.columns)
    if missing:
        raise ValueError(
            "Judgment file is missing required columns: "
            + ", ".join(sorted(missing))
        )
    if judgments.empty:
        raise ValueError(
            "The relevance-judgment file is empty. Add relevance labels first."
        )

    judgments["query_destination_id"] = (
        judgments["query_destination_id"].map(_clean_id)
    )
    judgments["relevant_destination_id"] = (
        judgments["relevant_destination_id"].map(_clean_id)
    )
    judgments["relevance_grade"] = pd.to_numeric(
        judgments["relevance_grade"], errors="raise"
    ).astype(int)

    if not judgments["relevance_grade"].between(0, 3).all():
        raise ValueError("relevance_grade must be an integer from 0 to 3.")

    if judgments.duplicated(
        ["query_destination_id", "relevant_destination_id"]
    ).any():
        raise ValueError("Duplicate query/destination judgment rows found.")

    id_column = "destination_id"
    if id_column not in destinations.columns:
        raise ValueError("Dataset is missing destination_id.")

    known_ids = set(destinations[id_column].map(_clean_id))
    referenced_ids = set(judgments["query_destination_id"]) | set(
        judgments["relevant_destination_id"]
    )
    unknown_ids = sorted(referenced_ids - known_ids)
    if unknown_ids:
        raise ValueError(
            "Unknown destination IDs in judgments: " + ", ".join(unknown_ids[:10])
        )

    if (
        judgments["query_destination_id"]
        == judgments["relevant_destination_id"]
    ).any():
        raise ValueError(
            "A query destination cannot be listed as its own relevant result."
        )

    return destinations, judgments


def dcg(relevance_grades, k):
    grades = np.asarray(relevance_grades[:k], dtype=float)
    if grades.size == 0:
        return 0.0
    gains = np.power(2.0, grades) - 1.0
    discounts = np.log2(np.arange(2, grades.size + 2))
    return float(np.sum(gains / discounts))


def evaluate_query(destinations, query_id, query_judgments, k, missing_by_query=None):
    id_to_name = destinations.set_index("destination_id")["destination_name"]
    query_name = str(id_to_name.loc[query_id])

    ranked = rank_destinations(
        df=destinations,
        keyword=query_name,
        top_n=k,
    )

    result_id_column = next(
        (
            column
            for column in ("source_destination_id", "destination_id")
            if column in ranked.columns
        ),
        None,
    )
    if result_id_column is None:
        raise ValueError(
            "Recommendation results do not contain a destination ID column."
        )

    ranked_ids = ranked[result_id_column].map(_clean_id).tolist()
    grade_map = dict(
        zip(
            query_judgments["relevant_destination_id"],
            query_judgments["relevance_grade"],
        )
    )
    unjudged_results = [
        destination_id
        for destination_id in ranked_ids
        if destination_id not in grade_map
    ]
    if unjudged_results:
        if missing_by_query is None:
            raise ValueError(
                f"Query {query_id}: review every returned top-{k} destination "
                "and add grade 0-3 for these IDs: "
                + ", ".join(unjudged_results)
            )
        missing_by_query[query_id] = unjudged_results
        return None

    retrieved_grades = [grade_map[destination_id] for destination_id in ranked_ids]
    relevant_total = int((query_judgments["relevance_grade"] > 0).sum())
    relevant_retrieved = int(sum(grade > 0 for grade in retrieved_grades))

    precision = relevant_retrieved / k
    recall = relevant_retrieved / relevant_total if relevant_total else 0.0

    ideal_grades = sorted(
        query_judgments["relevance_grade"].tolist(),
        reverse=True,
    )
    ideal_dcg = dcg(ideal_grades, k)
    ndcg = dcg(retrieved_grades, k) / ideal_dcg if ideal_dcg > 0 else 0.0

    return {
        "query_destination_id": query_id,
        "query_destination": query_name,
        "top_k": k,
        "relevant_destinations_in_judgments": relevant_total,
        "relevant_destinations_retrieved": relevant_retrieved,
        f"precision_at_{k}": precision,
        f"recall_at_{k}": recall,
        f"ndcg_at_{k}": ndcg,
        "ranked_destination_ids": "|".join(ranked_ids),
        "ranked_destination_names": " | ".join(
            ranked.get("name", ranked.get("destination_name", pd.Series(dtype=str)))
            .astype(str)
            .tolist()
        ),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Evaluate recommendation relevance with explicit relevance labels."
    )
    parser.add_argument(
        "--judgments",
        type=Path,
        default=JUDGMENTS_PATH,
        help="CSV containing explicit relevance judgments.",
    )
    parser.add_argument(
        "--judgments",
        type=Path,
        default=JUDGMENTS_PATH,
        help="CSV containing explicit relevance judgments.",
    )
    parser.add_argument(
        "--k",
        type=int,
        default=5,
        help="Ranking cutoff K (default: 5).",
    )
    args = parser.parse_args()
    if args.k < 1:
        parser.error("--k must be at least 1")

    destinations, judgments = load_inputs(args.judgments)
    query_ids = sorted(judgments["query_destination_id"].unique())

    rows = []
    missing_by_query = {}
    queries_without_relevant_labels = []

    for query_id in query_ids:
        query_judgments = judgments[
            judgments["query_destination_id"] == query_id
        ]
        if not (query_judgments["relevance_grade"] > 0).any():
            queries_without_relevant_labels.append(query_id)
            continue
        result = evaluate_query(
            destinations,
            query_id,
            query_judgments,
            args.k,
            missing_by_query=missing_by_query,
        )
        if result is not None:
            rows.append(result)

    if queries_without_relevant_labels:
        raise ValueError(
            "These query destinations have no relevant judgments (grade > 0): "
            + ", ".join(queries_without_relevant_labels)
        )

    if missing_by_query:
        print("Missing top-K relevance judgments:")
        for query_id, missing_ids in sorted(missing_by_query.items()):
            print(f"  {query_id}: {', '.join(missing_ids)}")
        raise ValueError(
            f"Add reviewed grade 0-3 judgments for all listed candidates "
            f"across {len(missing_by_query)} queries, then rerun evaluation."
        )

    per_query = pd.DataFrame(rows)
    metric_columns = [
        f"precision_at_{args.k}",
        f"recall_at_{args.k}",
        f"ndcg_at_{args.k}",
    ]
    summary = {
        "evaluation_type": ("human_reviewed_destination_relevance" if "human" in args.judgments.name.casefold() else "preliminary_destination_relevance"),
        "label_source": ("independently human-reviewed worksheet" if "human" in args.judgments.name.casefold() else "AI-assisted preliminary relevance_judgments.csv; not independently human-verified"),
        "total_destinations_in_dataset": int(len(destinations)),
        "evaluated_query_count": int(len(per_query)),
        "top_k": int(args.k),
        "mean_precision_at_k": float(per_query[metric_columns[0]].mean()),
        "mean_recall_at_k": float(per_query[metric_columns[1]].mean()),
        "mean_ndcg_at_k": float(per_query[metric_columns[2]].mean()),
        "label_scale": {
            "0": "not relevant",
            "1": "partially relevant",
            "2": "relevant",
            "3": "highly relevant",
        },
        "limitations": [
            "Results depend on the quality and coverage of the supplied relevance labels; describe the label source exactly as recorded above.",
            "This is a content-based destination similarity evaluation, not user-personalization accuracy.",
            "Every returned top-K destination must have an explicit judgment; recall is measured against relevant destinations included in the supplied judgment pool.",
        ],
    }

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    per_query_path = REPORT_DIR / "recommendation_quality_by_query.csv"
    summary_path = REPORT_DIR / "recommendation_quality_summary.json"
    per_query.to_csv(per_query_path, index=False)
    summary_path.write_text(
        json.dumps(summary, indent=4, ensure_ascii=False),
        encoding="utf-8",
    )

    print("=" * 60)
    print("RECOMMENDATION RELEVANCE EVALUATION")
    print("=" * 60)
    for key, value in summary.items():
        print(f"{key}: {value}")
    print(f"\nPer-query report: {per_query_path}")
    print(f"Summary report: {summary_path}")


if __name__ == "__main__":
    main()
