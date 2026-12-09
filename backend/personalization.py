"""Transparent demo personalization using synthetic history plus live session actions.

Synthetic events are training/demo fixtures, never represented as real users.
Live actions are stored separately in SQLite and immediately affect ranking.
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEMO_EVENTS = ROOT / "data" / "demo" / "synthetic_user_destination_events.csv"
DB_PATH = Path(os.getenv("SMARTDESTINATION_PERSONALIZATION_DB", ROOT / "database" / "travel_project.db"))
WEIGHTS = {"search": 0.7, "click": 1.0, "like": 2.5, "save": 3.0, "visited": 2.5, "rating": 1.0, "itinerary_add": 3.5, "dismiss": -2.0}


def _conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS live_user_events (
        event_id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id TEXT NOT NULL,
        destination_id TEXT NOT NULL,
        event_type TEXT NOT NULL,
        rating REAL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        is_synthetic INTEGER NOT NULL DEFAULT 0
    )""")
    conn.commit()
    return conn


def record_event(user_id: str, destination_id: str, event_type: str, rating: float | None = None) -> dict[str, Any]:
    user_id = user_id.strip()[:80]
    if not user_id or event_type not in WEIGHTS:
        raise ValueError("A user_id and supported event_type are required.")
    if event_type == "rating" and (rating is None or not 1 <= float(rating) <= 5):
        raise ValueError("rating events require a value from 1 to 5.")
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO live_user_events(user_id,destination_id,event_type,rating,is_synthetic) VALUES(?,?,?,?,0)",
            (user_id, str(destination_id), event_type, rating),
        )
        return {"event_id": cur.lastrowid, "user_id": user_id, "destination_id": str(destination_id),
                "event_type": event_type, "rating": rating, "is_synthetic": False}


def user_events(user_id: str) -> pd.DataFrame:
    demo = pd.DataFrame()
    if DEMO_EVENTS.exists():
        demo = pd.read_csv(DEMO_EVENTS, dtype={"user_id": str, "destination_id": str})
        demo = demo[demo.user_id.eq(user_id)].copy()
    with _conn() as conn:
        live = pd.read_sql_query(
            "SELECT user_id,destination_id,event_type,rating,created_at AS event_timestamp,0 AS is_synthetic "
            "FROM live_user_events WHERE user_id=? ORDER BY event_id DESC", conn, params=(user_id,)
        )
    if not live.empty:
        demo = pd.concat([demo, live], ignore_index=True)
    return demo


def personalize_catalogue(df: pd.DataFrame, user_id: str, limit: int = 5) -> tuple[pd.DataFrame, dict[str, Any]]:
    events = user_events(user_id)
    if df is None or df.empty:
        return df, {"user_id": user_id, "event_count": len(events), "mode": "empty"}
    result = df.copy()
    id_col = "destination_id" if "destination_id" in result.columns else "id"
    if id_col not in result.columns:
        return result.head(limit), {"user_id": user_id, "event_count": len(events), "mode": "catalogue_id_missing"}
    scores: dict[str, float] = {}
    for row in events.to_dict("records"):
        kind = str(row.get("event_type", "")).lower()
        weight = WEIGHTS.get(kind, 0.0)
        if kind == "rating":
            try:
                weight *= max(0.0, (float(row.get("rating", 3)) - 3.0) / 2.0)
            except (TypeError, ValueError):
                weight = 0.0
        key = str(row.get("destination_id", ""))
        scores[key] = scores.get(key, 0.0) + weight
    result["_personal_score"] = result[id_col].astype(str).map(scores).fillna(0.0)
    # Learn a simple content preference vector from interacted destinations.
    name_col = "destination_name" if "destination_name" in result.columns else "name"
    for col in ("category", "state_region", "travel_style_tags", "activity_tags", "landscape_type"):
        if col not in result.columns:
            continue
        preference: dict[str, float] = {}
        lookup = result.set_index(result[id_col].astype(str))[col].fillna("").astype(str).to_dict()
        for dest_id, score in scores.items():
            value = lookup.get(dest_id, "")
            for token in value.replace(";", "|").split("|"):
                token = token.strip().casefold()
                if token and score:
                    preference[token] = preference.get(token, 0.0) + score
        if preference:
            result["_personal_score"] += result[col].fillna("").astype(str).map(
                lambda value: sum(preference.get(t.strip().casefold(), 0.0) for t in value.replace(";", "|").split("|")) * 0.12
            )
    result = result.sort_values(["_personal_score"], ascending=False).drop(columns=["_personal_score"])
    profile = {
        "user_id": user_id,
        "event_count": int(len(events)),
        "synthetic_event_count": int(events.get("is_synthetic", pd.Series(dtype=int)).fillna(0).astype(int).sum()) if not events.empty else 0,
        "live_event_count": int((events.get("is_synthetic", pd.Series(dtype=int)).fillna(0).astype(int) == 0).sum()) if not events.empty else 0,
        "mode": "synthetic_history_plus_live_session",
        "note": "Demo preference reranking; not a trained Neural Collaborative Filtering probability.",
    }
    return result.head(limit), profile
