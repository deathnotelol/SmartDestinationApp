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
    """Blend the production catalogue rank with a user's explicit content preferences.

    This is transparent profile-based reranking, not collaborative filtering or NCF.
    """
    import re

    events = user_events(user_id)
    if df is None or df.empty:
        return df, {"user_id": user_id, "event_count": len(events), "mode": "empty"}

    result = df.copy().reset_index(drop=True)

    def row_keys(frame: pd.DataFrame) -> pd.Series:
        keys = pd.Series("", index=frame.index, dtype="object")
        for column in ("source_destination_id", "destination_id", "id"):
            if column in frame.columns:
                values = frame[column].fillna("").astype(str).str.strip()
                keys = keys.where(keys.ne(""), values)
        return keys

    keys = row_keys(result)
    if keys.eq("").all():
        return result.head(limit), {
            "user_id": user_id, "event_count": int(len(events)),
            "mode": "catalogue_id_missing",
        }

    # Preserve the existing hybrid AI ranking as the baseline instead of
    # sorting an unranked database table with arbitrary row order.
    baseline_order: dict[str, int] = {}
    try:
        from src.recommender import rank_destinations

        baseline = rank_destinations(
            df=result.copy(),
            keyword="popular famous highly rated tourist destinations in Myanmar",
            top_n=len(result),
        )
        if baseline is not None and not baseline.empty:
            baseline_keys = row_keys(baseline.reset_index(drop=True))
            baseline_order = {
                key: rank for rank, key in enumerate(baseline_keys.tolist())
                if key and key not in baseline_order
            }
    except Exception:
        baseline_order = {}

    if not baseline_order:
        rating = pd.to_numeric(
            result.get("user_rating", result.get("rating", pd.Series(0, index=result.index))),
            errors="coerce",
        ).fillna(0).clip(0, 5)
        popularity = result.get(
            "popularity_level", pd.Series("", index=result.index)
        ).fillna("").astype(str).str.casefold().map({
            "very high": 4, "very popular": 4, "high": 3,
            "popular": 3, "medium": 2, "moderate": 2, "low": 1,
        }).fillna(0)
        fallback_order = (rating * 0.7 + popularity * 0.3).sort_values(
            ascending=False, kind="stable"
        ).index.tolist()
        baseline_order = {
            str(keys.iloc[index]): rank
            for rank, index in enumerate(fallback_order)
            if str(keys.iloc[index])
        }

    total_rows = max(1, len(result))
    result["_baseline_score"] = keys.map(
        lambda key: 1.0 - (baseline_order.get(str(key), total_rows) / total_rows)
    ).astype(float)

    # Events may refer to either the source CSV ID or the internal SQLite ID.
    alias_to_index: dict[str, int] = {}
    for index, row in result.iterrows():
        for column in ("source_destination_id", "destination_id", "id"):
            value = str(row.get(column, "") or "").strip()
            if value:
                alias_to_index[value] = index

    event_weights = {
        "search": 0.15, "click": 0.35, "like": 3.5, "save": 4.0,
        "visited": 1.25, "itinerary_add": 3.0, "dismiss": -3.5,
    }
    row_event_scores = pd.Series(0.0, index=result.index)
    positive_seed_weights: dict[int, float] = {}
    negative_seed_weights: dict[int, float] = {}
    event_type_counts: dict[str, int] = {}
    if not events.empty:
        for event in events.to_dict("records"):
            kind = str(event.get("event_type", "")).strip().lower()
            event_type_counts[kind] = event_type_counts.get(kind, 0) + 1
            weight = event_weights.get(kind, 0.0)
            if kind == "rating":
                try:
                    weight = (float(event.get("rating", 3.0)) - 3.0) * 1.5
                except (TypeError, ValueError):
                    weight = 0.0
            event_id = str(event.get("destination_id", "") or "").strip()
            index = alias_to_index.get(event_id)
            if index is None or not weight:
                continue
            row_event_scores.loc[index] += weight
            if weight > 0:
                positive_seed_weights[index] = positive_seed_weights.get(index, 0.0) + weight
            else:
                negative_seed_weights[index] = negative_seed_weights.get(index, 0.0) + abs(weight)

    positive_total = sum(positive_seed_weights.values())
    negative_total = sum(negative_seed_weights.values())

    # Learn explicit field preferences. Category and region carry the strongest
    # signal; travel style, activities and landscape refine the matches.
    preference_fields = {
        "category": 1.25,
        "state_region": 1.10,
        "region": 1.10,
        "travel_style_tags": 1.20,
        "activity_tags": 0.95,
        "landscape_type": 0.85,
        "attraction_type": 0.75,
        "experience_profile": 0.60,
    }
    field_preferences: dict[str, dict[str, float]] = {}
    def split_tokens(value: Any) -> list[str]:
        if value is None or pd.isna(value):
            return []
        return [
            token.strip().casefold()
            for token in re.split(r"[;,|]", str(value))
            if token.strip()
        ]

    for field in preference_fields:
        if field not in result.columns:
            continue
        counts: dict[str, float] = {}
        for index, seed_weight in positive_seed_weights.items():
            for token in set(split_tokens(result.at[index, field])):
                counts[token] = counts.get(token, 0.0) + seed_weight
        if counts and positive_total:
            field_preferences[field] = {
                token: min(1.0, value / positive_total)
                for token, value in counts.items()
            }

    categorical_scores = pd.Series(0.0, index=result.index)
    categorical_weight_total = sum(
        preference_fields[field] for field in field_preferences
    )
    if categorical_weight_total:
        for field, preferences in field_preferences.items():
            weight = preference_fields[field]
            matches = result[field].map(
                lambda value: min(
                    1.0,
                    sum(preferences.get(token, 0.0) for token in set(split_tokens(value))),
                )
            )
            categorical_scores += matches * weight
        categorical_scores /= categorical_weight_total

    # TF-IDF profile centroid compares the user's positive history with all
    # catalogue descriptions/tags, so similar destinations can rise even when
    # the user has never interacted with them.
    content_scores = pd.Series(0.0, index=result.index)
    negative_content_scores = pd.Series(0.0, index=result.index)
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
        from scipy.sparse import csr_matrix

        text_fields = (
            "destination_name", "name", "category", "attraction_type",
            "state_region", "region", "landscape_type", "travel_style_tags",
            "activity_tags", "description", "experience_profile",
            "activity_details", "visitor_fit", "recommendation_text",
        )
        available = [field for field in text_fields if field in result.columns]
        documents = result[available].fillna("").astype(str).agg(" ".join, axis=1)
        vectorizer = TfidfVectorizer(
            lowercase=True, ngram_range=(1, 2), max_features=12000,
            min_df=1, stop_words="english", sublinear_tf=True,
        )
        matrix = vectorizer.fit_transform(documents.tolist())
        if positive_seed_weights:
            indices = list(positive_seed_weights)
            weights = pd.Series(
                [positive_seed_weights[index] for index in indices], dtype=float
            ).to_numpy()
            centroid = csr_matrix(weights.reshape(1, -1)) @ matrix[indices]
            content_scores = pd.Series(
                cosine_similarity(matrix, centroid).ravel(), index=result.index
            )
        if negative_seed_weights:
            indices = list(negative_seed_weights)
            weights = pd.Series(
                [negative_seed_weights[index] for index in indices], dtype=float
            ).to_numpy()
            centroid = csr_matrix(weights.reshape(1, -1)) @ matrix[indices]
            negative_content_scores = pd.Series(
                cosine_similarity(matrix, centroid).ravel(), index=result.index
            )
    except Exception:
        # Categorical profile scoring remains available if optional text tooling fails.
        pass

    max_direct = max(1.0, float(row_event_scores.clip(lower=0).max()))
    direct_scores = row_event_scores.clip(lower=0) / max_direct
    negative_direct_scores = (-row_event_scores.clip(upper=0)) / max(
        1.0, float((-row_event_scores.clip(upper=0)).max())
    )

    has_profile = bool(positive_seed_weights or negative_seed_weights)
    if has_profile:
        # Keep the established AI ranking as a small stabilising prior while
        # making actual user preferences the dominant ranking signal.
        result["_personal_score"] = (
            0.10 * result["_baseline_score"]
            + 0.40 * content_scores
            + 0.38 * categorical_scores
            + 0.12 * direct_scores
            - 0.18 * negative_content_scores
            - 0.16 * negative_direct_scores
        )
        result["_personal_score"] = result["_personal_score"].clip(lower=0)
    else:
        result["_personal_score"] = result["_baseline_score"]

    result["personalization_score"] = (
        result["_personal_score"].rank(method="min", ascending=True, pct=True) * 100
    ).round(1)
    result["personalization_reasons"] = ""
    for index in result.index:
        reasons = []
        if positive_seed_weights:
            for field in ("category", "state_region", "travel_style_tags", "activity_tags"):
                if field not in result.columns or field not in field_preferences:
                    continue
                matched = [
                    token for token in set(split_tokens(result.at[index, field]))
                    if field_preferences[field].get(token, 0.0) > 0
                ]
                if matched:
                    reasons.append(field.replace("_", " ") + ": " + ", ".join(sorted(matched)[:2]))
        if direct_scores.loc[index] > 0:
            reasons.append("direct interaction")
        result.at[index, "personalization_reasons"] = "; ".join(reasons[:3])

    result = result.sort_values(
        ["_personal_score", "_baseline_score"],
        ascending=[False, False],
        kind="stable",
    )
    top_preferences: dict[str, list[str]] = {}
    for field in ("category", "state_region", "travel_style_tags", "activity_tags"):
        if field in field_preferences:
            top_preferences[field] = [
                token for token, _ in sorted(
                    field_preferences[field].items(),
                    key=lambda item: item[1],
                    reverse=True,
                )[:5]
            ]

    top_seed_ids = [
        str(keys.iloc[index]) for index, _ in sorted(
            positive_seed_weights.items(), key=lambda item: item[1], reverse=True
        )[:5]
    ]
    profile = {
        "user_id": user_id,
        "event_count": int(len(events)),
        "live_event_count": int(len(events)),
        "synthetic_event_count": 0,
        "event_types": event_type_counts,
        "mode": "content_profile_reranking" if has_profile else "baseline_no_interactions",
        "positive_seed_count": int(len(positive_seed_weights)),
        "negative_seed_count": int(len(negative_seed_weights)),
        "top_seed_destination_ids": top_seed_ids,
        "top_preferences": top_preferences,
        "ranking_weights": {
            "baseline_ai": 0.10, "content_similarity": 0.40,
            "category_region_and_style": 0.38, "direct_interaction": 0.12,
        },
        "note": (
            "User-specific content reranking: baseline AI ranking + TF-IDF similarity + "
            "category/region/travel-style preferences + direct interaction signals. "
            "This is not trained collaborative filtering or NCF."
            if has_profile else
            "No interaction history yet; showing the existing baseline AI ranking."
        ),
    }
    return result.drop(
        columns=["_personal_score", "_baseline_score"], errors="ignore"
    ).head(limit), profile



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
