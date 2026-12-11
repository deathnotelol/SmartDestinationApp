"""
Phase 2.9 realistic-query test battery.

Runs 30+ bilingual queries through the full chat pipeline
(`ask_about_destination`) and records, for every query:

  * the user's expected intent (the constraints they actually stated),
  * the intent the system detected (region / category / budget / season),
  * the ranked destinations returned (rank order + names),
  * identified problems (empty result, unknown names, duplicates, constraint
    mismatches, fallback used, thin result set).

This is a TEST-CASE RECORD, not a human relevance judgment. The "problems"
column is rule-based: it flags structural mismatches, not subjective quality.

It complements `scripts/evaluate_recommendation_queries.py`, which computes
aggregate precision / NDCG / accuracy over a frozen 33-query battery.
"""

import argparse
import io
import json
import re
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd  # noqa: E402

from src.ai_assistant import (  # noqa: E402
    _detect_budget,
    _detect_category,
    _detect_region,
    _detect_season,
    _get_destination_dataframe,
    ask_about_destination,
)
from src.recommender import _destination_diversity_key  # noqa: E402

REPORT_DIR = ROOT_DIR / "reports"
NAME_PATTERN = re.compile(r"^\*\*\d+\.\s*(.+?)\*\*\s*$")

SEASON_MONTHS = {
    "winter": ["november", "december", "january", "february"],
    "summer": ["march", "april", "may"],
    "rainy": ["june", "july", "august", "september", "october"],
}

# ---------------------------------------------------------------------------
# Battery. `region`/`city`/`category`/`budget`/`season` state what the user
# explicitly asked for. Only the constraints the query really expresses are
# listed — they are read from the query text, never from destination metadata.
# ---------------------------------------------------------------------------
CASES = [
    # --- The five example queries from the Phase 2.9 specification ---
    {"q": "မန္တလေးက နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ။", "lang": "my",
     "region": "Mandalay Region", "city": "Mandalay"},
    {"q": "ပုဂံမှာ ဘုရားတွေ ဘယ်နေရာတွေရှိလဲ။", "lang": "my",
     "city": "Bagan", "category": "Religious"},
    {"q": "ရှမ်းပြည်နယ်မှာ သဘာဝရှုခင်းလှတဲ့နေရာတွေ ပြပေးပါ။", "lang": "my",
     "region": "Shan State", "category": "Nature"},
    {"q": "Yangon မှာ cultural places recommend လုပ်ပေးပါ။", "lang": "my",
     "region": "Yangon Region", "city": "Yangon", "category": "Culture"},
    {"q": "Recommend nature destinations under my budget.", "lang": "en",
     "category": "Nature", "budget": "Low"},

    # --- Burmese: regions, categories, budget, season ---
    {"q": "ရန်ကုန်မှာ စျေးသက်သာတဲ့ နေရာတွေ ပြပါ", "lang": "my",
     "region": "Yangon Region", "city": "Yangon", "budget": "Low"},
    {"q": "ကချင်ပြည်နယ်မှာ ဘာတွေရှိလဲ", "lang": "my", "region": "Kachin State"},
    {"q": "ရခိုင်ပြည်နယ်မှာ ကမ်းခြေတွေ ပြပါ", "lang": "my",
     "region": "Rakhine State", "category": "Beach"},
    {"q": "မော်လမြိုင်မှာ ဘုရားတွေ ရှိလား", "lang": "my",
     "city": "Mawlamyine", "category": "Religious"},
    {"q": "စစ်ကိုင်းတိုင်းမှာ သမိုင်းဝင်နေရာတွေ ပြပါ", "lang": "my",
     "region": "Sagaing Region", "category": "History"},
    {"q": "ရှမ်းပြည်နယ်မှာ ယဉ်ကျေးမှုနေရာတွေ ပြပါ", "lang": "my",
     "region": "Shan State", "category": "Culture"},
    {"q": "ကယားပြည်နယ်မှာ သဘာဝနေရာတွေ ပြပါ", "lang": "my",
     "region": "Kayah State", "category": "Nature"},
    {"q": "နေပြည်တော်မှာ နေရာတွေ ပြပါ", "lang": "my",
     "region": "Naypyidaw Union Territory", "city": "Naypyidaw"},
    {"q": "ပြင်ဦးလွင်မှာ အနားယူရမယ့်နေရာတွေ ပြပါ", "lang": "my",
     "city": "Pyin Oo Lwin"},
    {"q": "မွန်ပြည်နယ်မှာ ရေတံခွန်တွေ ပြပါ", "lang": "my",
     "region": "Mon State", "category": "Nature"},
    {"q": "တနင်္သာရီတိုင်းမှာ ကမ်းခြေတွေ ပြပါ", "lang": "my",
     "region": "Tanintharyi Region", "category": "Beach"},
    {"q": "ချင်းပြည်နယ်မှာ သဘာဝနေရာတွေ ရှိလား", "lang": "my",
     "region": "Chin State", "category": "Nature"},
    {"q": "မကွေးတိုင်းမှာ ဘုရားတွေ ပြပါ", "lang": "my",
     "region": "Magway Region", "category": "Religious"},
    {"q": "ဧရာဝတီတိုင်းမှာ ကမ်းခြေတွေ ပြပါ", "lang": "my",
     "region": "Ayeyarwady Region", "category": "Beach"},
    {"q": "ပဲခူးတိုင်းမှာ သမိုင်းဝင်နေရာတွေ ပြပါ", "lang": "my",
     "region": "Bago Region", "category": "History"},
    {"q": "ကရင်ပြည်နယ်မှာ သဘာဝနေရာတွေ ပြပါ", "lang": "my",
     "region": "Kayin State", "category": "Nature"},
    {"q": "မိသားစုနဲ့ သွားလို့ရတဲ့ နေရာတွေ ပြပါ", "lang": "my", "family": True},
    {"q": "ဆောင်းရာသီ သွားလို့ကောင်းတဲ့ နေရာတွေ ပြပါ", "lang": "my",
     "season": "Winter"},

    # --- English: regions, categories, budget, season, family ---
    {"q": "beaches in Myanmar", "lang": "en", "category": "Beach"},
    {"q": "nature destinations in Shan State", "lang": "en",
     "region": "Shan State", "category": "Nature"},
    {"q": "religious sites in Bagan", "lang": "en",
     "city": "Bagan", "category": "Religious"},
    {"q": "shopping places in Yangon", "lang": "en",
     "region": "Yangon Region", "city": "Yangon", "category": "Shopping"},
    {"q": "historical sites in Mandalay", "lang": "en",
     "region": "Mandalay Region", "city": "Mandalay", "category": "History"},
    {"q": "affordable places in Mandalay", "lang": "en",
     "region": "Mandalay Region", "city": "Mandalay", "budget": "Low"},
    {"q": "adventure destinations in Kachin State", "lang": "en",
     "region": "Kachin State", "category": "Adventure"},
    {"q": "family friendly places in Mandalay", "lang": "en",
     "region": "Mandalay Region", "city": "Mandalay", "family": True},
    {"q": "food and drink places in Yangon", "lang": "en",
     "region": "Yangon Region", "city": "Yangon", "category": "Food and drink"},
    {"q": "winter travel destinations in Shan State", "lang": "en",
     "region": "Shan State", "season": "Winter"},
    {"q": "cultural places in Mandalay", "lang": "en",
     "region": "Mandalay Region", "city": "Mandalay", "category": "Culture"},
    {"q": "wildlife and nature in Rakhine State", "lang": "en",
     "region": "Rakhine State", "category": "Nature"},
    {"q": "top attractions in Naypyidaw", "lang": "en",
     "region": "Naypyidaw Union Territory", "city": "Naypyidaw"},
    {"q": "cheap destinations in Yangon", "lang": "en",
     "region": "Yangon Region", "city": "Yangon", "budget": "Low"},
]

CONSTRAINT_FIELDS = ("region", "city", "category", "budget", "season")


def value_matches(field, actual, expected):
    actual = str(actual or "").casefold()
    expected = str(expected or "").casefold()
    if field == "city":
        # Records may use the "<town> area" spelling for the same town
        # (for example "Mawlamyine area"); treat it as the town itself.
        actual = re.sub(r"\s+area$", "", actual)
        expected = re.sub(r"\s+area$", "", expected)
    if field == "season":
        if not actual:
            return False
        if expected in actual or "year" in actual or "all" in actual:
            return True
        return any(month in actual for month in SEASON_MONTHS.get(expected, []))
    return actual == expected


def build_lookup(df):
    name_col = "name" if "name" in df.columns else "destination_name"
    lookup = {}
    for _, row in df.iterrows():
        name = str(row.get(name_col, "")).strip()
        if name and name not in lookup:
            lookup[name] = {
                "region": str(row.get("region", "") or "").strip(),
                "city": str(row.get("town_or_area", "") or "").strip(),
                "category": str(row.get("category", "") or "").strip(),
                "budget": str(row.get("budget", "") or "").strip(),
                "season": str(
                    row.get("season", row.get("best_season", "")) or ""
                ).strip(),
            }
    return lookup


def parse_top_names(answer, k):
    names = []
    for line in answer.splitlines():
        match = NAME_PATTERN.match(line.strip())
        if match:
            names.append(match.group(1).strip())
    return names[:k]


def expected_intent_text(case):
    parts = [f"{f}={case[f]}" for f in CONSTRAINT_FIELDS if case.get(f)]
    if case.get("family"):
        parts.append("family-friendly")
    return "; ".join(parts) if parts else "open travel request"


def detected_intent_text(region, category, budget, season, family):
    parts = []
    if region and region != "All":
        parts.append(f"region={region}")
    if category and category != "All":
        parts.append(f"category={category}")
    if budget and budget != "All":
        parts.append(f"budget={budget}")
    if season and season != "All":
        parts.append(f"season={season}")
    if family:
        parts.append("family-friendly")
    return "; ".join(parts) if parts else "open travel request"


def evaluate_case(df, case, lookup, k):
    answer, _method = ask_about_destination({}, case["q"])
    names = parse_top_names(answer, k)

    region = _detect_region(df, case["q"])
    category = _detect_category(df, case["q"])
    budget = _detect_budget(case["q"])
    season = _detect_season(case["q"])
    family = "family" in case and case["family"]

    rows = [lookup[n] for n in names if n in lookup]
    unknown = [n for n in names if n not in lookup]

    families = [_destination_diversity_key(n) for n in names]
    duplicates = len(families) - len(set(families))

    problems = []
    mismatches = []
    for field in CONSTRAINT_FIELDS:
        if not case.get(field):
            continue
        bad = [n for n, r in zip(names, rows) if not value_matches(field, r[field], case[field])]
        if bad:
            mismatches.append(f"{field}:{len(bad)}/{len(rows) or 1}")

    if not names:
        problems.append("empty_result")
    if unknown:
        problems.append(f"unknown_names:{len(unknown)}")
    if duplicates:
        problems.append(f"duplicate_recommendation:{duplicates}")
    if mismatches:
        problems.append("constraint_mismatch(" + ", ".join(mismatches) + ")")
    if 0 < len(names) < k:
        problems.append(f"thin_result:{len(names)}")
    if "Few exact" in answer or "No destination matched inside" in answer:
        problems.append("fallback_used")

    return {
        "query": case["q"],
        "language": case["lang"],
        "expected_intent": expected_intent_text(case),
        "detected_intent": detected_intent_text(region, category, budget, season, family),
        "returned_count": len(names),
        "rank_1": names[0] if len(names) > 0 else "",
        "rank_2": names[1] if len(names) > 1 else "",
        "rank_3": names[2] if len(names) > 2 else "",
        "rank_4": names[3] if len(names) > 3 else "",
        "rank_5": names[4] if len(names) > 4 else "",
        "problems": " | ".join(problems) if problems else "none",
        "top_names": " | ".join(names),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Run the Phase 2.9 realistic-query test battery."
    )
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument(
        "--csv-out", default=str(REPORT_DIR / "phase2_9_query_test_battery.csv")
    )
    parser.add_argument(
        "--json-out", default=str(REPORT_DIR / "phase2_9_query_test_battery.json")
    )
    args = parser.parse_args()

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

    df = _get_destination_dataframe()
    if df is None or df.empty:
        raise ValueError("Destination database is empty; import the dataset first.")
    lookup = build_lookup(df)

    rows = [evaluate_case(df, case, lookup, args.k) for case in CASES]
    frame = pd.DataFrame(rows)

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    frame.to_csv(args.csv_out, index=False)

    from collections import Counter
    problem_counts = Counter()
    for value in frame["problems"]:
        if value == "none":
            continue
        for item in value.split(" | "):
            key = item.split("(")[0].split(":")[0]
            problem_counts[key] += 1

    summary = {
        "test_type": "phase_2_9_realistic_query_battery",
        "note": (
            "Rule-based test-case record. 'problems' flags structural issues "
            "(empty results, unknown names, duplicates, constraint mismatches, "
            "fallback usage, thin result sets), not human relevance judgments."
        ),
        "query_count": len(CASES),
        "burmese_count": sum(1 for c in CASES if c["lang"] == "my"),
        "english_count": sum(1 for c in CASES if c["lang"] == "en"),
        "queries_with_problems": int(sum(1 for v in frame["problems"] if v != "none")),
        "problem_counts": dict(sorted(problem_counts.items())),
        "csv_out": str(args.csv_out),
    }
    Path(args.json_out).write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("=" * 68)
    print("PHASE 2.9 REALISTIC QUERY TEST BATTERY")
    print("=" * 68)
    print(f"Queries: {summary['query_count']} "
          f"(my={summary['burmese_count']}, en={summary['english_count']})")
    print(f"Queries with flagged problems: {summary['queries_with_problems']}")
    print("Problem frequency:")
    for key, count in summary["problem_counts"].items():
        print(f"  {key}: {count}")
    print(f"\nCSV: {args.csv_out}")
    print(f"JSON: {args.json_out}")


if __name__ == "__main__":
    main()
