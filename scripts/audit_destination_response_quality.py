"""
Regression checks for destination detail and recommendation response formatting.

Run after importing the current CSV into SQLite:
    python scripts/audit_destination_response_quality.py

These checks validate display consistency, not independent factual accuracy.
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.database import get_all_destinations
from src.recommender import rank_destinations
from src.language_mapping import normalize_query_to_english
from src.ai_assistant import (
    _clean_enriched_display, _format_destination, _format_recommendations,
    _detect_region, _filter_recommendation_candidates, _diversify_by_area,
)


def main():
    destinations = get_all_destinations()
    if destinations is None or destinations.empty:
        raise ValueError("Destination database is empty. Import the CSV first.")

    required = {"source_destination_id", "destination_name", "recommended_duration"}
    missing = required.difference(destinations.columns)
    if missing:
        raise ValueError(f"Database is missing required columns: {sorted(missing)}")

    mandalay_region = _detect_region(
        destinations, "မန္တလေးက နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ"
    )
    normalized_mandalay_query = normalize_query_to_english(
        "မန္တလေးက နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ"
    ).casefold()
    mandalay_rows = destinations[
        destinations["region"].fillna("").astype(str).str.casefold().eq("mandalay region")
    ]
    # Keep city and region intent separate: "မန္တလေးက" is covered by the
    # city-scope regression audit, while an explicit "မန္တလေးတိုင်းထဲက"
    # query is used here for regional diversity checks.
    mandalay_popular = _filter_recommendation_candidates(
        mandalay_rows, "မန္တလေးက နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ"
    )
    mandalay_region_popular = _filter_recommendation_candidates(
        mandalay_rows, "မန္တလေးတိုင်းထဲက နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ"
    )
    mandalay_general = _filter_recommendation_candidates(
        mandalay_rows, "မန္တလေးတိုင်းထဲက သွားလည်စရာနေရာတွေ ပြပေးပါ"
    )
    mandalay_city = _filter_recommendation_candidates(
        mandalay_rows, "မန္တလေးမြို့ပေါ်က နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ"
    )
    bagan_scope = _filter_recommendation_candidates(
        mandalay_rows, "ပုဂံက နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ"
    )
    mandalay_results = rank_destinations(
        df=mandalay_region_popular,
        region=mandalay_region,
        keyword="မန္တလေးက နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ",
        top_n=20,
    )
    mandalay_results = _diversify_by_area(mandalay_results, top_n=5)
    mandalay_city_results = rank_destinations(
        df=mandalay_city,
        region=mandalay_region,
        keyword="မန္တလေးမြို့ပေါ်က နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ",
        top_n=5,
    )

    bagan_rows = destinations[
        destinations["source_destination_id"].fillna("").astype(str).str.strip().eq("MM019")
    ]
    if bagan_rows.empty:
        raise ValueError("Bagan Archaeological Zone (MM019) was not found in SQLite.")

    bagan = bagan_rows.iloc[0].to_dict()
    detail = _format_destination(bagan, "en")

    def destination_detail(destination_id):
        matched = destinations[
            destinations["source_destination_id"].fillna("").astype(str).str.strip().eq(destination_id)
        ]
        return _format_destination(matched.iloc[0].to_dict(), "en") if not matched.empty else ""

    palace_detail = destination_detail("MM028")
    kuthodaw_detail = destination_detail("MM031")
    u_bein_detail = destination_detail("MM034")
    bagaya_detail = destination_detail("MM041")
    bagan_recommendation = _format_recommendations(
        bagan_rows, "Regression test: Bagan", "en"
    )
    sample_recommendations = _format_recommendations(
        destinations.head(5), "Regression test recommendations", "en"
    )

    experience_values = destinations.get("experience_profile", [])
    remaining_boilerplate_profiles = sum(
        "is catalogued as" in _clean_enriched_display(value, "experience").casefold()
        for value in experience_values
    )

    checks = {
        "Myanmar Mandalay wording resolves to Mandalay Region": (
            mandalay_region == "Mandalay Region"
        ),
        "Myanmar famous-place wording normalizes for semantic ranking": (
            "mandalay region" in normalized_mandalay_query
            and "popular" in normalized_mandalay_query
            and "places" in normalized_mandalay_query
        ),
        "famous Mandalay recommendations prefer High popularity records": (
            len(mandalay_popular) >= 5
            and mandalay_popular["popularity_level"].fillna("").astype(str).str.casefold().eq("high").all()
        ),
        "regional recommendations exclude generated template destination names": (
            not mandalay_general["destination_name"].fillna("").astype(str).str.contains(
                r"^.+ (?:Shwezigon Pagoda|Myoma Central Market|Heritage Monastery|Hilltop Viewpoint)$",
                case=False, regex=True, na=False,
            ).any()
        ),
        "ranked Mandalay famous results stay inside Mandalay Region": (
            not mandalay_results.empty
            and mandalay_results["region"].fillna("").astype(str).str.casefold().eq("mandalay region").all()
            and mandalay_results["popularity_level"].fillna("").astype(str).str.casefold().eq("high").all()
        ),
        "famous Mandalay list includes both Bagan and Mandalay city": (
            mandalay_results["town_or_area"].fillna("").astype(str).str.casefold().str.contains("bagan").any()
            and mandalay_results["town_or_area"].fillna("").astype(str).str.casefold().eq("mandalay").any()
        ),
        "famous Mandalay list is diversified across at least four areas": (
            mandalay_results["town_or_area"].fillna("").astype(str).nunique() >= 4
        ),
        "ranked Mandalay city results stay inside Mandalay town": (
            not mandalay_city_results.empty
            and mandalay_city_results["town_or_area"].fillna("").astype(str).str.casefold().eq("mandalay").all()
        ),
        "Mandalay city wording narrows to Mandalay town records": (
            not mandalay_city.empty
            and mandalay_city["town_or_area"].fillna("").astype(str).str.casefold().eq("mandalay").all()
        ),
        "Bagan wording narrows to Bagan and Nyaung-U records": (
            not bagan_scope.empty
            and bagan_scope["town_or_area"].fillna("").astype(str).str.casefold().str.contains(
                r"bagan|nyaung-u", regex=True, na=False
            ).all()
        ),
        "Bagan duration matches the CSV range (1-3 days)": (
            str(bagan.get("recommended_duration", "")).strip() == "1-3 days"
            and "1-3 days" in detail
        ),
        "generated catalogue sentence is hidden in detail": (
            "is catalogued as" not in detail.casefold()
        ),
        "generic cultural activity boilerplate is hidden": (
            "learn about local customs" not in detail.casefold()
            and "look for locally made crafts" not in detail.casefold()
        ),
        "Bagan destination-specific activities are displayed": (
            "Ananda Temple" in detail
            and "Myinkaba lacquerware workshop" in detail
            and "designated viewing areas" in detail
        ),
        "Bagan recommendation shows the enriched activity tags": (
            "Temple and pagoda visits" in bagan_recommendation
            and "Myinkaba lacquerware workshops" in bagan_recommendation
        ),
        "Bagan profile uses UNESCO-backed destination context": (
            "UNESCO-listed sacred landscape" in detail
            and "Buddhist art and architecture" in detail
        ),
        "Mandalay Palace detail includes moat and royal citadel context": (
            "moat" in palace_detail.casefold()
            and "citadel" in palace_detail.casefold()
        ),
        "Kuthodaw detail includes its 729 marble scripture slabs": (
            "729 marble slabs" in kuthodaw_detail
            and "Tipitaka" in kuthodaw_detail
        ),
        "U Bein Bridge detail identifies Taungthaman Lake": (
            "Taungthaman Lake" in u_bein_detail
            and "1.2-kilometre" in u_bein_detail
        ),
        "Bagaya Monastery detail includes 267 teak pillars": (
            "267 teak pillars" in bagaya_detail
        ),
        "Bagan recommendation output is free of catalogue boilerplate": (
            "is catalogued as" not in bagan_recommendation.casefold()
        ),
        "sample recommendation output is free of catalogue boilerplate": (
            "is catalogued as" not in sample_recommendations.casefold()
        ),
        "all catalogue experience profiles are free of generated catalogue sentences": (
            len(destinations) >= 1000 and remaining_boilerplate_profiles == 0
        ),
    }

    print("Mandalay Region famous top 5:")
    for _, row in mandalay_results.iterrows():
        print(f"  - {row.get('destination_name', '')} ({row.get('town_or_area', '')})")
    print("Mandalay city famous top 5:")
    for _, row in mandalay_city_results.iterrows():
        print(f"  - {row.get('destination_name', '')} ({row.get('town_or_area', '')})")

    for label, passed in checks.items():
        print(f"[{'PASS' if passed else 'FAIL'}] {label}")

    passed_count = sum(checks.values())
    failed_count = len(checks) - passed_count
    print(f"\nPassed: {passed_count}/{len(checks)}")
    if failed_count:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
