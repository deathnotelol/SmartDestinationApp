
import os
from functools import lru_cache
from typing import Optional

import numpy as np
import pandas as pd

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.database import DB_PATH, get_all_destinations

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EMBEDDINGS_PATH = os.path.join(
    BASE_DIR, "data", "processed", "destination_embeddings.npy"
)

DESTINATION_IDS_PATH = os.path.join(
    BASE_DIR, "data", "processed", "destination_ids.csv"
)

@lru_cache(maxsize=1)
def load_autoencoder_data():
    """
    Autoencoder embeddings နှင့် destination IDs များကို load လုပ်သည်။
    Embedding row နှင့် destination ID ကို တိတိကျကျ ချိတ်ဆက်ထားသည်။
    """
    if not (
        os.path.exists(EMBEDDINGS_PATH)
        and os.path.exists(DESTINATION_IDS_PATH)
    ):
        return None, None

    try:
        embeddings = np.load(EMBEDDINGS_PATH).astype(np.float32)
        ids_df = pd.read_csv(
            DESTINATION_IDS_PATH,
            dtype=str,
        )

        if "destination_id" in ids_df.columns:
            id_column = "destination_id"
        else:
            id_column = ids_df.columns[0]

        destination_ids = (
            ids_df[id_column]
            .fillna("")
            .astype(str)
            .str.strip()
            .tolist()
        )

        if len(destination_ids) != len(embeddings):
            print(
                "Warning: Embedding count and destination ID count "
                "do not match."
            )
            return None, None

        if len(set(destination_ids)) != len(destination_ids):
            print("Warning: Duplicate destination IDs found.")
            return None, None

        if not np.isfinite(embeddings).all():
            print("Warning: Embeddings contain NaN or Inf.")
            return None, None

        embedding_map = {
            destination_id: embeddings[i]
            for i, destination_id in enumerate(destination_ids)
        }

        return embedding_map, embeddings

    except Exception as exc:
        print(f"Autoencoder loading error: {exc}")
        return None, None

def build_combined_text(df: pd.DataFrame) -> pd.Series:
    """Recommendation အတွက် text fields များကို ပေါင်းစပ်သည်။"""

    cols = [
        "name",
        "category",
        "region",
        "budget",
        "season",
        "tags",
        "description",
        "hotel_name",
    ]

    for col in cols:
        if col not in df.columns:
            df[col] = ""

    return (
        (df["category"].fillna("").astype(str) + " ") * 2
        + (df["region"].fillna("").astype(str) + " ") * 2
        + df["budget"].fillna("").astype(str) + " "
        + df["season"].fillna("").astype(str) + " "
        + (df["tags"].fillna("").astype(str) + " ") * 2
        + df["name"].fillna("").astype(str) + " "
        + df["hotel_name"].fillna("").astype(str) + " "
        + df["description"].fillna("").astype(str)
    ).str.lower()

def find_query_destination(
    df: pd.DataFrame,
    keyword: str,
) -> Optional[str]:
    """
    Keyword က destination name သို့မဟုတ် destination ID
    ဖြစ်နေလျှင် သက်ဆိုင်ရာ source ID ကို ရှာပေးသည်။
    """
    if not keyword or not keyword.strip():
        return None

    query = keyword.strip().lower()

    id_col = (
        "source_destination_id"
        if "source_destination_id" in df.columns
        else "destination_id"
    )

    if id_col not in df.columns:
        return None

    ids = df[id_col].fillna("").astype(str).str.strip()

    # Destination ID ဖြင့် exact match
    exact_id = ids.str.lower() == query

    if exact_id.any():
        return ids[exact_id].iloc[0]

    # Destination name ဖြင့် exact match
    names = df["name"].fillna("").astype(str).str.strip().str.lower()
    exact_name = names == query

    if exact_name.any():
        return ids[exact_name].iloc[0] or None

    # Partial name match
    partial = names.str.contains(query, regex=False, na=False)

    if partial.any():
        matches = df.loc[partial].copy()
        matches["_name_length"] = (
            matches["name"].fillna("").astype(str).str.len()
        )

        matches = matches.sort_values("_name_length")

        result_id = str(matches.iloc[0][id_col]).strip()

        return result_id or None

    return None

def calculate_tfidf_scores(
    working: pd.DataFrame,
    query_str: str,
) -> np.ndarray:
    """TF-IDF similarity ကိုတွက်ချက်သည်။"""

    if not query_str.strip():
        return np.zeros(len(working), dtype=np.float32)

    try:
        vectorizer = TfidfVectorizer(
            stop_words="english",
            max_features=10000,
        )

        matrix = vectorizer.fit_transform(working["_corpus"])
        query_vector = vectorizer.transform([query_str])

        return cosine_similarity(
            query_vector,
            matrix,
        ).flatten()

    except ValueError:
        return np.zeros(len(working), dtype=np.float32)

def calculate_autoencoder_scores(
    working: pd.DataFrame,
    query_destination_id: str,
    embedding_map: dict,
) -> Optional[np.ndarray]:
    """
    ရွေးထားသော destination ၏ embedding နှင့်
    destination အားလုံး၏ cosine similarity ကိုတွက်သည်။
    """
    if not embedding_map:
        return None

    query_embedding = embedding_map.get(query_destination_id)

    if query_embedding is None:
        return None

    id_col = (
        "source_destination_id"
        if "source_destination_id" in working.columns
        else "destination_id"
    )

    if id_col not in working.columns:
        return None

    scores = np.zeros(len(working), dtype=np.float32)

    query_norm = np.linalg.norm(query_embedding)

    if query_norm == 0:
        return None

    for i, destination_id in enumerate(
        working[id_col].fillna("").astype(str).str.strip()
    ):
        candidate = embedding_map.get(destination_id)

        if candidate is None:
            continue

        candidate_norm = np.linalg.norm(candidate)

        if candidate_norm == 0:
            continue

        similarity = np.dot(
            query_embedding,
            candidate,
        ) / (query_norm * candidate_norm)

        scores[i] = float(np.clip(similarity, -1.0, 1.0))

    # Cosine similarity [-1, 1] ကို [0, 1] သို့ ပြောင်းသည်။
    return (scores + 1.0) / 2.0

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
    """
    Autoencoder + TF-IDF Hybrid Recommendation.

    - Destination name / ID ရွေးထားလျှင် Autoencoder similarity ကို သုံးသည်။
    - Autoencoder မရှိလျှင် TF-IDF fallback သုံးသည်။
    - Category, region, budget, season filters များကို ထိန်းထားသည်။
    """

    base_df = (
        get_all_destinations(db_path)
        if df is None
        else df.copy()
    )

    if base_df.empty:
        return base_df

    working = base_df.copy().reset_index(drop=True)

    # Required legacy fields
    required_defaults = {
        "name": "",
        "category": "",
        "region": "",
        "budget": "",
        "season": "",
        "tags": "",
        "description": "",
        "hotel_name": "",
        "rating": 4.5,
        "est_cost_mmk": 75000,
        "recommended_days": 2,
    }

    for col, default in required_defaults.items():
        if col not in working.columns:
            working[col] = default

    working["rating"] = pd.to_numeric(
        working["rating"], errors="coerce"
    ).fillna(4.5)

    working["est_cost_mmk"] = pd.to_numeric(
        working["est_cost_mmk"], errors="coerce"
    ).fillna(75000)

    working["recommended_days"] = pd.to_numeric(
        working["recommended_days"], errors="coerce"
    ).fillna(2).astype(int)

    working["_corpus"] = build_combined_text(working)

    # Build user query from filters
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

    # 1. TF-IDF scores
    tfidf_scores = calculate_tfidf_scores(
        working,
        query_str,
    )

    # Default: TF-IDF only
    similarity_scores = tfidf_scores.copy()
    recommendation_method = "TF-IDF"

    # 2. Load Autoencoder embeddings
    embedding_map, _ = load_autoencoder_data()

    # 3. Find selected destination from keyword
    query_destination_id = find_query_destination(
        working,
        keyword,
    )

    # 4. Autoencoder similarity
    if query_destination_id and embedding_map:
        autoencoder_scores = calculate_autoencoder_scores(
            working,
            query_destination_id,
            embedding_map,
        )

        if autoencoder_scores is not None:
            # Hybrid: 80% Autoencoder + 20% TF-IDF
            similarity_scores = (
                0.80 * autoencoder_scores
                + 0.20 * tfidf_scores
            )

            recommendation_method = "Autoencoder + TF-IDF"

            id_col = (
                "source_destination_id"
                if "source_destination_id" in working.columns
                else "destination_id"
            )

            working["_is_query_destination"] = (
                working[id_col]
                .fillna("")
                .astype(str)
                .str.strip()
                == query_destination_id
            )

    working["similarity_score"] = similarity_scores
    working["recommendation_method"] = recommendation_method

    # Metadata bonuses
    cat_bonus = (
        (
            working["category"].astype(str).str.lower()
            == category.lower()
        ).astype(float) * 0.25
        if category and category != "All"
        else 0.0
    )

    reg_bonus = (
        (
            working["region"].astype(str).str.lower()
            == region.lower()
        ).astype(float) * 0.25
        if region and region != "All"
        else 0.0
    )

    bud_bonus = (
        (
            working["budget"].astype(str).str.lower()
            == budget.lower()
        ).astype(float) * 0.10
        if budget and budget != "All"
        else 0.0
    )

    sea_bonus = (
        (
            (
                working["season"].astype(str).str.lower()
                == season.lower()
            )
            |
            (
                working["season"].astype(str).str.lower()
                == "all"
            )
        ).astype(float) * 0.10
        if season and season != "All"
        else 0.0
    )

    rating_bonus = (working["rating"] / 5.0) * 0.15

    working["match_score"] = (
        working["similarity_score"]
        + cat_bonus
        + reg_bonus
        + bud_bonus
        + sea_bonus
        + rating_bonus
    )

    # Don't recommend the selected destination itself.
    if "_is_query_destination" in working.columns:
        working = working[
            ~working["_is_query_destination"]
        ].copy()

        working.drop(
            columns=["_is_query_destination"],
            inplace=True,
        )

    ranked = working.sort_values(
        by=["match_score", "rating"],
        ascending=[False, False],
    )

    ranked = ranked.drop(
        columns=["_corpus"],
        errors="ignore",
    )

    if top_n is not None and top_n > 0:
        ranked = ranked.head(top_n)

    return ranked.reset_index(drop=True)