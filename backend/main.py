"""FastAPI endpoints wrapping the existing Python recommendation system.

Run from the repository root:
    uvicorn backend.main:app --reload --port 8000
"""
from __future__ import annotations

import os
import secrets
import sqlite3
import hashlib
import hmac
import time
import base64
import json
import urllib.request
import urllib.error
from pathlib import Path
from typing import Any, Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Header, Depends, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from fastapi.staticfiles import StaticFiles
from src.database import DB_PATH, IMAGES_DIR

from src.ai_assistant import _filter_recommendation_candidates, ask_about_destination
from src.database import (get_all_destinations, get_destination_by_id, create_destination, update_destination, delete_destination)
from src.itinerary import ORIGIN_HUBS, generate_itinerary
from src.language_mapping import normalize_query_to_english
from src.landmark_ranking import apply_landmark_priority
from src.recommender import rank_destinations
from backend.personalization import record_event, personalize_catalogue, user_events, interaction_analytics

_SESSION_SECRET = os.getenv("SMARTDESTINATION_SESSION_SECRET") or "smartdestination-change-this-session-secret"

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
os.makedirs(IMAGES_DIR, exist_ok=True)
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
    limit: int = Query(default=20, ge=1, le=2000),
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
    # Rank the complete homepage catalogue with the same hybrid recommender used by search.
    # This is a general-interest ranking, not a user-personalised prediction.
    try:
        ranked = rank_destinations(
            df=data,
            keyword="popular famous highly rated tourist destinations in Myanmar",
            top_n=limit,
        )
        if ranked is not None and not ranked.empty:
            return {"count": int(len(ranked)), "results": _records(ranked)}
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



@app.post("/api/personalization/event")
def personalization_event(payload: InteractionRequest, user: dict = Depends(_require_user)) -> dict[str, Any]:
    user_id = _account_user_id(user)
    try:
        event = record_event(user_id, payload.destination_id, payload.event_type, payload.rating)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"success": True, "event": event, "message": "Your interaction has been saved to your account."}


@app.get("/api/personalization/summary")
def personalization_my_summary(user: dict = Depends(_require_user)) -> dict[str, Any]:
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


@app.get("/api/personalization/users")
def personalization_users() -> dict[str, Any]:
    # Fixed demo identities make the presentation reproducible; events are isolated by user_id.
    return {"users": [
        {"user_id": "demo_user_001", "display_name": "Traveler A"},
        {"user_id": "demo_user_002", "display_name": "Traveler B"},
        {"user_id": "demo_user_003", "display_name": "Traveler C"},
        {"user_id": "demo_user_004", "display_name": "Traveler D"},
        {"user_id": "demo_user_005", "display_name": "Traveler E"},
    ], "mode": "presentation_demo_profiles"}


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
    ranked, profile = personalize_catalogue(data, user_id, limit=payload.limit)
    profile["account_username"] = user["username"]
    profile["mode"] = "authenticated_user_history"
    return {"results": _records(ranked), "personalization": profile}


@app.post("/api/personalization/recommendations")
def personalized_recommendations(payload: PersonalizationRequest) -> dict[str, Any]:
    data = _catalogue()
    ranked, profile = personalize_catalogue(data, payload.user_id, limit=payload.limit)
    return {"results": _records(ranked), "personalization": profile}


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


# ---------------------------------------------------------------------------
# Destination detail and lightweight admin CRUD (same SQLite catalogue)
# ---------------------------------------------------------------------------

def _admin_conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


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
        exists = conn.execute("SELECT id FROM admin_users WHERE username='admin'").fetchone()
        if not exists:
            conn.execute("INSERT INTO admin_users(username,password_hash,role) VALUES(?,?,?)",
                         ("admin", _password_hash("password"), "superadmin"))
        conn.commit()


def _session_token(user_id: int, username: str) -> str:
    secret = _SESSION_SECRET
    payload = base64.urlsafe_b64encode(json.dumps({
        "uid": user_id, "sub": username, "exp": int(time.time()) + 8 * 60 * 60
    }).encode()).decode().rstrip("=")
    signature = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return payload + "." + signature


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


def _require_user(user: dict = Depends(_require_session)) -> dict:
    if user.get("role") != "user":
        raise HTTPException(status_code=403, detail="A standard user account is required.")
    return user


def _account_user_id(user: dict) -> str:
    return "account_" + str(user["id"])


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
        "token": _session_token(row["id"], row["username"]),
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
    return {"token": _session_token(row["id"], row["username"]),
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
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    gh_token = os.getenv("GITHUB_TOKEN", "").strip()
    saved = []
    allowed = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    for upload in files:
        suffix = allowed.get(upload.content_type or "")
        if not suffix:
            raise HTTPException(status_code=415, detail="Only JPG, PNG and WEBP images are supported.")
        content = await upload.read()
        if not content or len(content) > 5 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Each image must be under 5 MB.")
        safe_name = secrets.token_hex(8) + suffix
        local_path = Path(IMAGES_DIR) / safe_name
        local_path.write_bytes(content)
        relative = "data/images/" + safe_name
        if repo and gh_token:
            url = "https://api.github.com/repos/" + repo + "/contents/" + relative
            request = urllib.request.Request(url, data=json.dumps({
                "message": "Upload destination image " + safe_name,
                "content": base64.b64encode(content).decode()
            }).encode(), headers={
                "Authorization": "Bearer " + gh_token,
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "Content-Type": "application/json"
            }, method="PUT")
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    response.read()
                image_url = "https://raw.githubusercontent.com/" + repo + "/" + os.getenv("GITHUB_BRANCH", "main").strip() + "/" + relative
            except Exception as exc:
                local_path.unlink(missing_ok=True)
                raise HTTPException(status_code=502, detail="GitHub image upload failed: " + str(exc))
        else:
            image_url = "/media/images/" + safe_name
        saved.append({"name": safe_name, "url": image_url, "path": relative})
    return {"images": saved}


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


@app.post("/api/admin/destinations")
def admin_create_destination(
    payload: dict[str, Any],
    _: dict = Depends(_require_admin),
) -> dict[str, Any]:
    if not str(payload.get("name") or payload.get("destination_name") or "").strip():
        raise HTTPException(status_code=422, detail="Destination name is required.")
    data = dict(payload)
    data["name"] = str(data.get("name") or data.get("destination_name")).strip()
    new_id = create_destination(data)
    return {"success": True, "id": new_id, "destination": get_destination_by_id(new_id)}


@app.put("/api/admin/destinations/{destination_id}")
def admin_update_destination(
    destination_id: int,
    payload: dict[str, Any],
    _: dict = Depends(_require_admin),
) -> dict[str, Any]:
    if not get_destination_by_id(destination_id):
        raise HTTPException(status_code=404, detail="Destination not found.")
    if not update_destination(destination_id, payload):
        raise HTTPException(status_code=422, detail="No editable fields supplied.")
    return {"success": True, "destination": get_destination_by_id(destination_id)}


@app.delete("/api/admin/destinations/{destination_id}")
def admin_delete_destination(
    destination_id: int,
    _: dict = Depends(_require_admin),
) -> dict[str, Any]:
    if not delete_destination(destination_id):
        raise HTTPException(status_code=404, detail="Destination not found.")
    return {"success": True, "deleted_id": destination_id}


@app.get("/api/admin/interaction-analytics")
def admin_interaction_analytics(user: dict = Depends(_require_admin)) -> dict[str, Any]:
    return interaction_analytics(_catalogue())


@app.get("/api/admin/verify")
def admin_verify(user: dict = Depends(_require_admin)) -> dict[str, Any]:
    return {"authenticated": True, "user": {"id": user["id"], "username": user["username"], "role": user["role"]}}
