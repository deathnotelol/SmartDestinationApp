from typing import Optional
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.database import DB_PATH, get_all_destinations


def build_combined_text(df: pd.DataFrame) -> pd.Series:
    """Recommendation feature အတွက် text field များကို ပေါင်းစပ်သည်။"""
    cols = ["name", "category", "region", "budget", "season", "tags", "description", "hotel_name"]
    for c in cols:
        if c not in df.columns:
            df[c] = ""
    return (
        (df["category"].fillna("").astype(str) + " ") * 2
        + (df["region"].fillna("").astype(str) + " ") * 2
        + (df["budget"].fillna("").astype(str) + " ")
        + (df["season"].fillna("").astype(str) + " ")
        + (df["tags"].fillna("").astype(str) + " ") * 2
        + df["name"].fillna("").astype(str) + " "
        + df["hotel_name"].fillna("").astype(str) + " "
        + df["description"].fillna("").astype(str)
    ).str.lower()


def rank_destinations(
    df: Optional[pd.DataFrame] = None,
    category: str = "All",
    region: str = "All",
    budget: str = "All",
    season: str = "All",
    keyword: str = "",
    top_n: Optional[int] = None,
    db_path: str = DB_PATH,
) -> pd.DataFrame:
    """TF-IDF + Cosine Similarity ဖြင့် destinations များကို rank ခွဲသည်။"""
    base_df = get_all_destinations(db_path) if df is None else df.copy()
    if base_df.empty:
        return base_df

    working = base_df.copy().reset_index(drop=True)
    working["rating"] = pd.to_numeric(working.get("rating", 4.5), errors="coerce").fillna(4.5)
    working["est_cost_mmk"] = pd.to_numeric(working.get("est_cost_mmk", 75000), errors="coerce").fillna(75000)
    working["recommended_days"] = pd.to_numeric(working.get("recommended_days", 2), errors="coerce").fillna(2).astype(int)

    working["_corpus"] = build_combined_text(working)

    query_parts = []
    if category and category != "All":
        query_parts.extend([category] * 2)
    if region and region != "All":
        query_parts.extend([region] * 2)
    if budget and budget != "All":
        query_parts.append(budget)
    if season and season != "All":
        query_parts.append(season)
    if keyword and keyword.strip():
        query_parts.extend([keyword.strip()] * 2)

    query_str = " ".join(query_parts).lower().strip()

    if query_str and len(working) > 0:
        vectorizer = TfidfVectorizer(stop_words="english")
        tfidf_matrix = vectorizer.fit_transform(working["_corpus"])
        query_vec = vectorizer.transform([query_str])
        sim_scores = cosine_similarity(query_vec, tfidf_matrix).flatten()
    else:
        sim_scores = [0.5] * len(working)

    working["similarity_score"] = sim_scores

    cat_bonus = (
        (working["category"].astype(str).str.lower() == category.lower()).astype(float) * 0.25
        if category and category != "All"
        else 0.0
    )
    reg_bonus = (
        (working["region"].astype(str).str.lower() == region.lower()).astype(float) * 0.25
        if region and region != "All"
        else 0.0
    )
    bud_bonus = (
        (working["budget"].astype(str).str.lower() == budget.lower()).astype(float) * 0.10
        if budget and budget != "All"
        else 0.0
    )
    sea_bonus = (
        (
            (working["season"].astype(str).str.lower() == season.lower())
            | (working["season"].astype(str).str.lower() == "all")
        ).astype(float)
        * 0.10
        if season and season != "All"
        else 0.0
    )
    rating_bonus = (working["rating"] / 5.0) * 0.15

    working["match_score"] = (
        working["similarity_score"] + cat_bonus + reg_bonus + bud_bonus + sea_bonus + rating_bonus
    )

    ranked = working.sort_values(by=["match_score", "rating"], ascending=[False, False]).drop(columns=["_corpus"])
    if top_n is not None and top_n > 0:
        ranked = ranked.head(top_n)
    return ranked.reset_index(drop=True)