"""Deterministic regression audit: distinct user profiles must yield distinct rankings."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.personalization import personalize_catalogue

CATALOGUE = pd.DataFrame([
    {"destination_id": "MM001", "source_destination_id": "MM001", "id": 1,
     "name": "Inle Lake", "destination_name": "Inle Lake", "category": "Nature",
     "state_region": "Shan State", "travel_style_tags": "Relaxation; Culture",
     "activity_tags": "Boating; Photography", "landscape_type": "Lake",
     "description": "Lake villages boat trips floating gardens and mountain scenery"},
    {"destination_id": "MM002", "source_destination_id": "MM002", "id": 2,
     "name": "Pindaya Cave", "destination_name": "Pindaya Cave", "category": "Nature",
     "state_region": "Shan State", "travel_style_tags": "Culture; Relaxation",
     "activity_tags": "Caving; Photography", "landscape_type": "Mountain",
     "description": "Limestone cave mountain scenery local culture and photography"},
    {"destination_id": "MM003", "source_destination_id": "MM003", "id": 3,
     "name": "Ngapali Beach", "destination_name": "Ngapali Beach", "category": "Beach",
     "state_region": "Rakhine State", "travel_style_tags": "Relaxation",
     "activity_tags": "Swimming; Photography", "landscape_type": "Coast",
     "description": "Coastal beach swimming seafood and seaside relaxation"},
    {"destination_id": "MM004", "source_destination_id": "MM004", "id": 4,
     "name": "Shwedagon Pagoda", "destination_name": "Shwedagon Pagoda", "category": "Religious",
     "state_region": "Yangon Region", "travel_style_tags": "Spiritual; Culture",
     "activity_tags": "Pilgrimage; Architecture", "landscape_type": "Urban",
     "description": "Golden Buddhist pagoda spiritual pilgrimage and architecture"},
    {"destination_id": "MM005", "source_destination_id": "MM005", "id": 5,
     "name": "Kuthodaw Pagoda", "destination_name": "Kuthodaw Pagoda", "category": "Religious",
     "state_region": "Mandalay Region", "travel_style_tags": "Spiritual; Culture",
     "activity_tags": "Pilgrimage; History", "landscape_type": "Urban",
     "description": "Buddhist pagoda spiritual history and religious architecture"},
    {"destination_id": "MM006", "source_destination_id": "MM006", "id": 6,
     "name": "Bagan Archaeological Zone", "destination_name": "Bagan Archaeological Zone",
     "category": "History", "state_region": "Mandalay Region",
     "travel_style_tags": "Culture; History", "activity_tags": "Temples; Photography",
     "landscape_type": "Plains", "description": "Ancient temples archaeological history and photography"},
])

def events(destination_id: str, event_type: str = "like") -> pd.DataFrame:
    return pd.DataFrame([{
        "user_id": "test", "destination_id": destination_id,
        "event_type": event_type, "rating": None, "is_synthetic": 0,
    }])

def main() -> None:
    # Freeze baseline order so this audit measures personalisation, not model drift.
    with patch("src.recommender.rank_destinations", side_effect=lambda df, **kwargs: df):
        with patch("backend.personalization.user_events", side_effect=lambda user_id: events("MM001")):
            user_a, profile_a = personalize_catalogue(CATALOGUE, "account_test_a", limit=6)
        with patch("backend.personalization.user_events", side_effect=lambda user_id: events("MM004")):
            user_b, profile_b = personalize_catalogue(CATALOGUE, "account_test_b", limit=6)

    ids_a = user_a["destination_id"].astype(str).tolist()
    ids_b = user_b["destination_id"].astype(str).tolist()
    categories_a = user_a.head(2)["category"].astype(str).tolist()
    categories_b = user_b.head(2)["category"].astype(str).tolist()

    assert ids_a != ids_b, f"User rankings unexpectedly identical: {ids_a}"
    assert ids_a[0] == "MM001", f"Liked destination was not pinned first: {ids_a}"
    assert ids_b[0] == "MM004", f"Liked destination was not pinned first: {ids_b}"

    # A saved destination must rank above a liked destination, and both must
    # remain visible instead of disappearing from the refreshed For You list.
    with patch("src.recommender.rank_destinations", side_effect=lambda df, **kwargs: df):
        with patch("backend.personalization.user_events", side_effect=lambda user_id: pd.DataFrame([
            {"user_id": user_id, "destination_id": "MM001", "event_type": "like", "rating": None, "is_synthetic": 0},
            {"user_id": user_id, "destination_id": "MM006", "event_type": "save", "rating": None, "is_synthetic": 0},
        ])):
            mixed, _ = personalize_catalogue(CATALOGUE, "account_test_mixed", limit=6)
    mixed_ids = mixed["destination_id"].astype(str).tolist()
    assert mixed_ids[:2] == ["MM006", "MM001"], f"Save/Like priority incorrect: {mixed_ids}"
    assert "Nature" in categories_a, f"User A did not surface Nature preference: {categories_a}"
    assert "Religious" in categories_b, f"User B did not surface Religious preference: {categories_b}"
    assert profile_a["mode"] == "content_profile_reranking"
    assert profile_b["mode"] == "content_profile_reranking"

    report = {
        "status": "PASS",
        "user_a": {"top_ids": ids_a[:5], "top_categories": categories_a,
                   "preferences": profile_a["top_preferences"]},
        "user_b": {"top_ids": ids_b[:5], "top_categories": categories_b,
                   "preferences": profile_b["top_preferences"]},
        "rankings_are_distinct": True,
        "liked_saved_pinned": True,
        "save_ranks_above_like": True,
        "note": "Deterministic synthetic unit fixture; not real-user performance evidence.",
    }
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    (reports / "personalization_ranking_audit.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("PERSONALIZATION RANKING AUDIT: PASS")
    print("User A top 5:", " > ".join(ids_a[:5]))
    print("User B top 5:", " > ".join(ids_b[:5]))
    print("Distinct user rankings:", ids_a != ids_b)
    print("Liked/saved remain at top; Save above Like:", mixed_ids[:2] == ["MM006", "MM001"])

if __name__ == "__main__":
    main()
