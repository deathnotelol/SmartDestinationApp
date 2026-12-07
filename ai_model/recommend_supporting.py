#!/usr/bin/env python3
"""Recommend hotels or restaurants from the trained supporting catalogues."""
from __future__ import annotations

import argparse
from pathlib import Path

import joblib
import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parents[1]
MODEL_FILES = {
    "hotel": ROOT / "models" / "supporting_hotel_recommender.joblib",
    "restaurant": ROOT / "models" / "supporting_restaurant_recommender.joblib",
}


def recommend(kind: str, query: str, area: str = "", region: str = "", top_k: int = 5):
    path = MODEL_FILES[kind]
    if not path.exists():
        raise FileNotFoundError(f"Model not found: {path}. Run: python ai_model/train_supporting_models.py")
    model = joblib.load(path)
    frame = pd.DataFrame(model["records"]).fillna("")
    candidate_idx = list(range(len(frame)))
    scope_note = "full catalogue"

    # Restrict to the requested town/area when possible. If unavailable, relax
    # to region and then to the full catalogue rather than returning no results.
    if area:
        area_mask = frame.get("town_or_area", pd.Series([""] * len(frame))).astype(str).str.casefold().str.contains(area.casefold(), regex=False)
        area_idx = frame.index[area_mask].tolist()
        if area_idx:
            candidate_idx = area_idx
            scope_note = f"town/area match: {area}"
    if area and not candidate_idx and region:
        pass
    if region and (not area or scope_note == "full catalogue"):
        region_mask = frame.get("state_region", pd.Series([""] * len(frame))).astype(str).str.casefold().str.contains(region.casefold(), regex=False)
        region_idx = frame.index[region_mask].tolist()
        if region_idx:
            candidate_idx = region_idx
            scope_note = f"region match/fallback: {region}"

    query_text = " ".join(part for part in [query, area, region] if part).strip()
    query_vector = model["vectorizer"].transform([query_text])
    scores = cosine_similarity(query_vector, model["matrix"])[0]
    ranked = sorted(candidate_idx, key=lambda idx: float(scores[idx]), reverse=True)[:max(1, top_k)]

    results = []
    for idx in ranked:
        row = frame.iloc[idx].to_dict()
        record_type = str(row.get("record_type", ""))
        status = str(row.get("verification_status", ""))
        if record_type == "illustrative_placeholder" or status == "demo_only_not_a_real_business":
            label = "SYNTHETIC DEMO — not a real business"
        else:
            label = "DIRECTORY-LISTED — current operation not verified"
        results.append({
            "id": row.get("hotel_id" if kind == "hotel" else "restaurant_id", ""),
            "name": row.get("hotel_name" if kind == "hotel" else "restaurant_name", ""),
            "town_or_area": row.get("town_or_area", ""),
            "state_region": row.get("state_region", ""),
            "price_range": row.get("price_range", ""),
            "features": row.get("facilities" if kind == "hotel" else "cuisine_or_food_type", ""),
            "rating": row.get("rating", ""),
            "record_type": record_type,
            "verification_status": status,
            "display_label": label,
            "similarity_score": round(float(scores[idx]), 4),
            "notes": row.get("notes", ""),
            "source_url": row.get("source_url", ""),
        })
    return results, scope_note


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--type", choices=["hotel", "restaurant"], required=True)
    parser.add_argument("--query", default="", help="Preferences such as budget, facilities, cuisine or style")
    parser.add_argument("--area", default="", help="Town/area to prioritize, e.g. Bagan or Yangon")
    parser.add_argument("--region", default="", help="State/region fallback")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    results, scope = recommend(args.type, args.query, args.area, args.region, args.top_k)
    print(f"\n{args.type.upper()} RECOMMENDATIONS — {scope}")
    for rank, item in enumerate(results, 1):
        print(f"\n{rank}. {item['name']} ({item['id']})")
        print(f"   Area: {item['town_or_area']} | Region: {item['state_region']}")
        print(f"   Price: {item['price_range'] or 'not supplied'}")
        print(f"   Features: {item['features'] or 'not supplied'}")
        print(f"   Similarity: {item['similarity_score']:.4f}")
        print(f"   Data status: {item['display_label']}")
        if item["notes"]:
            print(f"   Note: {item['notes']}")


if __name__ == "__main__":
    main()
