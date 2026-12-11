"""Build an exploratory destination graph from embeddings and geographic context.

The graph is an offline discovery foundation, not a verified route network or
a learned user-preference model. Edges combine embedding similarity, proximity,
and shared locality/category metadata. Output is deterministic and auditable.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import normalize

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT_DIR / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
EMBEDDING_PATH = ROOT_DIR / "data" / "processed" / "destination_embeddings.npy"
ID_PATH = ROOT_DIR / "data" / "processed" / "destination_ids.csv"
OUTPUT_DIR = ROOT_DIR / "data" / "processed" / "destination_graph"


def _clean(series: pd.Series) -> pd.Series:
    values = series.fillna("").astype(str).str.strip()
    return values.mask(values.str.casefold().isin({"nan", "none", "null", "n/a"}), "")


def _haversine_matrix(coords: np.ndarray) -> np.ndarray:
    radians = np.radians(coords.astype(np.float64))
    lat = radians[:, 0][:, None]
    lon = radians[:, 1][:, None]
    dlat = lat.T - lat
    dlon = lon.T - lon
    a = np.sin(dlat / 2.0) ** 2 + np.cos(lat) * np.cos(lat.T) * np.sin(dlon / 2.0) ** 2
    return 6371.0 * 2.0 * np.arctan2(np.sqrt(a), np.sqrt(np.maximum(0.0, 1.0 - a)))


def build_destination_graph(
    destinations: pd.DataFrame,
    embeddings: np.ndarray,
    destination_ids: pd.DataFrame,
    *,
    neighbors_per_node: int = 5,
    max_distance_km: float = 300.0,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    """Return a symmetric top-k graph and a quality/coverage report."""
    required = {"destination_id", "destination_name", "latitude", "longitude"}
    if not required.issubset(destinations.columns):
        raise ValueError(f"Destination CSV must include {sorted(required)}.")
    if "destination_id" not in destination_ids.columns:
        raise ValueError("Destination ID file is missing destination_id.")
    matrix = np.asarray(embeddings, dtype=np.float32)
    if matrix.ndim != 2 or not np.isfinite(matrix).all():
        raise ValueError("Embeddings must be a finite 2D matrix.")
    if len(destinations) != len(matrix) or len(destination_ids) != len(matrix):
        raise ValueError("Destination, ID, and embedding row counts do not match.")
    ids = _clean(destinations["destination_id"]).reset_index(drop=True)
    embedding_ids = _clean(destination_ids["destination_id"]).reset_index(drop=True)
    if ids.empty or ids.eq("").any() or ids.duplicated().any() or not ids.equals(embedding_ids):
        raise ValueError("Destination row order must exactly match unique embedding IDs.")
    if neighbors_per_node < 1 or neighbors_per_node >= len(matrix):
        raise ValueError("neighbors_per_node must be between 1 and n_samples - 1.")
    if not math.isfinite(max_distance_km) or max_distance_km <= 0:
        raise ValueError("max_distance_km must be a positive finite number.")

    frame = destinations.reset_index(drop=True).copy()
    coords = frame[["latitude", "longitude"]].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
    valid = np.isfinite(coords).all(axis=1)
    valid &= (coords[:, 0] >= 9) & (coords[:, 0] <= 29) & (coords[:, 1] >= 92) & (coords[:, 1] <= 102)
    if not valid.all():
        raise ValueError("All graph destinations must have valid Myanmar coordinates.")
    cosine = cosine_similarity(normalize(matrix, norm="l2"))
    cosine = np.clip((cosine + 1.0) / 2.0, 0.0, 1.0)
    distances = _haversine_matrix(coords)
    regions = _clean(frame.get("state_region", frame.get("region", pd.Series("", index=frame.index)))).str.casefold().to_numpy()
    areas = _clean(frame.get("town_or_area", pd.Series("", index=frame.index))).str.casefold().to_numpy()
    categories = _clean(frame.get("category", pd.Series("", index=frame.index))).str.casefold().to_numpy()

    proximity = np.exp(-distances / 80.0)
    same_locality = (areas[:, None] == areas[None, :]) & (regions[:, None] == regions[None, :])
    same_locality &= (areas[:, None] != "") & (regions[:, None] != "")
    same_category = (categories[:, None] == categories[None, :]) & (categories[:, None] != "")
    score = 0.60 * cosine + 0.25 * proximity + 0.10 * same_locality + 0.05 * same_category
    np.fill_diagonal(score, -np.inf)

    directed = set()
    for source in range(len(frame)):
        eligible = np.where(distances[source] <= max_distance_km)[0]
        eligible = eligible[eligible != source]
        # Preserve the geographic candidate bound. A locality with no nearby
        # candidate remains isolated instead of receiving a misleading distant edge.
        if not len(eligible):
            continue
        order = eligible[np.argsort(score[source, eligible])[::-1][:neighbors_per_node]]
        directed.update((source, int(target)) for target in order)

    undirected = set()
    for source, target in directed:
        undirected.add((min(source, target), max(source, target)))
    rows = []
    for left, right in sorted(undirected):
        rows.append({
            "source_destination_id": str(ids.iloc[left]),
            "source_destination_name": str(frame.iloc[left]["destination_name"]),
            "target_destination_id": str(ids.iloc[right]),
            "target_destination_name": str(frame.iloc[right]["destination_name"]),
            "edge_weight": round(float(score[left, right]), 6),
            "embedding_similarity": round(float(cosine[left, right]), 6),
            "geographic_distance_km": round(float(distances[left, right]), 2),
            "same_locality": bool(same_locality[left, right]),
            "same_category": bool(same_category[left, right]),
        })
    edges = pd.DataFrame(rows, columns=[
        "source_destination_id", "source_destination_name",
        "target_destination_id", "target_destination_name", "edge_weight",
        "embedding_similarity", "geographic_distance_km", "same_locality", "same_category",
    ])
    degree = {str(value): 0 for value in ids}
    for left, right in undirected:
        degree[str(ids.iloc[left])] += 1
        degree[str(ids.iloc[right])] += 1
    report: Dict[str, object] = {
        "method": "symmetric top-k graph from autoencoder cosine similarity, geographic proximity, locality and category",
        "total_destinations": int(len(frame)),
        "total_undirected_edges": int(len(edges)),
        "neighbors_per_node_target": int(neighbors_per_node),
        "max_candidate_distance_km": float(max_distance_km),
        "isolated_destinations": int(sum(value == 0 for value in degree.values())),
        "degree_min": int(min(degree.values())),
        "degree_max": int(max(degree.values())),
        "degree_mean": round(float(np.mean(list(degree.values()))), 3),
        "edge_weight_mean": round(float(edges["edge_weight"].mean()), 6) if len(edges) else None,
        "interpretation_note": "Exploratory catalogue graph only. Edge weights are heuristic ranking signals, not probabilities, verified road connections, or traveller-preference labels.",
        "distance_note": "Straight-line haversine distance between approximate catalogue coordinates; not road distance.",
    }
    return edges, report


def run(data_path: Path = DATA_PATH, embedding_path: Path = EMBEDDING_PATH,
        id_path: Path = ID_PATH, output_dir: Path = OUTPUT_DIR,
        neighbors_per_node: int = 5, max_distance_km: float = 300.0) -> Dict[str, object]:
    for path in (data_path, embedding_path, id_path):
        if not path.exists():
            raise FileNotFoundError(f"Required graph input not found: {path}")
    edges, report = build_destination_graph(
        pd.read_csv(data_path, encoding="utf-8-sig"),
        np.load(embedding_path),
        pd.read_csv(id_path, encoding="utf-8-sig", dtype=str),
        neighbors_per_node=neighbors_per_node,
        max_distance_km=max_distance_km,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    edges.to_csv(output_dir / "destination_graph_edges.csv", index=False, encoding="utf-8-sig")
    (output_dir / "destination_graph_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--neighbors", type=int, default=5)
    parser.add_argument("--max-distance-km", type=float, default=300.0)
    args = parser.parse_args()
    run(neighbors_per_node=args.neighbors, max_distance_km=args.max_distance_km)


if __name__ == "__main__":
    main()
