"""Cluster destinations from the existing PyTorch autoencoder embeddings.

This is unsupervised learning: no user labels or synthetic preference labels are
used. K is selected with a cosine silhouette score and a simpler-K tie-break.
Cluster IDs are arbitrary; inspect the saved profiles before assigning meanings.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, Iterable, Tuple

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import normalize

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT_DIR / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
EMBEDDING_PATH = ROOT_DIR / "data" / "processed" / "destination_embeddings.npy"
ID_PATH = ROOT_DIR / "data" / "processed" / "destination_ids.csv"
OUTPUT_DIR = ROOT_DIR / "data" / "processed" / "clusters"


def select_best_clustering(
    embeddings: np.ndarray,
    k_values: Iterable[int] = range(2, 11),
    random_state: int = 42,
) -> Tuple[np.ndarray, Dict[str, float], int]:
    """Fit candidate KMeans models and choose K by cosine silhouette score."""
    matrix = np.asarray(embeddings, dtype=np.float32)
    if matrix.ndim != 2 or matrix.shape[0] < 3 or matrix.shape[1] < 1:
        raise ValueError("Embeddings must be a 2D matrix with at least three rows.")
    if not np.isfinite(matrix).all():
        raise ValueError("Embeddings contain NaN or infinite values.")

    norms = np.linalg.norm(matrix, axis=1)
    if np.any(norms <= 1e-12):
        raise ValueError("Embeddings contain zero-length vectors; clustering is undefined.")

    matrix = normalize(matrix, norm="l2")
    scores: Dict[str, float] = {}
    labels_by_k: Dict[str, np.ndarray] = {}
    best_score = float("-inf")

    valid_k = sorted({int(k) for k in k_values if 2 <= int(k) < len(matrix)})
    if not valid_k:
        raise ValueError("No valid cluster counts. Choose K between 2 and n_samples - 1.")

    for k in valid_k:
        model = KMeans(
            n_clusters=k,
            n_init=20,
            random_state=random_state,
        )
        labels = model.fit_predict(matrix)
        if len(set(labels.tolist())) < 2:
            continue
        score = float(
            silhouette_score(
                matrix,
                labels,
                metric="cosine",
                sample_size=min(2000, len(matrix)),
                random_state=random_state,
            )
        )
        scores[str(k)] = score
        labels_by_k[str(k)] = labels
        best_score = max(best_score, score)

    if not scores:
        raise RuntimeError("No valid KMeans clustering could be evaluated.")

    # Prefer the simplest K when its silhouette score is effectively tied
    # with the best score, avoiding unnecessary cluster fragmentation.
    tie_tolerance = 0.005
    eligible_k = [
        int(k) for k, score in scores.items()
        if best_score - score <= tie_tolerance
    ]
    best_k = min(eligible_k)
    best_labels = labels_by_k[str(best_k)]
    return best_labels.astype(int), scores, int(best_k)


def _top_values(series: pd.Series, limit: int = 3) -> Dict[str, int]:
    values = series.fillna("").astype(str).str.strip()
    values = values[values.ne("") & values.str.casefold().ne("nan")]
    return {str(key): int(value) for key, value in values.value_counts().head(limit).items()}


def build_cluster_outputs(
    destinations: pd.DataFrame,
    embeddings: np.ndarray,
    destination_ids: pd.DataFrame,
    k_values: Iterable[int] = range(2, 11),
    random_state: int = 42,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    """Validate row identity and return cluster assignments plus interpretable profiles."""
    required = {"destination_id", "destination_name"}
    if not required.issubset(destinations.columns):
        raise ValueError(f"Destination CSV must include {sorted(required)}.")
    if "destination_id" not in destination_ids.columns:
        raise ValueError("Destination ID file is missing destination_id.")
    if len(destinations) != len(embeddings) or len(destination_ids) != len(embeddings):
        raise ValueError("Destination, ID, and embedding row counts do not match.")

    source_ids = destinations["destination_id"].astype(str).reset_index(drop=True)
    embedding_ids = destination_ids["destination_id"].astype(str).reset_index(drop=True)
    if not source_ids.equals(embedding_ids):
        raise ValueError("Destination row order does not match the embedding ID file.")

    labels, silhouette_scores, selected_k = select_best_clustering(
        embeddings, k_values=k_values, random_state=random_state
    )
    output = destinations.copy().reset_index(drop=True)
    output["cluster_id"] = labels

    profiles = []
    for cluster_id, group in output.groupby("cluster_id", sort=True):
        region_col = "state_region" if "state_region" in group.columns else "region"
        profiles.append({
            "cluster_id": int(cluster_id),
            "destination_count": int(len(group)),
            "top_regions": _top_values(group[region_col]) if region_col in group.columns else {},
            "top_categories": _top_values(group["category"]) if "category" in group.columns else {},
            "sample_destinations": group["destination_name"].astype(str).head(5).tolist(),
        })

    report: Dict[str, object] = {
        "method": "KMeans on L2-normalized PyTorch autoencoder embeddings",
        "selection_metric": "cosine silhouette score (higher is better)",
        "selection_policy": "choose the smallest K within 0.005 of the best silhouette score",
        "silhouette_interpretation": (
            "Weak separation in the current embedding space; treat clusters as exploratory."
            if max(silhouette_scores.values()) < 0.25 else
            "Internal separation score only; validate cluster meaning with human review."
        ),
        "total_destinations": int(len(output)),
        "embedding_dimensions": int(np.asarray(embeddings).shape[1]),
        "selected_k": selected_k,
        "silhouette_scores_by_k": silhouette_scores,
        "clusters": profiles,
        "interpretation_note": (
            "Cluster IDs are arbitrary. Profiles describe dataset composition, "
            "not verified travel themes or user preferences."
        ),
    }
    return output, report


def run(
    data_path: Path = DATA_PATH,
    embedding_path: Path = EMBEDDING_PATH,
    id_path: Path = ID_PATH,
    output_dir: Path = OUTPUT_DIR,
    min_k: int = 2,
    max_k: int = 10,
    random_state: int = 42,
) -> Dict[str, object]:
    for path in (data_path, embedding_path, id_path):
        if not path.exists():
            raise FileNotFoundError(f"Required clustering input not found: {path}")

    destinations = pd.read_csv(data_path, encoding="utf-8-sig")
    embeddings = np.load(embedding_path)
    destination_ids = pd.read_csv(id_path, encoding="utf-8-sig")
    clustered, report = build_cluster_outputs(
        destinations,
        embeddings,
        destination_ids,
        k_values=range(min_k, max_k + 1),
        random_state=random_state,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    columns = [
        column for column in (
            "destination_id", "destination_name", "state_region", "category",
            "town_or_area", "latitude", "longitude", "cluster_id",
        ) if column in clustered.columns
    ]
    clustered[columns].to_csv(
        output_dir / "destination_clusters.csv",
        index=False,
        encoding="utf-8-sig",
    )
    with open(output_dir / "clustering_report.json", "w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)

    print(json.dumps({
        "selected_k": report["selected_k"],
        "silhouette_scores_by_k": report["silhouette_scores_by_k"],
        "silhouette_interpretation": report["silhouette_interpretation"],
        "cluster_sizes": {
            str(item["cluster_id"]): item["destination_count"]
            for item in report["clusters"]
        },
        "assignments": str(output_dir / "destination_clusters.csv"),
        "report": str(output_dir / "clustering_report.json"),
    }, ensure_ascii=False, indent=2))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-k", type=int, default=2)
    parser.add_argument("--max-k", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    if args.min_k < 2 or args.max_k < args.min_k:
        parser.error("Require 2 <= --min-k <= --max-k.")
    run(min_k=args.min_k, max_k=args.max_k, random_state=args.seed, output_dir=args.output_dir)


if __name__ == "__main__":
    main()
