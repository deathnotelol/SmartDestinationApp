"""
Repeatable smoke audit for destination recommendation quality.

This is a structural/relevance sanity check, not a substitute for human
relevance judgments. It verifies hard filters, ranking order, duplicate
suppression, and category diversity using the current destination catalogue.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd

from src.database import get_all_destinations
from src.ai_assistant import _detect_budget
from src.recommender import (
    _destination_diversity_key,
    _family_friendly_mask,
    _season_suitability_mask,
    rank_destinations,
)

REPORT_DIR = ROOT_DIR / "reports"


def first_column(frame, names):
    for name in names:
        if name in frame.columns:
            return name
    return None


def first_populated_column(frame, names):
    """Choose the first available column that actually contains nonblank values."""
    for name in names:
        if name in frame.columns:
            values = frame[name].fillna("").astype(str).str.strip()
            if values.ne("").any():
                return name
    return None


def clean(value):
    if pd.isna(value):
        return ""
    return str(value).strip()


def most_common_value(frame, columns, excluded=()):
    column = first_column(frame, columns)
    if not column:
        return None
    values = frame[column].map(clean)
    values = values[values.ne("")]
    values = values[~values.str.casefold().isin(
        {str(item).casefold() for item in excluded}
    )]
    if values.empty:
        return None
    return values.value_counts().index[0]


def result_ids(results):
    column = first_populated_column(
        results,
        ["source_destination_id", "destination_id", "id"],
    )
    return results[column].map(clean).tolist() if column else []


def summarize_case(name, results, checks, notes=""):
    passed = all(checks.values()) if checks else False
    print(f"\n[{ 'PASS' if passed else 'FAIL' }] {name}")
    for check, value in checks.items():
        print(f"  {'OK' if value else 'FAIL'} - {check}")
    if notes:
        print(f"  {notes}")

    rows = []
    for rank, (_, row) in enumerate(results.iterrows(), start=1):
        rows.append({
            "test_case": name,
            "rank": rank,
            "destination_id": clean(
                row.get("source_destination_id", row.get("destination_id", ""))
            ),
            "destination_name": clean(row.get("name", row.get("destination_name", ""))),
            "category": clean(row.get("category", "")),
            "region": clean(row.get("region", row.get("state_region", ""))),
            "budget": clean(row.get("budget", row.get("budget_level", ""))),
            "match_score": row.get("match_score", None),
            "recommendation_method": clean(row.get("recommendation_method", "")),
        })
    return passed, rows


def main():
    parser = argparse.ArgumentParser(
        description="Run recommendation filter and diversity smoke checks."
    )
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()
    if args.k < 1:
        parser.error("--k must be at least 1")
    # Use the same SQLite-backed catalogue as the Streamlit app and the
    # semantic-cache builder. Reading the CSV here would produce a different
    # corpus fingerprint and overwrite the app's precomputed embedding cache.
    data = get_all_destinations()
    if data is None or data.empty:
        raise ValueError(
            "Destination database is empty. Import the current CSV dataset first."
        )

    print("=" * 68)
    print("SMART DESTINATION — RECOMMENDATION QUALITY AUDIT")
    print("=" * 68)
    print(f"Dataset rows: {len(data)}")
    print(f"Top K: {args.k}")

    all_rows = []
    outcomes = []

    def run_case(name, expect_category_diversity=True, **kwargs):
        results = rank_destinations(df=data, top_n=args.k, **kwargs)
        checks = {
            "returns at least one result": not results.empty,
            "does not exceed requested K": len(results) <= args.k,
        }
        if not results.empty and "match_score" in results:
            scores = pd.to_numeric(results["match_score"], errors="coerce").fillna(0)
            checks["scores are in descending order"] = scores.is_monotonic_decreasing
            names = results.get("name", pd.Series("", index=results.index)).map(clean)
            families = names.map(_destination_diversity_key)
            checks["no repeated attraction-name family"] = not families.duplicated().any()
            categories = results.get("category", pd.Series("", index=results.index)).map(clean)
            counts = Counter(value.casefold() or "unknown" for value in categories)
            if expect_category_diversity:
                checks["no category exceeds two results"] = max(counts.values(), default=0) <= 2
        passed, rows = summarize_case(name, results, checks)
        outcomes.append((name, passed))
        all_rows.extend(rows)
        return results

    # Generic open-ended requests should remain diverse across categories.
    family_en = run_case(
        "English family-friendly query",
        keyword="family friendly places for children and parents",
        family_friendly=True,
    )
    if not family_en.empty:
        family_ok = _family_friendly_mask(family_en).all()
        # Update the displayed outcome with the strict family suitability check.
        print(f"  {'OK' if family_ok else 'FAIL'} - every result is family-friendly")
        outcomes[-1] = (outcomes[-1][0], outcomes[-1][1] and bool(family_ok))

    family_my = run_case(
        "Myanmar family-friendly query",
        keyword="ကလေးများနဲ့ မိသားစုအပန်းဖြေဖို့ သင့်တော်တဲ့နေရာများ",
        family_friendly=True,
    )
    if not family_my.empty:
        family_ok = _family_friendly_mask(family_my).all()
        print(f"  {'OK' if family_ok else 'FAIL'} - every result is family-friendly")
        outcomes[-1] = (outcomes[-1][0], outcomes[-1][1] and bool(family_ok))

    # Explicit Burmese lowest-cost wording must be parsed as a Low budget
    # constraint, then the recommender must return only Low-tier destinations.
    lowest_cost_phrase = "ကုန်ကျစရိတ်အနည်းဆုံးဖြင့် ခရီးသွားလို့ရမည့်နေရာများ"
    parsed_budget = _detect_budget(lowest_cost_phrase)
    lowest_cost_results = run_case(
        "Burmese lowest-cost budget request",
        expect_category_diversity=False,
        keyword=lowest_cost_phrase,
        budget=parsed_budget,
    ) if parsed_budget == "Low" else pd.DataFrame()
    if parsed_budget != "Low":
        print("\n[FAIL] Burmese lowest-cost budget intent was not parsed as Low")
        outcomes.append(("Burmese lowest-cost budget intent parsing", False))
    elif not lowest_cost_results.empty:
        low_only = lowest_cost_results["budget"].map(clean).str.casefold().eq("low").all()
        print(f"  {'OK' if low_only else 'FAIL'} - every lowest-cost result is Low budget")
        outcomes[-1] = (outcomes[-1][0], outcomes[-1][1] and bool(low_only))
    else:
        print("\n[FAIL] Lowest-cost request returned no destinations")
        outcomes[-1] = (outcomes[-1][0], False)

    # Combined filters must remain constraints when a user requests both
    # the lowest-cost tier and a specific travel season.
    combined_phrase = "ကုန်ကျစရိတ်အနည်းဆုံးဖြင့် ဆောင်းရာသီခရီးသွားလို့ရမည့်နေရာများ"
    combined_results = run_case(
        "Burmese lowest-cost + winter request",
        expect_category_diversity=False,
        keyword=combined_phrase,
        budget="Low",
        season="Winter",
    )
    if not combined_results.empty:
        low_only = combined_results["budget"].map(clean).str.casefold().eq("low").all()
        winter_only = _season_suitability_mask(combined_results, "Winter").all()
        print(f"  {'OK' if low_only else 'FAIL'} - every result is Low budget")
        print(f"  {'OK' if winter_only else 'FAIL'} - every result is winter-suitable")
        outcomes[-1] = (
            outcomes[-1][0],
            outcomes[-1][1] and bool(low_only) and bool(winter_only),
        )

    budget_value = most_common_value(data, ["budget", "budget_level"], excluded=("All",))
    if budget_value:
        budget_results = run_case(
            f"Budget filter: {budget_value}",
            keyword=f"{budget_value} budget destinations",
            budget=budget_value,
        )
        if not budget_results.empty:
            ok = budget_results["budget"].map(clean).str.casefold().eq(
                budget_value.casefold()
            ).all()
            print(f"  {'OK' if ok else 'FAIL'} - every result matches the budget")
            outcomes[-1] = (outcomes[-1][0], outcomes[-1][1] and bool(ok))

    region_value = most_common_value(data, ["region", "state_region"], excluded=("All",))
    if region_value:
        region_results = run_case(
            f"Region filter: {region_value}",
            keyword=f"places to visit in {region_value}",
            region=region_value,
        )
        if not region_results.empty:
            region_col = first_column(region_results, ["region", "state_region"])
            ok = region_results[region_col].map(clean).str.casefold().eq(
                region_value.casefold()
            ).all()
            print(f"  {'OK' if ok else 'FAIL'} - every result matches the region")
            outcomes[-1] = (outcomes[-1][0], outcomes[-1][1] and bool(ok))

    category_value = most_common_value(data, ["category"], excluded=("All",))
    if category_value:
        category_results = run_case(
            f"Category filter: {category_value}",
            expect_category_diversity=False,
            keyword=f"{category_value} attractions",
            category=category_value,
        )
        if not category_results.empty:
            ok = category_results["category"].map(clean).str.casefold().eq(
                category_value.casefold()
            ).all()
            print(f"  {'OK' if ok else 'FAIL'} - every result matches the category")
            outcomes[-1] = (outcomes[-1][0], outcomes[-1][1] and bool(ok))

    winter_results = run_case(
        "Winter suitability filter",
        keyword="winter travel destinations",
        season="Winter",
    )
    if not winter_results.empty:
        ok = _season_suitability_mask(winter_results, "Winter").all()
        print(f"  {'OK' if ok else 'FAIL'} - every result is winter-suitable")
        outcomes[-1] = (outcomes[-1][0], outcomes[-1][1] and bool(ok))

    # Similar-destination mode should exclude its source and keep unique results.
    # Imported SQLite rows may contain an empty enriched destination_name
    # alongside the populated legacy name column. Select populated fields,
    # not merely the first column that exists.
    name_column = first_populated_column(data, ["destination_name", "name"])
    id_column = first_populated_column(
        data, ["source_destination_id", "destination_id", "id"]
    )
    if name_column and id_column:
        # Add a named Inle Lake regression case because this is a key
        # presentation example and its result quality needs explicit review.
        inle_rows = data[
            data[name_column].fillna("").astype(str).str.strip().str.casefold()
            == "inle lake"
        ]
        if not inle_rows.empty:
            inle_name = clean(inle_rows.iloc[0][name_column])
            inle_results = rank_destinations(
                df=data,
                keyword=inle_name,
                top_n=args.k,
            )
            inle_ids = result_ids(inle_results)
            inle_names = inle_results.get(
                "name", pd.Series("", index=inle_results.index)
            ).map(clean)
            inle_categories = inle_results.get(
                "category", pd.Series("", index=inle_results.index)
            ).map(clean).str.casefold()
            inle_families = inle_names.map(_destination_diversity_key)
            inle_checks = {
                "returns at least one result": not inle_results.empty,
                "source Inle Lake is excluded": not inle_names.str.casefold().eq("inle lake").any(),
                "all returned destinations are Nature category": inle_categories.eq("nature").all(),
                "no repeated attraction-name family": not inle_families.duplicated().any(),
                "does not exceed requested K": len(inle_results) <= args.k,
            }
            inle_passed, inle_report_rows = summarize_case(
                "Similar destinations: Inle Lake",
                inle_results,
                inle_checks,
            )
            outcomes.append(("Similar destinations: Inle Lake", inle_passed))
            all_rows.extend(inle_report_rows)
        else:
            print("\\n[SKIP] Similar destinations: Inle Lake (not found in database)")

        valid = data[
            data[name_column].notna()
            & data[id_column].notna()
            & data[name_column].astype(str).str.strip().ne("")
        ]
        if not valid.empty:
            anchor = valid.iloc[0]
            anchor_name = clean(anchor[name_column])
            anchor_id = clean(anchor[id_column])
            similar = rank_destinations(
                df=data,
                keyword=anchor_name,
                top_n=args.k,
            )
            ids = result_ids(similar)
            names = similar.get("name", pd.Series("", index=similar.index)).map(clean)
            families = names.map(_destination_diversity_key)
            checks = {
                "returns at least one result": not similar.empty,
                "source destination is excluded": anchor_id not in ids,
                "no repeated attraction-name family": not families.duplicated().any(),
                "does not exceed requested K": len(similar) <= args.k,
            }
            passed, rows = summarize_case(
                f"Similar destinations: {anchor_name}",
                similar,
                checks,
                "Category diversity cap is intentionally disabled for similarity mode.",
            )
            outcomes.append((f"Similar destinations: {anchor_name}", passed))
            all_rows.extend(rows)

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORT_DIR / "recommendation_quality_audit.csv"
    pd.DataFrame(all_rows).to_csv(report_path, index=False)

    passed_count = sum(1 for _, passed in outcomes if passed)
    failed_count = len(outcomes) - passed_count
    summary = {
        "dataset_rows": int(len(data)),
        "top_k": int(args.k),
        "passed_cases": passed_count,
        "failed_cases": failed_count,
        "cases": [
            {"name": name, "status": "PASS" if passed else "FAIL"}
            for name, passed in outcomes
        ],
        "report_csv": str(report_path.relative_to(ROOT_DIR)),
        "limitations": [
            "This audit checks hard-filter correctness and ranking structure, not human-judged semantic relevance.",
            "Burmese and English results should be reviewed by a person before claiming equivalent relevance.",
            "The dataset does not contain observed user clicks or travel-preference ground truth.",
        ],
    }
    summary_path = REPORT_DIR / "recommendation_quality_audit.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\n" + "=" * 68)
    print(f"Passed: {passed_count}")
    print(f"Failed: {failed_count}")
    print(f"CSV report: {report_path}")
    print(f"JSON summary: {summary_path}")
    print("=" * 68)

    if failed_count:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
