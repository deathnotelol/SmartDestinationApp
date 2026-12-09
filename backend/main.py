"""FastAPI endpoints wrapping the existing Python recommendation system.

Run from the repository root:
    uvicorn backend.main:app --reload --port 8000
"""
from __future__ import annotations

import os
from typing import Any, Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from src.ai_assistant import _filter_recommendation_candidates, ask_about_destination
from src.database import get_all_destinations
from src.itinerary import ORIGIN_HUBS, generate_itinerary
from src.language_mapping import normalize_query_to_english
from src.landmark_ranking import apply_landmark_priority
from src.recommender import rank_destinations

app = FastAPI(
    title="Smart Destination & Itinerary Recommender API",
    version="1.0.0",
    description="Myanmar destination search, hybrid AI recommendations and itinerary planning.",
)

origins = [
    item.strip()
    for item in os.getenv(
        "SMARTDESTINATION_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if item.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RecommendationRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    limit: int = Field(default=5, ge=1, le=20)
    category: str = "All"
    region: str = "All"
    budget: str = "All"
    season: str = "All"
    family_friendly: bool = False


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)


class ItineraryRequest(BaseModel):
    query: str = Field(default="", max_length=500)
    origin: str = "Yangon"
    days: int = Field(default=3, ge=1, le=14)
    places_per_day: int = Field(default=2, ge=1, le=5)
    max_total_budget_mmk: int = Field(default=0, ge=0)
    region: str = "All"
    category: str = "All"
    budget: str = "All"


def _records(frame: Optional[pd.DataFrame]) -> list[dict[str, Any]]:
    if frame is None or frame.empty:
        return []
    clean = frame.copy().astype(object)
    clean = clean.where(pd.notna(clean), None)
    return clean.to_dict(orient="records")


def _catalogue() -> pd.DataFrame:
    data = get_all_destinations()
    if data is None or data.empty:
        raise HTTPException(
            status_code=503,
            detail="Destination database is empty. Run python src/import_dataset.py.",
        )
    return data


@app.get("/")
def root() -> dict[str, str]:
    return {"name": app.title, "docs": "/docs", "health": "/api/health"}


@app.get("/api/health")
def health() -> dict[str, Any]:
    data = get_all_destinations()
    return {
        "status": "ok" if data is not None and not data.empty else "degraded",
        "destination_count": 0 if data is None else int(len(data)),
        "recommendation_engine": "TF-IDF + Autoencoder embeddings when artifacts are available",
        "semantic_model": "optional multilingual SentenceTransformer",
    }


@app.get("/api/model-info")
def model_info() -> dict[str, Any]:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    embedding_path = os.path.join(root, "data", "processed", "destination_embeddings.npy")
    autoencoder_path = os.path.join(root, "models", "destination_autoencoder.pth")
    semantic_enabled = os.getenv("SMARTDESTINATION_SEMANTIC_SEARCH", "0").strip().lower() in {"1", "true", "yes", "on"}
    return {
        "query_relevance": "TF-IDF vectorization + cosine similarity",
        "neural_representation_learning": "PyTorch autoencoder (128-dimensional latent embeddings)",
        "autoencoder_artifacts_available": os.path.exists(autoencoder_path),
        "destination_embeddings_available": os.path.exists(embedding_path),
        "multilingual_semantic_search_enabled": semantic_enabled,
        "semantic_model": os.getenv("SMARTDESTINATION_SEMANTIC_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"),
        "ranking_score_note": "Relative ranking signal; not a probability or preference prediction.",
        "geographic_policy": "Strict City Match; nearby areas only when explicitly requested.",
    }


@app.get("/api/destinations")
def destinations(
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    data = _catalogue()
    if q.strip():
        fields = [
            c for c in (
                "name", "destination_name", "town_or_area", "region",
                "state_region", "category",
            ) if c in data.columns
        ]
        mask = pd.Series(False, index=data.index)
        for field in fields:
            mask |= data[field].fillna("").astype(str).str.contains(
                q.strip(), case=False, regex=False
            )
        data = data.loc[mask]
    results = data.head(limit)
    return {"count": int(len(results)), "results": _records(results)}


@app.post("/api/recommendations")
def recommendations(payload: RecommendationRequest) -> dict[str, Any]:
    data = _catalogue()
    # Enforce named city/area scope before scoring. No nearby-city fallback.
    scoped = _filter_recommendation_candidates(data, payload.query)
    if scoped.empty:
        return {
            "query": payload.query, "count": 0, "results": [],
            "scope_policy": "strict_city_match",
        }
    ranking_query = normalize_query_to_english(payload.query)
    famous_intent = any(term in payload.query.casefold() for term in (
        "famous", "popular", "well-known", "well known", "top attractions",
        "နာမည်ကြီး", "လူသိများ", "ထင်ရှား", "အထင်ကရ",
    ))
    ranked = rank_destinations(
        df=scoped,
        category=payload.category,
        region=payload.region,
        budget=payload.budget,
        season=payload.season,
        keyword=ranking_query,
        top_n=max(payload.limit, 50),
        family_friendly=payload.family_friendly,
    )
    ranked = apply_landmark_priority(
        ranked, famous_intent=famous_intent, limit=payload.limit
    )
    method = (
        str(ranked["recommendation_method"].iloc[0])
        if not ranked.empty and "recommendation_method" in ranked.columns
        else "TF-IDF fallback"
    )
    if not ranked.empty and "landmark_priority_bonus" in ranked.columns and ranked["landmark_priority_bonus"].gt(0).any():
        method += " + Pilot Landmark Prior"
    return {
        "query": payload.query,
        "count": int(len(ranked)),
        "scope_policy": "strict_city_match",
        "recommendation_method": method,
        "results": _records(ranked),
    }


@app.post("/api/chat")
def chat(payload: ChatRequest) -> dict[str, str]:
    answer, source = ask_about_destination(place={}, question=payload.question)
    return {"question": payload.question, "answer": answer, "source": source}


@app.post("/api/itinerary")
def itinerary(payload: ItineraryRequest) -> dict[str, Any]:
    if payload.origin not in ORIGIN_HUBS:
        raise HTTPException(
            status_code=422,
            detail=f"origin must be one of: {', '.join(ORIGIN_HUBS)}",
        )
    data = _catalogue()
    query = payload.query.strip()
    scoped = _filter_recommendation_candidates(data, query) if query else data
    if scoped.empty:
        return {
            "feasible": False, "total_places": 0, "days": {},
            "message": "No destinations match the requested city/area.",
        }
    ranking_query = normalize_query_to_english(query) if query else ""
    ranked = rank_destinations(
        df=scoped,
        category=payload.category,
        region=payload.region,
        budget=payload.budget,
        keyword=ranking_query,
        top_n=150,
    )
    result = generate_itinerary(
        ranked_df=ranked,
        days=payload.days,
        places_per_day=payload.places_per_day,
        region=payload.region,
        category=payload.category,
        budget=payload.budget,
        max_total_budget_mmk=payload.max_total_budget_mmk,
        origin=payload.origin,
    )
    result["scope_policy"] = "strict_city_match" if query else "all_catalogue"
    return result
