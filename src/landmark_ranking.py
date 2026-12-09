"""Explainable prominence prior for source-listed landmarks in five pilot destinations.

The rank is a project editorial order based on official tourism/UNESCO destination
coverage, not an official government ranking. Nearby attractions are kept in a
separate catchment scope and should not be mistaken for city-centre attractions.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE_PATH = ROOT / "data" / "geography" / "landmark_master_catalogue.csv"


@lru_cache(maxsize=1)
def load_landmark_priority_map() -> dict[str, float]:
    if not CATALOGUE_PATH.exists():
        return {}
    try:
        frame = pd.read_csv(CATALOGUE_PATH, dtype=str).fillna("")
    except Exception as exc:
        print(f"Landmark catalogue unavailable; ranking without landmark prior: {exc}")
        return {}
    required = {"destination_id", "prominence_score", "ranking_eligibility"}
    if not required.issubset(frame.columns):
        return {}
    frame = frame[
        frame["ranking_eligibility"].eq("official_source_prior")
        & frame["destination_id"].str.strip().ne("")
    ]
    result: dict[str, float] = {}
    for _, row in frame.iterrows():
        try:
            score = float(row["prominence_score"])
        except (TypeError, ValueError):
            continue
        if 0.0 < score <= 1.0:
            result[str(row["destination_id"]).strip()] = score
    return result


def apply_landmark_priority(
    results: pd.DataFrame,
    *,
    famous_intent: bool = False,
    limit: int | None = None,
) -> pd.DataFrame:
    """Promote source-listed landmarks, with a stronger prior for famous-place queries."""
    if results is None or results.empty:
        return results
    id_column = (
        "source_destination_id"
        if "source_destination_id" in results.columns
        else "destination_id"
    )
    if id_column not in results.columns or "match_score" not in results.columns:
        return results.head(limit).copy() if limit else results.copy()

    priority_map = load_landmark_priority_map()
    working = results.copy()
    ids = working[id_column].fillna("").astype(str).str.strip()
    # Famous-place intent should surface nationally/city-recognized landmarks
    # before ordinary catalogue entries; other queries retain a smaller nudge.
    scale = 0.85 if famous_intent else 0.18
    working["landmark_priority_bonus"] = (
        ids.map(priority_map).fillna(0.0).astype(float) * scale
    )
    working["match_score"] = (
        pd.to_numeric(working["match_score"], errors="coerce").fillna(0.0)
        + working["landmark_priority_bonus"]
    )
    sort_columns = ["match_score"]
    ascending = [False]
    if "rating" in working.columns:
        sort_columns.append("rating")
        ascending.append(False)
    working = working.sort_values(sort_columns, ascending=ascending, na_position="last")
    return working.head(limit).reset_index(drop=True) if limit else working.reset_index(drop=True)
