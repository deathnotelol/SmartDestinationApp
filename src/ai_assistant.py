
import re
from functools import lru_cache
from typing import Dict, List, Tuple, Optional

import pandas as pd

from src.database import get_all_destinations
from src.recommender import rank_destinations
from src.language_mapping import normalize_query_to_english
from src.landmark_ranking import apply_landmark_priority

# ---------------------------------------------------------
# LANGUAGE / INTENT HELPERS
# ---------------------------------------------------------

def _clean_text(text: str) -> str:
    """မေးခွန်းကို normalize လုပ်သည်။"""
    return re.sub(r"\s+", " ", str(text or "").strip().lower())

def _contains_any(text: str, keywords: List[str]) -> bool:
    return any(keyword.lower() in text for keyword in keywords)

def _get_value(place: Dict, *keys, default="N/A"):
    for key in keys:
        value = place.get(key)

        if value is not None and str(value).strip() not in ("", "nan", "None"):
            return value

    return default

@lru_cache(maxsize=1)
def _get_destination_dataframe() -> pd.DataFrame:
    """Database မှ destination data ရယူသည်။"""
    df = get_all_destinations()

    if df.empty:
        return df

    # Populate legacy aliases from enriched CSV fields. Do not create blank
    # region/name columns that silently disable city and region intent filters.
    aliases = {
        "name": ("destination_name",),
        "region": ("state_region",),
        "category": (),
        "budget": ("budget_level",),
        "season": ("best_season",),
    }
    for target, sources in aliases.items():
        if target not in df.columns:
            df[target] = ""
        current = df[target].fillna("").astype(str).str.strip()
        if target == "region":
            current = current.mask(current.str.casefold().isin({"myanmar", "unknown"}), "")
        for source in sources:
            if source in df.columns:
                fallback = df[source].fillna("").astype(str).str.strip()
                current = current.where(current.ne(""), fallback)
        df[target] = current

    return df

def _find_destination(
    df: pd.DataFrame,
    question: str,
) -> Optional[Dict]:
    """မေးခွန်းထဲက destination အမည်ကို ရှာသည်။"""

    q = _clean_text(question)

    if df.empty:
        return None

    # Resolve well-known short names to their canonical dataset records.
    # "Bagan" refers to the main archaeological zone, not a township-level
    # pagoda record such as "Bagan Shwezigon Pagoda".
    destination_aliases = {
        "bagan": "Bagan Archaeological Zone",
        "ပုဂံ": "Bagan Archaeological Zone",
    }

    names = df["name"].fillna("").astype(str)
    for alias, canonical_name in destination_aliases.items():
        if re.search(
            rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])",
            q,
            flags=re.IGNORECASE,
        ):
            canonical = names[
                names.str.strip().str.casefold() == canonical_name.casefold()
            ]
            if not canonical.empty:
                return df.loc[canonical.index[0]].to_dict()

    # Exact name first, then partial name.
    exact = names[names.str.lower() == q]

    if not exact.empty:
        return df.loc[exact.index[0]].to_dict()

    # Longest matching name ကို ဦးစားပေးသည်။
    candidates = []

    for index, name in names.items():
        name = name.strip()

        if len(name) >= 3 and name.lower() in q:
            candidates.append((len(name), index))

    if candidates:
        _, best_index = max(candidates)
        return df.loc[best_index].to_dict()

    # Do not infer a destination from a single shared token such as
    # "Shan" in "Shan State"; that is a region constraint, not a place name.

    return None

# City/area aliases shared by destination filtering and scope reporting.
# Each rule pairs the user-facing aliases with the exact ``town_or_area``
# pattern used for a hard city scope, plus the display label.
AREA_SCOPE_RULES = [
    # Support formal names and common Myanmar query endings (က/မှာ/ရှိ).
    (("မန္တလေးမြို့ပေါ်", "မန္တလေးမြို့", "မန္တလေးမှာ", "မန္တလေးက", "မန္တလေးရှိ", "မန္တလေး", "mandalay city", "in mandalay city", "mandalay"), r"^mandalay$", "Mandalay"),
    (("နေပြည်တော်မြို့", "နေပြည်တော်မှာ", "နေပြည်တော်က", "နေပြည်တော်ရှိ", "နေပြည်တော်", "naypyidaw city", "nay pyi taw city", "naypyidaw", "nay pyi taw"), r"^naypyidaw$", "Naypyidaw"),
    (("တောင်ကြီးမြို့", "တောင်ကြီးမှာ", "တောင်ကြီးက", "တောင်ကြီးရှိ", "တောင်ကြီး", "taunggyi city", "taunggyi"), r"^taunggyi$", "Taunggyi"),
    (("ရန်ကုန်မြို့ပေါ်", "ရန်ကုန်မြို့", "ရန်ကုန်မှာ", "ရန်ကုန်က", "ရန်ကုန်ရှိ", "ရန်ကုန်", "yangon city", "in yangon", "yangon"), r"^yangon$", "Yangon"),
    (("ပုဂံမြို့", "ပုဂံမှာ", "ပုဂံက", "ပုဂံရှိ", "ပုဂံ", "bagan", "nyaung-u"), r"^(?:bagan(?: \(nyaung-u\))?|nyaung-u)$", "Bagan"),
    (("ပြင်ဦးလွင်မှာ", "ပြင်ဦးလွင်က", "ပြင်ဦးလွင်", "pyin oo lwin"), r"^pyin oo lwin$", "Pyin Oo Lwin"),
    (("အမရပူရမှာ", "အမရပူရက", "အမရပူရ", "amarapura"), r"^amarapura$", "Amarapura"),
    (("အင်းဝမှာ", "အင်းဝက", "အင်းဝ", "inwa", "ava"), r"^(?:inwa|ava)$", "Inwa"),
    (("မိုးကုတ်မှာ", "မိုးကုတ်က", "မိုးကုတ်", "mogok"), r"^mogok$", "Mogok"),
    (("မော်လမြိုင်မှာ", "မော်လမြိုင်က", "မော်လမြိုင်", "mawlamyine"), r"^mawlamyine(?: area)?$", "Mawlamyine"),
    (("ဘားအံမှာ", "ဘားအံက", "ဘားအံ", "hpa-an"), r"^hpa-an(?: area)?$", "Hpa-An"),
    (("ချောင်းသာကမ်းခြေ", "ချောင်းသာမှာ", "ချောင်းသာက", "ချောင်းသာ", "chaung tha beach", "chaung tha"), r"^chaung tha$", "Chaung Tha"),
    (("ငွေဆောင်ကမ်းခြေ", "ငွေဆောင်မှာ", "ငွေဆောင်က", "ငွေဆောင်", "ngwe saung beach", "ngwe saung"), r"^ngwe saung$", "Ngwe Saung"),
    (("ပုသိမ်မြို့", "ပုသိမ်မှာ", "ပုသိမ်က", "ပုသိမ်", "pathein city", "pathein"), r"^pathein$", "Pathein"),
]

# A request for an entire state/region must not be narrowed to its capital
# city merely because the city name is part of the region name.
REGION_SCOPE_PHRASES = (
    "mandalay region", "မန္တလေးတိုင်း",
    "yangon region", "ရန်ကုန်တိုင်း",
    "shan state", "ရှမ်းပြည်နယ်",
    "kachin state", "ကချင်ပြည်နယ်",
    "kayin state", "ကရင်ပြည်နယ်",
    "mon state", "မွန်ပြည်နယ်",
    "rakhine state", "ရခိုင်ပြည်နယ်",
    "bago region", "ပဲခူးတိုင်း",
    "sagaing region", "စစ်ကိုင်းတိုင်း",
    "magway region", "မကွေးတိုင်း",
    "ayeyarwady region", "ဧရာဝတီတိုင်း",
    "tanintharyi region", "တနင်္သာရီတိုင်း",
)


def _has_explicit_region_scope(question: str) -> bool:
    q = _clean_text(question)
    return any(term in q for term in REGION_SCOPE_PHRASES)


def _detect_requested_area(question: str) -> str:
    """Return a display label when the user explicitly names a city/area."""
    q = _clean_text(question)
    for terms, _pattern, label in sorted(
        AREA_SCOPE_RULES,
        key=lambda item: max(map(len, item[0])),
        reverse=True,
    ):
        if any(term.casefold() in q for term in terms):
            return label
    return ""


def detect_city_scope(question: str, df: Optional[pd.DataFrame] = None) -> str:
    """Return a recognized city/area label, including any catalogue locality.

    An explicit region/state request is never narrowed to its capital city.
    """
    q = _clean_text(question)
    if _has_explicit_region_scope(q):
        return ""
    for terms, _pattern, label in sorted(
        AREA_SCOPE_RULES,
        key=lambda item: max(map(len, item[0])),
        reverse=True,
    ):
        if any(term.casefold() in q for term in terms):
            return label
    if df is not None and "town_or_area" in df.columns:
        areas = [
            str(value).strip()
            for value in df["town_or_area"].dropna().unique().tolist()
            if str(value).strip()
        ]
        matches = [area for area in areas if _term_present(q, area.casefold())]
        if matches:
            return max(matches, key=len)
    return ""


def _detect_region(df: pd.DataFrame, question: str) -> str:
    """မေးခွန်းထဲမှ Region / State ကို ရှာသည်။"""

    q = _clean_text(question)

    region_values = pd.Series("", index=df.index, dtype="object")
    for column in ("state_region", "region"):
        if column in df.columns:
            values = df[column].fillna("").astype(str).str.strip()
            region_values = region_values.where(region_values.ne(""), values)

    regions = [
        value for value in region_values.unique().tolist()
        if value and value.casefold() not in {"nan", "none", "n/a"}
    ]

    regions = sorted(regions, key=len, reverse=True)

    for region in regions:
        if region.lower() in q:
            return region

    # English and Myanmar location aliases. A short Myanmar place reference
    # such as "မန္တလေးက" must still activate a hard region filter.
    aliases = {
        "နေပြည်တော်မြို့": "Naypyidaw Union Territory",
        "နေပြည်တော်": "Naypyidaw Union Territory",
        "nay pyi taw": "Naypyidaw Union Territory",
        "naypyidaw": "Naypyidaw Union Territory",
        "မန္တလေးတိုင်းဒေသကြီး": "Mandalay Region",
        "မန္တလေးတိုင်း": "Mandalay Region",
        "မန္တလေး": "Mandalay Region",
        "mandalay": "Mandalay Region",
        "ပုဂံ": "Mandalay Region",
        "bagan": "Mandalay Region",
        "ရန်ကုန်တိုင်းဒေသကြီး": "Yangon Region",
        "ရန်ကုန်တိုင်း": "Yangon Region",
        "ရန်ကုန်": "Yangon Region",
        "yangon": "Yangon Region",
        "ပဲခူးတိုင်းဒေသကြီး": "Bago Region",
        "ပဲခူးတိုင်း": "Bago Region",
        "ပဲခူး": "Bago Region",
        "bago": "Bago Region",
        "စစ်ကိုင်းတိုင်းဒေသကြီး": "Sagaing Region",
        "စစ်ကိုင်းတိုင်း": "Sagaing Region",
        "စစ်ကိုင်း": "Sagaing Region",
        "sagaing": "Sagaing Region",
        "မကွေးတိုင်းဒေသကြီး": "Magway Region",
        "မကွေးတိုင်း": "Magway Region",
        "မကွေး": "Magway Region",
        "magway": "Magway Region",
        "ဧရာဝတီတိုင်းဒေသကြီး": "Ayeyarwady Region",
        "ဧရာဝတီတိုင်း": "Ayeyarwady Region",
        "ဧရာဝတီ": "Ayeyarwady Region",
        "ayeyarwady": "Ayeyarwady Region",
        "တနင်္သာရီတိုင်းဒေသကြီး": "Tanintharyi Region",
        "တနင်္သာရီတိုင်း": "Tanintharyi Region",
        "တနင်္သာရီ": "Tanintharyi Region",
        "tanintharyi": "Tanintharyi Region",
        "ရှမ်းပြည်နယ်": "Shan State",
        "ရှမ်း": "Shan State",
        "shan": "Shan State",
        "တောင်ကြီးမြို့": "Shan State",
        "တောင်ကြီး": "Shan State",
        "taunggyi": "Shan State",
        "ကချင်ပြည်နယ်": "Kachin State",
        "ကချင်": "Kachin State",
        "kachin": "Kachin State",
        "မွန်ပြည်နယ်": "Mon State",
        "မွန်": "Mon State",
        "mon": "Mon State",
        "ရခိုင်ပြည်နယ်": "Rakhine State",
        "ရခိုင်": "Rakhine State",
        "rakhine": "Rakhine State",
        "ကရင်ပြည်နယ်": "Kayin State",
        "ကရင်": "Kayin State",
        "kayin": "Kayin State",
        "ကယားပြည်နယ်": "Kayah State",
        "ကယား": "Kayah State",
        "ကယားပြည်": "Kayah State",
        "ကယား": "Kayah State",
        "kayah": "Kayah State",
        "ချင်းပြည်နယ်": "Chin State",
        "ချင်း": "Chin State",
        "chin": "Chin State",
    }

    # Longer aliases first prevents a short name from shadowing a full region.
    for alias, region in sorted(aliases.items(), key=lambda item: len(item[0]), reverse=True):
        if alias in q:
            match = next(
                (r for r in regions if r.casefold() == region.casefold()),
                None,
            )
            if match:
                return match

    return "All"


def _filter_recommendation_candidates(
    df: pd.DataFrame,
    question: str,
) -> pd.DataFrame:
    """
    Apply a strict city/area scope before ranking. A region is not a city:
    Mandalay city must not return Bagan, Pyin Oo Lwin, or other Mandalay
    Region destinations. Keep regional queries broad only when no city is
    explicitly named.
    """
    if df is None or df.empty:
        return df

    q = _clean_text(question)
    candidates = df.copy()

    # Generated regional templates are retained for audit but excluded from
    # public recommendations unless the exact template name was requested.
    name_column = "destination_name" if "destination_name" in candidates.columns else "name"
    if name_column in candidates.columns:
        names = candidates[name_column].fillna("").astype(str).str.strip()
        template_name = names.str.match(
            r"^.+ (?:Shwezigon Pagoda|Myoma Central Market|Heritage Monastery|Hilltop Viewpoint)$",
            case=False,
            na=False,
        )
        explicitly_named = names.map(
            lambda value: bool(value) and value.casefold() in q
        )
        candidates = candidates.loc[~template_name | explicitly_named].copy()

    # City/area aliases map to the actual town_or_area values in the dataset.
    # These checks use the original Myanmar text as well as translated English.
    area_column = "town_or_area" if "town_or_area" in candidates.columns else None
    destination_names = (
        candidates[name_column].fillna("").astype(str).str.strip()
        if name_column in candidates.columns
        else pd.Series("", index=candidates.index)
    )
    areas = (
        candidates[area_column].fillna("").astype(str).str.strip().str.casefold()
        if area_column
        else pd.Series("", index=candidates.index)
    )

    # A request for an entire state/region must not be narrowed to its
    # capital city merely because the city name is part of the region name.
    has_explicit_region_scope = _has_explicit_region_scope(q)

    city_scope_applied = False
    for aliases, pattern, _label in sorted(
        AREA_SCOPE_RULES,
        key=lambda item: max(map(len, item[0])),
        reverse=True,
    ):
        if not has_explicit_region_scope and any(alias.casefold() in q for alias in aliases):
            area_mask = areas.str.fullmatch(pattern, case=False, na=False)
            # Never fall back to the whole catalogue when a city is named.
            # An empty city result is safer than recommending another city.
            candidates = candidates.loc[area_mask].copy()
            city_scope_applied = True
            break

    # Support every locality present in the dataset, not only the small set of
    # hand-written popular-city aliases above. Exact phrase matching prevents
    # arbitrary text fragments from being interpreted as a township.
    if not city_scope_applied and not has_explicit_region_scope and area_column:
        available_areas = [
            area for area in areas.dropna().unique().tolist()
            if area and area not in {"nan", "none", "null"}
        ]
        area_matches = [area for area in available_areas if _term_present(q, area)]
        if area_matches:
            selected_area = max(area_matches, key=len)
            candidates = candidates.loc[areas.eq(selected_area)].copy()

    popular_intent = _contains_any(q, [
        "famous", "popular", "well-known", "well known", "top attractions",
        "နာမည်ကြီး", "လူသိများ", "ထင်ရှား", "အထင်ကရ",
    ])
    if popular_intent and "popularity_level" in candidates.columns:
        high_popularity = candidates[
            candidates["popularity_level"].fillna("").astype(str).str.casefold().eq("high")
        ].copy()
        if len(high_popularity) >= 5:
            candidates = high_popularity

    return candidates


def _diversify_by_area(results: pd.DataFrame, top_n: int = 5) -> pd.DataFrame:
    """Prefer one high-ranked destination per town/area before filling the list."""
    if results is None or results.empty or "town_or_area" not in results.columns:
        return results.head(top_n) if results is not None else results

    ordered = results.copy()
    if "match_score" in ordered.columns:
        ordered = ordered.sort_values("match_score", ascending=False, kind="stable")

    selected_indices = []
    seen_areas = set()
    for index, row in ordered.iterrows():
        area = _clean_text(row.get("town_or_area", "")).casefold()
        if not area or area not in seen_areas:
            selected_indices.append(index)
            if area:
                seen_areas.add(area)
        if len(selected_indices) >= top_n:
            break

    if len(selected_indices) < top_n:
        for index in ordered.index:
            if index not in selected_indices:
                selected_indices.append(index)
            if len(selected_indices) >= top_n:
                break

    return ordered.loc[selected_indices].head(top_n).reset_index(drop=True)


def _term_present(text: str, term: str) -> bool:
    """Match an alias without false substrings.

    ASCII single words/phrases are matched on word boundaries so that "sea"
    does not match "season" and "hill" does not match "chill". Myanmar text
    has no word boundaries and is matched as a plain substring.
    """
    term = str(term or "").casefold()
    if not term:
        return False
    if re.fullmatch(r"[a-z0-9][a-z0-9 '\-]*", term):
        return re.search(
            rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])",
            text,
        ) is not None
    return term in text


def _detect_category(df: pd.DataFrame, question: str) -> str:
    """Category ကို English / Myanmar keyword ဖြင့် ခွဲခြားသည်။"""

    q = _clean_text(question)

    categories = (
        df["category"]
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )

    # Alias values must match the real category labels used by the dataset
    # (Culture / History / Shopping / Adventure / Food and drink). More
    # specific entertainment wording is checked before the broader nature
    # aliases so that "water park" is not treated as outdoor nature.
    category_aliases = {
        "Entertainment": [
            "entertainment", "water park", "amusement park", "theme park",
            "karaoke", "nightlife", "ကစားကွင်း", "ရေပန်းဥယျာဉ်",
        ],
        "Religious": [
            "religious", "religion", "pagoda", "temple", "monastery",
            "stupa", "pilgrimage", "buddha",
            "ဘုရား", "စေတီ", "ဘုရားဖူး", "ဘာသာရေး",
        ],
        "Beach": [
            "beach", "seaside", "seashore", "coast", "coastal", "island",
            "ကမ်းခြေ", "ပင်လယ်", "ကျွန်း",
        ],
        "Nature": [
            "nature", "natural", "scenic", "wildlife", "forest", "lake",
            "waterfall", "mountain", "cave", "river", "trekking", "hiking",
            "national park", "botanical garden", "hot spring",
            # Avoid the bare "တော" / "တောင်" forms: they occur inside place
            # names such as "နေပြည်တော်" (Naypyidaw) and "တောင်ကြီး"
            # (Taunggyi), which wrongly forced a Nature category.
            "သဘာဝ", "ရေကန်", "ရေတံခွန်", "သစ်တော", "တောင်တန်း", "တောအုပ်",
        ],
        "Culture": [
            "culture", "cultural", "heritage", "tradition", "traditional",
            "ethnic", "craft", "village",
            "ယဉ်ကျေးမှု", "ရိုးရာ",
        ],
        "History": [
            "history", "historical", "historic", "ancient",
            "archaeological", "colonial", "ruins", "palace", "fort",
            "သမိုင်း", "သမိုင်းဝင်", "ရှေးဟောင်း",
        ],
        "Shopping": [
            "shopping", "market", "bazaar", "souvenir", "mall",
            "ဈေး", "ဆိုင်", "ဈေးဝယ်",
        ],
        "Adventure": [
            "adventure", "adventurous", "extreme",
            "စွန့်စားခန်း",
        ],
        "Food and drink": [
            "food", "cuisine", "dining", "culinary", "restaurant", "foodie",
            "အစားအသောက်", "အစားအစာ",
        ],
    }

    for category, aliases in category_aliases.items():
        if any(_term_present(q, alias) for alias in aliases):
            match = next(
                (
                    c for c in categories
                    if c.lower() == category.lower()
                ),
                None,
            )

            if match:
                return match

    for category in categories:
        if category.lower() in q:
            return category

    return "All"

def _detect_budget(question: str) -> str:
    q = _clean_text(question)

    if _contains_any(q, [
        "low budget",
        "low cost",
        "low-cost",
        "cheap",
        "budget friendly",
        "budget-friendly",
        "on a budget",
        "under my budget",
        "within my budget",
        "in my budget",
        "affordable",
        "စျေးသက်သာ",
        "ဈေးသက်သာ",
        "ငွေနည်း",
        "ဘတ်ဂျက်နည်း",
        "ကုန်ကျစရိတ်အနည်းဆုံး",
        "ကုန်ကျစရိတ်နည်း",
        "အနည်းဆုံးကုန်ကျစရိတ်",
        "အသက်သာဆုံး",
        "စရိတ်အသက်သာဆုံး",
        "အကုန်အကျနည်း",
        "ငွေအနည်းဆုံး",
        "သက်သာဆုံး",
    ]):
        return "Low"

    if _contains_any(q, [
        "medium budget",
        "moderate budget",
        "အလယ်အလတ်",
    ]):
        return "Medium"

    if _contains_any(q, [
        "high budget",
        "luxury",
        "expensive",
        "ဇိမ်ခံ",
    ]):
        return "High"

    return "All"

def _detect_season(question: str) -> str:
    q = _clean_text(question)

    if _contains_any(q, [
        "summer",
        "hot season",
        "နွေရာသီ",
    ]):
        return "Summer"

    if _contains_any(q, [
        "rainy",
        "monsoon",
        "မိုးရာသီ",
    ]):
        return "Rainy"

    if _contains_any(q, [
        "winter",
        "cold season",
        "ဆောင်းရာသီ",
    ]):
        return "Winter"

    return "All"

# ---------------------------------------------------------
# RESPONSE HELPERS
# ---------------------------------------------------------

def _detect_language(question: str) -> str:
    """မေးခွန်းထဲတွင် မြန်မာ Unicode ပါဝင်မှုကို စစ်၍ ဘာသာစကားရွေးသည်။"""
    return "my" if re.search(r"[\u1000-\u109F]", str(question or "")) else "en"


def _clean_enriched_display(value: str, kind: str = "") -> str:
    """Remove known catalogue boilerplate while preserving destination-specific text."""
    text = str(value or "").strip()
    if not text:
        return ""

    if kind == "activities":
        boilerplate = [
            r"Visit the listed attraction and take time to observe its setting and notable features\.?",
            r"Explore the natural surroundings on foot where paths and local conditions allow\.?",
            r"Learn about local customs and community life respectfully\.?",
            r"Look for locally made crafts and learn about traditional techniques where available\.?",
            r"Allow time for landscape, architecture, or everyday local-life photography; follow site rules\.?",
        ]
        for pattern in boilerplate:
            text = re.sub(pattern, "", text, flags=re.IGNORECASE)

    elif kind == "planning":
        text = re.sub(
            r"General seasonal guidance:\s*[^.]*?(?:\(months:\s*[^)]*\))?\.?",
            "",
            text,
            flags=re.IGNORECASE,
        )

    elif kind == "experience":
        # Remove generated catalogue boilerplate; use structured fields below.
        text = re.sub(
            r".+? is catalogued as an? .+? attraction in .+?\.\s*"
            r"Its recorded setting is .+? and its travel category is .+\.\s*"
            r"The catalogue associates it with .+?\.?$",
            "",
            text,
            flags=re.IGNORECASE,
        )

    elif kind == "visitor":
        text = re.sub(
            r"^Visitor fit in the catalogue:\s*",
            "",
            text,
            flags=re.IGNORECASE,
        )

    return re.sub(r"\s+", " ", text).strip(" ;,.-")


def _format_destination(place: Dict, language: str = "en") -> str:
    """Format the destination record and its enriched planning fields."""
    name = _get_value(place, "name")
    region = _get_value(place, "region", "state_region")
    category = _get_value(place, "category")
    budget = _get_value(place, "budget", "budget_level")
    season = _get_value(place, "best_season", "season")
    description = _get_value(place, "description", default="")
    rating = _get_value(place, "rating", "user_rating")
    # Prefer the source CSV's human-readable duration range; legacy numeric
    # recommended_days may contain only a stale minimum.
    days = _get_value(place, "recommended_duration", "recommended_days")
    experience = _get_value(place, "experience_profile", default="")
    activities = _get_value(place, "activity_details", "activity_tags", default="")
    visitor_fit = _get_value(place, "visitor_fit", default="")
    planning = _get_value(place, "planning_guidance", default="")
    recommendation = _get_value(place, "recommendation_text", default="")

    # The enriched catalogue may repeat the short description at the start
    # of the experience profile. Remove that duplicate instead of displaying
    # the same sentence twice.
    if description and experience.casefold().startswith(str(description).casefold()):
        experience = experience[len(str(description)):].lstrip(" .;:-")
    experience = _clean_enriched_display(experience, "experience")
    if not experience:
        attraction = _get_value(place, "attraction_type", default="")
        area = _get_value(place, "town_or_area", default="")
        landscape = _get_value(place, "landscape_type", default="")
        themes = _get_value(place, "travel_style_tags", "tags", default="")
        profile_parts = []
        if attraction and area:
            profile_parts.append(f"{attraction} attraction in {area}")
        elif attraction:
            profile_parts.append(f"{attraction} attraction")
        if landscape:
            profile_parts.append(f"Setting: {landscape}")
        if themes:
            profile_parts.append("Travel themes: " + str(themes).replace(";", ", "))
        experience = ". ".join(profile_parts)

    activities = _clean_enriched_display(activities, "activities")
    if not activities:
        activities = _clean_enriched_display(
            _get_value(place, "activity_tags", default=""), "activities"
        )
    visitor_fit = _clean_enriched_display(visitor_fit, "visitor")
    planning = _clean_enriched_display(planning, "planning")

    # Some legacy recommendation_text rows are serialized copies of the
    # same metadata already displayed above, not additional advice.
    recommendation_prefix = " ".join(
        str(value).strip()
        for value in (name, category, _get_value(place, "attraction_type", default=""),
                      _get_value(place, "landscape_type", default=""))
        if str(value).strip() and str(value).strip().lower() not in {"n/a", "none"}
    ).casefold()
    if recommendation_prefix and str(recommendation).casefold().startswith(recommendation_prefix):
        recommendation = ""

    cost = _get_value(place, "est_cost_mmk", default=None)
    try:
        numeric_cost = float(cost) if cost is not None else 0
    except (ValueError, TypeError):
        numeric_cost = 0
    if numeric_cost > 0:
        cost_text = f"{int(numeric_cost):,} MMK/day"
    else:
        cost_tier = _get_value(place, "estimated_cost_tier", default=None)
        cost_text = (
            str(cost_tier)
            if cost_tier and str(cost_tier).lower() not in ("none", "nan", "n/a")
            else ("အချက်အလက်မရှိသေးပါ" if language == "my" else "Not available")
        )

    missing = {"", "nan", "none", "n/a"}
    def present(value):
        return str(value).strip() not in missing

    if language == "my":
        lines = [
            f"### {name}",
            "",
            f"- **တိုင်းဒေသကြီး / ပြည်နယ်:** {region}",
            f"- **အမျိုးအစား:** {category}",
            f"- **ခရီးစရိတ်အဆင့်:** {budget}",
            f"- **ခန့်မှန်းကုန်ကျစရိတ်:** {cost_text}",
            f"- **သွားရောက်ရန် သင့်တော်သောရာသီ:** {season}",
            f"- **အကြံပြုကြာချိန်:** {days}",
            f"- **အဆင့်သတ်မှတ်ချက်:** {rating}",
        ]
        sections = [
            ("နေရာအကြောင်း", description),
            ("အတွေ့အကြုံပုံစံ", experience),
            ("လုပ်ဆောင်နိုင်သည့်အရာများ", activities),
            ("သင့်တော်သောခရီးသွားများ", visitor_fit),
            ("ခရီးစဉ်စီစဉ်ရန် အကြံပြုချက်", planning),
            ("AI အကြံပြုချက်", recommendation),
        ]
    else:
        lines = [
            f"### {name}",
            "",
            f"- **Region:** {region}",
            f"- **Category:** {category}",
            f"- **Budget:** {budget}",
            f"- **Estimated cost:** {cost_text}",
            f"- **Best season:** {season}",
            f"- **Recommended duration:** {days}",
            f"- **Rating:** {rating}",
        ]
        sections = [
            ("About this destination", description),
            ("Experience profile", experience),
            ("Things to do", activities),
            ("Suitable visitors", visitor_fit),
            ("Planning guidance", planning),
            ("Recommendation", recommendation),
        ]

    for heading, value in sections:
        if present(value):
            lines.extend(["", f"**{heading}**", "", str(value).strip()])

    return "\n".join(lines) + "\n"


def _format_recommendations(
    results: pd.DataFrame,
    intro: str,
    language: str = "en",
) -> str:
    """Format ranked destinations without cutting enriched field values."""
    if results is None or results.empty:
        if language == "my":
            return f"{intro}\n\nသက်ဆိုင်ရာ ခရီးသွားနေရာကို database ထဲတွင် ရှာမတွေ့သေးပါ။"
        return f"{intro}\n\nNo matching destinations were found in the database."

    results = results.copy()
    ranking_column = (
        "match_score" if "match_score" in results.columns
        else "similarity_score" if "similarity_score" in results.columns
        else None
    )
    if ranking_column:
        results[ranking_column] = pd.to_numeric(
            results[ranking_column], errors="coerce"
        ).fillna(0)
        results = results.sort_values(
            ranking_column, ascending=False, kind="stable"
        )

    missing = {"", "nan", "none", "n/a"}
    def value(row, *keys):
        for key in keys:
            item = row.get(key, "")
            if item is not None and str(item).strip().lower() not in missing:
                return str(item).strip()
        return ""

    lines = [intro, ""]
    for index, (_, row) in enumerate(results.head(5).iterrows(), start=1):
        name = value(row, "name") or "Unknown"
        region = value(row, "region") or "N/A"
        category = value(row, "category") or "N/A"
        budget = value(row, "budget") or "N/A"
        experience = value(row, "experience_profile")
        description = value(row, "description")
        if description and experience.casefold().startswith(description.casefold()):
            experience = experience[len(description):].lstrip(" .;:-")
        experience = _clean_enriched_display(experience, "experience")
        if not experience:
            attraction = value(row, "attraction_type")
            area = value(row, "town_or_area")
            landscape = value(row, "landscape_type")
            themes = value(row, "travel_style_tags", "tags")
            profile_parts = []
            if attraction and area:
                profile_parts.append(f"{attraction} attraction in {area}")
            elif attraction:
                profile_parts.append(f"{attraction} attraction")
            if landscape:
                profile_parts.append(f"Setting: {landscape}")
            if themes:
                profile_parts.append("Travel themes: " + themes.replace(";", ", "))
            experience = ". ".join(profile_parts)

        # Prefer concise source activity tags over generic generated prose.
        activities = _clean_enriched_display(
            value(row, "activity_tags", "travel_style_tags", "activity_details"),
            "activities",
        )
        if not activities:
            activities = _clean_enriched_display(
                value(row, "activity_details"), "activities"
            )
        visitors = _clean_enriched_display(
            value(row, "visitor_fit", "family_friendly_estimate"), "visitor"
        )
        season = value(row, "best_season", "season")
        planning = _clean_enriched_display(value(row, "planning_guidance"), "planning")

        if language == "my":
            lines.extend([
                f"**{index}. {name}**",
                f"- **တိုင်းဒေသကြီး / ပြည်နယ်:** {region}",
                f"- **မြို့ / ဒေသ:** {value(row, 'town_or_area') or 'အချက်အလက်မရှိသေးပါ'}",
                f"- **အမျိုးအစား:** {category}",
                f"- **ခရီးစရိတ်အဆင့်:** {budget}",
            ])
            labels = [
                ("အတွေ့အကြုံပုံစံ", experience),
                ("လုပ်ဆောင်နိုင်သည့်အရာများ", activities),
                ("သင့်တော်သောခရီးသွားများ", visitors),
                ("သင့်တော်သောရာသီ", season),
                ("ခရီးစဉ်စီစဉ်ရန်", planning),
            ]
        else:
            lines.extend([
                f"**{index}. {name}**",
                f"- **Region:** {region}",
                f"- **Town / Area:** {value(row, 'town_or_area') or 'Not available'}",
                f"- **Category:** {category}",
                f"- **Budget:** {budget}",
            ])
            labels = [
                ("Experience", experience),
                ("Activities", activities),
                ("Suitable visitors", visitors),
                ("Best season", season),
                ("Planning guidance", planning),
            ]

        for label, item in labels:
            if item:
                lines.append(f"- **{label}:** {item}")
        lines.append("")

    if language == "my":
        lines.append(
            "*AI အဆင့်သတ်မှတ်ရမှတ်သည် နေရာများကို စီစဉ်ပေးသည့် ranking တန်ဖိုးသာဖြစ်ပြီး "
            "ခရီးသွားအတွေ့အကြုံ၏ အောင်မြင်နိုင်ခြေ ရာခိုင်နှုန်း မဟုတ်ပါ။*"
        )
    else:
        lines.append(
            "*The AI ranking score orders candidates; it is not a probability "
            "or a guarantee of travel experience.*"
        )
    return "\n".join(lines)

def _get_recommendation_method(
    results: pd.DataFrame,
    default: str = "TF-IDF",
) -> str:
    """Return the method actually used by the ranking function."""
    if (
        results is not None
        and not results.empty
        and "recommendation_method" in results.columns
    ):
        methods = (
            results["recommendation_method"]
            .dropna()
            .astype(str)
            .str.strip()
        )
        methods = methods[methods != ""]
        if not methods.empty:
            return methods.iloc[0]
    return default


def _merge_unique(
    primary: pd.DataFrame,
    secondary: pd.DataFrame,
    top_n: int,
) -> pd.DataFrame:
    """Combine two ranked frames, keeping the first occurrence of each place."""
    frames = [
        frame for frame in (primary, secondary)
        if frame is not None and not frame.empty
    ]
    if not frames:
        return pd.DataFrame()
    if len(frames) == 1:
        return frames[0].head(top_n).reset_index(drop=True)

    combined = pd.concat(frames, ignore_index=True)
    for key in ("destination_id", "source_destination_id", "name"):
        if key in combined.columns:
            values = (
                combined[key].fillna("").astype(str).str.strip().str.casefold()
            )
            if values.ne("").all():
                combined = combined.loc[~values.duplicated(keep="first")]
                break
    return combined.head(top_n).reset_index(drop=True)


def _rank_with_fallback(
    df: pd.DataFrame,
    *,
    region: str,
    category: str,
    budget: str,
    season: str,
    family_intent: bool,
    keyword: str,
    top_n: int = 5,
    broaden_df: Optional[pd.DataFrame] = None,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    """
    Rank destinations, then recover from an empty result with same-area matches.

    Geographic scope stays a hard requirement: the requested city/region is
    never widened while an exact-area result exists. Category, budget and
    season are soft preferences that are relaxed only when the strict search
    returns nothing (season, then budget, then category, so the core category
    intent survives longest). Relaxation stops as soon as any same-area result
    appears, so the list is never padded with off-intent places. Every
    relaxation is reported back so the response can explain the fallback
    instead of presenting it as an exact match.
    """
    current = {"category": category, "budget": budget, "season": season}
    info: Dict[str, object] = {
        "fallback": False,
        "relaxed": [],
        "widened_area": False,
    }

    results = rank_destinations(
        df=df, region=region, category=category, budget=budget,
        season=season, family_friendly=family_intent, keyword=keyword,
        top_n=top_n,
    )
    if results is None:
        results = pd.DataFrame()

    for field in ("season", "budget", "category"):
        if not results.empty:
            break
        if current[field] == "All":
            continue
        current[field] = "All"
        extra = rank_destinations(
            df=df, region=region, category=current["category"],
            budget=current["budget"], season=current["season"],
            family_friendly=family_intent, keyword=keyword, top_n=top_n,
        )
        if extra is None or extra.empty:
            continue
        results = _merge_unique(results, extra, top_n)
        info["fallback"] = True
        info["relaxed"] = list(info["relaxed"]) + [field]

    # Only when the precise area returns nothing at all do we widen to the
    # surrounding region, and the response says so.
    if results.empty and broaden_df is not None and not broaden_df.empty:
        widened = rank_destinations(
            df=broaden_df, region=region, category=category, budget=budget,
            season=season, family_friendly=family_intent, keyword=keyword,
            top_n=top_n,
        )
        if widened is not None and not widened.empty:
            results = widened
            info["fallback"] = True
            info["widened_area"] = True

    return results, info


_FALLBACK_LABELS_MY = {
    "category": "အမျိုးအစား", "budget": "ခရီးစရိတ်", "season": "ရာသီ",
}
_FALLBACK_LABELS_EN = {
    "category": "category", "budget": "budget", "season": "season",
}


def _fallback_note(info: Dict[str, object], language: str) -> str:
    """Explain, in the user's language, when results had to be broadened."""
    if not info or not info.get("fallback"):
        return ""

    if info.get("widened_area"):
        if language == "my":
            return (
                "\n\n*(တောင်းဆိုထားသော ဒေသအတွင်း ကိုက်ညီသည့်နေရာ မတွေ့သဖြင့် "
                "ပတ်ဝန်းကျင်ရှိ အနီးစပ်ဆုံးနေရာများကို ပြသထားပါသည်။)*"
            )
        return (
            "\n\n*(No destination matched inside the requested area, so the "
            "closest destinations from the surrounding region are shown instead.)*"
        )

    fields = [
        field for field in (info.get("relaxed") or [])
        if field in _FALLBACK_LABELS_EN
    ]
    if not fields:
        return ""

    if language == "my":
        labels = ", ".join(_FALLBACK_LABELS_MY[field] for field in fields)
        return (
            f"\n\n*(တောင်းဆိုထားသော {labels} အတွက် ကိုက်ညီသည့်နေရာ အနည်းငယ်သာရှိသဖြင့် "
            "တူညီသောဒေသအတွင်းမှ အခြားနေရာများကို ဖြည့်စွက်ပြသထားပါသည်။)*"
        )
    labels = ", ".join(_FALLBACK_LABELS_EN[field] for field in fields)
    return (
        f"\n\n*(Few exact matches for the requested {labels}; additional "
        "destinations from the same area are included to complete the list.)*"
    )


# ---------------------------------------------------------
# MAIN ASSISTANT
# ---------------------------------------------------------

def ask_about_destination(
    place: Dict,
    question: str,
    chat_history: List[Dict[str, str]] | None = None,
    provider_mode: str = "Auto",
    openrouter_model: str = "",
    provider_only: List[str] | None = None,
    allow_fallbacks: bool = False,
    enable_reasoning: bool = False,
) -> Tuple[str, str]:
    """
    API-free bilingual Myanmar Travel Assistant.

    English questions receive English responses; Myanmar questions receive
    Myanmar responses. Legacy API parameters remain for app.py compatibility.
    """

    cleaned_q = (question or "").strip()
    language = _detect_language(cleaned_q)

    if not cleaned_q:
        return (
            "မေးခွန်းတစ်ခု ရိုက်ထည့်ပေးပါ။" if language == "my"
            else "Please enter a question.",
            "Input Prompt",
        )

    df = _get_destination_dataframe()

    if df.empty:
        return (
            "Database ထဲမှာ destination data မရှိသေးပါ။"
            if language == "my"
            else "There are no destination records in the database yet.",
            "Database",
        )

    # Convert Myanmar destination names and terms into English.
    normalized_q = normalize_query_to_english(cleaned_q)
    q = _clean_text(normalized_q)

    # Similar-destination intent must be checked before general information
    # intent because Myanmar questions may contain both "အကြောင်း" and
    # "တူညီတဲ့နေရာ" in the same sentence.
    # Similarity mode is only for explicit comparison requests.
    # Generic "recommend/find good places" requests must rank by intent,
    # region, category, season and budget instead of using a stale anchor.
    similar_intent = _contains_any(q, [
        "similar", "similarity", "similar to", "like this",
        "related places", "alternative destinations", "places like",
        "ဆင်တူ", "ဆင်တူတဲ့", "တူတဲ့နေရာ", "တူညီ",
        "အလားတူ", "နဲ့တူ", "လိုမျိုး",
    ])

    list_intent = _contains_any(q, [
        "where should", "where can", "places in", "destinations in",
        "show me", "list", "find places", "recommend places",
        "ဘယ်နေရာ", "ဘယ်ကို", "နေရာတွေ", "ပြပေး", "ရှာပေး",
        "နေရာများ", "ခရီးသွားနေရာ",
    ])

    info_intent = _contains_any(q, [
        "about", "information", "tell me", "describe", "details",
        "အကြောင်း", "အချက်အလက်", "ရှင်းပြ", "ပြောပြ",
    ])

    itinerary_intent = _contains_any(q, [
        "itinerary", "travel plan", "trip plan", "plan a trip",
        "ခရီးစဉ်", "ခရီးစီစဉ်", "ရက်တာ",
    ])

    # Keep both normalized English and the original Myanmar wording so
    # filters still work when a phrase is not covered by the translation map.
    filter_query = f"{normalized_q} {cleaned_q}"
    region = _detect_region(df, filter_query)
    category = _detect_category(df, filter_query)
    budget = _detect_budget(filter_query)
    season = _detect_season(filter_query)
    family_intent = _contains_any(_clean_text(filter_query), [
        "family", "family-friendly", "family friendly", "children", "kids",
        "with children", "မိသားစု", "ကလေး", "ကလေးများ",
    ])
    popular_intent = _contains_any(_clean_text(filter_query), [
        "famous", "popular", "well-known", "well known", "top attractions",
        "နာမည်ကြီး", "လူသိများ", "ထင်ရှား", "အထင်ကရ",
    ])
    # Apply geographic scope to the user's original wording. The translated
    # query may expand a city name into its parent region (e.g. "Mandalay
    # Region"), which must not override a more precise city-level request.
    recommendation_df = _filter_recommendation_candidates(df, cleaned_q)
    # When a city/area narrowed the catalogue, the full frame is kept as a
    # region-level fallback that is only used if the precise area is empty.
    broaden_df = df if len(recommendation_df) < len(df) else None
    requested_area = _detect_requested_area(cleaned_q)

    mentioned_place = _find_destination(df, normalized_q)

    # Do not let a previously selected destination override a new
    # free-form request that clearly describes region/category/budget/season.
    # Use the chat's selected place only for an actual destination lookup or
    # an otherwise context-dependent follow-up such as "show similar places".
    has_explicit_request_filters = (
        region != "All" or category != "All"
        or budget != "All" or season != "All" or family_intent
    )
    selected_place = mentioned_place
    general_recommendation_terms = [
        "nature", "scenic", "family-friendly", "family friendly", "family", "children", "kids", "relaxing", "adventure",
        "beach", "island", "budget", "cheap", "affordable", "winter",
        "summer", "rainy", "places in", "destinations in", "recommend",
        "suggest", "သဘာဝ", "မိသားစု", "အပန်းဖြေ", "ကမ်းခြေ",
        "ပင်လယ်", "စျေးသက်သာ", "ဈေးသက်သာ", "ဆောင်းရာသီ", "ကလေးများ",
    ]
    is_general_recommendation = _contains_any(
        q, general_recommendation_terms
    )
    if has_explicit_request_filters or is_general_recommendation:
        selected_place = None
    elif (
        selected_place is None
        and isinstance(place, dict)
        and place
    ):
        selected_place = place

    # 1. Similar destination recommendation.
    # This branch intentionally takes priority over destination information.
    if similar_intent:
        if selected_place:
            destination_name = str(selected_place.get("name", "")).strip()
            if not destination_name:
                destination_name = "the selected destination"

            results = rank_destinations(
        df=recommendation_df,
                keyword=destination_name,
                region=region if region != "All" else "All",
                category=category,
                budget=budget,
                season=season,
                family_friendly=family_intent,
                top_n=5,
            )

            if language == "my":
                intro = (
                    f"**{destination_name}** နဲ့ ဆင်တူတဲ့ "
                    "ခရီးသွားနေရာ ၅ ခုကို ရှာပေးထားပါတယ်။"
                )
            else:
                intro = (
                    f"Here are 5 destinations similar to "
                    f"**{destination_name}**."
                )

            answer = _format_recommendations(results, intro, language)
            return (
                answer,
                f"AI Recommendation Model ({_get_recommendation_method(results, 'Autoencoder + TF-IDF / TF-IDF fallback')})",
            )

        # A reference destination is optional. When users describe a travel
        # style, region, category, season or budget, rank the whole catalogue
        # from that query instead of forcing a clarification question.
        results, fallback_info = _rank_with_fallback(
            recommendation_df,
            category=category,
            region=region,
            budget=budget,
            season=season,
            family_friendly=family_intent,
            keyword=filter_query,
            top_n=5,
            broaden_df=broaden_df,
        )
        if language == "my":
            intro = "**သင့်မေးခွန်းနဲ့ ကိုက်ညီတဲ့ ခရီးသွားနေရာများ** ကို AI model က ရွေးချယ်ပေးထားပါတယ်။"
        else:
            intro = "Here are destinations ranked by how well they match your travel request."
        intro += _fallback_note(fallback_info, language)
        return (
            _format_recommendations(results, intro, language),
            f"AI Recommendation Model ({_get_recommendation_method(results)})",
        )

    # 2. Destination information.
    if selected_place and (
        info_intent
        or itinerary_intent
        or (
            mentioned_place
            and not list_intent
            and category == "All"
            and budget == "All"
            and season == "All"
        )
    ):
        answer = _format_destination(selected_place, language)

        if itinerary_intent:
            if language == "my":
                answer += (
                    "\n\n**ခရီးစဉ်အကြံပြုချက်**\n\n"
                    "အကြံပြုထားသော ကြာချိန်ကို အခြေခံပြီး ခရီးစဉ် "
                    "ရေးဆွဲနိုင်ပါတယ်။ အနီးအနားရှိ နေရာများကိုလည်း "
                    "ထပ်မံရွေးချယ်နိုင်ပါတယ်။"
                )
            else:
                answer += (
                    "\n\n**Itinerary note**\n\n"
                    "Use the recommended duration as a starting point "
                    "for planning your trip. Nearby destinations can also "
                    "be added to your itinerary."
                )

        return answer, "SQLite Destination Knowledge Base"

    # 3. Filter-based destination search.
    if (
        region != "All"
        or category != "All"
        or budget != "All"
        or season != "All"
        or family_intent
        or list_intent
    ):
        results, fallback_info = _rank_with_fallback(
            recommendation_df,
            category=category,
            region=region,
            budget=budget,
            season=season,
            family_intent=family_intent,
            keyword=filter_query,
            top_n=50 if popular_intent else 5,
            broaden_df=broaden_df,
        )
        if popular_intent:
            results = apply_landmark_priority(results, famous_intent=True)
            results = _diversify_by_area(results, top_n=5)

        filters = []
        if requested_area:
            filters.append(requested_area)
        elif region != "All":
            filters.append(region)
        if category != "All":
            filters.append(category)
        if budget != "All":
            filters.append(f"{budget} budget")
        if season != "All":
            filters.append(f"{season} season")
        if family_intent:
            filters.append("family-friendly")

        description = ", ".join(filters) if filters else (
            "သင့်တော်သော" if language == "my" else "matching"
        )

        # Report the number actually returned rather than a fixed "5" so a
        # thin result set (for example one History site in Mandalay) is not
        # described as a full list of five.
        result_count = 0 if results is None else len(results)
        if language == "my":
            intro = (
                f"**{description}** အတွက် destination "
                f"အကြံပြုချက် {result_count} ခုကို ရှာပေးထားပါတယ်။"
            )
        else:
            intro = (
                f"Here are {result_count} destinations matching **{description}**."
            )

        intro += _fallback_note(fallback_info, language)

        return (
            _format_recommendations(results, intro, language),
            f"{_get_recommendation_method(results)} + Metadata Recommendation Model",
        )

    # 4. Default selected destination information.
    if selected_place:
        answer = _format_destination(selected_place, language)
        return answer, "SQLite Destination Dataset"

    # 5. General travel-query fallback: use the complete query as a TF-IDF
    # signal so open-ended travel requests still receive model-ranked results.
    results, fallback_info = _rank_with_fallback(
        recommendation_df,
        category=category,
        region=region,
        budget=budget,
        season=season,
        family_intent=family_intent,
        keyword=filter_query,
        top_n=5,
        broaden_df=broaden_df,
    )
    if language == "my":
        intro = "သင့်မေးခွန်းကို အခြေခံပြီး Dataset ထဲမှ သင့်တော်နိုင်တဲ့ ခရီးသွားနေရာများကို AI model က အဆင့်သတ်မှတ်ရွေးချယ်ပေးထားပါတယ်။"
    else:
        intro = "The AI recommendation model ranked these destinations against your travel question."
    intro += _fallback_note(fallback_info, language)
    return (
        _format_recommendations(results, intro, language),
        f"AI Recommendation Model ({_get_recommendation_method(results)})",
    )
