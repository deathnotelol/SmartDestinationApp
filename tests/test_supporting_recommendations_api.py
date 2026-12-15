"""API contract tests for the source-listed pilot city business directory."""
from fastapi import HTTPException
from backend import main


def test_supporting_recommendations_returns_only_pilot_city_directory(monkeypatch):
    def fake_recommend(city, top_k=5, db_path=None):
        assert city == "Bagan"
        return {
            "hotels": [{"id":"1","name":"Real Hotel","record_type":"directory_listed_real_business"}],
            "restaurants": [{"id":"2","name":"Real Restaurant","record_type":"directory_listed_real_business"}],
        }
    monkeypatch.setattr(main, "recommend_businesses", fake_recommend)
    result = main.supporting_recommendations(main.SupportingRecommendationsRequest(area="Bagan"))
    assert [x["name"] for x in result["hotels"]["directory_listed"]] == ["Real Hotel"]
    assert [x["name"] for x in result["restaurants"]["directory_listed"]] == ["Real Restaurant"]
    assert result["hotels"]["demo_profiles"] == []
    assert result["restaurants"]["demo_profiles"] == []
    assert "not live-verified" in result["disclosure"]


def test_supporting_recommendations_requires_a_location():
    try:
        main.supporting_recommendations(main.SupportingRecommendationsRequest())
        assert False, "Expected HTTPException"
    except HTTPException as exc:
        assert exc.status_code == 422


def test_supporting_recommendations_does_not_fallback_to_other_cities(monkeypatch):
    monkeypatch.setattr(main, "recommend_businesses", lambda city, top_k=5, db_path=None: {"hotels": [], "restaurants": []})
    result = main.supporting_recommendations(main.SupportingRecommendationsRequest(area="Inle Lake"))
    assert result["hotels"]["directory_listed"] == []
    assert result["restaurants"]["directory_listed"] == []
    assert result["hotels"]["demo_profiles"] == []
