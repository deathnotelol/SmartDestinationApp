"""FastAPI endpoints wrapping the existing Python recommendation system.

Run from the repository root:
    uvicorn backend.main:app --reload --port 8000
"""
from __future__ import annotations

import os
import io
import logging
import secrets
import sqlite3
import hashlib
import hmac
import time
import base64
import json
import re
import urllib.request
import urllib.error
from pathlib import Path
from typing import Any, Optional

import pandas as pd
from PIL import Image
from fastapi import FastAPI, HTTPException, Query, Header, Depends, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
import tempfile
from backend import github_images
from backend import image_recovery
from src.database import DB_PATH, IMAGES_DIR, ensure_database
from src.database import (
    parse_image_list,
    get_all_destinations,
    get_destination_by_id,
    create_destination,
    update_destination,
    delete_destination,
)

from backend.business_catalog import init_business_catalog, recommend_businesses, list_businesses, save_business, delete_business
from src.ai_assistant import (
    _filter_recommendation_candidates,
    ask_about_destination,
    detect_city_scope,
    _detect_region,
)
from src.destination_search import search_destinations, clear_destination_search_cache
from src.itinerary import ORIGIN_HUBS, build_origin_catalogue, generate_itinerary
from src.language_mapping import normalize_query_to_english, clear_language_mapping_caches
from src.landmark_ranking import apply_landmark_priority
from src.recommender import (
    clear_recommendation_caches,
    count_unique_public_destinations,
    rank_destinations,
)
from backend.personalization import (
    personalize_catalogue,
    user_events,
    interaction_analytics,
    record_event,
    toggle_event,
    destination_engagement,
    reset_user,
    seen_destination_ids,
    saved_destinations,
    TOGGLE_EVENT_TYPES,
)

_SESSION_SECRET_FILE = Path(__file__).resolve().parents[1] / ".smartdestination_session_secret"
_SESSION_TTL_SECONDS = 8 * 60 * 60
_ADMIN_SESSION_TTL_SECONDS = 7 * 24 * 60 * 60


def _load_session_secret() -> str:
    """Return a stable HMAC secret across backend restarts.

    Production should set ``SMARTDESTINATION_SESSION_SECRET``. For the local
    demo, a generated secret is persisted to a local, git-ignored file so a
    normal backend reload/restart does not invalidate every signed-in session.
    This keeps the existing stateless signed-token design; no session database
    or server-side session store is introduced.
    """
    configured = os.getenv("SMARTDESTINATION_SESSION_SECRET", "").strip()
    if configured:
        return configured
    if os.getenv("RAILWAY_ENVIRONMENT_ID") or os.getenv("RAILWAY_ENVIRONMENT_NAME"):
        # On Railway the container filesystem is ephemeral, so a generated file
        # would not be stable anyway. Use a per-process secret (sessions end on
        # restart) and say so loudly; set the variable to make sessions stable.
        logging.getLogger("smartdestination").warning(
            "SMARTDESTINATION_SESSION_SECRET is not set: sessions will be invalidated on every restart."
        )
        return secrets.token_urlsafe(48)
    try:
        if _SESSION_SECRET_FILE.exists():
            existing = _SESSION_SECRET_FILE.read_text(encoding="utf-8").strip()
            if existing:
                return existing
        generated = secrets.token_urlsafe(48)
        try:
            descriptor = os.open(
                _SESSION_SECRET_FILE,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
        except FileExistsError:
            existing = _SESSION_SECRET_FILE.read_text(encoding="utf-8").strip()
            return existing or generated
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(generated)
        return generated
    except OSError:
        # Last-resort process-local secret. The env var remains the supported
        # production path when the filesystem is not writable.
        return secrets.token_urlsafe(32)


_SESSION_SECRET = _load_session_secret()

app = FastAPI(
    title="Smart Destination & Itinerary Recommender API",
    version="1.0.0",
    description="Myanmar destination search, hybrid AI recommendations and itinerary planning.",
)

# Exact production frontend origin plus the local Vite development origins.
# Extra origins can be supplied through SMARTDESTINATION_CORS_ORIGINS
# (comma-separated) without enabling broad wildcard/regex matching.
origins = list(dict.fromkeys(
    [
        "https://smart-destination-app.vercel.app",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    + [
        item.strip()
        for item in os.getenv("SMARTDESTINATION_CORS_ORIGINS", "").split(",")
        if item.strip()
    ]
))
os.makedirs(IMAGES_DIR, exist_ok=True)


@app.on_event("startup")
def _recover_image_links_on_startup() -> None:
    """Re-link EMPTY image rows from the manifest; existing data is never overwritten."""
    if os.getenv("SMARTDESTINATION_DISABLE_IMAGE_RECOVERY", "").strip().lower() in {"1", "true", "yes"}:
        return
    try:
        ensure_database(DB_PATH)
        init_business_catalog(DB_PATH)
        if os.path.exists(DB_PATH):
            image_recovery.recover_image_links(DB_PATH, PROJECT_ROOT)
    except Exception:
        logging.getLogger("smartdestination").warning("Image recovery skipped after an error.")


app.mount("/media/images", StaticFiles(directory=IMAGES_DIR), name="destination-images")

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


class InteractionRequest(BaseModel):
    user_id: Optional[str] = Field(default=None, max_length=80)
    destination_id: str = Field(..., min_length=1, max_length=40)
    event_type: str = Field(..., pattern="^(search|click|like|save|visited|rating|itinerary_add|dismiss)$")
    rating: Optional[float] = Field(default=None, ge=1, le=5)


class PersonalizationRequest(BaseModel):
    user_id: Optional[str] = Field(default=None, max_length=80)
    limit: int = Field(default=10, ge=1, le=50)


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)


class ItineraryRouteSuggestionsRequest(BaseModel):
    origin: str = Field(min_length=2, max_length=200)
    destination: str = Field(min_length=2, max_length=200)
    limit: int = Field(default=12, ge=4, le=24)


class ItineraryRequest(BaseModel):
    query: str = Field(default="", max_length=500)
    origin: str = Field(default="Yangon", min_length=2, max_length=200)
    return_destination: str = Field(default="", max_length=200)
    via_stop_ids: list[str] = Field(default_factory=list)
    days: int = Field(default=3, ge=1, le=14)
    places_per_day: int = Field(default=2, ge=1, le=5)
    max_total_budget_mmk: int = Field(default=0, ge=0)
    region: str = "All"
    category: str = "All"
    budget: str = "All"
    season: str = "All"
    travelers: int = Field(default=1, ge=1, le=10)
    interests: list[str] = Field(default_factory=list)
    include_saved: bool = False
    excluded_saved_ids: list[str] = Field(default_factory=list)


class SupportingRecommendationsRequest(BaseModel):
    area: str = Field(default="", max_length=200)
    region: str = Field(default="", max_length=100)
    hotel_query: str = Field(default="", max_length=500)
    restaurant_query: str = Field(default="", max_length=500)
    top_k: int = Field(default=5, ge=1, le=10)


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

def _route_destination_id(row: Any) -> str:
    """Return the same stable destination identifier exposed by route suggestions."""
    for column in ("source_destination_id", "destination_id", "id"):
        value = row.get(column) if hasattr(row, "get") else None
        if value is not None and not pd.isna(value) and str(value).strip().casefold() not in {"", "nan", "none"}:
            return str(value).strip()
    return ""


def _selected_route_stops(data: pd.DataFrame, requested_ids: list[str]) -> pd.DataFrame:
    """Resolve selected route stops by stable ID, preserving distinct stops at shared coordinates."""
    wanted = {str(value).strip() for value in requested_ids if str(value).strip()}
    if not wanted:
        return data.iloc[0:0].copy()
    if data is None or data.empty:
        raise HTTPException(status_code=422, detail="One or more selected route stops could not be found.")

    identities = data.apply(_route_destination_id, axis=1)
    via_rows = data.loc[identities.isin(wanted)].copy()
    found_ids = set(identities.loc[identities.isin(wanted)].tolist())
    missing_ids = wanted - found_ids
    if missing_ids:
        raise HTTPException(
            status_code=422,
            detail="One or more selected route stops could not be found. Please refresh the route suggestions and select the stops again.",
        )

    # Deduplicate repeated database copies by ID only. Name/coordinate-based
    # deduplication can incorrectly discard a different selected attraction.
    via_rows["_route_stop_identity"] = via_rows.apply(_route_destination_id, axis=1)
    via_rows = via_rows.drop_duplicates(subset=["_route_stop_identity"], keep="first")
    return via_rows.drop(columns=["_route_stop_identity"], errors="ignore")



def _resolve_itinerary_origin(data: pd.DataFrame, requested: str) -> Optional[dict[str, Any]]:
    """Resolve a typed Myanmar/English locality to its dataset-backed coordinates."""
    raw = str(requested or "").strip()
    if not raw:
        return None
    detected_area = detect_city_scope(raw, data)
    normalized = str(detected_area or normalize_query_to_english(raw)).strip()

    def key(value: str) -> str:
        value = str(value or "").casefold().strip()
        value = re.sub(r"\b(township|town|city|district)\b", " ", value)
        value = re.sub(r"[^a-z0-9 ]+", " ", value)
        return " ".join(value.split())

    requested_key = key(normalized or raw)
    if not requested_key:
        return None
    origins = build_origin_catalogue(data)
    matches = []
    for item in origins:
        area_key = key(item.get("area", ""))
        region_key = key(item.get("region", ""))
        full_key = key(item.get("value", ""))
        if requested_key == area_key or requested_key == full_key:
            return item
        if area_key and (
            requested_key.startswith(area_key + " ")
            or area_key.startswith(requested_key + " ")
        ):
            score = len(area_key)
            if region_key and region_key in requested_key:
                score += 1000
            matches.append((score, item))
    if matches:
        matches.sort(key=lambda pair: pair[0], reverse=True)
        return matches[0][1]

    # Also accept an exact destination/attraction name as a starting point.
    name_col = "destination_name" if "destination_name" in data.columns else "name"
    if name_col in data.columns:
        names = data[name_col].fillna("").astype(str).str.strip()
        exact = data.loc[names.str.casefold().eq(normalized.casefold())]
        if not exact.empty:
            row = exact.iloc[0]
            try:
                return {
                    "value": raw, "label": raw, "area": raw, "region": "",
                    "latitude": float(row["latitude"]),
                    "longitude": float(row["longitude"]),
                }
            except (KeyError, TypeError, ValueError):
                pass
    return None

@app.get("/")
def root() -> dict[str, str]:
    return {"name": app.title, "docs": "/docs", "health": "/api/health"}


@app.get("/api/health")
def health() -> dict[str, Any]:
    data = get_all_destinations()
    record_count = 0 if data is None else int(len(data))
    unique_count = count_unique_public_destinations(data)
    return {
        "status": "ok" if data is not None and not data.empty else "degraded",
        # Raw SQLite rows, including generated township template records.
        "destination_count": record_count,
        # Distinct destinations the public catalogue can actually show.
        "unique_destination_count": unique_count,
        "destination_count_note": (
            "destination_count counts database records; unique_destination_count "
            "counts distinct public destinations returned by /api/destinations."
        ),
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
    limit: int = Query(default=20, ge=1, le=2000),
) -> dict[str, Any]:
    data = _catalogue()
    record_total = int(len(data))
    unique_total = count_unique_public_destinations(data)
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
    # Rank the complete homepage catalogue with the same hybrid recommender used by search.
    # This is a general-interest ranking, not a user-personalised prediction.
    try:
        ranked = rank_destinations(
            df=data,
            keyword="popular famous highly rated tourist destinations in Myanmar",
            top_n=limit,
        )
        if ranked is not None and not ranked.empty:
            # Keep the recently admin-added Maravijaya Buddha visible at the
            # top of the public catalogue instead of burying it below older,
            # highly-rated dataset entries. This is a display priority only;
            # it does not alter model scores or the stored database record.
            name_column = "name" if "name" in ranked.columns else "destination_name"
            featured_names = {
                "maravijaya buddha",
                "māravijaya buddha",
                "maravijaya buddha statue",
            }
            if name_column in ranked.columns:
                normalized_names = (
                    ranked[name_column].fillna("").astype(str).str.strip().str.casefold()
                )
                featured_mask = normalized_names.isin(featured_names)
                if featured_mask.any():
                    ranked = pd.concat(
                        [ranked.loc[featured_mask], ranked.loc[~featured_mask]],
                        ignore_index=True,
                    )
            return {
                "count": int(len(ranked)),
                "total_records": record_total,
                "unique_destination_count": unique_total,
                "results": _records(ranked),
            }
    except Exception:
        # Keep discovery available if optional model artifacts are unavailable.
        pass

    popularity_order = {"very high": 0, "very popular": 0, "high": 1, "popular": 1, "medium": 2, "moderate": 2, "low": 3}
    if "popularity_level" in data.columns:
        data["_popularity_rank"] = data["popularity_level"].fillna("").astype(str).str.strip().str.lower().map(popularity_order).fillna(4)
    else:
        data["_popularity_rank"] = 4
    rating = pd.to_numeric(data.get("user_rating", pd.Series(index=data.index, dtype=float)), errors="coerce").fillna(0)
    reviews = pd.to_numeric(data.get("review_count", pd.Series(index=data.index, dtype=float)), errors="coerce").fillna(0)
    data["_rating_rank"] = rating
    data["_review_rank"] = reviews
    results = data.sort_values(["_popularity_rank", "_rating_rank", "_review_rank"], ascending=[True, False, False]).head(limit)
    results = results.drop(columns=["_popularity_rank", "_rating_rank", "_review_rank"], errors="ignore")
    return {
        "count": int(len(results)),
        "total_records": record_total,
        "unique_destination_count": unique_total,
        "results": _records(results),
    }


@app.post("/api/recommendations")
def recommendations(payload: RecommendationRequest) -> dict[str, Any]:
    data = _catalogue()
    # Enforce named city/area scope before scoring. No nearby-city fallback.
    # Only report a strict city scope when a known city/area was recognised;
    # an unrecognised query is a clearly-labelled open catalogue search.
    area_scope = detect_city_scope(payload.query)

    # Bilingual, tiered destination search: exact names/aliases first, then
    # partial names, township/region matches, and finally semantic relevance.
    try:
        search = search_destinations(
            payload.query,
            limit=payload.limit,
            category=payload.category,
            region=payload.region,
            budget=payload.budget,
            season=payload.season,
            family_friendly=payload.family_friendly,
        )
    except Exception:
        search = None

    if search is not None:
        results = _records(pd.DataFrame(search.get("results", [])))
        raw_policy = search.get("scope_policy", "open_catalogue")
        scope_kind = search.get("scope_kind") or ""
        if raw_policy == "strict_place_match":
            scope_policy = (
                "strict_region_match" if scope_kind == "region" else "strict_city_match"
            )
        else:
            scope_policy = raw_policy
        scope_area = area_scope or search.get("scope") or None
        if scope_policy.startswith("strict"):
            scope_note = None
        elif scope_policy == "unknown_place":
            scope_note = (
                "No destination matched that place name; no unrelated results were returned."
            )
        else:
            scope_note = (
                "No specific city/area was recognised; results are ranked across the full catalogue."
            )
        return {
            "query": payload.query,
            "count": len(results),
            "scope_policy": scope_policy,
            "scope_area": scope_area,
            "scope_note": scope_note,
            "recommendation_method": "Bilingual Tiered Search (exact > alias > partial > area > semantic)",
            "match_summary": search.get("match_summary", {}),
            "results": results,
        }

    # Defensive fallback to the original hybrid pipeline.
    scope_policy = "strict_city_match" if area_scope else "open_catalogue"
    scope_note = None if area_scope else (
        "No specific city/area was recognised; results are ranked across the full catalogue."
    )
    scoped = _filter_recommendation_candidates(data, payload.query)
    if scoped.empty:
        return {
            "query": payload.query, "count": 0, "results": [],
            "scope_policy": scope_policy,
            "scope_area": area_scope or None,
            "scope_note": scope_note,
        }
    ranking_query = normalize_query_to_english(payload.query)
    famous_intent = any(term in payload.query.casefold() for term in (
        "famous", "popular", "well-known", "well known", "top attractions",
        "နာမည်ကြီး", "လူသိများ", "ထင်ရှား", "အထင်ကရ",
    ))
    ranked = rank_destinations(
        df=scoped,
        category=payload.category,
        region=effective_region,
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
        "scope_policy": scope_policy,
        "scope_area": area_scope or None,
        "scope_note": scope_note,
        "recommendation_method": method,
        "results": _records(ranked),
    }



def _require_session(x_admin_token: Optional[str] = Header(default=None)) -> dict:
    """Validate a signed session and reload the current account role from SQLite."""
    if not x_admin_token:
        raise HTTPException(status_code=401, detail="Please sign in.")
    try:
        payload, signature = x_admin_token.split(".", 1)
        expected = hmac.new(_SESSION_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("signature")
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if int(data["exp"]) < int(time.time()):
            raise ValueError("expired")
        _init_admin_schema()
        with _admin_conn() as conn:
            row = conn.execute(
                "SELECT id,username,role,is_active FROM admin_users WHERE id=?",
                (data["uid"],),
            ).fetchone()
        if not row or not row["is_active"]:
            raise ValueError("inactive")
        return dict(row)
    except Exception:
        raise HTTPException(status_code=401, detail="Session expired or invalid. Please sign in again.")


def _require_admin(user: dict = Depends(_require_session)) -> dict:
    if user.get("role") not in {"admin", "superadmin"}:
        raise HTTPException(status_code=403, detail="Admin access is required.")
    return user


def _require_superadmin(user: dict = Depends(_require_session)) -> dict:
    if user.get("role") != "superadmin":
        raise HTTPException(status_code=403, detail="Superadmin access is required.")
    return user


def _require_user(user: dict = Depends(_require_session)) -> dict:
    if user.get("role") != "user":
        raise HTTPException(status_code=403, detail="A standard user account is required.")
    return user


def _account_user_id(user: dict) -> str:
    return "account_" + str(user["id"])


def _optional_session(x_admin_token: Optional[str] = Header(default=None)) -> Optional[dict]:
    """Return the signed-in account, or None when no valid token is supplied.

    Used by endpoints that work for guests but can read account data (for
    example saved destinations) when a user happens to be signed in.
    """
    if not x_admin_token:
        return None
    try:
        return _require_session(x_admin_token)
    except HTTPException:
        return None



@app.get("/api/destinations/engagement")
def destination_engagement_summary(user: Optional[dict] = Depends(_optional_session)) -> dict[str, Any]:
    """Public aggregate Like counts; account-specific active state when signed in."""
    user_id = _account_user_id(user) if user else None
    return {"destinations": destination_engagement(user_id=user_id)}


@app.post("/api/personalization/event")
def personalization_event(payload: InteractionRequest, user: dict = Depends(_require_session)) -> dict[str, Any]:
    # The interaction always belongs to the authenticated account: the optional
    # user_id in the payload is deliberately ignored, never trusted.
    user_id = _account_user_id(user)
    try:
        if payload.event_type in TOGGLE_EVENT_TYPES:
            # Like/Unlike, Save/Unsave and Not-Interested toggles remove the
            # previous state instead of stacking duplicates.
            result = toggle_event(user_id, payload.destination_id, payload.event_type, payload.rating)
            engagement = destination_engagement(
                [payload.destination_id], user_id=user_id
            ).get(payload.destination_id, {"like_count": 0, "liked_by_me": False})
            return {
                "success": True,
                "event": result,
                "active": bool(result.get("active")),
                "like_count": int(engagement["like_count"]),
                "message": "Your preference was updated.",
            }
        event = record_event(user_id, payload.destination_id, payload.event_type, payload.rating)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"success": True, "event": event, "active": True, "message": "Your interaction has been saved to your account."}


@app.get("/api/personalization/summary")
def personalization_my_summary(user: dict = Depends(_require_session)) -> dict[str, Any]:
    user_id = _account_user_id(user)
    events = user_events(user_id)
    if events.empty:
        return {"user_id": user_id, "destinations": {}}
    live = events[events.get("is_synthetic", pd.Series(0, index=events.index)).fillna(0).astype(int).eq(0)]
    summary: dict[str, dict[str, Any]] = {}
    for row in live.to_dict("records"):
        destination_id = str(row.get("destination_id", ""))
        event_type = str(row.get("event_type", ""))
        if not destination_id or event_type not in {"like", "save", "visited", "rating"}:
            continue
        item = summary.setdefault(destination_id, {"like": 0, "save": 0, "visited": 0, "rating": 0, "rating_value": None})
        item[event_type] += 1
        if event_type == "rating" and row.get("rating") is not None:
            item["rating_value"] = float(row["rating"])
    return {"user_id": user_id, "destinations": summary}


@app.get("/api/personalization/saved")
def personalization_saved(user: dict = Depends(_require_user)) -> dict[str, Any]:
    # Only the signed-in account's own saves are returned.
    user_id = _account_user_id(user)
    data = _catalogue()
    saved = saved_destinations(data, user_id)
    return {"user_id": user_id, "count": int(len(saved)), "results": _records(saved)}


@app.post("/api/personalization/reset")
def personalization_reset(payload: PersonalizationRequest, user: dict = Depends(_require_user)) -> dict[str, Any]:
    # Clears the signed-in account's own personalization history.
    user_id = _account_user_id(user)
    try:
        result = reset_user(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"success": True, "deleted": int(result.get("deleted", 0)), "message": "Personalization history cleared."}


@app.get("/api/personalization/profile")
def personalization_my_profile(user: dict = Depends(_require_user)) -> dict[str, Any]:
    user_id = _account_user_id(user)
    events = user_events(user_id)
    return {
        "user_id": user_id,
        "total_events": int(len(events)),
        "live_events": int(len(events)),
        "event_types": events["event_type"].value_counts().to_dict() if not events.empty else {},
    }


@app.post("/api/personalization/recommendations")
def personalized_recommendations(payload: PersonalizationRequest, user: dict = Depends(_require_user)) -> dict[str, Any]:
    data = _catalogue()
    user_id = _account_user_id(user)
    # Keep active Like/Save choices visible at the top of For You; the
    # personalization ranker pins them before geographically relevant discoveries.
    ranked, profile = personalize_catalogue(data, user_id, limit=payload.limit)
    profile["account_username"] = user["username"]
    profile["mode"] = "authenticated_user_history"
    return {"results": _records(ranked), "personalization": profile}


@app.post("/api/chat")
def chat(payload: ChatRequest) -> dict[str, str]:
    answer, source = ask_about_destination(place={}, question=payload.question)
    return {"question": payload.question, "answer": answer, "source": source}


@app.get("/api/itinerary/origins")
def itinerary_origins() -> dict[str, Any]:
    """Return all dataset localities as selectable itinerary starting points."""
    data = _catalogue()
    origins = build_origin_catalogue(data)
    known_areas = {str(item["area"]).casefold() for item in origins}
    for name, (latitude, longitude) in ORIGIN_HUBS.items():
        if name.casefold() not in known_areas:
            origins.append({
                "value": name, "label": name, "area": name, "region": "",
                "latitude": latitude, "longitude": longitude,
                "destination_count": 0,
                "coordinate_basis": "legacy city reference coordinate",
            })
    origins.sort(key=lambda item: (item["region"], item["area"], item["label"]))
    return {
        "count": len(origins),
        "results": origins,
        "coordinate_note": "Locality coordinates are approximate median proxies from destination records, not exact town-centre or attraction coordinates.",
    }


@app.post("/api/itinerary/route-suggestions")
def itinerary_route_suggestions(payload: ItineraryRouteSuggestionsRequest) -> dict[str, Any]:
    """Recommend notable catalogue stops near the corridor between two selected towns."""
    data = _catalogue()
    start = _resolve_itinerary_origin(data, payload.origin)
    end = _resolve_itinerary_origin(data, payload.destination)
    if not start or not end:
        raise HTTPException(status_code=422, detail="Choose valid starting and destination towns from the suggestions.")
    a = (float(start["latitude"]), float(start["longitude"]))
    b = (float(end["latitude"]), float(end["longitude"]))
    lat_scale = 111.0
    lon_scale = max(20.0, 111.0 * abs(__import__("math").cos(__import__("math").radians((a[0] + b[0]) / 2))))
    ax, ay = a[1] * lon_scale, a[0] * lat_scale
    bx, by = b[1] * lon_scale, b[0] * lat_scale
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy or 1.0
    frame = data.copy()
    frame["_lat"] = pd.to_numeric(frame.get("latitude"), errors="coerce")
    frame["_lon"] = pd.to_numeric(frame.get("longitude"), errors="coerce")
    frame["_route_stop_id"] = frame.apply(_route_destination_id, axis=1)
    frame = frame[
        frame["_lat"].between(9, 29)
        & frame["_lon"].between(92, 102)
        & frame["_route_stop_id"].ne("")
    ].copy()
    frame["_x"] = frame["_lon"] * lon_scale
    frame["_y"] = frame["_lat"] * lat_scale
    t = (((frame["_x"] - ax) * dx + (frame["_y"] - ay) * dy) / denom).clip(0, 1)
    frame["_corridor_km"] = (((frame["_x"] - (ax + t * dx)) ** 2 + (frame["_y"] - (ay + t * dy)) ** 2) ** 0.5)
    frame["_progress"] = t
    frame = frame[(frame["_corridor_km"] <= 85) & (frame["_progress"] > 0.04) & (frame["_progress"] < 0.96)]
    if frame.empty:
        return {"results": [], "count": 0}

    def cell(row: Any, key: str, default: Any = "") -> Any:
        value = row.get(key, default)
        return default if value is None or (not isinstance(value, (list, dict)) and pd.isna(value)) else value

    name_col = "destination_name" if "destination_name" in frame.columns else "name"
    frame = frame.sort_values(["_corridor_km", "_progress"], ascending=[True, True], kind="stable")
    groups = []
    seen_areas = set()
    for _, row in frame.iterrows():
        area_name = str(cell(row, "town_or_area") or cell(row, "region") or "Myanmar").strip()
        key = area_name.casefold()
        if key in seen_areas:
            continue
        seen_areas.add(key)
        locality = frame[frame.get("town_or_area", pd.Series(index=frame.index, dtype=str)).fillna("").astype(str).str.casefold().eq(key)]
        if locality.empty:
            locality = pd.DataFrame([row])
        cards = []
        for _, place in locality.sort_values("_corridor_km").head(3).iterrows():
            cards.append({"id": str(cell(place, "_route_stop_id") or ""), "name": str(cell(place, name_col) or "Myanmar attraction"), "category": str(cell(place, "category") or "Attraction"), "description": str(cell(place, "description") or cell(place, "experience_profile") or ""), "image_path": cell(place, "image_path") or cell(place, "images") or "", "latitude": float(place["_lat"]), "longitude": float(place["_lon"])})
        groups.append({"locality": area_name, "region": str(cell(row, "region") or cell(row, "state_region") or ""), "distance_from_route_km": round(float(row["_corridor_km"]), 1), "route_progress": round(float(row["_progress"]), 2), "destinations": cards})
        if len(groups) >= payload.limit:
            break
    return {"results": groups, "count": len(groups), "origin": start["value"], "destination": end["value"]}


@app.post("/api/itinerary")
def itinerary(payload: ItineraryRequest, user: Optional[dict] = Depends(_optional_session)) -> dict[str, Any]:
    data = _catalogue()
    resolved_origin = _resolve_itinerary_origin(data, payload.origin)
    normalized_origin = normalize_query_to_english(payload.origin).strip()
    origin = (
        str(resolved_origin["value"]) if resolved_origin
        else next(
            (hub for hub in ORIGIN_HUBS if hub.casefold() == normalized_origin.casefold()),
            str(payload.origin).strip(),
        )
    )
    origin_coordinates = (
        (float(resolved_origin["latitude"]), float(resolved_origin["longitude"]))
        if resolved_origin else ORIGIN_HUBS.get(origin)
    )
    if origin_coordinates is None:
        raise HTTPException(
            status_code=422,
            detail="Starting location was not found. Choose a suggested city, township, or destination.",
        )
    return_text = payload.return_destination.strip() or payload.origin
    resolved_return = _resolve_itinerary_origin(data, return_text)
    normalized_return = normalize_query_to_english(return_text).strip()
    return_destination = (
        str(resolved_return["value"]) if resolved_return
        else next((hub for hub in ORIGIN_HUBS if hub.casefold() == normalized_return.casefold()), return_text)
    )
    return_coordinates = (
        (float(resolved_return["latitude"]), float(resolved_return["longitude"]))
        if resolved_return else ORIGIN_HUBS.get(return_destination)
    )
    if return_coordinates is None:
        raise HTTPException(status_code=422, detail="Return destination was not found. Choose a suggested city or township.")
    query = payload.query.strip()
    interests = [item.strip() for item in payload.interests if item and item.strip()]
    # Combine the original query with its English normalization so locality
    # matching works for both Burmese and English place names.
    scope_query = " ".join(
        part for part in (query, normalize_query_to_english(query)) if part
    )
    scoped = _filter_recommendation_candidates(data, scope_query) if query else data
    itinerary_area = detect_city_scope(scope_query, data) if query else ""
    # A region named in the free-text destination field is a hard geographic
    # constraint when the explicit region selector is left at "All".
    detected_region = _detect_region(data, scope_query) if query else "All"
    effective_region = (
        payload.region
        if payload.region and payload.region.casefold() != "all"
        else detected_region
    )
    if effective_region and effective_region.casefold() != "all":
        region_column = "state_region" if "state_region" in data.columns else "region"
        if region_column not in data.columns:
            return {
                "feasible": False, "total_places": 0, "days": {},
                "message": "ရွေးချယ်ထားသော တိုင်းဒေသကြီး/ပြည်နယ်အချက်အလက် မရရှိပါ။",
            }
        region_mask = data[region_column].fillna("").astype(str).str.strip().str.casefold().eq(
            effective_region.strip().casefold()
        )
        scoped = scoped.loc[region_mask.reindex(scoped.index, fill_value=False)].copy()
        if scoped.empty:
            return {
                "feasible": False, "total_places": 0, "days": {},
                "message": f"{effective_region} အတွင်း သတ်မှတ်ချက်များနှင့် ကိုက်ညီသော နေရာ မတွေ့ပါ။",
                "scope_policy": "strict_region_match",
                "scope_area": effective_region,
            }
    direct_destination_match = False
    if query and not itinerary_area and len(scoped) == len(data):
        # Do not silently replace an unrecognized destination with unrelated
        # places from the full catalogue. Exact attraction-name searches remain
        # valid when a user types a landmark rather than its township.
        name_col = "destination_name" if "destination_name" in data.columns else "name"
        if name_col in data.columns:
            names = data[name_col].fillna("").astype(str).str.casefold()
            direct_matches = pd.Series(False, index=data.index)
            for term in (query.casefold(), normalize_query_to_english(query).casefold()):
                term = term.strip()
                if term:
                    direct_matches |= names.str.contains(term, regex=False, na=False)
            if direct_matches.any():
                scoped = data.loc[direct_matches].copy()
                direct_destination_match = True
        if not direct_destination_match:
            return {
                "feasible": False, "total_places": 0, "days": {},
                "message": "သွားလိုသည့် မြို့၊ မြို့နယ် သို့မဟုတ် နေရာအမည်ကို မတွေ့ပါ။ နေရာအမည်ကို ပြန်စစ်ပြီး ရှာပေးပါ။",
            }
    if scoped.empty:
        return {
            "feasible": False, "total_places": 0, "days": {},
            "message": "သွားလိုသည့်နေရာအတွက် ခရီးသွားမှတ်တမ်း မတွေ့ပါ။",
        }
    # The user's travel interests join the query text so the existing AI ranker
    # also sees them, while itinerary planning adds a smaller tag-based boost.
    keyword_parts = [normalize_query_to_english(query)] if query else []
    keyword_parts.extend(interests)
    ranking_query = " ".join(part for part in keyword_parts if part)
    ranked = rank_destinations(
        df=scoped,
        category=payload.category,
        region=effective_region,
        budget=payload.budget,
        season=payload.season,
        keyword=ranking_query,
        top_n=200,
    )
    # Optional saved destinations (soft preference only) for the signed-in account.
    preferred_ids: list[str] = []
    saved_requested = 0
    if payload.include_saved and user and user.get("role") == "user":
        saved = saved_destinations(data, _account_user_id(user))
        if not saved.empty:
            # Resolve ids the same way the app does (source_destination_id first).
            def _row_id(row: dict) -> str:
                for column in ("source_destination_id", "destination_id", "id"):
                    value = row.get(column)
                    if value is not None and str(value).strip() not in ("", "nan", "none", "None"):
                        return str(value).strip()
                return ""
            saved_ids = [_row_id(row) for row in saved.to_dict("records")]
            saved_ids = [value for value in saved_ids if value]
            excluded = {str(value).strip() for value in payload.excluded_saved_ids}
            saved_requested = len(saved_ids)
            preferred_ids = [value for value in saved_ids if value not in excluded]
    if payload.via_stop_ids:
        # Resolve and validate every selected ID before deduplication. Stops are
        # intentionally allowed to cross region boundaries along the chosen route.
        via_rows = _selected_route_stops(data, payload.via_stop_ids)
        # Sort selected stopovers by their projected position from the chosen
        # origin toward the requested destination, not by checkbox click order
        # or database row order.
        route_target = _resolve_itinerary_origin(data, query)
        if route_target:
            start_lat, start_lon = origin_coordinates
            end_lat, end_lon = float(route_target["latitude"]), float(route_target["longitude"])
            lat_scale = 111.0
            lon_scale = max(20.0, 111.0 * abs(__import__("math").cos(
                __import__("math").radians((start_lat + end_lat) / 2)
            )))
            ax, ay = start_lon * lon_scale, start_lat * lat_scale
            bx, by = end_lon * lon_scale, end_lat * lat_scale
            dx, dy = bx - ax, by - ay
            denom = dx * dx + dy * dy or 1.0
            via_rows["_route_progress"] = via_rows.apply(
                lambda row: (
                    ((float(row.get("longitude")) * lon_scale - ax) * dx
                     + (float(row.get("latitude")) * lat_scale - ay) * dy) / denom
                ) if pd.notna(row.get("latitude")) and pd.notna(row.get("longitude")) else 0.0,
                axis=1,
            )
            via_rows = via_rows.sort_values("_route_progress", kind="stable").drop(
                columns=["_route_progress"], errors="ignore"
            )
        via_rows["is_route_stopover"] = True
        score_values = pd.to_numeric(ranked.get("match_score", pd.Series([1.0])), errors="coerce").fillna(0)
        top_score = max(1.0, float(score_values.max() or 0))
        via_rows["match_score"] = top_score * 1.25
        ranked = pd.concat([ranked, via_rows], ignore_index=True)

    result = generate_itinerary(
        ranked_df=ranked,
        days=payload.days,
        places_per_day=payload.places_per_day,
        region=effective_region,
        category=payload.category,
        budget=payload.budget,
        max_total_budget_mmk=payload.max_total_budget_mmk,
        origin=origin,
        travelers=payload.travelers,
        interests=interests,
        preferred_ids=preferred_ids,
        origin_coordinates=origin_coordinates,
        return_to_origin=True,
        return_coordinates=return_coordinates,
        required_stop_ids=payload.via_stop_ids,
    )
    result["return_destination"] = return_destination
    result["via_stop_ids"] = payload.via_stop_ids
    if not result.get("feasible") and payload.via_stop_ids and result.get("route_stops_exceed_daily_limit"):
        result["message"] = (
            "ရွေးထားသော Route Stopover များနှင့် ခရီးသွားချိန်သည် တစ်နေ့တာအတွက် မလုံလောက်ပါ။ "
            "Stopover အရေအတွက်လျှော့ပါ၊ သို့မဟုတ် ခရီးရက်တိုးပြီး ပြန်လည်စီစဉ်ပါ။"
        )
    elif not result.get("feasible") and payload.via_stop_ids:
        result["message"] = (
            "ရွေးထားသော Route Stopover များနှင့် မူလသွားမည့်နေရာကို ချိတ်ဆက်၍ "
            "လက်တွေ့ကျသော ခရီးစဉ် မတည်ဆောက်နိုင်ပါ။ Stopover များကို ပြန်ရွေးချယ်ပါ။"
        )
    if itinerary_area:
        result["scope_policy"] = "strict_city_match"
    elif effective_region and effective_region.casefold() != "all":
        result["scope_policy"] = "strict_region_match"
    elif not query:
        result["scope_policy"] = "all_catalogue"
    elif direct_destination_match:
        result["scope_policy"] = "exact_destination_match"
    else:
        result["scope_policy"] = "open_catalogue"
    result["scope_area"] = itinerary_area or (effective_region if effective_region.casefold() != "all" else None)
    result["season"] = payload.season
    result["include_saved_requested"] = bool(payload.include_saved)
    result["saved_destinations_available"] = saved_requested
    result["saved_destinations_preferred"] = len(preferred_ids)
    return result


@app.post("/api/supporting-recommendations")
def supporting_recommendations(payload: SupportingRecommendationsRequest) -> dict[str, Any]:
    """Return only source-listed businesses from the five pilot cities."""
    area = payload.area.strip()
    region = payload.region.strip()
    if not area and not region:
        raise HTTPException(status_code=422, detail="A destination area or region is required.")
    try:
        records = recommend_businesses(area or region, top_k=payload.top_k, db_path=DB_PATH)
    except Exception:
        logging.getLogger("smartdestination").exception("Supporting business directory lookup failed.")
        raise HTTPException(status_code=503, detail="Hotel and restaurant directory is temporarily unavailable.")

    return {
        "area": area or region,
        "region": region,
        "hotels": {
            "scope": f"Pilot city directory: {area or region}",
            "directory_listed": records["hotels"],
            "demo_profiles": [],
        },
        "restaurants": {
            "scope": f"Pilot city directory: {area or region}",
            "directory_listed": records["restaurants"],
            "demo_profiles": [],
        },
        "disclosure": (
            "Source-listed real businesses only. Current operation, room/table availability and prices "
            "are not live-verified. Confirm directly with the business before visiting."
        ),
    }


# ---------------------------------------------------------------------------
# Destination detail and lightweight admin CRUD (same SQLite catalogue)
# ---------------------------------------------------------------------------

def _admin_conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    ensure_database(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


PROJECT_ROOT = Path(__file__).resolve().parents[1]
IMAGE_MANIFEST_PATH = Path(
    os.environ.get("SMARTDESTINATION_IMAGE_MANIFEST", "").strip()
    or (PROJECT_ROOT / "data" / "supporting" / "destination_images.csv")
).expanduser()


def _admin_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "none", "null"} else text


def _admin_destination_payload(payload: dict[str, Any], *, creating: bool) -> dict[str, Any]:
    """Validate the admin form and align legacy/enriched field names.

    Create requests must supply the fields the admin workflow promises to
    validate. Update requests validate any field that is actually supplied so
    partial edits (for example image-only changes) remain possible.
    """
    data = dict(payload)
    name = _admin_text(payload.get("name") or payload.get("destination_name"))
    region = _admin_text(payload.get("region") or payload.get("state_region"))
    township = _admin_text(payload.get("town_or_area") or payload.get("township"))

    if creating or any(key in payload for key in ("name", "destination_name")):
        if not name:
            raise HTTPException(status_code=422, detail="Destination name is required.")
        if len(name) > 200:
            raise HTTPException(status_code=422, detail="Destination name must be 200 characters or fewer.")
        data["name"] = name
        data["destination_name"] = name

    if creating or any(key in payload for key in ("region", "state_region")):
        if not region:
            raise HTTPException(status_code=422, detail="State / region is required.")
        data["region"] = region
        data["state_region"] = region

    if creating or any(key in payload for key in ("town_or_area", "township")):
        if not township:
            raise HTTPException(status_code=422, detail="Township / area is required.")
        data["town_or_area"] = township

    if creating or any(key in payload for key in ("latitude", "longitude")):
        raw_lat = payload.get("latitude")
        raw_lon = payload.get("longitude")
        if raw_lat in (None, "") or raw_lon in (None, ""):
            raise HTTPException(status_code=422, detail="Latitude and longitude are required.")
        try:
            latitude = float(raw_lat)
            longitude = float(raw_lon)
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail="Latitude and longitude must be numbers.")
        if not (9 <= latitude <= 29) or not (92 <= longitude <= 102):
            raise HTTPException(
                status_code=422,
                detail="Coordinates must be inside Myanmar (latitude 9–29, longitude 92–102).",
            )
        data["latitude"] = latitude
        data["longitude"] = longitude

    if payload.get("recommended_days") not in (None, ""):
        try:
            days = int(float(payload["recommended_days"]))
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail="Recommended days must be a number.")
        if days < 1 or days > 60:
            raise HTTPException(status_code=422, detail="Recommended days must be between 1 and 60.")
        data["recommended_days"] = days

    source_id = _admin_text(payload.get("source_destination_id"))
    if source_id:
        data["source_destination_id"] = source_id
    else:
        data.pop("source_destination_id", None)
    return data


def _resolve_local_image_path(value: Any) -> Optional[Path]:
    """Return an existing file under data/images, or None for remote/unsafe paths."""
    raw = _admin_text(value)
    if not raw or raw.startswith(("http://", "https://", "data:image/")):
        return None
    normalized = raw.replace("\\", "/")
    image_relative = None
    if normalized.startswith("/media/images/"):
        image_relative = normalized.split("/media/images/", 1)[1]
    elif normalized.startswith("media/images/"):
        image_relative = normalized.split("media/images/", 1)[1]
    elif normalized.startswith("data/images/"):
        image_relative = normalized.split("data/images/", 1)[1]
    if image_relative is not None:
        candidate = Path(IMAGES_DIR) / image_relative
    else:
        candidate = Path(normalized)
        if candidate.is_absolute():
            legacy_root = os.getenv("SMARTDESTINATION_LEGACY_IMAGE_DIR", "").strip()
            legacy_roots = [Path(legacy_root)] if legacy_root else []
            legacy_roots.append(PROJECT_ROOT / "data" / "images")
            for root in legacy_roots:
                try:
                    relative = candidate.resolve().relative_to(root.resolve())
                    candidate = Path(IMAGES_DIR) / relative
                    break
                except (OSError, ValueError):
                    continue
        else:
            candidate = PROJECT_ROOT / candidate
    try:
        resolved = candidate.resolve()
        resolved.relative_to(Path(IMAGES_DIR).resolve())
    except (OSError, ValueError):
        return None
    return resolved if resolved.is_file() else None


def _image_status(image_value: Any) -> str:
    images = parse_image_list(image_value)
    if not images:
        return "missing"
    blocked = False
    for image in images:
        text = str(image).strip()
        if text.startswith(("http://", "https://", "data:image/")):
            if "thumb.wikimedia.org/" in text or "commons.wikimedia.org/" in text:
                blocked = True
                continue
            return "external"
        if _resolve_local_image_path(image):
            return "local"
    return "blocked" if blocked else "broken_local"


def _referenced_image_paths() -> set[str]:
    """Collect every local image path still referenced by the DB or manifest."""
    referenced: set[str] = set()
    with _admin_conn() as conn:
        rows = conn.execute("SELECT image_path FROM destinations").fetchall()
    for row in rows:
        for image in parse_image_list(row["image_path"]):
            path = _resolve_local_image_path(image)
            if path:
                referenced.add(str(path))
    manifest_path = IMAGE_MANIFEST_PATH
    if manifest_path.exists():
        try:
            manifest = pd.read_csv(manifest_path, encoding="utf-8-sig")
            for image in manifest.get("image_path", pd.Series(dtype=str)).fillna(""):
                path = _resolve_local_image_path(image)
                if path:
                    referenced.add(str(path))
        except Exception:
            pass
    return referenced


def _remove_destination_images(image_value: Any) -> list[str]:
    """Delete local files that belonged only to a just-deleted destination."""
    referenced = _referenced_image_paths()
    removed: list[str] = []
    for image in parse_image_list(image_value):
        path = _resolve_local_image_path(image)
        if not path or str(path) in referenced:
            continue
        try:
            path.unlink()
            removed.append(path.name)
        except OSError:
            pass
    return removed



def _password_hash(password: str, salt: Optional[bytes] = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 240000)
    return salt.hex() + "$" + digest.hex()


def _password_matches(password: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split("$", 1)
        actual = _password_hash(password, bytes.fromhex(salt_hex)).split("$", 1)[1]
        return hmac.compare_digest(actual, digest_hex)
    except Exception:
        return False


_DEFAULT_ADMIN_PASSWORDS = ("password", "superadmin", "admin")
_ADMIN_BOOTSTRAPPED: set[str] = set()
_ADMIN_PASSWORD_MIN_LENGTH = 12


def _configured_admin_password() -> str:
    """Bootstrap admin password from SMARTDESTINATION_ADMIN_PASSWORD (never defaulted)."""
    value = os.getenv("SMARTDESTINATION_ADMIN_PASSWORD", "")
    if not value:
        return ""
    if len(value) < _ADMIN_PASSWORD_MIN_LENGTH or value.lower() in _DEFAULT_ADMIN_PASSWORDS:
        logging.getLogger("smartdestination").warning(
            "SMARTDESTINATION_ADMIN_PASSWORD ignored: it must be at least %d characters and not a default.",
            _ADMIN_PASSWORD_MIN_LENGTH,
        )
        return ""
    return value


def _secure_admin_accounts(conn: sqlite3.Connection) -> None:
    """Once per process: no privileged account may keep a well-known default password.

    * A privileged account whose password is still a known default is replaced by
      the configured bootstrap password when its username matches, otherwise disabled.
    * With SMARTDESTINATION_ADMIN_PASSWORD set and no such account, the bootstrap
      superadmin is created. Real (non-default) passwords are never touched.
    """
    log = logging.getLogger("smartdestination")
    configured = _configured_admin_password()
    username = os.getenv("SMARTDESTINATION_ADMIN_USERNAME", "admin").strip() or "admin"
    rows = conn.execute(
        "SELECT id,username,password_hash FROM admin_users "
        "WHERE role IN ('admin','superadmin') AND is_active=1"
    ).fetchall()
    for row in rows:
        if any(_password_matches(pw, row["password_hash"]) for pw in _DEFAULT_ADMIN_PASSWORDS):
            if configured and row["username"] == username:
                conn.execute("UPDATE admin_users SET password_hash=? WHERE id=?",
                             (_password_hash(configured), row["id"]))
                log.warning("Replaced the default password of admin account '%s'.", row["username"])
            else:
                conn.execute("UPDATE admin_users SET is_active=0 WHERE id=?", (row["id"],))
                log.warning("Disabled admin account '%s': it used a default password.", row["username"])
    if configured and not conn.execute(
        "SELECT 1 FROM admin_users WHERE username=?", (username,)
    ).fetchone():
        conn.execute("INSERT INTO admin_users(username,password_hash,role) VALUES(?,?,?)",
                     (username, _password_hash(configured), "superadmin"))
        log.warning("Created bootstrap superadmin '%s'.", username)
    if not conn.execute(
        "SELECT 1 FROM admin_users WHERE role IN ('admin','superadmin') AND is_active=1"
    ).fetchone():
        log.warning("No active admin account exists. Set SMARTDESTINATION_ADMIN_PASSWORD to create one.")


def _init_admin_schema():
    with _admin_conn() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS admin_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'admin',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        if DB_PATH not in _ADMIN_BOOTSTRAPPED:
            _secure_admin_accounts(conn)
            _ADMIN_BOOTSTRAPPED.add(DB_PATH)
        conn.commit()


def _session_token(user_id: int, username: str, role: str = "user") -> str:
    secret = _SESSION_SECRET
    ttl = _ADMIN_SESSION_TTL_SECONDS if role in {"admin", "superadmin"} else _SESSION_TTL_SECONDS
    payload = base64.urlsafe_b64encode(json.dumps({
        "uid": user_id, "sub": username, "exp": int(time.time()) + ttl
    }).encode()).decode().rstrip("=")
    signature = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return payload + "." + signature




@app.post("/api/auth/register")
def register_account(payload: dict[str, Any]) -> dict[str, Any]:
    _init_admin_schema()
    username = str(payload.get("username", "")).strip()
    password = str(payload.get("password", ""))
    if len(username) < 3 or len(username) > 40:
        raise HTTPException(status_code=422, detail="Username must be 3–40 characters.")
    if len(password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters.")
    try:
        with _admin_conn() as conn:
            cur = conn.execute(
                "INSERT INTO admin_users(username,password_hash,role,is_active) VALUES(?,?,?,1)",
                (username, _password_hash(password), "user"),
            )
            conn.commit()
            user_id = cur.lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="This username is already taken.")
    return {
        "token": _session_token(user_id, username),
        "user": {"id": user_id, "username": username, "role": "user"},
    }


@app.post("/api/auth/login")
def account_login(payload: dict[str, Any]) -> dict[str, Any]:
    _init_admin_schema()
    username = str(payload.get("username", "")).strip()
    password = str(payload.get("password", ""))
    with _admin_conn() as conn:
        row = conn.execute(
            "SELECT * FROM admin_users WHERE username=? AND is_active=1",
            (username,),
        ).fetchone()
    if not row or not _password_matches(password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Username or password is incorrect.")
    return {
        "token": _session_token(row["id"], row["username"], row["role"]),
        "user": {"id": row["id"], "username": row["username"], "role": row["role"]},
    }


@app.get("/api/auth/me")
def account_me(user: dict = Depends(_require_session)) -> dict[str, Any]:
    return {"user": {"id": user["id"], "username": user["username"], "role": user["role"]}}


@app.post("/api/admin/login")
def admin_login(payload: dict[str, Any]) -> dict[str, Any]:
    _init_admin_schema()
    username = str(payload.get("username", "")).strip()
    password = str(payload.get("password", ""))
    with _admin_conn() as conn:
        row = conn.execute("SELECT * FROM admin_users WHERE username=? AND is_active=1", (username,)).fetchone()
    if not row or not _password_matches(password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Username or password is incorrect.")
    if row["role"] not in {"admin", "superadmin"}:
        raise HTTPException(status_code=403, detail="This account is not an administrator.")
    return {"token": _session_token(row["id"], row["username"], row["role"]),
            "user": {"id": row["id"], "username": row["username"], "role": row["role"]}}


@app.get("/api/admin/users")
def admin_list_users(user: dict = Depends(_require_admin)) -> dict[str, Any]:
    _init_admin_schema()
    with _admin_conn() as conn:
        rows = conn.execute("SELECT id,username,role,is_active,created_at FROM admin_users ORDER BY id").fetchall()
    return {"results": [dict(row) for row in rows]}


@app.post("/api/admin/users")
def admin_create_user(payload: dict[str, Any], user: dict = Depends(_require_admin)) -> dict[str, Any]:
    username = str(payload.get("username", "")).strip()
    password = str(payload.get("password", ""))
    if len(username) < 3 or len(password) < 8:
        raise HTTPException(status_code=422, detail="Username must be 3+ characters and password 8+ characters.")
    role = str(payload.get("role", "admin"))
    if role not in {"admin", "user"}:
        raise HTTPException(status_code=422, detail="Role must be admin or user.")
    try:
        with _admin_conn() as conn:
            cur = conn.execute("INSERT INTO admin_users(username,password_hash,role) VALUES(?,?,?)",
                               (username, _password_hash(password), role))
            conn.commit()
            new_id = cur.lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Username already exists.")
    return {"success": True, "id": new_id}


@app.put("/api/admin/users/{user_id}")
def admin_update_user(user_id: int, payload: dict[str, Any], user: dict = Depends(_require_admin)) -> dict[str, Any]:
    fields = []
    values = []
    if payload.get("username") is not None:
        username = str(payload["username"]).strip()
        if len(username) < 3:
            raise HTTPException(status_code=422, detail="Username must be at least 3 characters.")
        fields.append("username=?"); values.append(username)
    if payload.get("role") is not None:
        role = str(payload["role"])
        if role not in {"admin", "user"}:
            raise HTTPException(status_code=422, detail="Role must be admin or user.")
        if user_id == user["id"] and role not in {"admin", "superadmin"}:
            raise HTTPException(status_code=400, detail="You cannot remove your own admin role.")
        fields.append("role=?"); values.append(role)
    if payload.get("password"):
        password = str(payload["password"])
        if len(password) < 8:
            raise HTTPException(status_code=422, detail="Password must be at least 8 characters.")
        fields.append("password_hash=?"); values.append(_password_hash(password))
    if "is_active" in payload and user_id != user["id"]:
        fields.append("is_active=?"); values.append(1 if payload["is_active"] else 0)
    if not fields:
        raise HTTPException(status_code=422, detail="No valid user changes supplied.")
    values.append(user_id)
    try:
        with _admin_conn() as conn:
            cur = conn.execute("UPDATE admin_users SET " + ",".join(fields) + " WHERE id=?", values)
            conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Username already exists.")
    if not cur.rowcount:
        raise HTTPException(status_code=404, detail="User not found.")
    return {"success": True}


@app.delete("/api/admin/users/{user_id}")
def admin_delete_user(user_id: int, user: dict = Depends(_require_admin)) -> dict[str, Any]:
    if user_id == user["id"]:
        raise HTTPException(status_code=400, detail="You cannot delete your own active account.")
    with _admin_conn() as conn:
        cur = conn.execute("DELETE FROM admin_users WHERE id=?", (user_id,))
        conn.commit()
    if not cur.rowcount:
        raise HTTPException(status_code=404, detail="User not found.")
    return {"success": True}



@app.post("/api/admin/change-password")
def admin_change_password(payload: dict[str, Any], user: dict = Depends(_require_admin)) -> dict[str, bool]:
    current = str(payload.get("current_password", ""))
    new = str(payload.get("new_password", ""))
    if len(new) < 8:
        raise HTTPException(status_code=422, detail="New password must be at least 8 characters.")
    with _admin_conn() as conn:
        row = conn.execute("SELECT password_hash FROM admin_users WHERE id=?", (user["id"],)).fetchone()
        if not row or not _password_matches(current, row["password_hash"]):
            raise HTTPException(status_code=401, detail="Current password is incorrect.")
        conn.execute("UPDATE admin_users SET password_hash=? WHERE id=?", (_password_hash(new), user["id"]))
        conn.commit()
    return {"success": True}

@app.post("/api/admin/images")
async def admin_upload_images(files: list[UploadFile] = File(...), user: dict = Depends(_require_admin)) -> dict[str, Any]:
    """Validate, optimise and store images in GitHub (data/images/uploads/).

    The response URLs are permanent raw.githubusercontent.com links; only the URL
    is saved in SQLite. All files of one request go into a single commit.
    """
    allowed = {"image/jpeg", "image/png", "image/webp"}
    prepared: list[tuple[str, bytes]] = []
    for upload in files:
        if (upload.content_type or "") not in allowed:
            raise HTTPException(status_code=415, detail="Only JPG, PNG and WEBP images are supported.")
        content = await upload.read()
        if not content or len(content) > 5 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Each image must be under 5 MB.")
        # Never trust the browser's content type: verify the bytes are a real,
        # displayable image before storing them.
        try:
            with Image.open(io.BytesIO(content)) as probe:
                probe.verify()
            with Image.open(io.BytesIO(content)) as probe:
                if probe.format not in {"JPEG", "PNG", "WEBP"}:
                    raise HTTPException(status_code=415, detail="Only JPG, PNG and WEBP images are supported.")
            data, ext = github_images.optimize_image(content)
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=422, detail="The uploaded file is not a valid image.")
        prepared.append((github_images.content_name(data, ext), data))

    if not github_images.is_configured():
        # Self-hosted production uses a persistent directory outside the Git checkout.
        # This avoids requiring GitHub tokens and prevents every photo upload from
        # creating a commit or triggering a deployment.
        Path(IMAGES_DIR).mkdir(parents=True, exist_ok=True)
        saved = []
        for name, data in prepared:
            target = Path(IMAGES_DIR) / name
            if not target.exists():
                target.write_bytes(data)
            saved.append({"name": name, "url": "/media/images/" + name, "path": "data/images/" + name})
        return {"images": saved}

    try:
        saved = await run_in_threadpool(github_images.upload_images, prepared)
    except github_images.GitHubStorageError as exc:
        raise HTTPException(status_code=502, detail="Image storage is busy, please retry: " + str(exc))
    return {"images": saved}


@app.get("/api/admin/backup")
def admin_backup_database(user: dict = Depends(_require_superadmin)) -> FileResponse:
    """Download a consistent SQLite snapshot (superadmin only).

    Uses SQLite's online backup API, so it is safe while the app is writing.
    The snapshot contains account password hashes: store it privately.
    """
    ensure_database(DB_PATH)
    fd, tmp_path = tempfile.mkstemp(prefix="sd-backup-", suffix=".db")
    os.close(fd)
    try:
        source = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        try:
            target = sqlite3.connect(tmp_path)
            try:
                source.backup(target)
                check = target.execute("PRAGMA integrity_check").fetchone()
            finally:
                target.close()
        finally:
            source.close()
        if not check or check[0] != "ok":
            raise RuntimeError("integrity_check failed")
    except Exception:
        os.unlink(tmp_path)
        raise HTTPException(status_code=500, detail="Database backup failed.")
    filename = "travel_project_" + time.strftime("%Y%m%d_%H%M%S", time.gmtime()) + ".db"
    return FileResponse(
        tmp_path,
        media_type="application/vnd.sqlite3",
        filename=filename,
        headers={"Cache-Control": "no-store"},
        background=BackgroundTask(os.unlink, tmp_path),
    )


def _sync_image_manifest(destination_id: int) -> None:
    """Best-effort: mirror a destination's GitHub image URLs into the manifest."""
    if not github_images.is_configured():
        return
    try:
        item = get_destination_by_id(destination_id) or {}
        source_id = str(item.get("source_destination_id") or "").strip() or f"CUSTOM-{destination_id}"
        github_images.sync_manifest(
            source_id,
            str(item.get("name") or item.get("destination_name") or ""),
            str(item.get("state_region") or item.get("region") or ""),
            str(item.get("town_or_area") or ""),
            parse_image_list(item.get("image_path")),
        )
    except Exception:
        # The database already holds the URLs; the manifest is a mirror.
        pass


@app.get("/api/destinations/{destination_id}")
def destination_detail(destination_id: int) -> dict[str, Any]:
    item = get_destination_by_id(destination_id)
    if not item:
        raise HTTPException(status_code=404, detail="Destination not found.")
    return item


@app.get("/api/admin/status")
def admin_status() -> dict[str, bool]:
    _init_admin_schema()
    return {"enabled": True}


@app.get("/api/admin/destinations")
def admin_list_destinations(user: dict = Depends(_require_admin)) -> dict[str, Any]:
    """Return every catalogue row, including admin-created custom records.

    The public endpoint is deliberately ranked and deduplicated; the admin
    table must not hide a record just because it lacks popularity data.
    """
    data = get_all_destinations()
    if "id" in data.columns:
        data = data.sort_values("id", ascending=False)
    if "image_path" in data.columns:
        data["image_status"] = data["image_path"].map(_image_status)
    else:
        data["image_status"] = "missing"
    return {"count": int(len(data)), "results": _records(data)}


@app.post("/api/admin/destinations")
def admin_create_destination(
    payload: dict[str, Any],
    _: dict = Depends(_require_admin),
) -> dict[str, Any]:
    data = _admin_destination_payload(payload, creating=True)
    try:
        new_id = create_destination(data)
    except ValueError as exc:
        message = str(exc)
        status = 409 if "already" in message.lower() else 422
        raise HTTPException(status_code=status, detail=message)
    clear_recommendation_caches()
    clear_language_mapping_caches()
    clear_destination_search_cache()
    _sync_image_manifest(new_id)
    return {"success": True, "id": new_id, "destination": get_destination_by_id(new_id)}


@app.put("/api/admin/destinations/{destination_id}")
def admin_update_destination(
    destination_id: int,
    payload: dict[str, Any],
    _: dict = Depends(_require_admin),
) -> dict[str, Any]:
    existing = get_destination_by_id(destination_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Destination not found.")
    previous_image_value = existing.get("image_path", "")
    data = _admin_destination_payload(payload, creating=False)
    try:
        updated = update_destination(destination_id, data)
    except ValueError as exc:
        message = str(exc)
        status = 409 if "already" in message.lower() else 422
        raise HTTPException(status_code=status, detail=message)
    if not updated:
        raise HTTPException(status_code=422, detail="No editable fields supplied.")
    # Remove old local photos only after the DB update succeeds, and only if
    # no other destination or manifest row still references those files.
    removed_files = _remove_destination_images(previous_image_value)
    clear_recommendation_caches()
    clear_language_mapping_caches()
    clear_destination_search_cache()
    _sync_image_manifest(destination_id)
    return {
        "success": True,
        "destination": get_destination_by_id(destination_id),
        "removed_local_images": removed_files,
    }


def _remove_manifest_entries(keys: set[str]) -> None:
    """Remove stale image-manifest rows for a deleted destination only."""
    manifest_path = IMAGE_MANIFEST_PATH
    if not manifest_path.exists() or not keys:
        return
    try:
        manifest = pd.read_csv(manifest_path, encoding="utf-8-sig")
        if "destination_id" not in manifest.columns:
            return
        keep = ~manifest["destination_id"].astype("string").str.strip().isin(keys)
        if bool(keep.all()):
            return
        temp_path = manifest_path.with_suffix(".csv.tmp")
        manifest.loc[keep].to_csv(temp_path, index=False, encoding="utf-8-sig")
        os.replace(temp_path, manifest_path)
    except Exception:
        # A stale manifest row is harmless; never block the actual deletion.
        pass


@app.delete("/api/admin/destinations/{destination_id}")
def admin_delete_destination(
    destination_id: int,
    _: dict = Depends(_require_admin),
) -> dict[str, Any]:
    existing = get_destination_by_id(destination_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Destination not found.")
    image_value = existing.get("image_path", "")
    if not delete_destination(destination_id):
        raise HTTPException(status_code=404, detail="Destination not found.")

    manifest_keys = {str(existing.get("source_destination_id") or "").strip()}
    manifest_keys.add(f"CUSTOM-{destination_id}")
    manifest_keys.discard("")
    _remove_manifest_entries(manifest_keys)
    removed_files = _remove_destination_images(image_value)

    clear_recommendation_caches()
    clear_language_mapping_caches()
    clear_destination_search_cache()
    return {
        "success": True,
        "deleted_id": destination_id,
        "removed_local_images": removed_files,
    }


@app.get("/api/admin/businesses")
def admin_list_businesses(
    business_type: str = Query(default="", pattern="^(|hotel|restaurant)$"),
    city: str = Query(default=""),
    search: str = Query(default="", max_length=160),
    _: dict = Depends(_require_admin),
) -> dict[str, Any]:
    init_business_catalog(DB_PATH)
    rows = list_businesses(business_type=business_type, city=city, search=search, db_path=DB_PATH)
    return {"count": len(rows), "results": rows}


@app.post("/api/admin/businesses")
def admin_create_business(payload: dict[str, Any], _: dict = Depends(_require_admin)) -> dict[str, Any]:
    try:
        saved = save_business(payload, db_path=DB_PATH)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {"success": True, "business": saved}


@app.put("/api/admin/businesses/{business_id}")
def admin_update_business(business_id: int, payload: dict[str, Any], _: dict = Depends(_require_admin)) -> dict[str, Any]:
    try:
        saved = save_business(payload, business_id=business_id, db_path=DB_PATH)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"success": True, "business": saved}


@app.delete("/api/admin/businesses/{business_id}")
def admin_delete_business(business_id: int, _: dict = Depends(_require_admin)) -> dict[str, Any]:
    try:
        delete_business(business_id, db_path=DB_PATH)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"success": True}


@app.get("/api/admin/interaction-analytics")
def admin_interaction_analytics(user: dict = Depends(_require_admin)) -> dict[str, Any]:
    return interaction_analytics(_catalogue())


@app.get("/api/admin/verify")
def admin_verify(user: dict = Depends(_require_admin)) -> dict[str, Any]:
    return {"authenticated": True, "user": {"id": user["id"], "username": user["username"], "role": user["role"]}}
