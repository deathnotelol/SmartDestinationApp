import hashlib
import os
import re
import time
from collections import OrderedDict
from functools import lru_cache
from typing import Optional

import numpy as np
import pandas as pd

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.database import DB_PATH, get_all_destinations
from src.runtime_embeddings import build_runtime_embedding_map


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EMBEDDINGS_PATH = os.path.join(
    BASE_DIR, "data", "processed", "destination_embeddings.npy"
)

DESTINATION_IDS_PATH = os.path.join(
    BASE_DIR, "data", "processed", "destination_ids.csv"
)

SEMANTIC_CACHE_PATH = os.path.join(
    BASE_DIR, "data", "processed", "semantic_destination_embeddings.npz"
)


def _semantic_corpus_fingerprint(corpus: tuple) -> str:
    payload = "\\0".join(corpus).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _semantic_model_name() -> str:
    return os.getenv(
        "SMARTDESTINATION_SEMANTIC_MODEL",
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    )


def _profile_log(stage: str, started_at: float) -> None:
    """Print optional performance timings when profiling is enabled."""
    if os.getenv("SMARTDESTINATION_PROFILE", "0").strip().lower() in {
        "1", "true", "yes", "on"
    }:
        elapsed = time.perf_counter() - started_at
        print(f"[Recommendation timing] {stage}: {elapsed:.3f}s", flush=True)


# ---------------------------------------------------------
# DATA LOADING
# ---------------------------------------------------------

@lru_cache(maxsize=1)
def load_autoencoder_data(db_path: str = DB_PATH):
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

        if ids_df.empty or embeddings.ndim != 2:
            print("Warning: Invalid embedding or destination ID data.")
            return None, None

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

        if any(not value for value in destination_ids):
            print("Warning: Empty destination IDs found.")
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

        # Admin-created catalogue rows are embedded at inference time with the
        # frozen training preprocessor and the existing encoder. The trained
        # model and its original embedding artifact are never refitted here.
        try:
            catalogue = get_all_destinations(db_path)
            runtime_embeddings = build_runtime_embedding_map(
                catalogue,
                base_destination_ids=set(embedding_map),
            )
            embedding_map.update(runtime_embeddings)
            if runtime_embeddings:
                print(
                    "Runtime Autoencoder embeddings available for "
                    f"{len(runtime_embeddings)} additional destinations.",
                    flush=True,
                )
        except Exception as exc:
            # Keep catalogue search and the original trained embeddings
            # available if optional runtime inference cannot run.
            print(f"Runtime destination embedding fallback: {exc}", flush=True)

        return embedding_map, embeddings

    except Exception as exc:
        print(f"Autoencoder loading error: {exc}")
        return None, None


# ---------------------------------------------------------
# DATA NORMALIZATION HELPERS
# ---------------------------------------------------------

def _clean_text_series(series: pd.Series) -> pd.Series:
    """NaN/None စသည့် တန်ဖိုးများကို empty string အဖြစ် ပြောင်းသည်."""
    result = series.fillna("").astype(str).str.strip()

    invalid_values = {"nan", "none", "null", "n/a"}
    result = result.mask(
        result.str.lower().isin(invalid_values),
        "",
    )

    return result


def _first_available_column(
    df: pd.DataFrame,
    column_names: list,
) -> pd.Series:
    """
    ပေးထားသော column များထဲမှ ပထမဆုံး non-empty value ကို ယူသည်။
    Database legacy field နှင့် CSV field နှစ်မျိုးလုံးကို ထောက်ပံ့သည်။
    """
    result = pd.Series("", index=df.index, dtype="object")

    for column in column_names:
        if column not in df.columns:
            continue

        values = _clean_text_series(df[column])
        result = result.where(result.astype(str).str.strip() != "", values)

    return result


def _normalize_destination_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Database နှင့် CSV column အမည်ကွဲပြားမှုများကို ညှိပေးသည်."""
    working = df.copy()

    aliases = {
        "name": ["name", "destination_name"],
        "region": ["region", "state_region"],
        "category": ["category"],
        "budget": ["budget", "budget_level"],
        "season": ["season", "best_season"],
        "rating": ["rating", "user_rating"],
        "tags": ["tags", "activity_tags", "travel_style_tags"],
        "description": ["description"],
        "attraction_type": ["attraction_type"],
        "landscape_type": ["landscape_type"],
        "activity_tags": ["activity_tags"],
        "travel_style_tags": ["travel_style_tags"],
        "hotel_name": ["hotel_name"],
        "estimated_cost_tier": ["estimated_cost_tier"],
        "family_friendly_estimate": ["family_friendly_estimate"],
        "ideal_months": ["ideal_months"],
        "indoor_outdoor": ["indoor_outdoor"],
        "mobility_accessibility": ["mobility_accessibility"],
        "popularity_level": ["popularity_level"],
        "transport_options": ["transport_options"],
        "photo_opportunities": ["photo_opportunities"],
        "experience_profile": ["experience_profile"],
        "activity_details": ["activity_details"],
        "visitor_fit": ["visitor_fit"],
        "planning_guidance": ["planning_guidance"],
        "recommendation_text": ["recommendation_text"],
    }

    for target, source_columns in aliases.items():
        values = _first_available_column(working, source_columns)

        if target not in working.columns:
            working[target] = values
        else:
            current = _clean_text_series(working[target])
            working[target] = current.where(current != "", values)

    return working


# ---------------------------------------------------------
# TEXT FEATURES FOR TF-IDF
# ---------------------------------------------------------

def _combined_text_from_normalized(working: pd.DataFrame) -> pd.Series:
    """Build the weighted TF-IDF text from an already-normalized frame."""
    category = _clean_text_series(working["category"])
    attraction = _clean_text_series(working["attraction_type"])
    landscape = _clean_text_series(working["landscape_type"])
    region = _clean_text_series(working["region"])
    budget = _clean_text_series(working["budget"])
    season = _clean_text_series(working["season"])
    activities = _clean_text_series(working["activity_tags"])
    travel_style = _clean_text_series(working["travel_style_tags"])
    family_friendly = _clean_text_series(working["family_friendly_estimate"])
    tags = _clean_text_series(working["tags"])
    name = _clean_text_series(working["name"])
    description = _clean_text_series(working["description"])
    hotel_name = _clean_text_series(working["hotel_name"])
    ideal_months = _clean_text_series(working["ideal_months"])
    indoor_outdoor = _clean_text_series(working["indoor_outdoor"])
    accessibility = _clean_text_series(working["mobility_accessibility"])
    popularity = _clean_text_series(working["popularity_level"])
    transport = _clean_text_series(working["transport_options"])
    photo_opportunities = _clean_text_series(working["photo_opportunities"])
    experience_profile = _clean_text_series(working["experience_profile"])
    activity_details = _clean_text_series(working["activity_details"])
    visitor_fit = _clean_text_series(working["visitor_fit"])
    planning_guidance = _clean_text_series(working["planning_guidance"])
    recommendation_text = _clean_text_series(working["recommendation_text"])

    combined_activities = (
        activities + " " + travel_style + " " + tags
    ).str.strip()

    return (
        (category + " ") * 3
        + (attraction + " ") * 3
        + (landscape + " ") * 3
        + (combined_activities + " ") * 2
        + (family_friendly + " ") * 2
        + (region + " ") * 2
        + (indoor_outdoor + " ") * 2
        + accessibility + " "
        + popularity + " "
        + transport + " "
        + photo_opportunities + " "
        + (experience_profile + " ") * 2
        + (activity_details + " ") * 2
        + (visitor_fit + " ") * 2
        + planning_guidance + " "
        + recommendation_text + " "
        + budget + " "
        + season + " "
        + ideal_months + " "
        + name + " "
        + hotel_name + " "
        + description
    ).str.lower().str.strip()


def build_combined_text(df: pd.DataFrame) -> pd.Series:
    """Normalize a destination frame and build its weighted TF-IDF corpus."""
    return _combined_text_from_normalized(
        _normalize_destination_columns(df)
    )


# Prepared catalogues are content-addressed: a changed destination, filter,
# category or any other column produces a new fingerprint, so stale rows are
# never served after an admin/database update. Only catalogue-derived data is
# cached here; user-specific ranking is always recomputed per request.
_PREPARED_CATALOGUE_CACHE: "OrderedDict[str, pd.DataFrame]" = OrderedDict()
_PREPARED_CATALOGUE_CACHE_MAX = 8


def _frame_fingerprint(df: pd.DataFrame) -> str:
    """Return a stable fingerprint for the destination frame contents."""
    try:
        hashed = pd.util.hash_pandas_object(df, index=False, categorize=False)
    except Exception:
        hashed = pd.util.hash_pandas_object(
            df.astype(str), index=False, categorize=False
        )
    payload = hashed.to_numpy(dtype="uint64", copy=False).tobytes()
    return (
        f"{len(df)}:"
        + hashlib.blake2b(payload, digest_size=16).hexdigest()
    )


def prepare_catalogue(df: pd.DataFrame) -> pd.DataFrame:
    """Return a normalized catalogue with its cached ``_corpus`` column."""
    if df is None:
        return df

    fingerprint = _frame_fingerprint(df)
    cached = _PREPARED_CATALOGUE_CACHE.get(fingerprint)
    if cached is not None:
        _PREPARED_CATALOGUE_CACHE.move_to_end(fingerprint)
        return cached.copy()

    prepared = _normalize_destination_columns(df).reset_index(drop=True)
    prepared["_corpus"] = _combined_text_from_normalized(prepared)

    _PREPARED_CATALOGUE_CACHE[fingerprint] = prepared.copy()
    while len(_PREPARED_CATALOGUE_CACHE) > _PREPARED_CATALOGUE_CACHE_MAX:
        _PREPARED_CATALOGUE_CACHE.popitem(last=False)
    return prepared


def clear_recommendation_caches() -> None:
    """Drop catalogue, vectorizer and semantic caches after a data change.

    Content-derived keys already prevent stale reuse when the data changes.
    This explicit hook lets admin catalogue updates release memory and refresh
    every optional model cache immediately.
    """
    _PREPARED_CATALOGUE_CACHE.clear()
    _build_tfidf_index.cache_clear()
    _encode_semantic_corpus.cache_clear()
    load_autoencoder_data.cache_clear()


# ---------------------------------------------------------
# DESTINATION LOOKUP
# ---------------------------------------------------------
# မြန်မာအမည် -> Database ထဲရှိ English Destination Name
DESTINATION_ALIASES = {
    "အင်းလေးကန်": "Inle Lake",
    "အင်းလေး": "Inle Lake",
    "အင်းလေးရေကန်": "Inle Lake",
}

def _canonical_destination_query(keyword: str) -> str:
    """မြန်မာ Destination alias ကို English canonical name သို့ ပြောင်းသည်။"""
    if not keyword:
        return ""

    query = str(keyword).strip()
    query_lower = query.lower()

    # Alias အရှည်ဆုံးကို အရင်စစ်သည်။
    for alias in sorted(DESTINATION_ALIASES, key=len, reverse=True):
        if alias.lower() in query_lower:
            return DESTINATION_ALIASES[alias]

    return query

def find_query_destination(
    df: pd.DataFrame,
    keyword: str,
) -> Optional[str]:
    """
    Destination name, Myanmar alias သို့မဟုတ် destination ID
    ကို အသုံးပြုပြီး သက်ဆိုင်ရာ source ID ကို ရှာသည်။
    """
    if not keyword or not str(keyword).strip():
        return None

    working = _normalize_destination_columns(df)

    # မြန်မာ alias ကို English name သို့ ပြောင်းသည်။
    query = _canonical_destination_query(keyword).lower().strip()

    id_col = (
        "source_destination_id"
        if "source_destination_id" in working.columns
        else "destination_id"
    )

    if id_col not in working.columns or "name" not in working.columns:
        return None

    ids = _clean_text_series(working[id_col])

    # Destination ID အတိအကျ
    exact_id = ids.str.lower() == query
    if exact_id.any():
        return ids[exact_id].iloc[0]

    names = _clean_text_series(working["name"]).str.lower()

    # English Destination Name အတိအကျ
    exact_name = names == query
    if exact_name.any():
        result_id = ids[exact_name].iloc[0]
        return result_id or None

    # Partial name match
    partial = names.str.contains(query, regex=False, na=False)

    if partial.any():
        matches = working.loc[partial].copy()
        matches["_name_length"] = (
            _clean_text_series(matches["name"]).str.len()
        )

        matches = matches.sort_values("_name_length")
        result_id = str(matches.iloc[0][id_col]).strip()

        return result_id or None

    return None

# ---------------------------------------------------------
# SIMILARITY CALCULATIONS
# ---------------------------------------------------------

@lru_cache(maxsize=8)
def _build_tfidf_index(corpus: tuple):
    """Cache the fitted TF-IDF vectorizer and sparse catalogue matrix."""
    vectorizer = TfidfVectorizer(
        stop_words="english",
        max_features=15000,
        ngram_range=(1, 2),
        sublinear_tf=True,
    )
    matrix = vectorizer.fit_transform(list(corpus))
    return vectorizer, matrix


def calculate_tfidf_scores(
    working: pd.DataFrame,
    query_str: str,
) -> np.ndarray:
    """TF-IDF cosine similarity with a cached catalogue index."""
    if not query_str or not query_str.strip():
        return np.zeros(len(working), dtype=np.float32)

    try:
        corpus = tuple(_clean_text_series(working["_corpus"]).tolist())
        vectorizer, matrix = _build_tfidf_index(corpus)
        query_vector = vectorizer.transform([query_str])

        if query_vector.nnz == 0:
            return np.zeros(len(working), dtype=np.float32)

        return cosine_similarity(
            query_vector,
            matrix,
        ).flatten().astype(np.float32)

    except ValueError:
        return np.zeros(len(working), dtype=np.float32)


@lru_cache(maxsize=1)
def _load_semantic_model():
    """
    Load a multilingual Sentence Transformer only when the optional package
    is installed. The app remains fully usable with TF-IDF if unavailable.
    """
    if os.getenv("SMARTDESTINATION_SEMANTIC_SEARCH", "0").strip().lower() in {
        "0", "false", "no", "off"
    }:
        return None

    started_at = time.perf_counter()
    try:
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(_semantic_model_name(), device="cpu")
        _profile_log("semantic model load (cache miss)", started_at)
        return model
    except Exception as exc:
        _profile_log("semantic model load failed", started_at)
        print(f"Optional semantic model unavailable; using TF-IDF: {exc}")
        return None


@lru_cache(maxsize=8)
def _encode_semantic_corpus(corpus: tuple):
    """Cache multilingual destination vectors for the current catalogue."""
    model = _load_semantic_model()
    if model is None:
        return None

    started_at = time.perf_counter()
    fingerprint = _semantic_corpus_fingerprint(corpus)
    model_name = _semantic_model_name()

    # Reuse a precomputed catalogue embedding artifact when its source text
    # and model match exactly. This avoids the 1,000-row cold-start encode.
    if os.path.exists(SEMANTIC_CACHE_PATH):
        try:
            with np.load(SEMANTIC_CACHE_PATH, allow_pickle=False) as cached:
                cached_fingerprint = str(cached["corpus_fingerprint"].item())
                cached_model_name = str(cached["model_name"].item())
                cached_vectors = np.asarray(
                    cached["embeddings"], dtype=np.float32
                )
            if (
                cached_fingerprint == fingerprint
                and cached_model_name == model_name
                and cached_vectors.ndim == 2
                and cached_vectors.shape[0] == len(corpus)
                and np.isfinite(cached_vectors).all()
            ):
                _profile_log(
                    f"semantic catalogue disk cache load ({len(corpus)} destinations)",
                    started_at,
                )
                return cached_vectors
            print(
                "Semantic embedding cache is stale or incompatible; "
                "rebuilding it.", flush=True
            )
        except Exception as exc:
            print(f"Could not read semantic embedding cache: {exc}", flush=True)

    try:
        vectors = model.encode(
            list(corpus),
            batch_size=32,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )
        result = np.asarray(vectors, dtype=np.float32)
        os.makedirs(os.path.dirname(SEMANTIC_CACHE_PATH), exist_ok=True)
        temporary_path = SEMANTIC_CACHE_PATH + ".tmp"
        with open(temporary_path, "wb") as cache_file:
            np.savez_compressed(
                cache_file,
                corpus_fingerprint=np.asarray(fingerprint),
                model_name=np.asarray(model_name),
                embeddings=result,
            )
        os.replace(temporary_path, SEMANTIC_CACHE_PATH)
        _profile_log(
            f"semantic catalogue encode + disk cache save ({len(corpus)} destinations)",
            started_at,
        )
        return result
    except Exception as exc:
        _profile_log("semantic catalogue encode failed", started_at)
        print(f"Semantic corpus encoding failed; using TF-IDF: {exc}")
        return None


def calculate_semantic_scores(
    working: pd.DataFrame,
    query_str: str,
) -> Optional[np.ndarray]:
    """
    Multilingual sentence-level cosine similarity for free-form queries.
    This improves meaning-based matching while preserving a lexical fallback.
    """
    if not query_str or not query_str.strip() or "_corpus" not in working:
        return None

    model = _load_semantic_model()
    if model is None:
        return None

    try:
        semantic_started = time.perf_counter()
        corpus = tuple(
            _clean_text_series(working["_corpus"]).tolist()
        )
        corpus_vectors = _encode_semantic_corpus(corpus)
        _profile_log("semantic catalogue cache lookup", semantic_started)
        if corpus_vectors is None or len(corpus_vectors) != len(working):
            return None

        query_started = time.perf_counter()
        query_vector = model.encode(
            [query_str],
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )[0]
        _profile_log("semantic query encode", query_started)
        score_started = time.perf_counter()
        scores = np.clip(
            np.dot(corpus_vectors, np.asarray(query_vector, dtype=np.float32)),
            0.0,
            1.0,
        ).astype(np.float32)
        _profile_log("semantic cosine scoring", score_started)
        return scores
    except Exception as exc:
        print("[Recommendation timing] semantic scoring failed; see the error below.", flush=True)
        print(f"Semantic query encoding failed; using TF-IDF: {exc}")
        return None


def calculate_autoencoder_scores(
    working: pd.DataFrame,
    query_destination_id: str,
    embedding_map: dict,
) -> Optional[np.ndarray]:
    """
    ရွေးထားသော destination embedding နှင့် candidate embeddings များ၏
    cosine similarity ကိုတွက်သည်။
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

    query_norm = np.linalg.norm(query_embedding)

    if query_norm == 0:
        return None

    scores = np.zeros(len(working), dtype=np.float32)

    ids = _clean_text_series(working[id_col])

    for i, destination_id in enumerate(ids):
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

        # Cosine similarity [-1, 1] ကို [0, 1] သို့ ပြောင်းသည်။
        scores[i] = float(
            np.clip((similarity + 1.0) / 2.0, 0.0, 1.0)
        )

    return scores


def _metadata_match_bonus(
    working: pd.DataFrame,
    query_row: pd.Series,
) -> np.ndarray:
    """
    Query destination နှင့် category/attraction/landscape တူညီမှုအလိုက်
    အနည်းငယ် bonus ပေးသည်။ ဤ bonus များသည် similarity score မဟုတ်ပါ။
    """
    bonus = np.zeros(len(working), dtype=np.float32)

    # Similarity should reflect the actual travel experience, not just
    # broad category labels. Landscape, attraction type and activities are
    # therefore weighted more strongly than category alone.
    feature_weights = {
        "category": 0.05,
        "attraction_type": 0.10,
        "landscape_type": 0.14,
        "activity_tags": 0.08,
        "travel_style_tags": 0.05,
        "indoor_outdoor": 0.04,
    }

    for column, weight in feature_weights.items():
        if column not in working.columns:
            continue

        query_value = str(query_row.get(column, "")).strip().lower()

        if not query_value or query_value in {"nan", "none", "n/a"}:
            continue

        candidate_values = _clean_text_series(
            working[column]
        ).str.lower()

        bonus += (
            candidate_values == query_value
        ).to_numpy(dtype=np.float32) * weight

    return bonus


def _intent_preference_bonus(
    working: pd.DataFrame,
    keyword: str,
    family_friendly: bool = False,
) -> np.ndarray:
    """
    Add explainable family, relaxation and nature preference boosts.

    Natural-place evidence is drawn from destination-specific fields rather
    than generic enrichment tags, which may be shared by many records.
    These are ranking signals, not factual suitability guarantees.
    """
    bonus = np.zeros(len(working), dtype=np.float32)
    query = str(keyword or "").casefold()

    family_values = _clean_text_series(
        working.get(
            "family_friendly_estimate",
            pd.Series("", index=working.index),
        )
    ).str.casefold()
    attraction = _clean_text_series(
        working.get("attraction_type", pd.Series("", index=working.index))
    ).str.casefold()
    landscape = _clean_text_series(
        working.get("landscape_type", pd.Series("", index=working.index))
    ).str.casefold()
    description = _clean_text_series(
        working.get("description", pd.Series("", index=working.index))
    ).str.casefold()
    name = _clean_text_series(
        working.get("name", pd.Series("", index=working.index))
    ).str.casefold()
    setting = _clean_text_series(
        working.get("indoor_outdoor", pd.Series("", index=working.index))
    ).str.casefold()
    accessibility = _clean_text_series(
        working.get("mobility_accessibility", pd.Series("", index=working.index))
    ).str.casefold()

    # Do not use the full TF-IDF corpus here: generic generated tags such as
    # "Nature;Photography;Relaxation" appear on many unrelated attractions.
    place_evidence = (
        attraction + " " + landscape + " " + description + " " + name
    )

    if family_friendly:
        family_match = family_values.str.contains(
            r"family|families|child|all ages|kid",
            regex=True,
            na=False,
        )
        all_ages_match = family_values.str.contains(
            r"very family.?friendly|all ages|suitable for all ages",
            regex=True,
            na=False,
        )
        older_children_match = family_values.str.contains(
            r"older children|older kids|best for families with older",
            regex=True,
            na=False,
        )
        bonus += family_match.to_numpy(dtype=np.float32) * 0.04
        bonus += all_ages_match.to_numpy(dtype=np.float32) * 0.08
        bonus -= older_children_match.to_numpy(dtype=np.float32) * 0.025

        family_nature_match = attraction.str.contains(
            r"lake|park|garden|wildlife park|zoo|sanctuary|beach|"
            r"botanical|viewpoint|nature reserve|elephant camp",
            regex=True,
            na=False,
        )
        difficult_attraction = attraction.str.contains(
            r"railway bridge|viaduct|trekking route|trekking trail|"
            r"mountain pass|remote cave",
            regex=True,
            na=False,
        )
        accessible_match = accessibility.str.contains(
            r"fully accessible|partially accessible|mostly flat|paved access",
            regex=True,
            na=False,
        )
        bonus += family_nature_match.to_numpy(dtype=np.float32) * 0.10
        bonus -= difficult_attraction.to_numpy(dtype=np.float32) * 0.09
        bonus += accessible_match.to_numpy(dtype=np.float32) * 0.025

    relaxation_request = bool(re.search(
        r"relax|relaxing|leisure|unwind|recreation|picnic|အပန်းဖြေ|အနားယူ|အပန်းအဖြေ",
        query,
    ))
    nature_request = bool(re.search(
        r"nature|natural|outdoor|wildlife|forest|mountain|lake|waterfall|"
        r"cave|river|national park|သဘာဝ|တော|တောင်|ရေကန်|ရေတံခွန်",
        query,
    ))

    if relaxation_request:
        relaxation_match = place_evidence.str.contains(
            r"lake|beach|garden|park|waterfront|scenic|resort|"
            r"swimming|picnic|botanical|island",
            regex=True,
            na=False,
        )
        bonus += relaxation_match.to_numpy(dtype=np.float32) * 0.10

    if nature_request:
        strong_nature_match = place_evidence.str.contains(
            r"forest|mountain|lake|waterfall|cave|river|national park|"
            r"nature reserve|wildlife|bird.?watch|trekking|hiking|"
            r"hot spring|mangrove|wetland|ကျွန်း|တောင်တန်း|ရေကန်|ရေတံခွန်",
            regex=True,
            na=False,
        )
        outdoor_match = (
            setting.str.contains(r"outdoor|mixed", regex=True, na=False)
            | landscape.str.contains(
                r"natural|rural|mountain|forest|lake|coastal|wetland",
                regex=True,
                na=False,
            )
        )
        built_attraction_match = attraction.str.contains(
            r"shopping mall|shopping center|amusement park|theme park|"
            r"water park|indoor entertainment|commercial complex|"
            r"railway bridge|viaduct|shopping complex",
            regex=True,
            na=False,
        )
        bonus += strong_nature_match.to_numpy(dtype=np.float32) * 0.16
        bonus += outdoor_match.to_numpy(dtype=np.float32) * 0.05
        bonus -= built_attraction_match.to_numpy(dtype=np.float32) * 0.10

    return bonus

def _destination_diversity_key(name: str) -> str:
    """
    Group obvious location-prefixed copies of the same named attraction.
    The current dataset contains many township-labelled Shwezigon Pagoda
    records; they should not occupy all five recommendation slots.
    """
    normalized = " ".join(
        str(name or "").strip().lower().replace("-", " ").split()
    )

    if normalized.endswith("shwezigon pagoda"):
        return "shwezigon pagoda"

    return normalized


def count_unique_public_destinations(df: Optional[pd.DataFrame]) -> int:
    """Count unique public destination names using the recommender's own key.

    The database keeps one record per generated township template, so the raw
    row count is higher than the number of distinct places the public catalogue
    can show. ``/api/health`` uses this alongside the raw record count so the
    frontend never labels records as unique destinations.
    """
    if df is None or df.empty:
        return 0

    column = "name" if "name" in df.columns else "destination_name"
    if column not in df.columns:
        return int(len(df))

    names = _clean_text_series(df[column])
    return int(names.map(_destination_diversity_key).nunique())


def _select_diverse_recommendations(
    ranked: pd.DataFrame,
    top_n: Optional[int],
    max_per_category: Optional[int] = None,
) -> pd.DataFrame:
    """
    Avoid repeated attraction names and, for open-ended requests, prevent
    one category from occupying most of the short recommendation list.
    Similar-destination searches can leave max_per_category unset because
    category consistency is part of what makes those results similar.
    """
    if ranked is None or ranked.empty or not top_n or top_n <= 0:
        return ranked

    selected_indices = []
    seen_families = set()
    category_counts = {}

    # First pass: preserve ranking order while applying diversity limits.
    for index, row in ranked.iterrows():
        family = _destination_diversity_key(row.get("name", ""))
        category = str(row.get("category", "") or "").strip().casefold()
        category = category or "unknown"

        if family in seen_families:
            continue

        if (
            max_per_category is not None
            and category_counts.get(category, 0) >= max_per_category
        ):
            continue

        seen_families.add(family)
        category_counts[category] = category_counts.get(category, 0) + 1
        selected_indices.append(index)

        if len(selected_indices) >= top_n:
            break

    # If strict diversity limits leave too few results, fill remaining slots
    # with the next-highest-ranked unique attractions rather than returning
    # an unnecessarily short list.
    if len(selected_indices) < top_n:
        selected_set = set(selected_indices)
        for index, row in ranked.iterrows():
            if index in selected_set:
                continue
            family = _destination_diversity_key(row.get("name", ""))
            if family in seen_families:
                continue
            seen_families.add(family)
            selected_indices.append(index)
            if len(selected_indices) >= top_n:
                break

    return ranked.loc[selected_indices].copy()


# ---------------------------------------------------------
# SEASON / FAMILY SUITABILITY FILTERS
# ---------------------------------------------------------

def _season_suitability_mask(df: pd.DataFrame, requested_season: str) -> pd.Series:
    """Match season labels and month ranges in the enriched destination data."""
    season = str(requested_season or "").strip().casefold()
    if not season or season == "all":
        return pd.Series(True, index=df.index)

    month_groups = {
        "winter": ["november", "december", "january", "february"],
        "summer": ["march", "april", "may"],
        "rainy": ["june", "july", "august", "september", "october"],
    }
    month_names = month_groups.get(season, [])
    text_columns = [
        column for column in ("season", "best_season", "ideal_months")
        if column in df.columns
    ]
    if not text_columns:
        return pd.Series(False, index=df.index)

    combined = pd.Series("", index=df.index, dtype="object")
    for column in text_columns:
        combined = combined + " " + _clean_text_series(df[column]).str.casefold()

    label_match = combined.str.contains(
        rf"\b{re.escape(season)}\b|year.round|all.season",
        regex=True,
        na=False,
    )
    month_match = pd.Series(False, index=df.index)
    for month in month_names:
        month_match = month_match | combined.str.contains(
            rf"\b{month}\b", regex=True, na=False
        )
    return label_match | month_match


def _family_friendly_mask(df: pd.DataFrame) -> pd.Series:
    """Keep destinations explicitly described as suitable for families/children."""
    if "family_friendly_estimate" not in df.columns:
        return pd.Series(False, index=df.index)

    values = _clean_text_series(
        df["family_friendly_estimate"]
    ).str.casefold()
    positive = values.str.contains(
        r"family|families|child|all ages|kid",
        regex=True,
        na=False,
    )
    negative = values.str.contains(
        r"not family|unsuitable|not suitable|adults only",
        regex=True,
        na=False,
    )
    return positive & ~negative


# ---------------------------------------------------------
# MAIN RECOMMENDATION FUNCTION
# ---------------------------------------------------------

def rank_destinations(
    df: Optional[pd.DataFrame] = None,
    category: str = "All",
    region: str = "All",
    budget: str = "All",
    season: str = "All",
    keyword: str = "",
    top_n: Optional[int] = None,
    family_friendly: bool = False,
    db_path: str = DB_PATH,
    knowledge_context: str = "",
) -> pd.DataFrame:
    """
    Autoencoder + TF-IDF Hybrid Recommendation.

    - Destination name/ID ရှာဖွေမှုတွင် Autoencoder 65% + TF-IDF 35% သုံးသည်။
    - Autoencoder မရှိလျှင် TF-IDF ကို fallback အဖြစ် သုံးသည်။
    - Category, region, budget, season filters များကို ထိန်းထားသည်။
    - Category, attraction type, landscape type တူညီမှုကို ထပ်မံစဉ်းစားသည်။
    - မရှိသော estimated cost ကို အတုအယောင် default မထည့်ပါ။
    """
    profile_enabled = os.getenv("SMARTDESTINATION_PROFILE", "0").strip().lower() in {
        "1", "true", "yes", "on"
    }
    total_started = time.perf_counter()
    stage_started = time.perf_counter()

    base_df = (
        get_all_destinations(db_path)
        if df is None
        else df.copy()
    )

    if profile_enabled:
        _profile_log("database/dataframe load", stage_started)
    if base_df is None or base_df.empty:
        return pd.DataFrame() if base_df is None else base_df

    stage_started = time.perf_counter()
    # Build the semantic catalogue before applying user filters. This keeps
    # the sentence-transformer corpus stable across different queries, so
    # changing family/budget/season filters does not trigger a new 1,000-row
    # embedding pass for every filtered subset. The prepared frame is cached by
    # content fingerprint, so only catalogue data is reused; the ranking,
    # personalization and user filters below still run per request.
    catalogue = prepare_catalogue(base_df)
    if profile_enabled:
        _profile_log("catalogue normalization + text build", stage_started)
    stage_started = time.perf_counter()
    catalogue_id_col = (
        "source_destination_id"
        if "source_destination_id" in catalogue.columns
        else "destination_id"
    )

    working = catalogue.copy()

    # Explicit user filters are constraints, not merely ranking bonuses.
    # "All" values remain eligible for season because the dataset may mark a
    # destination as suitable year-round.
    for column, selected_value in (
        ("region", region),
        ("category", category),
        ("budget", budget),
    ):
        if selected_value and str(selected_value).casefold() != "all":
            if column not in working.columns:
                return working.iloc[0:0].copy()
            working = working[
                _clean_text_series(working[column]).str.casefold()
                == str(selected_value).strip().casefold()
            ].copy()

    if season and str(season).casefold() != "all":
        working = working[
            _season_suitability_mask(working, season)
        ].copy()

    if family_friendly:
        working = working[
            _family_friendly_mask(working)
        ].copy()

    if profile_enabled:
        _profile_log("user filters", stage_started)
    if working.empty:
        return working

    # လိုအပ်သော legacy columns များကိုသာ default ထားသည်။
    required_defaults = {
        "name": "",
        "category": "",
        "region": "",
        "budget": "",
        "season": "",
        "tags": "",
        "description": "",
        "hotel_name": "",
        "attraction_type": "",
        "landscape_type": "",
        "activity_tags": "",
        "travel_style_tags": "",
        "family_friendly_estimate": "",
        "rating": np.nan,
        "est_cost_mmk": np.nan,
        "recommended_days": np.nan,
    }

    for column, default in required_defaults.items():
        if column not in working.columns:
            working[column] = default

    # Rating ကို user_rating မှလည်း ယူနိုင်သည်။
    working["rating"] = pd.to_numeric(
        working["rating"],
        errors="coerce",
    )

    # Ranking အတွက် rating မရှိပါက bonus သုညသာပေးမည်။
    rating_for_score = (
        working["rating"]
        .fillna(0)
        .clip(lower=0, upper=5)
    )

    # Cost ကို numeric ပြောင်းသော်လည်း 75,000 ကဲ့သို့
    # အတုအယောင် default မထည့်ပါ။
    working["est_cost_mmk"] = pd.to_numeric(
        working["est_cost_mmk"],
        errors="coerce",
    )

    working.loc[
        working["est_cost_mmk"] <= 0,
        "est_cost_mmk",
    ] = np.nan

    working["recommended_days"] = pd.to_numeric(
        working["recommended_days"],
        errors="coerce",
    )

    # ``_corpus`` was built once by ``prepare_catalogue`` and survives user
    # filtering, so it is not rebuilt here.

    # -----------------------------------------------------
    # Build query from filters
    # -----------------------------------------------------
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

    # -----------------------------------------------------
    # Identify query destination
    # -----------------------------------------------------
    query_destination_id = find_query_destination(
        working,
        keyword,
    )

    query_row = None
    query_profile_text = ""

    if query_destination_id:
        id_col = (
            "source_destination_id"
            if "source_destination_id" in working.columns
            else "destination_id"
        )

        if id_col in working.columns:
            matching_rows = (
                _clean_text_series(working[id_col])
                == query_destination_id
            )

            if matching_rows.any():
                query_index = working.index[matching_rows][0]
                query_row = working.loc[query_index]
                query_profile_text = str(
                    working.loc[query_index, "_corpus"]
                )

                # A named destination comparison should stay within the
                # source destination's primary category unless the user has
                # explicitly selected another category. Without this scope,
                # a Nature query such as "Inle Lake" can be diluted by
                # unrelated pagodas or cultural sites that share generic
                # generated text.
                if (
                    (not category or str(category).strip().casefold() == "all")
                    and "category" in working.columns
                ):
                    source_category = str(query_row.get("category", "")).strip()
                    if source_category:
                        working = working[
                            _clean_text_series(working["category"]).str.casefold()
                            == source_category.casefold()
                        ].copy()

                # The source category narrows the candidate frame. Re-align
                # the rating bonus to that frame before vector arithmetic.
                rating_for_score = (
                    pd.to_numeric(working["rating"], errors="coerce")
                    .fillna(0)
                    .clip(lower=0, upper=5)
                )

    # For destination-to-destination recommendation, use the full
    # destination profile as the TF-IDF query instead of only its name.
    # Reuse previously saved, reviewed web evidence as an additional
    # descriptive signal for destination-to-destination matching. Only the
    # caller supplies verified/probable evidence; raw unverified text is not
    # used to alter ranking.
    query_base = query_profile_text if query_profile_text else query_str
    evidence_context = str(knowledge_context or "").strip()
    tfidf_query = " ".join(
        part for part in (query_base, evidence_context) if part
    )

    stage_started = time.perf_counter()
    tfidf_scores = calculate_tfidf_scores(
        working,
        tfidf_query,
    )
    if profile_enabled:
        _profile_log("TF-IDF scoring", stage_started)

    similarity_scores = tfidf_scores.copy()
    recommendation_method = "TF-IDF"

    # Free-form questions use multilingual semantic similarity when the
    # optional Sentence Transformers package/model is available.
    # Keep TF-IDF as a lexical signal and a safe fallback.
    if not query_destination_id:
        # Encode the full catalogue once, then select scores for the
        # filtered candidates by stable destination ID. The cached corpus
        # therefore remains identical across different user filters.
        stage_started = time.perf_counter()
        semantic_scores_all = calculate_semantic_scores(
            catalogue,
            keyword.strip() if keyword and keyword.strip() else query_str,
        )
        if profile_enabled:
            _profile_log("semantic scoring total", stage_started)
        if semantic_scores_all is not None and catalogue_id_col in working.columns:
            semantic_lookup = dict(zip(
                _clean_text_series(catalogue[catalogue_id_col]),
                semantic_scores_all,
            ))
            semantic_scores = (
                _clean_text_series(working[catalogue_id_col])
                .map(semantic_lookup)
                .fillna(0.0)
                .to_numpy(dtype=np.float32)
            )
            similarity_scores = (
                0.70 * semantic_scores
                + 0.30 * tfidf_scores
            )
            recommendation_method = "Multilingual Semantic + TF-IDF (70/30)"

    # -----------------------------------------------------
    # Hybrid Autoencoder + TF-IDF (65/35)
    # -----------------------------------------------------
    embedding_map, _ = load_autoencoder_data(db_path=db_path)

    if query_destination_id and embedding_map:
        autoencoder_scores = calculate_autoencoder_scores(
            working,
            query_destination_id,
            embedding_map,
        )

        if autoencoder_scores is not None:
            # For destination-to-destination comparisons, balance the
            # learned representation with explicit profile-text overlap.
            # This reduces unrelated destinations that share only a broad
            # category while preserving the Autoencoder signal.
            similarity_scores = (
                0.65 * autoencoder_scores
                + 0.35 * tfidf_scores
            )

            recommendation_method = "Autoencoder + TF-IDF (65/35)"

    working["similarity_score"] = similarity_scores
    working["recommendation_method"] = recommendation_method

    # -----------------------------------------------------
    # Filter-based metadata bonuses
    # -----------------------------------------------------
    cat_bonus = (
        (
            _clean_text_series(working["category"]).str.lower()
            == category.strip().lower()
        ).astype(float) * 0.25
        if category and category != "All"
        else 0.0
    )

    reg_bonus = (
        (
            _clean_text_series(working["region"]).str.lower()
            == region.strip().lower()
        ).astype(float) * 0.25
        if region and region != "All"
        else 0.0
    )

    bud_bonus = (
        (
            _clean_text_series(working["budget"]).str.lower()
            == budget.strip().lower()
        ).astype(float) * 0.10
        if budget and budget != "All"
        else 0.0
    )

    season_values = _clean_text_series(
        working["season"]
    ).str.lower()

    sea_bonus = (
        (
            (season_values == season.strip().lower())
            | (season_values == "all")
        ).astype(float) * 0.10
        if season and season != "All"
        else 0.0
    )

    # Query destination profile matching bonus.
    profile_bonus = (
        _metadata_match_bonus(working, query_row)
        if query_row is not None
        else 0.0
    )

    rating_bonus = (rating_for_score / 5.0) * 0.15
    intent_bonus = _intent_preference_bonus(
        working,
        keyword,
        family_friendly=family_friendly,
    )

    working["match_score"] = (
        working["similarity_score"]
        + cat_bonus
        + reg_bonus
        + bud_bonus
        + sea_bonus
        + profile_bonus
        + rating_bonus
        + intent_bonus
    )

    # Query destination ကို recommendation result ထဲ မထည့်ပါ။
    # Query destination နှင့် ၎င်း၏ Myanmar alias duplicate
# record များကို recommendation result ထဲ မထည့်ပါ။
    if query_row is not None:
        query_id_col = (
            "source_destination_id"
            if "source_destination_id" in working.columns
            else "destination_id"
        )

        # မူရင်း destination ၏ canonical name
        target_name = _canonical_destination_query(
            str(query_row.get("name", ""))
        ).strip().lower()

        # Candidate များ၏ Myanmar alias များကိုလည်း canonical name ပြောင်းစစ်သည်။
        canonical_names = (
            _clean_text_series(working["name"])
            .map(_canonical_destination_query)
            .str.strip()
            .str.lower()
        )

        # ID တူတာနှင့် နာမည်တူ/alias တူတာအားလုံးကို ဖယ်ထုတ်သည်။
        keep_mask = canonical_names != target_name

        if query_id_col in working.columns:
            keep_mask &= (
                _clean_text_series(working[query_id_col])
                != query_destination_id
            )

        working = working.loc[keep_mask].copy()

    # Ranking score ကို အရင်၊ rating ကို tie-breaker အဖြစ် သုံးသည်။
    ranked = working.sort_values(
        by=["match_score", "rating"],
        ascending=[False, False],
        na_position="last",
    )

    ranked = ranked.drop(
        columns=["_corpus"],
        errors="ignore",
    )

    if top_n is not None and top_n > 0:
        # Keep open-ended recommendations varied across categories.
        # For a named destination comparison, retain category consistency.
        ranked = _select_diverse_recommendations(
            ranked,
            top_n,
            max_per_category=None if query_destination_id else 2,
        )

    result = ranked.reset_index(drop=True)
    if profile_enabled:
        _profile_log("recommendation total", total_started)
    return result
