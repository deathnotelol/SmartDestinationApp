"""Bilingual, destination-aware search layer for the home page.

This module adds an explicit, transparent *match tier* on top of the existing
recommendation system. It does not build a second recommendation engine: it
reuses

* the destination catalogue (:func:`src.database.get_all_destinations`),
* the Myanmar alias tables (``destination_aliases``) maintained by
  :mod:`src.language_mapping` / :mod:`src.import_language_mapping`,
* the geographic alias reference (``data/geography/geographic_aliases.csv``),
* the production geography scope
  (:func:`src.ai_assistant._filter_recommendation_candidates`),
* the hybrid recommender (:func:`src.recommender.rank_destinations`), and
* the landmark prominence prior (:func:`src.landmark_ranking.apply_landmark_priority`).

Ranking priority (documented priority, highest first)::

    1 exact destination name
    2 exact Burmese / English alias
    3 partial destination name or alias
    4 township / region match
    5 AI semantic relevance (existing hybrid recommender)
    6 related category / activity match

Exact matches are pinned above generic semantic results, and a named
city/region keeps its geographic constraint for the related results.
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import pandas as pd

from src.ai_assistant import _detect_region, _filter_recommendation_candidates, detect_city_scope
from src.database import DB_PATH, get_all_destinations, get_connection
from src.landmark_ranking import apply_landmark_priority, load_landmark_priority_map
from src.language_mapping import normalize_query_to_english
from src.recommender import rank_destinations

ROOT = Path(__file__).resolve().parents[1]
LANGUAGE_TEMPLATE_PATH = ROOT / "data" / "destination_language_mapping_template.csv"
GEO_ALIASES_PATH = ROOT / "data" / "geography" / "geographic_aliases.csv"
GEO_UNITS_PATH = ROOT / "data" / "geography" / "geographic_units.csv"

TIER_EXACT_NAME = 1
TIER_EXACT_ALIAS = 2
TIER_PARTIAL = 3
TIER_AREA = 4
TIER_SEMANTIC = 5
TIER_CATEGORY = 6

TIER_LABELS = {
    TIER_EXACT_NAME: "exact_name",
    TIER_EXACT_ALIAS: "exact_alias",
    TIER_PARTIAL: "partial_name",
    TIER_AREA: "township_region",
    TIER_SEMANTIC: "semantic_related",
    TIER_CATEGORY: "category_activity",
}

# Burmese place terms already recognised by the production geography scope in
# src/ai_assistant._filter_recommendation_candidates. They let the search layer
# recognise a Myanmar-language locality so the geographic constraint is kept.
BURMESE_PLACE_TERMS = (
    "ရန်ကုန်", "မန္တလေး", "ပုဂံ", "နေပြည်တော်", "တောင်ကြီး", "ပြင်ဦးလွင်",
    "အမရပူရ", "အင်းဝ", "မိုးကုတ်", "မော်လမြိုင်", "ဘားအံ", "ညောင်ဦး", "အင်းလေးကန်",
)

# Well-known English Myanmar townships not necessarily present in town_or_area.
# Used only to enforce "a named locality with no matching destination must not
# silently return unrelated places". No translations are invented here.
EXTRA_KNOWN_TOWNS = (
    "kyaukse", "meiktila", "pakokku", "pyay", "taungoo", "magway", "pathein",
    "sittwe", "myeik", "thandwe", "loikaw", "shwebo", "bhamo", "katha",
    "yamethin", "mudon", "thanlyin", "myingyan", "monywa", "hinthada",
)

_POPULAR_TERMS = (
    "famous", "popular", "well-known", "well known", "top attractions",
    "နာမည်ကြီး", "လူသိများ", "ထင်ရှား", "အထင်ကရ",
)

# Category / activity wording mapped to labels that already exist in the
# catalogue's ``category`` column.
CATEGORY_TERMS: Dict[str, Tuple[str, ...]] = {
    "Nature": ("nature", "natural", "scenic", "lake", "waterfall", "mountain",
               "forest", "wildlife", "cave", "river", "hot spring", "garden",
               "သဘာဝ", "ရေကန်", "ရေတံခွန်", "တောင်တန်း", "သစ်တော"),
    "Religious": ("religious", "pagoda", "temple", "monastery", "stupa",
                  "buddha", "pilgrimage", "ဘုရား", "စေတီ", "ဘာသာရေး"),
    "Culture": ("culture", "cultural", "museum", "heritage", "ယဉ်ကျေးမှု", "ပြတိုက်"),
    "History": ("history", "historical", "ancient", "archaeological", "ruins",
                "သမိုင်း", "ရှေးဟောင်း"),
    "Shopping": ("shopping", "market", "bazaar", "souvenir", "ဈေး", "စျေး"),
    "Beach": ("beach", "seaside", "coast", "island", "ကမ်းခြေ", "ပင်လယ်", "ကျွန်း"),
    "Adventure": ("adventure", "trekking", "hiking", "camping", "စွန့်စားခန်း", "တောင်တက်"),
    "Food and drink": ("food", "cuisine", "restaurant", "tea shop", "အစားအသောက်", "ဒေသခံအစားအစာ"),
}

# Ordinary trip wording that must keep broad/related results instead of being
# mistaken for an unknown place name.
THEMATIC_TERMS = (
    "relax", "relaxing", "honeymoon", "romantic", "solo", "family", "budget",
    "luxury", "adventure", "shopping", "nightlife", "photography", "sunset",
    "sunrise", "culture", "cultural", "history", "historical", "nature",
    "beach", "mountain", "lake", "temple", "pagoda", "food", "hotel",
    "resort", "trip", "travel", "tour", "itinerary", "weather", "festival",
    "monsoon", "summer", "winter", "rainy", "cool", "hot", "things to do",
)

_PLACE_SUFFIX = re.compile(
    r"(?:ville|town|city|burgh|borough|shire|port|ford|dale|vale|abad|pur|stan|land)$",
    re.IGNORECASE,
)


def _norm(value: Any) -> str:
    """NFC-normalise, collapse whitespace and casefold. Burmese is preserved."""
    text = unicodedata.normalize("NFC", str(value or ""))
    return re.sub(r"\s+", " ", text.strip()).casefold()


def _compact(value: Any) -> str:
    """Whitespace-free form, tolerant of spacing differences in both scripts."""
    return re.sub(r"\s+", "", _norm(value))


def _is_ascii(text: str) -> bool:
    return bool(text) and all(ord(ch) < 128 for ch in text)


def _substring_ok(term: str) -> bool:
    """Guard short ASCII terms so 'an' does not match half the catalogue."""
    if not term:
        return False
    return not _is_ascii(term) or len(term) >= 3


def _phrase_in(query: str, term: str) -> bool:
    """Whole-word match for ASCII terms; plain substring for Myanmar text."""
    if not term or not query:
        return False
    if _is_ascii(term):
        return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", query) is not None
    return term in query


def _compact_token_match(query_norm: str, value_compact: str) -> bool:
    """Match spaced/unspaced spellings without matching inside a longer word.

    ``nyaung shwe`` and ``Nyaungshwe`` match; ``dawkalaw`` does not match
    ``kalaw``.
    """
    if not value_compact or not _is_ascii(value_compact):
        return False
    tokens = re.findall(r"[a-z0-9']+", query_norm)
    for start in range(len(tokens)):
        joined = ""
        for token in tokens[start:start + 4]:
            joined += token
            if joined == value_compact:
                return True
            if len(joined) >= len(value_compact):
                break
    return False


def _canonical_key(row: pd.Series) -> str:
    for column in ("source_destination_id", "destination_id", "id"):
        value = row.get(column)
        if value is not None:
            text = str(value).strip()
            if text and text.lower() != "nan":
                return text
    return ""


def _http_photo(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if text.startswith("["):
        try:
            import json as _json

            parsed = _json.loads(text)
            if isinstance(parsed, list):
                for item in parsed:
                    item = str(item).strip()
                    if item.startswith(("http://", "https://")):
                        return item
        except Exception:
            return ""
        return ""
    if "," in text:
        for part in text.split(","):
            part = part.strip()
            if part.startswith(("http://", "https://")):
                return part
        return ""
    return text if text.startswith(("http://", "https://")) else ""


@lru_cache(maxsize=4)
def _load_index(db_path: str = DB_PATH) -> Optional[Dict[str, Any]]:
    """Build (and cache) the searchable view of the catalogue and its aliases."""
    frame = get_all_destinations(db_path)
    if frame is None or frame.empty:
        return None

    frame = frame.reset_index(drop=True)
    frame["_row_id"] = frame["id"].astype(str)
    pos_by_row_id = {row_id: position for position, row_id in enumerate(frame["_row_id"])}
    valid_ids = set(pos_by_row_id)

    name_col = "destination_name" if "destination_name" in frame.columns else "name"
    name_norm = frame[name_col].fillna("").astype(str).map(_norm)
    name_compact = frame[name_col].fillna("").astype(str).map(_compact)

    by_source: Dict[str, str] = {}
    if "source_destination_id" in frame.columns:
        for row_id, source in zip(frame["_row_id"], frame["source_destination_id"].fillna("").astype(str)):
            source = source.strip()
            if source:
                by_source[source] = row_id

    alias_map: Dict[str, Set[str]] = {}
    alias_compact_map: Dict[str, Set[str]] = {}
    gaps: List[Dict[str, str]] = []

    def add_alias(alias: str, target: str) -> None:
        key = _norm(alias)
        if not key or not target:
            return
        alias_map.setdefault(key, set()).add(target)
        alias_compact_map.setdefault(_compact(alias), set()).add(target)

    # 1) Aliases stored in SQLite (currently all language_code='my').
    try:
        conn = get_connection(db_path)
        try:
            rows = conn.execute(
                "SELECT alias, destination_db_id, source_destination_id FROM destination_aliases"
            ).fetchall()
        finally:
            conn.close()
        for row in rows:
            alias = str(row["alias"] or "").strip()
            db_id = row["destination_db_id"]
            source_id = str(row["source_destination_id"] or "").strip()
            target = ""
            if db_id is not None and str(db_id) in valid_ids:
                target = str(db_id)
            elif source_id and source_id in by_source:
                target = by_source[source_id]
            if target:
                add_alias(alias, target)
            else:
                gaps.append({
                    "kind": "orphan_alias",
                    "alias": alias,
                    "destination_db_id": "" if db_id is None else str(db_id),
                    "source_destination_id": source_id,
                })
    except Exception:
        pass

    # 2) English alternative names from the reviewed language mapping template.
    if LANGUAGE_TEMPLATE_PATH.exists():
        try:
            template = pd.read_csv(LANGUAGE_TEMPLATE_PATH, dtype=str, encoding="utf-8-sig").fillna("")
            for _, row in template.iterrows():
                english = str(row.get("english_name") or "").strip()
                if not english:
                    continue
                source_id = str(row.get("source_destination_id") or "").strip()
                db_id = str(row.get("destination_db_id") or "").strip()
                target = by_source.get(source_id) or (db_id if db_id in valid_ids else "")
                if target:
                    add_alias(english, target)
        except Exception:
            pass

    # 3) Geographic aliases -> town/region scope (English + Myanmar spelling).
    area_alias_map: Dict[str, str] = {}
    geo_targets: Dict[str, str] = {}
    town_values = [str(v).strip() for v in frame.get("town_or_area", pd.Series(dtype=str)).dropna().astype(str)]
    region_values = [str(v).strip() for v in frame.get("state_region", pd.Series(dtype=str)).dropna().astype(str)]
    if GEO_UNITS_PATH.exists():
        try:
            units = pd.read_csv(GEO_UNITS_PATH, dtype=str, encoding="utf-8-sig").fillna("")
            for _, unit in units.iterrows():
                geo_id = str(unit.get("geo_id") or "").strip()
                geo_en = _norm(unit.get("geo_name_en"))
                if not geo_id or not geo_en:
                    continue
                for value in town_values:
                    if value and _norm(value) in geo_en:
                        geo_targets.setdefault(geo_id, value)
                        break
                if geo_id not in geo_targets:
                    for value in region_values:
                        if value and _norm(value) in geo_en:
                            geo_targets.setdefault(geo_id, value)
                            break
        except Exception:
            geo_targets = {}
    if GEO_ALIASES_PATH.exists():
        try:
            geo_aliases = pd.read_csv(GEO_ALIASES_PATH, dtype=str, encoding="utf-8-sig").fillna("")
            for _, row in geo_aliases.iterrows():
                alias = str(row.get("alias_name") or "").strip()
                target = geo_targets.get(str(row.get("geo_id") or "").strip(), "")
                if alias and target:
                    area_alias_map[_norm(alias)] = target
        except Exception:
            pass

    town_norm_values = sorted({_norm(v) for v in town_values if v and v.lower() != "nan"})
    region_norm_values = sorted({_norm(v) for v in region_values if v and v.lower() != "nan"})
    town_display = {
        _norm(v): str(v).strip()
        for v in town_values
        if v and str(v).strip() and str(v).strip().lower() != "nan"
    }
    region_display = {
        _norm(v): str(v).strip()
        for v in region_values
        if v and str(v).strip() and str(v).strip().lower() != "nan"
    }

    return {
        "frame": frame,
        "pos_by_row_id": pos_by_row_id,
        "name_col": name_col,
        "name_norm": name_norm,
        "name_compact": name_compact,
        "by_source": by_source,
        "alias_map": alias_map,
        "alias_compact_map": alias_compact_map,
        "area_alias_map": area_alias_map,
        "town_values": town_norm_values,
        "region_values": region_norm_values,
        "town_display": town_display,
        "region_display": region_display,
        "region_set": set(region_norm_values),
        "gaps": gaps,
        "landmark_map": load_landmark_priority_map(),
    }


def clear_destination_search_cache() -> None:
    """Invalidate the SQLite-backed search index after admin catalogue changes."""
    _load_index.cache_clear()


def mapping_gaps(db_path: str = DB_PATH) -> List[Dict[str, str]]:
    """Expose audited alias gaps (orphan rows) without inventing translations."""
    index = _load_index(db_path)
    return list(index.get("gaps", [])) if index else []


def _tier_records(index: Dict[str, Any], query_norm: str, query_compact: str) -> pd.DataFrame:
    """Rows whose name or alias matches the query, tagged with a tier/reason."""
    frame = index["frame"]
    name_norm = index["name_norm"]
    name_compact = index["name_compact"]
    tiers: Dict[str, int] = {}
    reasons: Dict[str, str] = {}

    def record(row_id: str, tier: int, reason: str) -> None:
        current = tiers.get(row_id)
        if current is None or tier < current:
            tiers[row_id] = tier
            reasons[row_id] = reason

    row_ids = frame["_row_id"]

    # Tier 1 - exact destination name.
    for position in frame.index[name_norm.eq(query_norm)]:
        record(row_ids.at[position], TIER_EXACT_NAME, "exact destination name")

    # Tier 2 - exact alias (Burmese or English).
    exact_alias_ids = set(index["alias_map"].get(query_norm, set()))
    if query_compact:
        exact_alias_ids |= set(index["alias_compact_map"].get(query_compact, set()))
    for row_id in exact_alias_ids:
        record(row_id, TIER_EXACT_ALIAS, "exact alias match")

    # Tier 3 - partial destination name or partial alias.
    if _substring_ok(query_norm):
        candidates = name_norm[name_norm.str.contains(re.escape(query_norm), regex=True, na=False)]
        for position in candidates.index:
            record(row_ids.at[position], TIER_PARTIAL, "partial destination name")
    if _substring_ok(query_compact):
        candidates = name_compact[name_compact.str.contains(re.escape(query_compact), regex=True, na=False)]
        for position in candidates.index:
            record(row_ids.at[position], TIER_PARTIAL, "partial destination name")
    if _substring_ok(query_norm) or _substring_ok(query_compact):
        for alias_norm, ids in index["alias_map"].items():
            hit = _substring_ok(query_norm) and (query_norm in alias_norm or alias_norm in query_norm)
            if not hit and query_compact and _substring_ok(query_compact):
                compact_alias = _compact(alias_norm)
                hit = query_compact in compact_alias or compact_alias in query_compact
            if hit:
                for row_id in ids:
                    record(row_id, TIER_PARTIAL, "partial alias match")

    if not tiers:
        return frame.iloc[0:0].copy()
    matched = frame[frame["_row_id"].isin(tiers.keys())].copy()
    matched["_tier"] = matched["_row_id"].map(tiers)
    matched["_reason"] = matched["_row_id"].map(reasons)
    return matched


def _place_scope(
    index: Dict[str, Any],
    query_norm: str,
    query_compact: str,
) -> Tuple[Set[str], Optional[str], bool, str]:
    """Resolve a named township/region. Returns (ids, label, recognised, kind).

    Only geography that is actually present in the catalogue or the reviewed
    geographic alias file is used. No translations are invented here.
    """
    frame = index["frame"]
    row_ids = frame["_row_id"]

    def area_hit(value: str) -> bool:
        value_norm = _norm(value)
        if not _substring_ok(value_norm):
            return False
        if _phrase_in(query_norm, value_norm):
            return True
        # Tolerate spacing differences such as "Nyaung Shwe" vs "Nyaungshwe".
        compact = _compact(value_norm)
        return _compact_token_match(query_norm, compact)

    # Explicit region/state wording (English, Burmese, with or without "Region").
    if re.search(r"(?:region|state|တိုင်း|ပြည်နယ်)", query_norm):
        region = _detect_region(frame, query_norm)
        if region and region != "All":
            mask = frame["state_region"].fillna("").astype(str).map(_norm).eq(_norm(region))
            if mask.any():
                return set(row_ids[mask]), region, True, "region"

    region_hits = [r for r in index["region_values"] if area_hit(r)]
    if region_hits:
        mask = frame["state_region"].fillna("").astype(str).map(_norm).isin(region_hits)
        labels = [index["region_display"].get(r, r) for r in region_hits]
        return set(row_ids[mask]), ", ".join(labels), True, "region"

    town_hits = [t for t in index["town_values"] if area_hit(t)]
    if town_hits:
        mask = frame["town_or_area"].fillna("").astype(str).map(_norm).isin(town_hits)
        labels = [index["town_display"].get(t, t) for t in town_hits]
        return set(row_ids[mask]), ", ".join(labels), True, "town"

    area_hits = [
        target for alias, target in index["area_alias_map"].items()
        if area_hit(alias)
    ]
    if area_hits:
        targets = sorted(set(area_hits))
        target_norm = {_norm(t) for t in targets}
        mask = (
            frame["town_or_area"].fillna("").astype(str).map(_norm).isin(target_norm)
            | frame["state_region"].fillna("").astype(str).map(_norm).isin(target_norm)
        )
        kind = "region" if target_norm <= index["region_set"] else "town"
        return set(row_ids[mask]), ", ".join(targets), True, kind

    for town in EXTRA_KNOWN_TOWNS:
        if _phrase_in(query_norm, town) or _compact_token_match(query_norm, _compact(town)):
            return set(), town, True, "town"

    # Short region names ("Shan", "Kayah", "Kachin") that are not full region
    # values still name a region. This fallback runs after town matching so a
    # city such as "Mandalay" or "Taunggyi" keeps its tighter town scope.
    region = _detect_region(frame, query_norm)
    if region and region != "All":
        mask = frame["state_region"].fillna("").astype(str).map(_norm).eq(_norm(region))
        if mask.any():
            return set(row_ids[mask]), region, True, "region"

    return set(), None, False, ""


def _order_results(frame: pd.DataFrame, landmark_map: Dict[str, float]) -> pd.DataFrame:
    """Deterministic order: tier, then prominence, then catalogue prominence."""
    working = frame.reset_index(drop=True)
    name_col = "destination_name" if "destination_name" in working.columns else "name"
    working["_seq"] = range(len(working))
    working["_name_len"] = working[name_col].fillna("").astype(str).str.len()
    source_prominence = (
        working.get("source_destination_id", pd.Series("", index=working.index))
        .fillna("").astype(str).map(landmark_map).fillna(0.0)
    )
    # Editorial prior for a prominent landmark that may be created in Admin
    # without a source-catalogue ID. This is a curated rule, not learned ML.
    landmark_names = working[name_col].fillna("").astype(str).map(_norm)
    landmark_regions = working.get("state_region", pd.Series("", index=working.index)).fillna("").astype(str).map(_norm)
    maravijaya_prior = (
        landmark_names.str.contains("maravijaya", regex=False)
        & landmark_regions.str.contains("naypyidaw", regex=False)
    ).astype(float)
    working["_prominence"] = source_prominence.clip(lower=maravijaya_prior)
    working["_popularity"] = (
        working.get("popularity_level", pd.Series("", index=working.index))
        .fillna("").astype(str).str.casefold()
        .map({"very high": 0, "very popular": 0, "high": 1, "popular": 1, "medium": 2, "moderate": 2, "low": 3})
        .fillna(4)
    )
    working["_rating"] = pd.to_numeric(
        working.get("user_rating", pd.Series(index=working.index, dtype=float)), errors="coerce"
    ).fillna(0.0)

    direct = working[working["_tier"].le(TIER_PARTIAL)]
    area = working[working["_tier"].eq(TIER_AREA)]
    related = working[working["_tier"].ge(TIER_SEMANTIC)]

    exact = direct[direct["_tier"].le(TIER_EXACT_ALIAS)].sort_values(
        by=["_tier", "_prominence", "_popularity", "_rating", "_name_len"],
        ascending=[True, False, True, False, True],
        kind="stable",
    )
    partial = direct[direct["_tier"].eq(TIER_PARTIAL)].sort_values(
        by=["_name_len", "_prominence", "_popularity", "_rating"],
        ascending=[True, False, True, False],
        kind="stable",
    )
    area = area.sort_values(
        by=["_prominence", "_popularity", "_rating", "_name_len"],
        ascending=[False, True, False, True],
        kind="stable",
    )
    related = related.sort_values(
        by=["_tier", "_seq"], ascending=[True, True], kind="stable"
    )
    return pd.concat([exact, partial, area, related], ignore_index=True, sort=False)


def _looks_like_unknown_place(text: str) -> bool:
    """Heuristic for a place-name-shaped query with no catalogue match.

    Thematic trip wording ("relaxing beach trip") stays open so the semantic
    recommender can still help; an unrecognised place name ("Zzzznowhereville")
    returns a clear no-match instead of unrelated destinations.
    """
    words = re.findall(r"[A-Za-z][A-Za-z'\-]*", str(text or ""))
    if not words or len(words) > 3:
        return False
    lowered = " ".join(word.casefold() for word in words)
    if any(term in lowered for term in THEMATIC_TERMS):
        return False
    if all(word[0].isupper() for word in words):
        return True
    if len(words) == 1:
        return bool(_PLACE_SUFFIX.search(words[0]))
    return False


def search_destinations(
    query: str,
    limit: int = 20,
    category: str = "All",
    region: str = "All",
    budget: str = "All",
    season: str = "All",
    family_friendly: bool = False,
    db_path: str = DB_PATH,
) -> Dict[str, Any]:
    """Destination-aware bilingual search returning an ordered ``results`` list."""
    index = _load_index(db_path)
    if index is None:
        return {"results": [], "match_summary": {}, "scope": None}

    text = str(query or "").strip()
    if len(text) < 2:
        return {"results": [], "match_summary": {}, "scope": None}

    frame = index["frame"]
    landmark_map = index["landmark_map"]
    # Normalize Myanmar locality/destination aliases before exact and
    # geographic-scope matching. Keep the original text for the strict
    # catalogue locality filter below.
    normalized_text = normalize_query_to_english(text, db_path=db_path)
    # Preserve the original wording for exact alias tiers; use the normalized
    # wording separately for city/region scope recognition.
    query_norm = _norm(text)
    query_compact = _compact(text)
    scope_query_norm = _norm(normalized_text)
    scope_query_compact = _compact(normalized_text)

    # The production scope removes generated template rows and applies hard
    # city/popularity constraints. Region scoping is added below because the
    # production city filter intentionally leaves regions broad.
    scoped = _filter_recommendation_candidates(frame, text)
    public_ids = set(scoped["_row_id"].tolist()) if not scoped.empty else set()

    city_scope = detect_city_scope(text, frame)
    if city_scope:
        # Preserve the user's explicit city/locality even when a built-in
        # translation also expands its name to a parent region (e.g. Mandalay).
        scope_ids = set(public_ids)
        scope_label = city_scope
        recognised = True
        scope_kind = "town"
    else:
        scope_ids, scope_label, recognised, scope_kind = _place_scope(
            index, scope_query_norm, scope_query_compact
        )
    place_recognised = recognised

    if not public_ids:
        return {
            "results": [],
            "match_summary": {},
            "scope": scope_label,
            "scope_kind": scope_kind or ("town" if recognised else ""),
            "scope_policy": "strict_place_match" if recognised else "open_catalogue",
        }

    matched = _tier_records(index, query_norm, query_compact)
    if not matched.empty:
        exact_ids = set(
            matched.loc[matched["_tier"].eq(TIER_EXACT_NAME), "_row_id"].tolist()
        )
        matched = matched[matched["_row_id"].isin(public_ids | exact_ids)].copy()
    matched_ids = set(matched["_row_id"].tolist()) if not matched.empty else set()

    # If the query names one destination exactly (English name or Burmese
    # alias), keep related results in that destination's own township. This is
    # what makes "Inle Lake" and "အင်းလေးကန်" behave the same way.
    if not matched.empty:
        exact_rows = matched[matched["_tier"].le(TIER_EXACT_ALIAS)]
        if not exact_rows.empty and "town_or_area" in exact_rows.columns:
            exact_towns = sorted({
                _norm(value)
                for value in exact_rows["town_or_area"].fillna("").astype(str)
                if _norm(value) and _norm(value) != "nan"
            })
            if exact_towns:
                mask = frame["town_or_area"].fillna("").astype(str).map(_norm).isin(exact_towns)
                scope_ids = set(frame.loc[mask, "_row_id"].tolist())
                labels = sorted({
                    str(value).strip()
                    for value in exact_rows["town_or_area"].fillna("").astype(str)
                    if str(value).strip() and str(value).strip().lower() != "nan"
                })
                scope_label = ", ".join(labels)
                recognised = True
                scope_kind = "town"

    # A user-named township/region is a hard geographic constraint for the
    # lower tiers, but exact destination names/aliases stay above it.
    if place_recognised and scope_ids and not matched.empty:
        keep_exact = matched["_tier"].le(TIER_EXACT_ALIAS)
        in_scope = matched["_row_id"].isin(scope_ids & public_ids)
        matched = matched[keep_exact | in_scope].copy()
        matched_ids = set(matched["_row_id"].tolist())

    if recognised and not scope_ids and matched.empty:
        return {
            "results": [],
            "match_summary": {},
            "scope": scope_label,
            "scope_kind": scope_kind,
            "scope_policy": "strict_place_match",
        }

    # Geographic tier - only rows inside the explicitly named place, and only
    # rows the production scope considers public.
    tier4_ids = ((scope_ids & public_ids) if recognised else set()) - matched_ids
    if tier4_ids:
        tier4 = frame[frame["_row_id"].isin(tier4_ids)].copy()
        tier4["_tier"] = TIER_AREA
        tier4["_reason"] = "township/region: " + (scope_label or query_norm)
        matched = pd.concat([matched, tier4], ignore_index=True, sort=False) if not matched.empty else tier4
        matched_ids |= tier4_ids

    matched_categories = {
        label for label, terms in CATEGORY_TERMS.items()
        if any(_phrase_in(query_norm, _norm(term)) for term in terms)
    }

    if (
        matched.empty
        and not recognised
        and not matched_categories
        and _looks_like_unknown_place(text)
    ):
        return {
            "results": [],
            "match_summary": {},
            "scope": text,
            "scope_kind": "unknown",
            "scope_policy": "unknown_place",
        }

    # Semantic tier - only inside the named place when one was recognised, so
    # a city/region query can never drift to another area.
    if len(matched_ids) < int(limit):
        semantic_source = frame[frame["_row_id"].isin(public_ids)].copy()
        if recognised:
            semantic_source = semantic_source[
                semantic_source["_row_id"].isin(scope_ids)
            ]
        if not semantic_source.empty:
            keyword = normalize_query_to_english(text)
            semantic_ids: List[str] = []
            try:
                ranked = rank_destinations(
                    df=semantic_source,
                    category=category,
                    region=region,
                    budget=budget,
                    season=season,
                    keyword=keyword,
                    top_n=max(int(limit) * 4, 60),
                    family_friendly=family_friendly,
                )
                famous_intent = any(term in text.casefold() for term in _POPULAR_TERMS)
                ranked = apply_landmark_priority(ranked, famous_intent=famous_intent, limit=None)
                for _, row in ranked.iterrows():
                    row_id = str(row.get("id", "")).strip()
                    if row_id in index["pos_by_row_id"]:
                        semantic_ids.append(row_id)
            except Exception:
                semantic_ids = []

            extra_rows: List[pd.Series] = []
            seen = set(matched_ids)
            for row_id in semantic_ids:
                if row_id in seen:
                    continue
                seen.add(row_id)
                row = frame.loc[index["pos_by_row_id"][row_id]].copy()
                is_category = bool(matched_categories) and _norm(row.get("category", "")) in {
                    _norm(c) for c in matched_categories
                }
                row["_tier"] = TIER_CATEGORY if is_category else TIER_SEMANTIC
                row["_reason"] = "category/activity match" if is_category else "semantic relevance"
                extra_rows.append(row)
            if extra_rows:
                extra = pd.DataFrame(extra_rows)
                matched = pd.concat([matched, extra], ignore_index=True, sort=False) if not matched.empty else extra

    if matched.empty:
        return {
            "results": [],
            "match_summary": {},
            "scope": scope_label,
            "scope_kind": scope_kind,
            "scope_policy": "strict_place_match" if recognised else "open_catalogue",
        }

    ordered = _order_results(matched, landmark_map)

    famous_intent = any(term in text.casefold() for term in _POPULAR_TERMS)
    bonus_scale = 0.85 if famous_intent else 0.18

    summary: Dict[str, int] = {}
    records: List[Dict[str, Any]] = []
    seen_keys: Set[str] = set()
    seen_names: Set[str] = set()
    for _, row in ordered.iterrows():
        key = _canonical_key(row) or str(row.get("_row_id", ""))
        name_key = _norm(row.get("destination_name") or row.get("name") or "")
        if (key and key in seen_keys) or (name_key and name_key in seen_names):
            continue
        if key:
            seen_keys.add(key)
        if name_key:
            seen_names.add(name_key)
        tier = int(row.get("_tier", TIER_SEMANTIC))
        label = TIER_LABELS.get(tier, "related")
        summary[label] = summary.get(label, 0) + 1
        record = {
            column: (None if (isinstance(value, float) and pd.isna(value)) else value)
            for column, value in row.items()
            if column not in {"_tier", "_reason", "_seq", "_name_len", "_prominence", "_popularity", "_rating"}
        }
        record["search_rank"] = len(records) + 1
        record["match_tier"] = tier
        record["match_type"] = label
        record["match_reason"] = row.get("_reason", "")
        record["photo"] = _http_photo(row.get("image_path", ""))
        source_key = str(row.get("source_destination_id", "")).strip()
        record["landmark_priority_bonus"] = round(
            float(row.get("_prominence", landmark_map.get(source_key, 0.0))) * bonus_scale, 6
        )
        records.append(record)
        if len(records) >= int(limit):
            break

    return {
        "results": records,
        "match_summary": summary,
        "scope": scope_label,
        "scope_kind": scope_kind,
        "scope_policy": "strict_place_match" if recognised else "open_catalogue",
    }
