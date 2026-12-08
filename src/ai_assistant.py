
import re
from typing import Dict, List, Tuple, Optional

import pandas as pd

from src.database import get_all_destinations
from src.recommender import rank_destinations
from src.language_mapping import normalize_query_to_english
from src.knowledge_store import get_destination_knowledge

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

def _get_destination_dataframe() -> pd.DataFrame:
    """Database မှ destination data ရယူသည်။"""
    df = get_all_destinations()

    if df.empty:
        return df

    for col in ["name", "region", "category", "budget", "season"]:
        if col not in df.columns:
            df[col] = ""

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

def _detect_region(df: pd.DataFrame, question: str) -> str:
    """မေးခွန်းထဲမှ Region / State ကို ရှာသည်။"""

    q = _clean_text(question)

    if "region" not in df.columns:
        return "All"

    regions = (
        df["region"]
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )

    regions = sorted(regions, key=len, reverse=True)

    for region in regions:
        if region.lower() in q:
            return region

    # Common English shorthand
    aliases = {
        "shan": "Shan State",
        "kachin": "Kachin State",
        "mandalay": "Mandalay Region",
        "yangon": "Yangon Region",
        "bagan": "Mandalay Region",
        "naypyidaw": "Naypyidaw Union Territory",
        "nay pyi taw": "Naypyidaw Union Territory",
    }

    for alias, region in aliases.items():
        if alias in q:
            match = next(
                (
                    r for r in regions
                    if r.lower() == region.lower()
                ),
                None,
            )

            if match:
                return match

    return "All"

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

    category_aliases = {
        "Nature": [
            "nature", "natural", "သဘာဝ",
        ],
        "Beach": [
            "beach", "sea", "island", "ကမ်းခြေ", "ပင်လယ်",
        ],
        "Religious": [
            "religious", "pagoda", "temple", "ဘုရား", "စေတီ",
        ],
        "Historical": [
            "historical", "history", "သမိုင်းဝင်",
        ],
        "Cultural": [
            "cultural", "culture", "ယဉ်ကျေးမှု",
        ],
        "Entertainment": [
            "entertainment", "water park", "amusement park",
            "theme park", "ကစားကွင်း", "ရေပန်းဥယျာဉ်",
        ],
    }

    for category, aliases in category_aliases.items():
        if _contains_any(q, aliases):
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
        "cheap",
        "budget friendly",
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


def _format_destination(place: Dict, language: str = "en") -> str:
    """Destination အချက်အလက်ကို မေးခွန်း၏ ဘာသာစကားအလိုက် Markdown ပြောင်းသည်."""

    name = _get_value(place, "name")
    region = _get_value(place, "region", "state_region")
    category = _get_value(place, "category")
    budget = _get_value(place, "budget", "budget_level")
    season = _get_value(place, "season", "best_season")
    description = _get_value(place, "description")
    rating = _get_value(place, "rating", "user_rating")
    days = _get_value(place, "recommended_days", "recommended_duration")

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

    if language == "my":
        return (
            f"### {name}\n\n"
            f"- **တိုင်းဒေသကြီး / ပြည်နယ်:** {region}\n"
            f"- **အမျိုးအစား:** {category}\n"
            f"- **ခရီးစရိတ်အဆင့်:** {budget}\n"
            f"- **ခန့်မှန်းကုန်ကျစရိတ်:** {cost_text}\n"
            f"- **သွားရောက်ရန် သင့်တော်သောရာသီ:** {season}\n"
            f"- **အကြံပြုကြာချိန်:** {days}\n"
            f"- **အဆင့်သတ်မှတ်ချက်:** {rating}\n\n"
            f"**နေရာအကြောင်း**\n\n{description}\n"
        )

    return (
        f"### {name}\n\n"
        f"- **Region:** {region}\n"
        f"- **Category:** {category}\n"
        f"- **Budget:** {budget}\n"
        f"- **Estimated cost:** {cost_text}\n"
        f"- **Best season:** {season}\n"
        f"- **Recommended duration:** {days}\n"
        f"- **Rating:** {rating}\n\n"
        f"**About this destination**\n\n{description}\n"
    )


def _format_recommendations(
    results: pd.DataFrame,
    intro: str,
    language: str = "en",
) -> str:
    """Similarity score အမြင့်ဆုံးမှ အနိမ့်ဆုံးအတိုင်း စီပြီး Markdown ပြောင်းသည်."""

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

    lines = [intro, ""]

    for index, (_, row) in enumerate(results.head(5).iterrows(), start=1):
        name = row.get("name", "Unknown")
        region = row.get("region", "N/A")
        category = row.get("category", "N/A")
        budget = row.get("budget", "N/A")
        score = float(row.get("match_score", row.get("similarity_score", 0)) or 0)

        if language == "my":
            lines.append(
                f"**{index}. {name}**\n"
                f"- **တိုင်းဒေသကြီး / ပြည်နယ်:** {region}\n"
                f"- **အမျိုးအစား:** {category}\n"
                f"- **ခရီးစရိတ်အဆင့်:** {budget}\n"
                f"- **AI အဆင့်သတ်မှတ်ရမှတ်:** {score:.3f}\n"
            )
        else:
            lines.append(
                f"**{index}. {name}**\n"
                f"- **Region:** {region}\n"
                f"- **Category:** {category}\n"
                f"- **Budget:** {budget}\n"
                f"- **AI ranking score:** {score:.3f}\n"
            )

    if language == "my":
        lines.append(
            "\n*AI အဆင့်သတ်မှတ်ရမှတ်သည် ranking တန်ဖိုးသာဖြစ်ပြီး "
            "ခရီးသွားအတွေ့အကြုံ သို့မဟုတ် အောင်မြင်နိုင်ခြေ ရာခိုင်နှုန်း မဟုတ်ပါ။*"
        )
    else:
        lines.append(
            "\n*The AI ranking score is a model ranking value, not a "
            "probability or a guarantee of travel experience.*"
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


def _saved_destination_evidence(place: Dict) -> Tuple[str, List[Dict]]:
    """Load saved evidence and retrieve it on demand when this destination has none."""
    destination_id = str(place.get("source_destination_id", "") or "").strip()
    destination_name = str(
        place.get("name") or place.get("destination_name") or ""
    ).strip()
    if not destination_id:
        return "", []

    try:
        rows = get_destination_knowledge(
            destination_id, include_unverified=True, limit=5
        )

        # Streamlit Cloud has its own database copy. If no evidence exists
        # there yet, retrieve a small set on the first destination question,
        # save it, and reuse it on later questions without searching again.
        if not rows and destination_name:
            from src.web_retrieval import search_web
            from src.knowledge_store import (
                save_web_evidence,
                refresh_evidence_confidence,
            )

            query = (
                f"{destination_name} Myanmar travel attractions activities "
                "visitor information"
            )
            search_result = search_web(query, max_results=3)
            if search_result.get("ok"):
                for item in search_result.get("results", []):
                    save_web_evidence(
                        destination_id=destination_id,
                        result=item,
                        search_query=query,
                    )
                refresh_evidence_confidence(destination_id)
                rows = get_destination_knowledge(
                    destination_id, include_unverified=True, limit=5
                )
    except Exception as exc:
        # Web retrieval is optional: the local catalogue assistant must keep
        # responding even if the hosted app cannot reach the search provider.
        print(f"Destination web knowledge unavailable: {exc}")
        rows = []

    visible_rows = [
        row for row in rows
        if str(row.get("verification_status", "")).lower() in {
            "verified", "probable", "unverified"
        }
    ]
    ranking_rows = [
        row for row in visible_rows
        if str(row.get("verification_status", "")).lower() in {
            "verified", "probable"
        }
    ]
    context = " ".join(
        str(row.get("value", "") or "")[:1200]
        for row in ranking_rows[:3]
    )
    return context[:3500], visible_rows


def _append_evidence_sources(
    answer: str,
    evidence_rows: List[Dict],
    language: str = "en",
) -> str:
    """Append transparent source links without presenting evidence as verified fact."""
    if not evidence_rows:
        return answer
    heading = (
        "\n\n**သိမ်းဆည်းထားသော Web Sources (ပြန်လည်စစ်ဆေးရန်)**\n"
        if language == "my"
        else "\n\n**Previously saved web sources (review status shown)**\n"
    )
    lines = []
    for row in evidence_rows[:5]:
        title = str(row.get("source_title", "") or "Web source").replace("[", "(").replace("]", ")")
        url = str(row.get("source_url", "") or "").strip()
        status = str(row.get("verification_status", "unverified") or "unverified")
        if url.startswith(("https://", "http://")):
            lines.append(f"- [{title}]({url}) — {status}")
    if not lines:
        return answer
    note = (
        "\n*မှတ်ချက် — Web source များသည် အလိုအလျောက် အတည်ပြုပြီးသား မဟုတ်ပါ။*"
        if language == "my"
        else "\n*Note: Stored web sources are references, not automatically verified facts.*"
    )
    return answer + heading + "\n".join(lines) + note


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

            knowledge_context, evidence_rows = _saved_destination_evidence(selected_place)
            results = rank_destinations(
                df=df,
                keyword=destination_name,
                region=region if region.casefold() in q else "All",
                category=category,
                budget=budget,
                season=season,
                family_friendly=family_intent,
                top_n=5,
                knowledge_context=knowledge_context,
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
            answer = _append_evidence_sources(answer, evidence_rows, language)
            return (
                answer,
                f"AI Recommendation Model ({_get_recommendation_method(results, 'Autoencoder + TF-IDF / TF-IDF fallback')})",
            )

        # A reference destination is optional. When users describe a travel
        # style, region, category, season or budget, rank the whole catalogue
        # from that query instead of forcing a clarification question.
        results = rank_destinations(
            df=df,
            category=category,
            region=region,
            budget=budget,
            season=season,
            family_friendly=family_intent,
            keyword=filter_query,
            top_n=5,
        )
        if language == "my":
            intro = "**သင့်မေးခွန်းနဲ့ ကိုက်ညီတဲ့ ခရီးသွားနေရာများ** ကို AI model က ရွေးချယ်ပေးထားပါတယ်။"
        else:
            intro = "Here are destinations ranked by how well they match your travel request."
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
        _, evidence_rows = _saved_destination_evidence(selected_place)
        answer = _append_evidence_sources(answer, evidence_rows, language)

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
        results = rank_destinations(
            df=df,
            category=category,
            region=region,
            budget=budget,
            season=season,
            family_friendly=family_intent,
            keyword=filter_query,
            top_n=5,
        )

        filters = []
        if region != "All":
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

        if language == "my":
            intro = (
                f"**{description}** အတွက် destination "
                "အကြံပြုချက် ၅ ခုကို ရှာပေးထားပါတယ်။"
            )
        else:
            intro = f"Here are 5 destinations matching **{description}**."

        return (
            _format_recommendations(results, intro, language),
            f"{_get_recommendation_method(results)} + Metadata Recommendation Model",
        )

    # 4. Default selected destination information.
    if selected_place:
        answer = _format_destination(selected_place, language)
        _, evidence_rows = _saved_destination_evidence(selected_place)
        answer = _append_evidence_sources(answer, evidence_rows, language)
        return answer, "SQLite + Saved Web Knowledge"

    # 5. General travel-query fallback: use the complete query as a TF-IDF
    # signal so open-ended travel requests still receive model-ranked results.
    results = rank_destinations(
        df=df,
        category=category,
        region=region,
        budget=budget,
        season=season,
        family_friendly=family_intent,
        keyword=filter_query,
        top_n=5,
    )
    if language == "my":
        intro = "သင့်မေးခွန်းကို အခြေခံပြီး Dataset ထဲမှ သင့်တော်နိုင်တဲ့ ခရီးသွားနေရာများကို AI model က အဆင့်သတ်မှတ်ရွေးချယ်ပေးထားပါတယ်။"
    else:
        intro = "The AI recommendation model ranked these destinations against your travel question."
    return (
        _format_recommendations(results, intro, language),
        f"AI Recommendation Model ({_get_recommendation_method(results)})",
    )
