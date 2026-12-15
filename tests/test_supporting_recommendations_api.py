"""API contract tests for provenance-aware stay-and-dine recommendations."""
import pytest
from fastapi import HTTPException

from backend import main


def test_supporting_recommendations_separates_real_listings_from_demo(monkeypatch):
    def fake_recommend(kind, query, area, region, top_k):
        if kind == "hotel":
            return [
                {"id": "H1", "name": "Listed Hotel", "record_type": "directory_listed_real_business"},
                {"id": "H2", "name": "Demo Hotel", "record_type": "illustrative_placeholder"},
            ], "town/area match: Bagan"
        return [
            {"id": "R1", "name": "Listed Restaurant", "record_type": "directory_listed_real_business"},
            {"id": "R2", "name": "Demo Restaurant", "verification_status": "demo_only_not_a_real_business"},
        ], "town/area match: Bagan"

    monkeypatch.setattr(main, "recommend_supporting", fake_recommend)
    result = main.supporting_recommendations(
        main.SupportingRecommendationsRequest(
            area="Bagan", hotel_query="budget", restaurant_query="local food"
        )
    )

    assert [x["id"] for x in result["hotels"]["directory_listed"]] == ["H1"]
    assert [x["id"] for x in result["hotels"]["demo_profiles"]] == ["H2"]
    assert [x["id"] for x in result["restaurants"]["directory_listed"]] == ["R1"]
    assert [x["id"] for x in result["restaurants"]["demo_profiles"]] == ["R2"]
    assert "not live-verified" in result["disclosure"]


def test_supporting_recommendations_requires_a_location():
    with pytest.raises(HTTPException) as exc:
        main.supporting_recommendations(main.SupportingRecommendationsRequest())
    assert exc.value.status_code == 422


def test_supporting_recommendations_returns_service_unavailable_without_models(monkeypatch):
    def missing_model(*args, **kwargs):
        raise FileNotFoundError("model missing")

    monkeypatch.setattr(main, "recommend_supporting", missing_model)
    with pytest.raises(HTTPException) as exc:
        main.supporting_recommendations(
            main.SupportingRecommendationsRequest(area="Bagan")
        )
    assert exc.value.status_code == 503
