"""Evaluate how well autoencoder embeddings preserve catalogue feature-space neighbours.

This is an unsupervised representation diagnostic, not a human relevance benchmark.
It compares latent-space cosine neighbours with the original preprocessed feature
space and reports neighbourhood retention, pairwise similarity correlation, and
latent-dimension utilization. It does not train or overwrite model artifacts.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics.pairwise import cosine_similarity
from scipy import sparse

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
FEATURES = ROOT / "data" / "processed" / "destination_features.npz"
IDS = ROOT / "data" / "processed" / "destination_ids.csv"
EMBEDDINGS = ROOT / "data" / "processed" / "destination_embeddings.npy"
MODEL_INFO = ROOT / "models" / "autoencoder_info.json"
REPORT = ROOT / "data" / "processed" / "evaluation" / "embedding_quality_report.json"


def _top_k(matrix: np.ndarray, k: int) -> np.ndarray:
    scores = matrix.copy()
    np.fill_diagonal(scores, -np.inf)
    return np.argsort(-scores, axis=1, kind="stable")[:, :k]


def main() -> None:
    for path in (DATA, FEATURES, IDS, EMBEDDINGS):
        if not path.exists():
            raise FileNotFoundError(f"Required model-evaluation input missing: {path}")

    destinations = pd.read_csv(DATA, dtype={"destination_id": str}).fillna("")
    ids = pd.read_csv(IDS, dtype={"destination_id": str})
    features = sparse.load_npz(FEATURES).tocsr()
    embeddings = np.load(EMBEDDINGS)

    destination_ids = destinations["destination_id"].astype(str).str.strip().reset_index(drop=True)
    feature_ids = ids["destination_id"].astype(str).str.strip().reset_index(drop=True)
    if not destination_ids.equals(feature_ids):
        raise ValueError("Dataset and processed destination ID order do not match.")
    n = len(destination_ids)
    if features.shape[0] != n or embeddings.ndim != 2 or embeddings.shape[0] != n:
        raise ValueError(
            f"Row-count mismatch: dataset={n}, features={features.shape}, "
            f"embeddings={embeddings.shape}"
        )
    if embeddings.shape[1] < 1 or not np.isfinite(embeddings).all():
        raise ValueError("Embeddings must have at least one dimension and contain only finite values.")
    if not np.isfinite(features.data).all():
        raise ValueError("Preprocessed feature matrix contains NaN or infinite values.")
    if n < 3:
        raise ValueError("At least three destinations are required for neighbour evaluation.")

    feature_similarity = cosine_similarity(features)
    latent_similarity = cosine_similarity(embeddings)
    upper = np.triu_indices(n, k=1)
    feature_pairs = feature_similarity[upper]
    latent_pairs = latent_similarity[upper]
    pearson = float(np.corrcoef(feature_pairs, latent_pairs)[0, 1])
    spearman_value = float(spearmanr(feature_pairs, latent_pairs).statistic)

    neighbour_retention = {}
    for k in (5, 10):
        actual_k = min(k, n - 1)
        feature_neighbours = _top_k(feature_similarity, actual_k)
        latent_neighbours = _top_k(latent_similarity, actual_k)
        overlaps = [
            len(set(feature_neighbours[i]).intersection(latent_neighbours[i])) / actual_k
            for i in range(n)
        ]
        neighbour_retention[str(actual_k)] = round(float(np.mean(overlaps)), 6)

    latent_std = np.std(embeddings, axis=0)
    centered = embeddings - embeddings.mean(axis=0, keepdims=True)
    covariance = np.cov(centered, rowvar=False)
    eigenvalues = np.linalg.eigvalsh(covariance)
    eigenvalues = np.clip(eigenvalues, 0.0, None)
    total_variance = float(eigenvalues.sum())
    probabilities = eigenvalues / total_variance if total_variance > 0 else eigenvalues
    nonzero = probabilities[probabilities > 0]
    effective_rank = float(np.exp(-np.sum(nonzero * np.log(nonzero)))) if nonzero.size else 0.0

    category_match = []
    region_match = []
    for row_index, neighbour_indices in enumerate(_top_k(latent_similarity, min(5, n - 1))):
        source = destinations.iloc[row_index]
        for neighbour_index in neighbour_indices:
            candidate = destinations.iloc[int(neighbour_index)]
            category_match.append(str(source.get("category", "")).casefold() == str(candidate.get("category", "")).casefold())
            region_match.append(str(source.get("state_region", "")).casefold() == str(candidate.get("state_region", "")).casefold())

    model_info = {}
    if MODEL_INFO.exists():
        model_info = json.loads(MODEL_INFO.read_text(encoding="utf-8"))

    report = {
        "evaluation_type": "unsupervised_embedding_neighbourhood_preservation",
        "dataset_records": int(n),
        "input_feature_dimensions": int(features.shape[1]),
        "embedding_dimensions": int(embeddings.shape[1]),
        "embedding_finite": True,
        "embedding_norm_min": float(np.linalg.norm(embeddings, axis=1).min()),
        "embedding_norm_mean": float(np.linalg.norm(embeddings, axis=1).mean()),
        "embedding_norm_max": float(np.linalg.norm(embeddings, axis=1).max()),
        "active_latent_dimensions_std_gt_1e-6": int(np.sum(latent_std > 1e-6)),
        "effective_latent_rank": round(effective_rank, 6),
        "pairwise_cosine_similarity_pearson": round(pearson, 6) if np.isfinite(pearson) else None,
        "pairwise_cosine_similarity_spearman": round(spearman_value, 6) if np.isfinite(spearman_value) else None,
        "top_k_neighbour_overlap_vs_input_features": neighbour_retention,
        "top_5_same_category_rate_percent": round(float(np.mean(category_match) * 100), 2),
        "top_5_same_region_rate_percent": round(float(np.mean(region_match) * 100), 2),
        "training_metadata": model_info,
        "interpretation": (
            "Neighbour overlap and pairwise correlation measure how much the latent space "
            "preserves the preprocessed feature-space geometry. They are not human relevance, "
            "personalization, or travel-outcome metrics."
        ),
        "warnings": [],
    }
    if report["pairwise_cosine_similarity_spearman"] is None or report["pairwise_cosine_similarity_spearman"] < 0.5:
        report["warnings"].append("Latent cosine similarity has weak rank correlation with input feature-space similarity.")
    if min(neighbour_retention.values()) < 0.3:
        report["warnings"].append("Latent top-K neighbours have low overlap with input feature-space neighbours.")
    if report["active_latent_dimensions_std_gt_1e-6"] < embeddings.shape[1] * 0.5:
        report["warnings"].append("Fewer than half of latent dimensions show meaningful variation.")

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("AUTOENCODER EMBEDDING QUALITY EVALUATION")
    for key, value in report.items():
        print(f"{key}: {value}")
    print(f"Report: {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
