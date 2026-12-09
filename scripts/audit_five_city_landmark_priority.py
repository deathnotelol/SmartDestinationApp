#!/usr/bin/env python3
"""Validate five-city prominence metadata and its model-training coverage."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/myanmar_1000_tourist_destinations_enriched.csv"
LANDMARKS = ROOT / "data/geography/landmark_master_catalogue.csv"
REPORT = ROOT / "reports/five_city_landmark_priority_audit.json"


def main() -> None:
    df = pd.read_csv(DATA, dtype=str).fillna("")
    lm = pd.read_csv(LANDMARKS, dtype=str).fillna("")
    required = {"destination_id", "prominence_rank", "prominence_score",
                "prominence_tier", "prominence_scope", "popularity_level"}
    missing = sorted(required - set(df.columns))
    if missing:
        raise SystemExit(f"Missing prominence columns: {missing}")
    if len(df) < 1000 or df["destination_id"].duplicated().any():
        raise SystemExit("Catalogue size or destination ID uniqueness check failed")
    ranked = df[df["prominence_rank"].str.strip().ne("")].copy()
    ranked["prominence_rank_num"] = pd.to_numeric(ranked["prominence_rank"], errors="coerce")
    ranked["prominence_score_num"] = pd.to_numeric(ranked["prominence_score"], errors="coerce")
    if ranked[["prominence_rank_num", "prominence_score_num"]].isna().any().any():
        raise SystemExit("Invalid numeric prominence rank/score")
    if not ranked["prominence_score_num"].between(0, 1).all():
        raise SystemExit("Prominence scores must be between 0 and 1")
    if ranked.duplicated(["prominence_scope", "prominence_rank"]).any():
        raise SystemExit("Duplicate rank within prominence scope")
    if set(ranked["destination_id"]) != set(lm["destination_id"]):
        raise SystemExit("Main catalogue and landmark master IDs do not match")
    expected = {
        "Yangon": ["MM001", "MM002", "MM004", "MM003", "MM109"],
        "Mandalay catchment": ["MM028", "MM029", "MM030", "MM031", "MM032"],
        "Bagan": ["MM019", "MM020", "MM021", "MM022", "MM023"],
        "Naypyidaw": ["MM076", "MM1004", "MM077", "MM079", "MM078"],
        "Taunggyi catchment": ["MM197", "MM053", "MM355"],
    }
    for scope, ids in expected.items():
        subset = ranked[ranked["prominence_scope"].eq(scope)].sort_values("prominence_rank_num")
        if subset["destination_id"].tolist()[:len(ids)] != ids:
            raise SystemExit(f"Unexpected top prominence order for {scope}")
    top_five = ranked[ranked["prominence_rank_num"].le(5)]
    if not top_five["popularity_level"].str.casefold().eq("high").all():
        raise SystemExit("Top-five landmarks must have High popularity")
    report = {
        "catalogue_records": int(len(df)),
        "unique_destination_ids": int(df["destination_id"].nunique()),
        "ranked_landmarks": int(len(ranked)),
        "ranked_landmarks_by_scope": ranked.groupby("prominence_scope")["destination_id"].count().to_dict(),
        "top_landmark_ids_by_scope": {
            scope: ranked[ranked["prominence_scope"].eq(scope)].sort_values("prominence_rank_num")
            ["destination_id"].head(5).tolist()
            for scope in expected
        },
        "top_five_marked_high_popularity": int(len(top_five)),
        "model_features": ["prominence_rank", "prominence_score", "prominence_tier", "prominence_scope"],
        "ranking_prior_source": "data/geography/landmark_master_catalogue.csv",
        "rank_semantics": "Project editorial order based on official-source destination coverage; not an official published rank.",
        "validation": "PASS",
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("FIVE-CITY LANDMARK PRIORITY AUDIT: PASS")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
