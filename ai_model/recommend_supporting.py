#!/usr/bin/env python3
"""Recommend hotels or restaurants with content similarity and budget-aware reranking."""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import joblib
import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parents[1]
MODEL_FILES = {
    "hotel": ROOT / "models" / "supporting_hotel_recommender.joblib",
    "restaurant": ROOT / "models" / "supporting_restaurant_recommender.joblib",
}

BUDGET_KEYWORDS = {
    "budget": (
        "budget", "cheap", "cheapest", "affordable", "inexpensive",
        "economical", "low cost", "low-cost", "low budget",
    ),
    "mid_range": (
        "mid range", "mid-range", "midrange", "moderate", "medium price",
        "moderately priced",
    ),
    "luxury": (
        "luxury", "luxurious", "high-end", "high end", "upscale",
        "premium", "expensive",
    ),
}


def detect_budget_preference(query: str) -> str:
    """Return an explicit budget tier only when the query contains a known phrase."""
    normalized = re.sub(r"[^a-z0-9]+", " ", str(query).casefold()).strip()
    for tier, keywords in BUDGET_KEYWORDS.items():
        for keyword in keywords:
            normalized_keyword = re.sub(r"[^a-z0-9]+", " ", keyword.casefold()).strip()
            if re.search(rf"\b{re.escape(normalized_keyword)}\b", normalized):
                return tier
    return ""


def price_tier(kind: str, price_range: str):
    """Classify the supplied illustrative price band; unknown prices remain neutral."""
    values = [int(value.replace(",", "")) for value in re.findall(r"\d[\d,]*", str(price_range))]
    if len(values) < 2:
        return ""
    midpoint = (values[0] + values[1]) / 2
    if kind == "hotel":
        if midpoint < 70000:
            return "budget"
        if midpoint < 140000:
            return "mid_range"
        return "luxury"
    if midpoint < 6500:
        return "budget"
    if midpoint < 15000:
        return "mid_range"
    return "luxury"


def budget_fit(preference: str, candidate_tier: str) -> float:
    """Score price-tier fit from 0 to 1; missing prices receive a neutral score."""
    if not candidate_tier:
        return 0.5
    fit = {
        "budget": {"budget": 1.0, "mid_range": 0.5, "luxury": 0.0},
        "mid_range": {"budget": 0.5, "mid_range": 1.0, "luxury": 0.5},
        "luxury": {"budget": 0.0, "mid_range": 0.5, "luxury": 1.0},
    }
    return fit[preference][candidate_tier]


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
    if region and (not area or scope_note == "full catalogue"):
        region_mask = frame.get("state_region", pd.Series([""] * len(frame))).astype(str).str.casefold().str.contains(region.casefold(), regex=False)
        region_idx = frame.index[region_mask].tolist()
        if region_idx:
            candidate_idx = region_idx
            scope_note = f"region match/fallback: {region}"

    query_text = " ".join(part for part in [query, area, region] if part).strip()
    query_vector = model["vectorizer"].transform([query_text])
    similarity_scores = cosine_similarity(query_vector, model["matrix"])[0]
    preference = detect_budget_preference(query)
    ranking_scores = {}
    candidate_tiers = {}
    for idx in candidate_idx:
        tier = price_tier(kind, frame.iloc[idx].get("price_range", ""))
        candidate_tiers[idx] = tier
        if preference:
            fit = budget_fit(preference, tier)
            ranking_scores[idx] = 0.8 * float(similarity_scores[idx]) + 0.2 * fit
        else:
            ranking_scores[idx] = float(similarity_scores[idx])

    ranked = sorted(candidate_idx, key=lambda idx: ranking_scores[idx], reverse=True)[:max(1, top_k)]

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
            "review_count": row.get("review_count", ""),
            "address_or_area": row.get("address_or_area", ""),
            "association_scope": row.get("association_scope", ""),
            "source_note": row.get("source_note", ""),
            "record_type": record_type,
            "verification_status": status,
            "display_label": label,
            "similarity_score": round(float(similarity_scores[idx]), 4),
            "budget_preference": preference or "not specified",
            "price_tier": candidate_tiers[idx] or "unknown",
            "budget_fit_score": round(budget_fit(preference, candidate_tiers[idx]), 4) if preference else None,
            "ranking_score": round(float(ranking_scores[idx]), 4),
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
    preference = results[0]["budget_preference"] if results else detect_budget_preference(args.query)
    print(f"\n{args.type.upper()} RECOMMENDATIONS — {scope}")
    if preference != "not specified" and preference:
        print(f"Budget preference: {preference.replace('_', '-')}")
        print("Ranking: 80% text similarity + 20% explicit price-tier fit")
    else:
        print("Ranking: text similarity (no explicit budget preference detected)")
    for rank, item in enumerate(results, 1):
        print(f"\n{rank}. {item['name']} ({item['id']})")
        print(f"   Area: {item['town_or_area']} | Region: {item['state_region']}")
        print(f"   Price: {item['price_range'] or 'not supplied'}")
        print(f"   Features: {item['features'] or 'not supplied'}")
        print(f"   Similarity: {item['similarity_score']:.4f} | Ranking score: {item['ranking_score']:.4f}")
        if item["budget_fit_score"] is not None:
            print(f"   Price tier: {item['price_tier']} | Budget fit: {item['budget_fit_score']:.2f}")
        print(f"   Data status: {item['display_label']}")
        if item["notes"]:
            print(f"   Note: {item['notes']}")


if __name__ == "__main__":
    main()
