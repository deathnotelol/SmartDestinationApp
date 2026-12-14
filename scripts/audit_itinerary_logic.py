"""Regression audit for itinerary selection, route feasibility, and cost arithmetic.

Run after importing the current enriched CSV:
    python scripts/audit_itinerary_logic.py

All route distances, durations, and MMK amounts are illustrative estimates,
not live transport quotes or verified market prices.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd

from src.database import get_all_destinations
from src.recommender import rank_destinations
from src.itinerary import (
    DAILY_TRAVEL_LIMIT_HOURS,
    MAX_DAILY_TRAVEL_HOURS,
    MAX_DAILY_ROUTE_DISTANCE_KM,
    MAX_DAILY_INTERCITY_DISTANCE_KM,
    generate_itinerary,
)

REPORT_DIR = ROOT / "reports"
# Include major destinations across the country's regions, not only the four
# most common demo hubs. These are catalogue localities, not route guarantees.
ORIGINS = (
    "Yangon", "Mandalay", "Bagan", "Naypyidaw", "Taunggyi",
    "Pathein", "Chaung Tha", "Ngwe Saung", "Mawlamyine", "Dawei",
    "Sittwe", "Myitkyina", "Bago", "Hpa-An", "Monywa",
    "Pyay", "Taungoo", "Loikaw", "Mrauk-U",
)


def clean(value):
    return "" if pd.isna(value) else str(value).strip()


def main() -> int:
    data = get_all_destinations()
    if data is None or data.empty:
        raise SystemExit("Destination database is empty; run python src/import_dataset.py first.")

    ranked = rank_destinations(df=data, keyword="Myanmar famous travel destinations", top_n=150)
    if ranked.empty:
        raise SystemExit("Recommender returned no candidates for itinerary audit.")

    checks: dict[str, bool] = {
        "database has at least 1000 destinations": len(data) >= 1000,
        "ranker returns candidate destinations": len(ranked) > 0,
    }
    cases = []
    any_feasible = False

    for origin in ORIGINS:
        plan = generate_itinerary(
            ranked_df=ranked,
            days=3,
            places_per_day=2,
            origin=origin,
            max_total_budget_mmk=5_000_000,
        )
        days = plan.get("days") or {}
        places = [
            place
            for day_places in days.values()
            for place in (day_places if isinstance(day_places, list) else [])
        ]
        total = plan.get("estimated_total_mmk")
        daily = plan.get("daily_breakdown") or {}
        daily_total_sum = sum(int(item.get("total_mmk") or 0) for item in daily.values())
        ids = [
            clean(place.get("source_destination_id") or place.get("destination_id") or place.get("id"))
            for place in places
        ]
        ids = [value for value in ids if value]

        cost = plan.get("cost_breakdown") or {}
        cost_components = sum(
            int(cost.get(key) or 0)
            for key in (
                "transport_mmk", "accommodation_mmk", "food_mmk",
                "entrance_mmk", "local_transport_mmk", "other_mmk",
            )
        )
        case_checks = {
            "origin is preserved": plan.get("origin") == origin,
            "scheduled places do not exceed requested capacity": len(places) <= 6,
            "no duplicate destination IDs": len(ids) == len(set(ids)),
            "daily cost sum matches itinerary total": total is None or daily_total_sum == int(total),
            "cost components match itinerary total": total is None or cost_components == int(total),
            "budget ceiling is respected": total is None or int(total) <= 5_000_000,
            "daily time stays within configured limit": all(
                (
                    float(item.get("total_time_hours") or 0)
                    <= (
                        MAX_DAILY_INTERCITY_DISTANCE_KM / 65.0 + 0.6
                        if float(item.get("visit_hours") or 0) == 0
                        and float(item.get("intercity_transfer_distance_km") or 0) > 0
                        else DAILY_TRAVEL_LIMIT_HOURS + 0.1
                    )
                )
                for item in daily.values()
            ),
            "daily intercity transfer distance stays within 800 km": all(
                float(item.get("intercity_transfer_distance_km") or 0)
                <= MAX_DAILY_INTERCITY_DISTANCE_KM + 1
                for item in daily.values()
            ),
            "daily travel stays within configured limit": all(
                float(item.get("travel_hours") or 0) <= MAX_DAILY_TRAVEL_HOURS + 0.1
                for item in daily.values()
            ),
            # The 250 km cap applies to local sightseeing travel only.
            # Intercity transfers are tracked separately and may legitimately
            # exceed the local sightseeing limit; transfer-only days may cover
            # up to 800 km at the intercity driving estimate.
            "daily local route distance stays within configured limit": all(
                float(item.get("local_route_distance_km", item.get("route_distance_km", 0)) or 0)
                <= MAX_DAILY_ROUTE_DISTANCE_KM + 1
                for item in daily.values()
            ),
        }
        feasible = bool(plan.get("total_places"))
        any_feasible = any_feasible or feasible
        checks[f"{origin}: all itinerary invariants"] = all(case_checks.values())
        cases.append({
            "origin": origin,
            "feasible": feasible,
            "total_places": int(plan.get("total_places") or 0),
            "planned_days": int(plan.get("planned_days") or 0),
            "estimated_total_mmk": total,
            "budget_limit_mmk": plan.get("budget_limit_mmk"),
            "daily_breakdown": daily,
            "checks": case_checks,
        })
        print(f"{origin}: {'FEASIBLE' if feasible else 'NO FEASIBLE PLAN'} | "
              f"places={len(places)} | days={len(days)} | total_mmk={total}")

    checks["at least one origin produces a feasible itinerary"] = any_feasible

    # Verify a restrictive category filter is never silently violated.
    categories = (
        ranked.get("category", pd.Series(dtype=str))
        .fillna("").astype(str).str.strip()
    )
    category_values = [value for value in categories.unique() if value]
    if category_values:
        selected_category = category_values[0]
        filtered = generate_itinerary(
            ranked_df=ranked,
            days=3,
            places_per_day=2,
            origin="Yangon",
            category=selected_category,
            max_total_budget_mmk=5_000_000,
        )
        filtered_places = [
            place
            for day_places in (filtered.get("days") or {}).values()
            for place in (day_places if isinstance(day_places, list) else [])
        ]
        category_ok = all(
            clean(place.get("category")).casefold() == selected_category.casefold()
            for place in filtered_places
        )
        checks["category filter is respected"] = category_ok
    else:
        checks["category filter is respected"] = False

    summary = {
        "dataset_rows": int(len(data)),
        "ranked_candidate_rows": int(len(ranked)),
        "origins_tested": list(ORIGINS),
        "all_checks_passed": all(checks.values()),
        "checks": checks,
        "cases": cases,
        "limitations": [
            "Travel distance uses straight-line coordinates multiplied by an estimate factor; it is not a road-routing engine.",
            "Travel time excludes live traffic, road closures, ferry, flight, and public-transport timetables.",
            "Cost fields are illustrative MMK estimates, not verified current prices.",
            "Passing these invariants validates arithmetic and constraints, not real-world route accuracy.",
        ],
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "itinerary_logic_audit.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    pd.DataFrame([
        {
            "origin": case["origin"],
            "feasible": case["feasible"],
            "total_places": case["total_places"],
            "planned_days": case["planned_days"],
            "estimated_total_mmk": case["estimated_total_mmk"],
        }
        for case in cases
    ]).to_csv(REPORT_DIR / "itinerary_logic_audit.csv", index=False, encoding="utf-8-sig")

    failed = [name for name, passed in checks.items() if not passed]
    print(f"\nItinerary logic checks: {len(checks) - len(failed)}/{len(checks)} passed")
    print(f"JSON report: {REPORT_DIR / 'itinerary_logic_audit.json'}")
    print(f"CSV report: {REPORT_DIR / 'itinerary_logic_audit.csv'}")
    if failed:
        print("FAILED: " + "; ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
