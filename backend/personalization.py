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



def interaction_analytics(catalogue: pd.DataFrame | None = None) -> dict[str, Any]:
    """Aggregate synthetic demo events and live SQLite events separately."""
    synthetic = pd.DataFrame()
    if DEMO_EVENTS.exists():
        synthetic = pd.read_csv(DEMO_EVENTS, dtype={"user_id": str, "destination_id": str})
        synthetic["is_synthetic"] = 1
    with _conn() as conn:
        live = pd.read_sql_query(
            "SELECT user_id,destination_id,event_type,rating,created_at AS event_timestamp,0 AS is_synthetic "
            "FROM live_user_events ORDER BY event_id DESC", conn
        )
    frames = [frame for frame in (synthetic, live) if not frame.empty]
    events = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(
        columns=["user_id", "destination_id", "event_type", "rating", "is_synthetic"]
    )
    if events.empty:
        return {"totals": {"all_events": 0, "live_events": 0, "synthetic_events": 0, "users": 0},
                "event_types": [], "top_destinations": [], "users": []}
    events["event_type"] = events["event_type"].fillna("unknown").astype(str)
    events["user_id"] = events["user_id"].fillna("").astype(str)
    events["destination_id"] = events["destination_id"].fillna("").astype(str)
    events["is_synthetic"] = pd.to_numeric(events["is_synthetic"], errors="coerce").fillna(0).astype(int)
    live_events = events[events["is_synthetic"].eq(0)]
    type_order = ["like", "save", "visited", "rating", "click", "search", "itinerary_add", "dismiss"]
    type_counts = events.groupby(["event_type", "is_synthetic"]).size().to_dict()
    event_types = [{"event_type": kind,
                    "live": int(type_counts.get((kind, 0), 0)),
                    "synthetic": int(type_counts.get((kind, 1), 0))}
                   for kind in type_order if type_counts.get((kind, 0), 0) or type_counts.get((kind, 1), 0)]
    names: dict[str, str] = {}
    if catalogue is not None and not catalogue.empty:
        id_col = next((c for c in ("destination_id", "source_destination_id", "id") if c in catalogue.columns), None)
        name_col = next((c for c in ("destination_name", "name", "title") if c in catalogue.columns), None)
        if id_col and name_col:
            names = dict(zip(catalogue[id_col].astype(str), catalogue[name_col].fillna("").astype(str)))
    top = live_events.groupby(["destination_id", "event_type"]).size().unstack(fill_value=0)
    top_rows = []
    destination_totals = top.sum(axis=1).sort_values(ascending=False).head(10)
    for destination_id, total in destination_totals.items():
        row = top.loc[destination_id]
        counts = {kind: int(row.get(kind, 0)) for kind in ("like", "save", "visited", "rating", "click", "search")}
        top_rows.append({"destination_id": str(destination_id), "name": names.get(str(destination_id), str(destination_id)),
                         "total": int(total), **counts})
    account_names: dict[str, str] = {}
    try:
        with _conn() as conn:
            account_rows = conn.execute("SELECT id,username FROM admin_users").fetchall()
        account_names = {"account_" + str(row["id"]): str(row["username"]) for row in account_rows}
    except sqlite3.OperationalError:
        pass
    user_rows = []
    if not live_events.empty:
        grouped = live_events.groupby("user_id")
        for user_id, group in grouped.size().sort_values(ascending=False).head(20).items():
            user_rows.append({"user_id": str(user_id), "username": account_names.get(str(user_id), str(user_id)), "total": int(group),
                              "likes": int((live_events[live_events.user_id.eq(user_id)].event_type == "like").sum()),
                              "saves": int((live_events[live_events.user_id.eq(user_id)].event_type == "save").sum()),
                              "visited": int((live_events[live_events.user_id.eq(user_id)].event_type == "visited").sum()),
                              "ratings": int((live_events[live_events.user_id.eq(user_id)].event_type == "rating").sum())})
    return {
        "totals": {"all_events": int(len(events)), "live_events": int(len(live_events)),
                   "synthetic_events": int(events["is_synthetic"].sum()),
                   "users": int(live_events["user_id"].nunique())},
        "event_types": event_types, "top_destinations": top_rows, "users": user_rows,
        "disclosure": "Synthetic demo events and live user actions are reported separately. Only live events appear in user and destination leaderboards."
    }
