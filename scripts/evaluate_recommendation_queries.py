"""
Reproducible end-to-end recommendation quality evaluation over realistic queries.

This script runs the full bilingual query pipeline (`ask_about_destination`)
against a fixed battery of Burmese and English queries. Each query carries the
constraints the user explicitly stated (region, city, category, budget,
season). Metrics measure whether the *returned* destinations satisfy those
stated constraints.

IMPORTANT: these are structural / functional relevance metrics. They are NOT
human-judged semantic relevance and NOT personalization accuracy. The project
does not contain observed user preference or visit-history labels, so no metric
here is presented as ground-truth recommendation accuracy. Where human/AI
relevance judgments DO exist (destination-to-destination), they are evaluated
separately by `ai_model/evaluate_recommendation_quality.py`.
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

import numpy as np
import pandas as pd

from src.ai_assistant import _get_destination_dataframe, ask_about_destination
from src.recommender import _destination_diversity_key

REPORT_DIR = ROOT_DIR / "reports"

# ---------------------------------------------------------------------------
# Query battery. Each entry states the constraints the user explicitly gave.
# `city` is a town_or_area constraint; `region` is a state/region constraint.
# Only constraints the user actually expressed are listed. Expectations are
# derived from the query text, not from any destination's metadata.
# ---------------------------------------------------------------------------
QUERIES = [
    # ---- Burmese ----
    {"q": "မန္တလေးက နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ။", "lang": "my",
     "region": "Mandalay Region", "city": "Mandalay"},
    {"q": "ပုဂံမှာ ဘုရားတွေ ဘယ်နေရာတွေရှိလဲ။", "lang": "my",
     "city": "Bagan", "category": "Religious"},
    {"q": "ရှမ်းပြည်နယ်မှာ သဘာဝရှုခင်းလှတဲ့နေရာတွေ ပြပေးပါ။", "lang": "my",
     "region": "Shan State", "category": "Nature"},
    {"q": "ရန်ကုန်မှာ စျေးသက်သာတဲ့ နေရာတွေ ပြပါ", "lang": "my",
     "region": "Yangon Region", "city": "Yangon", "budget": "Low"},
    {"q": "ကချင်ပြည်နယ်မှာ ဘာတွေရှိလဲ", "lang": "my",
     "region": "Kachin State"},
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
    # ---- English ----
    {"q": "Yangon cultural places recommend", "lang": "en",
     "region": "Yangon Region", "city": "Yangon", "category": "Culture"},
    {"q": "Mandalay historical sites", "lang": "en",
     "region": "Mandalay Region", "city": "Mandalay", "category": "History"},
    {"q": "Beaches in Myanmar", "lang": "en", "category": "Beach"},
    {"q": "nature destinations in Shan State", "lang": "en",
     "region": "Shan State", "category": "Nature"},
    {"q": "religious sites in Bagan", "lang": "en",
     "city": "Bagan", "category": "Religious"},
    {"q": "shopping places in Yangon", "lang": "en",
     "region": "Yangon Region", "city": "Yangon", "category": "Shopping"},
    {"q": "affordable places in Mandalay", "lang": "en",
     "region": "Mandalay Region", "city": "Mandalay", "budget": "Low"},
    {"q": "adventure destinations in Kachin State", "lang": "en",
     "region": "Kachin State", "category": "Adventure"},
    {"q": "family friendly places in Mandalay", "lang": "en",
     "region": "Mandalay Region", "city": "Mandalay"},
    {"q": "wildlife and nature in Rakhine State", "lang": "en",
     "region": "Rakhine State", "category": "Nature"},
    {"q": "historical places in Bago Region", "lang": "en",
     "region": "Bago Region", "category": "History"},
    {"q": "cultural places in Mandalay", "lang": "en",
     "region": "Mandalay Region", "city": "Mandalay", "category": "Culture"},
    {"q": "cheap destinations in Yangon", "lang": "en",
     "region": "Yangon Region", "city": "Yangon", "budget": "Low"},
    {"q": "beaches in Tanintharyi", "lang": "en",
     "region": "Tanintharyi Region", "category": "Beach"},
    {"q": "top attractions in Naypyidaw", "lang": "en",
     "region": "Naypyidaw Union Territory", "city": "Naypyidaw"},
    {"q": "nature in Kayah State", "lang": "en",
     "region": "Kayah State", "category": "Nature"},
    {"q": "food and drink places in Yangon", "lang": "en",
     "region": "Yangon Region", "city": "Yangon", "category": "Food and drink"},
    {"q": "winter travel destinations in Shan State", "lang": "en",
     "region": "Shan State", "season": "Winter"},
]

CONSTRAINT_FIELDS = ("region", "city", "category", "budget", "season")
NAME_PATTERN = re.compile(r"^\*\*\d+\.\s*(.+?)\*\*\s*$")

SEASON_MONTHS = {
    "winter": ["november", "december", "january", "february"],
    "summer": ["march", "april", "may"],
    "rainy": ["june", "july", "august", "september", "october"],
}


def value_matches(field, actual, expected):
    """Field-aware comparison; season labels expand to their month ranges."""
    actual = str(actual or "").casefold()
    expected = str(expected or "").casefold()
    if field == "city":
        # Some records use the "<town> area" spelling for the same town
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


def parse_top_names(answer: str, k: int):
    names = []
    for line in answer.splitlines():
        match = NAME_PATTERN.match(line.strip())
        if match:
            names.append(match.group(1).strip())
    return names[:k]


def dcg(gains):
    gains = np.asarray(gains, dtype=float)
    if gains.size == 0:
        return 0.0
    discounts = np.log2(np.arange(2, gains.size + 2))
    return float(np.sum((np.power(2.0, gains) - 1.0) / discounts))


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


def metrics_for_query(entry, returned_names, lookup, k):
    constraints = {f: entry[f] for f in CONSTRAINT_FIELDS if entry.get(f)}
    rows = [lookup[n] for n in returned_names if n in lookup]
    unknown = [n for n in returned_names if n not in lookup]

    families = [_destination_diversity_key(n) for n in returned_names]
    duplicates = len(families) - len(set(families))

    def field_accuracy(field):
        if field not in constraints:
            return None
        if not rows:
            return 0.0
        hit = sum(
            1 for r in rows
            if value_matches(field, r[field], constraints[field])
        )
        return hit / len(rows)

    # Rule-based graded relevance: number of stated constraints satisfied.
    n_constraints = len(constraints)
    grades = []
    for r in rows:
        g = sum(
            1 for field, expected in constraints.items()
            if value_matches(field, r[field], expected)
        )
        grades.append(g)

    strict_relevant = sum(1 for g in grades if g == n_constraints and n_constraints > 0)
    precision = strict_relevant / k if k else 0.0

    ideal = [n_constraints] * min(k, len(rows))
    ndcg = dcg(grades) / dcg(ideal) if ideal and dcg(ideal) > 0 else None

    return {
        "query": entry["q"],
        "language": entry["lang"],
        "specified_constraints": n_constraints,
        "returned_count": len(returned_names),
        "matched_metadata": len(rows),
        "unknown_names": len(unknown),
        "duplicate_count": duplicates,
        "duplicate_rate": duplicates / len(returned_names) if returned_names else 0.0,
        "region_accuracy": field_accuracy("region"),
        "city_accuracy": field_accuracy("city"),
        "category_accuracy": field_accuracy("category"),
        "budget_accuracy": field_accuracy("budget"),
        "season_accuracy": field_accuracy("season"),
        "precision_at_k": precision,
        "ndcg_at_k": ndcg,
        "top_names": " | ".join(returned_names),
    }


def aggregate(rows):
    if not rows:
        return {}
    frame = pd.DataFrame(rows)
    result = {
        "query_count": int(len(frame)),
        "coverage": float((frame["returned_count"] > 0).mean()),
        "mean_duplicate_rate": float(frame["duplicate_rate"].mean()),
    }
    for column, label in (
        ("region_accuracy", "region"),
        ("city_accuracy", "city"),
        ("category_accuracy", "category"),
        ("budget_accuracy", "budget"),
        ("season_accuracy", "season"),
        ("precision_at_k", "precision_at_k"),
        ("ndcg_at_k", "ndcg_at_k"),
    ):
        values = frame[column].dropna()
        result[f"mean_{label}_accuracy" if column.endswith("accuracy") else f"mean_{label}"] = (
            float(values.mean()) if len(values) else None
        )
        result[f"{label}_evaluated_queries"] = int(len(values))
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Evaluate bilingual recommendation queries with structural metrics."
    )
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--json-out", default=str(REPORT_DIR / "query_intent_quality_summary.json"))
    args = parser.parse_args()
    if args.k < 1:
        parser.error("--k must be at least 1")

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

    df = _get_destination_dataframe()
    if df is None or df.empty:
        raise ValueError("Destination database is empty; import the dataset first.")
    lookup = build_lookup(df)

    rows = []
    for entry in QUERIES:
        answer, _method = ask_about_destination({}, entry["q"])
        names = parse_top_names(answer, args.k)
        rows.append(metrics_for_query(entry, names, lookup, args.k))

    overall = aggregate(rows)
    burmese = aggregate([r for r in rows if r["language"] == "my"])
    english = aggregate([r for r in rows if r["language"] == "en"])

    summary = {
        "evaluation_type": "structural_query_constraint_satisfaction",
        "label_source": (
            "User-stated query constraints (region/city/category/budget/season). "
            "Rule-based, NOT human semantic relevance and NOT personalization accuracy."
        ),
        "top_k": args.k,
        "query_count": len(QUERIES),
        "overall": overall,
        "burmese": burmese,
        "english": english,
        "limitations": [
            "Relevance here means 'matches the constraints the user explicitly stated', not human-judged topical relevance.",
            "The database has no observed user preference, click or visit-history labels.",
            "Accuracy fields are averaged only over queries that stated that constraint.",
            "A named city with no records yields an empty result by design (strict city scope).",
        ],
    }

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    per_query_path = REPORT_DIR / "query_intent_quality_by_query.csv"
    pd.DataFrame(rows).to_csv(per_query_path, index=False)
    Path(args.json_out).write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("=" * 68)
    print("RECOMMENDATION QUERY INTENT QUALITY EVALUATION")
    print("=" * 68)
    for scope, data in (("OVERALL", overall), ("BURMESE", burmese), ("ENGLISH", english)):
        print(f"\n[{scope}]")
        for key, value in data.items():
            if isinstance(value, float):
                print(f"  {key}: {value:.4f}")
            else:
                print(f"  {key}: {value}")
    print(f"\nPer-query CSV: {per_query_path}")
    print(f"Summary JSON: {args.json_out}")


if __name__ == "__main__":
    main()
