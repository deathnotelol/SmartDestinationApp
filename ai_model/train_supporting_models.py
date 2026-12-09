#!/usr/bin/env python3
"""Train TF-IDF content-based recommenders for hotel and restaurant catalogues."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "supporting"
MODELS = ROOT / "models"

CONFIG = {
    "hotel": {
        "file": "hotels.csv",
        "id": "hotel_id",
        "name": "hotel_name",
        "fields": ["hotel_name", "destination_name", "state_region", "town_or_area", "price_range", "facilities", "association_scope"],
        "artifact": "supporting_hotel_recommender.joblib",
    },
    "restaurant": {
        "file": "restaurants.csv",
        "id": "restaurant_id",
        "name": "restaurant_name",
        "fields": ["restaurant_name", "destination_name", "state_region", "town_or_area", "cuisine_or_food_type", "price_range", "association_scope"],
        "artifact": "supporting_restaurant_recommender.joblib",
    },
}


def clean(value) -> str:
    if pd.isna(value):
        return ""
    return str(value).replace(";", " ").replace("_", " ").strip()


def train_one(kind: str) -> dict:
    cfg = CONFIG[kind]
    path = DATA / cfg["file"]
    if not path.exists():
        raise FileNotFoundError(f"Supporting dataset not found: {path}")
    frame = pd.read_csv(path, encoding="utf-8-sig").astype("string").fillna("").astype(str)
    frame = frame[frame[cfg["name"]].astype(str).str.strip().ne("")].copy()
    if frame.empty:
        raise ValueError(f"No usable {kind} records in {path}")

    text_rows = frame[cfg["fields"]].apply(
        lambda row: " ".join(clean(row[col]) for col in cfg["fields"]), axis=1
    )
    vectorizer = TfidfVectorizer(
        lowercase=True, strip_accents="unicode", ngram_range=(1, 2),
        min_df=1, max_features=12000, sublinear_tf=True,
    )
    matrix = vectorizer.fit_transform(text_rows.tolist())
    artifact = {
        "kind": kind,
        "vectorizer": vectorizer,
        "matrix": matrix,
        "records": frame.to_dict(orient="records"),
        "text_fields": cfg["fields"],
        "algorithm": "TF-IDF + cosine similarity (content-based recommendation)",
        "record_count": int(len(frame)),
        "feature_count": int(matrix.shape[1]),
    }
    MODELS.mkdir(parents=True, exist_ok=True)
    output = MODELS / cfg["artifact"]
    joblib.dump(artifact, output)

    record_types = frame.get("record_type", pd.Series(dtype=str)).astype(str).value_counts().to_dict()
    verification = frame.get("verification_status", pd.Series(dtype=str)).astype(str).value_counts().to_dict()
    return {
        "kind": kind,
        "records": len(frame),
        "features": int(matrix.shape[1]),
        "record_types": record_types,
        "verification_status": verification,
        "artifact": str(output.relative_to(ROOT)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--type", choices=["hotel", "restaurant", "both"], default="both")
    args = parser.parse_args()
    kinds = ["hotel", "restaurant"] if args.type == "both" else [args.type]
    results = [train_one(kind) for kind in kinds]
    metadata = {"algorithm": "TF-IDF vectorization with cosine-similarity ranking", "models": results}
    metadata_path = MODELS / "supporting_models_metadata.json"
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SUPPORTING RECOMMENDER MODELS TRAINED")
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
