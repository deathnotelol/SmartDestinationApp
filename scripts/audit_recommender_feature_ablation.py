"""Compare hybrid recommendation rankings with and without generated enrichment text.

This is a feature-ablation diagnostic. The supplied relevance labels are
AI-assisted preliminary labels, not independently human-reviewed ground truth.
No ranking weights or production recommendation behavior are changed.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.recommender import rank_destinations
DATA = ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
JUDGMENTS = ROOT / "data" / "processed" / "evaluation" / "relevance_judgments.csv"
REPORT = ROOT / "data" / "processed" / "evaluation" / "recommender_feature_ablation.json"
REVIEW_QUEUE = ROOT / "data" / "processed" / "evaluation" / "recommender_feature_ablation_review.csv"
K = 5

# These fields are repeated or generated for many low-confidence records.
# The ablation removes them only from rows without source-backed provenance.
GENERATED_TEXT_FIELDS = (
    "activity_tags",
    "travel_style_tags",
    "experience_profile",
    "activity_details",
    "visitor_fit",
    "planning_guidance",
    "recommendation_text",
)


def dcg(grades: list[int]) -> float:
    values = np.asarray(grades, dtype=float)
    if values.size == 0:
        return 0.0
    gains = np.power(2.0, values) - 1.0
    discounts = np.log2(np.arange(2, values.size + 2))
    return float(np.sum(gains / discounts))


def evaluate_ranked_ids(ranked_ids: list[str], grade_map: dict[str, int], all_grades: list[int]) -> dict | None:
    if not ranked_ids or any(destination_id not in grade_map for destination_id in ranked_ids):
        return None
    grades = [grade_map[destination_id] for destination_id in ranked_ids]
    relevant_total = sum(grade > 0 for grade in all_grades)
    relevant_retrieved = sum(grade > 0 for grade in grades)
    precision = relevant_retrieved / len(ranked_ids)
    recall = relevant_retrieved / relevant_total if relevant_total else 0.0
    ideal = sorted(all_grades, reverse=True)[: len(ranked_ids)]
    ideal_dcg = dcg(ideal)
    ndcg = dcg(grades) / ideal_dcg if ideal_dcg else 0.0
    return {
        "precision_at_k": round(float(precision), 6),
        "recall_at_k": round(float(recall), 6),
        "ndcg_at_k": round(float(ndcg), 6),
        "returned_count": len(ranked_ids),
    }


def get_ranked_ids(frame: pd.DataFrame, query_name: str) -> list[str]:
    ranked = rank_destinations(df=frame, keyword=query_name, top_n=K)
    id_col = next(
        (name for name in ("source_destination_id", "destination_id") if name in ranked.columns),
        None,
    )
    if id_col is None:
        raise ValueError("rank_destinations output has no destination ID column.")
    return ranked[id_col].astype(str).str.strip().tolist()


def main() -> None:
    if not DATA.exists() or not JUDGMENTS.exists():
        raise FileNotFoundError("Dataset and explicit relevance-judgment CSV are required.")
    data = pd.read_csv(DATA, dtype={"destination_id": str}).fillna("")
    judgments = pd.read_csv(
        JUDGMENTS,
        dtype={"query_destination_id": str, "relevant_destination_id": str},
    ).fillna("")
    required = {"query_destination_id", "relevant_destination_id", "relevance_grade"}
    if required - set(judgments.columns):
        raise ValueError(f"Judgment file missing columns: {sorted(required - set(judgments.columns))}")
    if data["destination_id"].duplicated().any():
        raise ValueError("Dataset contains duplicate destination IDs.")
    judgments["relevance_grade"] = pd.to_numeric(judgments["relevance_grade"], errors="raise").astype(int)
    if not judgments["relevance_grade"].between(0, 3).all():
        raise ValueError("Relevance grades must be integers from 0 to 3.")

    id_to_name = data.set_index("destination_id")["destination_name"].astype(str).to_dict()
    unknown_queries = sorted(set(judgments["query_destination_id"]) - set(id_to_name))
    if unknown_queries:
        raise ValueError(f"Unknown query destination IDs: {unknown_queries}")

    method = data.get("enrichment_method", pd.Series("", index=data.index)).astype(str).str.casefold()
    source_backed = method.str.contains(r"source-backed|official tourism/government source checked", regex=True)
    ablated = data.copy()
    for column in GENERATED_TEXT_FIELDS:
        if column in ablated.columns:
            ablated.loc[~source_backed, column] = ""

    per_query = []
    review_rows = []
    for query_id, query_rows in judgments.groupby("query_destination_id", sort=True):
        grade_map = dict(zip(query_rows["relevant_destination_id"].astype(str), query_rows["relevance_grade"].astype(int)))
        all_grades = query_rows["relevance_grade"].astype(int).tolist()
        query_name = id_to_name[query_id]
        baseline_ids = get_ranked_ids(data, query_name)
        ablated_ids = get_ranked_ids(ablated, query_name)
        baseline_metrics = evaluate_ranked_ids(baseline_ids, grade_map, all_grades)
        ablated_metrics = evaluate_ranked_ids(ablated_ids, grade_map, all_grades)
        baseline_unjudged = [destination_id for destination_id in baseline_ids if destination_id not in grade_map]
        ablation_unjudged = [destination_id for destination_id in ablated_ids if destination_id not in grade_map]
        for variant, ranked_ids in (("baseline", baseline_ids), ("generated_text_ablated", ablated_ids)):
            for rank, destination_id in enumerate(ranked_ids, start=1):
                candidate = data.loc[data["destination_id"].astype(str) == destination_id].iloc[0]
                review_rows.append({
                    "query_destination_id": query_id,
                    "query_destination": query_name,
                    "ranking_variant": variant,
                    "rank": rank,
                    "candidate_destination_id": destination_id,
                    "candidate_destination": str(candidate.get("destination_name", "")),
                    "candidate_region": str(candidate.get("state_region", "")),
                    "candidate_category": str(candidate.get("category", "")),
                    "preliminary_relevance_grade": grade_map.get(destination_id, ""),
                    "human_relevance_grade": "",
                    "human_review_status": "pending",
                })
        per_query.append({
            "query_destination_id": query_id,
            "query_destination": query_name,
            "baseline_top_k_ids": baseline_ids,
            "ablation_top_k_ids": ablated_ids,
            "top_k_overlap": round(
                len(set(baseline_ids).intersection(ablated_ids)) / max(1, len(baseline_ids)), 6
            ),
            "unjudged_baseline_ids": baseline_unjudged,
            "unjudged_ablation_ids": ablation_unjudged,
            "baseline_preliminary_metrics": baseline_metrics,
            "ablation_preliminary_metrics": ablated_metrics,
            "metrics_comparable": baseline_metrics is not None and ablated_metrics is not None,
        })

    comparable = [row for row in per_query if row["metrics_comparable"]]
    summary = {}
    for label, key in (("baseline", "baseline_preliminary_metrics"), ("ablation", "ablation_preliminary_metrics")):
        summary[label] = {
            metric: round(float(np.mean([row[key][metric] for row in comparable])), 6)
            if comparable else None
            for metric in ("precision_at_k", "recall_at_k", "ndcg_at_k")
        }

    report = {
        "evaluation_type": "hybrid_recommender_generated_text_feature_ablation",
        "dataset_records": int(len(data)),
        "source_backed_rows": int(source_backed.sum()),
        "rows_with_generated_text_removed": int((~source_backed).sum()),
        "fields_ablated": list(GENERATED_TEXT_FIELDS),
        "judgment_query_count": int(judgments["query_destination_id"].nunique()),
        "judgment_row_count": int(len(judgments)),
        "label_source": "AI-assisted preliminary labels; not independently human-verified",
        "comparable_query_count": len(comparable),
        "queries_requiring_human_judgments": [row["query_destination_id"] for row in per_query if not row["metrics_comparable"]],
        "human_review_queue_rows": len(review_rows),
        "mean_top_k_overlap": round(float(np.mean([row["top_k_overlap"] for row in per_query])), 6) if per_query else None,
        "preliminary_metrics": summary,
        "per_query": per_query,
        "interpretation": (
            "This experiment measures ranking sensitivity to generated enrichment text. "
            "A higher preliminary metric does not establish a true quality improvement because "
            "the relevance labels are AI-assisted and not human-verified. Do not change production "
            "ranking weights based on this experiment alone."
        ),
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    pd.DataFrame(review_rows).to_csv(REVIEW_QUEUE, index=False, encoding="utf-8-sig")
    print("HYBRID RECOMMENDER FEATURE ABLATION")
    print(json.dumps({k: v for k, v in report.items() if k not in {"per_query"}}, ensure_ascii=False, indent=2))
    print(f"Report: {REPORT.relative_to(ROOT)}")
    print(f"Human review queue: {REVIEW_QUEUE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
