
"""Rule-based itinerary generation using AI-ranked destinations."""

from typing import Any, Dict, List

import pandas as pd

def _clean(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()

def generate_itinerary(
    ranked_df: pd.DataFrame,
    days: int = 3,
    places_per_day: int = 2,
    region: str = "All",
    category: str = "All",
    budget: str = "All",
    max_total_budget_mmk: int = 0,
) -> Dict[str, Any]:
    """
    Generate a day-by-day itinerary from AI-ranked destinations.

    This is a dataset-based planning function, not live route optimization.
    """

    days = max(1, min(int(days), 14))
    places_per_day = max(1, min(int(places_per_day), 5))

    empty_result = {
        "days": {},
        "total_places": 0,
        "estimated_total_mmk": None,
        "known_cost_places": 0,
        "missing_cost_places": 0,
        "filters": {
            "region": region,
            "category": category,
            "budget": budget,
        },
    }

    if ranked_df is None or ranked_df.empty:
        return empty_result

    df = ranked_df.copy()

    # Apply optional filters.
    filter_columns = [
        ("region", region),
        ("category", category),
        ("budget", budget),
    ]

    for column, selected in filter_columns:
        if selected == "All" or not selected:
            continue

        if column not in df.columns:
            return empty_result

        df = df[
            df[column].fillna("").astype(str).str.casefold()
            == str(selected).casefold()
        ]

    if df.empty:
        return empty_result

    # Keep AI ranking order when available.
    if "match_score" in df.columns:
        df = df.sort_values("match_score", ascending=False)

    # Parse costs without treating missing values as zero.
    if "est_cost_mmk" in df.columns:
        df["_itinerary_cost"] = pd.to_numeric(
            df["est_cost_mmk"], errors="coerce"
        )
        df.loc[df["_itinerary_cost"] <= 0, "_itinerary_cost"] = pd.NA
    else:
        df["_itinerary_cost"] = pd.NA

    # Optional total budget constraint.
    if max_total_budget_mmk > 0:
        selected_rows = []
        running_cost = 0

        for _, row in df.iterrows():
            cost = row["_itinerary_cost"]

            # Unknown costs are not assumed to be free.
            if pd.isna(cost):
                continue

            cost = int(cost)

            if running_cost + cost <= max_total_budget_mmk:
                selected_rows.append(row)
                running_cost += cost

        if not selected_rows:
            return empty_result

        df = pd.DataFrame(selected_rows)

    max_places = days * places_per_day
    df = df.head(max_places).reset_index(drop=True)

    day_plan: Dict[str, List[Dict[str, Any]]] = {}
    known_total = 0
    known_cost_places = 0
    missing_cost_places = 0

    for index, row in df.iterrows():
        day_number = index // places_per_day + 1
        day_key = f"Day {day_number}"

        rec = row.drop(labels=["_itinerary_cost"]).to_dict()

        cost = row["_itinerary_cost"]

        if pd.notna(cost):
            cost = int(cost)
            known_total += cost
            known_cost_places += 1
            rec["estimated_cost_mmk"] = cost
        else:
            missing_cost_places += 1
            rec["estimated_cost_mmk"] = None

        rec["day"] = day_number
        rec["visit_order"] = index % places_per_day + 1

        day_plan.setdefault(day_key, []).append(rec)

    return {
        "days": day_plan,
        "total_places": len(df),
        "estimated_total_mmk": (
            known_total if known_cost_places > 0 else None
        ),
        "known_cost_places": known_cost_places,
        "missing_cost_places": missing_cost_places,
        "filters": {
            "region": region,
            "category": category,
            "budget": budget,
        },
    }