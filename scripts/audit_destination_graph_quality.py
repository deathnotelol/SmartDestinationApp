"""Compare the exploratory destination graph with the existing embedding baseline.

This is a release-readiness audit, not a user-preference quality benchmark.
It measures graph coverage, edge composition, and overlap with the current
embedding top-k recommendations. Low overlap is a reason to keep graph
reranking offline until reviewed, not proof that either method is incorrect.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EDGE_PATH = ROOT / "data/processed/destination_graph/destination_graph_edges.csv"
BASELINE_PATH = ROOT / "data/processed/evaluation/recommendation_results.csv"
CATALOGUE_PATH = ROOT / "reports/destination_catalogue_review.csv"
OUTPUT_PATH = ROOT / "reports/destination_graph_quality_audit.json"


def _rate(series: pd.Series) -> float | None:
    return round(float(series.astype(bool).mean()), 4) if len(series) else None


def audit_graph_quality(
    edges: pd.DataFrame,
    baseline: pd.DataFrame,
    catalogue: pd.DataFrame | None = None,
    *,
    top_k: int = 5,
) -> dict:
    edge_required = {
        "source_destination_id", "target_destination_id", "edge_weight",
        "embedding_similarity", "geographic_distance_km", "same_locality",
        "same_category",
    }
    baseline_required = {
        "source_destination_id", "recommended_destination_id", "rank",
        "similarity_score", "same_category", "same_region",
    }
    if not edge_required.issubset(edges.columns):
        raise ValueError(f"Graph edges missing columns: {sorted(edge_required - set(edges.columns))}")
    if not baseline_required.issubset(baseline.columns):
        raise ValueError(f"Baseline recommendations missing columns: {sorted(baseline_required - set(baseline.columns))}")
    if top_k < 1:
        raise ValueError("top_k must be at least 1")

    graph_ids = set(edges["source_destination_id"].astype(str)) | set(edges["target_destination_id"].astype(str))
    adjacency: dict[str, set[str]] = {item: set() for item in graph_ids}
    for row in edges.itertuples(index=False):
        left, right = str(row.source_destination_id), str(row.target_destination_id)
        adjacency.setdefault(left, set()).add(right)
        adjacency.setdefault(right, set()).add(left)

    ranked = baseline.copy()
    ranked["source_destination_id"] = ranked["source_destination_id"].astype(str)
    ranked["recommended_destination_id"] = ranked["recommended_destination_id"].astype(str)
    ranked["rank"] = pd.to_numeric(ranked["rank"], errors="raise")
    ranked = ranked.sort_values(["source_destination_id", "rank"])
    grouped = {
        source: group.head(top_k)["recommended_destination_id"].tolist()
        for source, group in ranked.groupby("source_destination_id")
    }
    common = sorted(set(grouped) & set(adjacency))
    overlap = []
    top1_in_graph = []
    for source in common:
        recs = grouped[source]
        graph_neighbors = adjacency[source]
        overlap.append(len(set(recs) & graph_neighbors) / max(1, len(recs)))
        top1_in_graph.append(bool(recs and recs[0] in graph_neighbors))

    degree_values = [len(value) for value in adjacency.values()]
    graph_same_category = _rate(edges["same_category"])
    baseline_same_category = _rate(ranked.head(len(grouped) * top_k)["same_category"])
    graph_same_locality = _rate(edges["same_locality"])
    graph_distance = pd.to_numeric(edges["geographic_distance_km"], errors="coerce")
    report = {
        "status": "REVIEW_REQUIRED",
        "top_k": int(top_k),
        "graph": {
            "destination_nodes_with_edges": int(len(adjacency)),
            "undirected_edges": int(len(edges)),
            "isolated_nodes_in_edge_file": 0,
            "degree_min": int(min(degree_values)) if degree_values else 0,
            "degree_max": int(max(degree_values)) if degree_values else 0,
            "degree_mean": round(float(np.mean(degree_values)), 4) if degree_values else None,
            "same_category_edge_rate": graph_same_category,
            "same_locality_edge_rate": graph_same_locality,
            "mean_straight_line_distance_km": round(float(graph_distance.mean()), 3) if graph_distance.notna().any() else None,
            "mean_embedding_similarity": round(float(pd.to_numeric(edges["embedding_similarity"], errors="coerce").mean()), 4),
        },
        "baseline_comparison": {
            "baseline_sources": int(len(grouped)),
            "sources_shared_with_graph": int(len(common)),
            "shared_source_coverage": round(len(common) / max(1, len(grouped)), 4),
            "mean_top_k_overlap_fraction": round(float(np.mean(overlap)), 4) if overlap else None,
            "median_top_k_overlap_fraction": round(float(np.median(overlap)), 4) if overlap else None,
            "sources_with_any_overlap_fraction": round(float(np.mean(np.asarray(overlap) > 0)), 4) if overlap else None,
            "baseline_top1_present_in_graph_fraction": round(float(np.mean(top1_in_graph)), 4) if top1_in_graph else None,
            "baseline_same_category_rate": baseline_same_category,
            "baseline_same_region_rate": _rate(ranked["same_region"]),
        },
        "catalogue_quality_context": {},
        "decision": {
            "online_reranking": "DO_NOT_ENABLE",
            "reason": "Graph-to-baseline overlap is diagnostic only and does not establish user preference quality. Review edge samples and catalogue provenance before any online experiment.",
        },
        "limitations": [
            "No real-user clicks, saves, visits, or preference labels are available in this audit.",
            "The existing baseline is itself a similarity-based reference, not ground-truth relevance.",
            "Graph distances use approximate coordinates and straight-line haversine distance, not road routes.",
            "Catalogue enrichment and operational details may be generated or unverified.",
        ],
    }

    if catalogue is not None and not catalogue.empty:
        if "enrichment_method" in catalogue:
            rule_based = catalogue["enrichment_method"].astype(str).str.contains("rule-based", case=False, na=False)
            report["catalogue_quality_context"]["rule_based_enrichment_records"] = int(rule_based.sum())
        if "data_confidence" in catalogue:
            proxy = catalogue["data_confidence"].astype(str).str.contains("approximate township/locality-center proxy", case=False, na=False)
            report["catalogue_quality_context"]["approximate_coordinate_proxy_records"] = int(proxy.sum())
        if "activity_details" in catalogue:
            details = catalogue["activity_details"].fillna("").astype(str).str.strip()
            report["catalogue_quality_context"]["repeated_activity_detail_records"] = int(details[details.ne("")].duplicated(keep=False).sum())
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edges", type=Path, default=EDGE_PATH)
    parser.add_argument("--baseline", type=Path, default=BASELINE_PATH)
    parser.add_argument("--catalogue", type=Path, default=CATALOGUE_PATH)
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    for path in (args.edges, args.baseline):
        if not path.exists():
            raise FileNotFoundError(f"Required audit input not found: {path}")
    catalogue = pd.read_csv(args.catalogue, dtype=str) if args.catalogue.exists() else None
    report = audit_graph_quality(
        pd.read_csv(args.edges),
        pd.read_csv(args.baseline),
        catalogue,
        top_k=args.top_k,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
