"""Budget-aware itinerary generation with illustrative MMK estimates."""

from typing import Any, Dict, List, Optional, Tuple

import math
import pandas as pd


# Reference travel hubs used for approximate distance-based transport estimates.
# Coordinates are approximate city centers, not exact user GPS locations.
ORIGIN_HUBS = {
    "Yangon": (16.8661, 96.1951),
    "Mandalay": (21.9588, 96.0891),
    "Naypyidaw": (19.7633, 96.0785),
    "Taunggyi": (20.7892, 97.0378),
    "Mawlamyine": (16.4905, 97.6283),
    "Bagan": (21.1717, 94.8585),
}

ROAD_DISTANCE_FACTOR = 1.35
ILLUSTRATIVE_TRANSPORT_RATE_MMK_PER_KM = 100


def _clean(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def _number(value: Any, default: float = 0) -> float:
    try:
        if value is None or pd.isna(value):
            return default
        result = float(value)
        return result if math.isfinite(result) and result >= 0 else default
    except (TypeError, ValueError):
        return default


def _haversine_km(
    point_a: Tuple[float, float],
    point_b: Tuple[float, float],
) -> float:
    """Calculate straight-line distance; road distance is approximated separately."""
    lat1, lon1 = map(math.radians, point_a)
    lat2, lon2 = map(math.radians, point_b)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    value = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    return 6371.0 * 2 * math.atan2(math.sqrt(value), math.sqrt(max(0.0, 1 - value)))


def _coordinates(row: pd.Series) -> Optional[Tuple[float, float]]:
    lat = _number(row.get("latitude"), -999)
    lon = _number(row.get("longitude"), -999)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    if lat == -999 or lon == -999:
        return None
    return lat, lon


def _transport_cost(
    start: Optional[Tuple[float, float]],
    end: Optional[Tuple[float, float]],
) -> int:
    if start is None or end is None:
        return 0
    straight_distance = _haversine_km(start, end)
    estimated_road_distance = straight_distance * ROAD_DISTANCE_FACTOR
    amount = estimated_road_distance * ILLUSTRATIVE_TRANSPORT_RATE_MMK_PER_KM
    return int(round(amount / 1000.0) * 1000)


def _empty_result(
    region: str,
    category: str,
    budget: str,
    origin: str,
    budget_limit: int,
) -> Dict[str, Any]:
    return {
        "days": {},
        "daily_breakdown": {},
        "total_places": 0,
        "estimated_total_mmk": None,
        "known_cost_places": 0,
        "missing_cost_places": 0,
        "remaining_budget_mmk": None,
        "budget_limit_mmk": budget_limit,
        "origin": origin,
        "filters": {"region": region, "category": category, "budget": budget},
        "cost_breakdown": {},
        "estimate_note": (
            "Illustrative demo estimates only. Transport uses approximate "
            "straight-line distance with a road-distance multiplier; it is not live routing."
        ),
    }


def _build_costed_plan(
    selected: pd.DataFrame,
    days: int,
    places_per_day: int,
    origin: str,
) -> Dict[str, Any]:
    origin_point = ORIGIN_HUBS.get(origin, ORIGIN_HUBS["Yangon"])
    day_plan: Dict[str, List[Dict[str, Any]]] = {}
    daily_breakdown: Dict[str, Dict[str, int]] = {}

    selected = selected.reset_index(drop=True)
    actual_days = min(days, int(math.ceil(len(selected) / places_per_day)))
    previous_day_end = origin_point

    totals = {
        "transport_mmk": 0,
        "accommodation_mmk": 0,
        "food_mmk": 0,
        "entrance_mmk": 0,
        "local_transport_mmk": 0,
        "other_mmk": 0,
    }

    for day_index in range(actual_days):
        start = day_index * places_per_day
        end = min(start + places_per_day, len(selected))
        day_rows = selected.iloc[start:end]
        day_key = f"Day {day_index + 1}"

        first_point = _coordinates(day_rows.iloc[0])
        last_point = _coordinates(day_rows.iloc[-1])

        transport = _transport_cost(previous_day_end, first_point)
        if day_index == actual_days - 1:
            transport += _transport_cost(last_point, origin_point)

        accommodation_values = [
            _number(row.get("estimated_accommodation_per_night_mmk"))
            for _, row in day_rows.iterrows()
        ]
        food_values = [
            _number(row.get("estimated_food_per_day_mmk"))
            for _, row in day_rows.iterrows()
        ]
        entrance = sum(
            _number(row.get("estimated_entrance_fee_mmk"))
            for _, row in day_rows.iterrows()
        )
        local_values = [
            _number(row.get("estimated_local_transport_per_day_mmk"))
            for _, row in day_rows.iterrows()
        ]
        other_values = [
            _number(row.get("estimated_other_per_day_mmk"))
            for _, row in day_rows.iterrows()
        ]

        # One overnight stay between travel days; no accommodation on the final day.
        accommodation = (
            int(round(sum(accommodation_values) / max(1, len(accommodation_values))))
            if day_index < actual_days - 1 and accommodation_values
            else 0
        )
        food = int(round(sum(food_values) / max(1, len(food_values)))) if food_values else 0
        local_transport = (
            int(round(sum(local_values) / max(1, len(local_values))))
            if local_values else 0
        )
        other = int(round(sum(other_values) / max(1, len(other_values)))) if other_values else 0

        breakdown = {
            "transport_mmk": transport,
            "accommodation_mmk": accommodation,
            "food_mmk": food,
            "entrance_mmk": int(entrance),
            "local_transport_mmk": local_transport,
            "other_mmk": other,
        }
        breakdown["total_mmk"] = sum(breakdown.values())
        daily_breakdown[day_key] = breakdown

        for key in totals:
            totals[key] += breakdown[key]

        places = []
        for visit_order, (_, row) in enumerate(day_rows.iterrows(), start=1):
            rec = row.to_dict()
            rec["day"] = day_index + 1
            rec["visit_order"] = visit_order
            rec["estimated_cost_mmk"] = int(
                _number(row.get("estimated_entrance_fee_mmk"))
            )
            places.append(rec)

        day_plan[day_key] = places
        if last_point is not None:
            previous_day_end = last_point

    totals["total_mmk"] = sum(totals.values())

    return {
        "days": day_plan,
        "daily_breakdown": daily_breakdown,
        "cost_breakdown": totals,
        "estimated_total_mmk": totals["total_mmk"],
        "actual_days": actual_days,
    }


def generate_itinerary(
    ranked_df: pd.DataFrame,
    days: int = 3,
    places_per_day: int = 2,
    region: str = "All",
    category: str = "All",
    budget: str = "All",
    max_total_budget_mmk: int = 0,
    origin: str = "Yangon",
) -> Dict[str, Any]:
    """
    Build an AI-ranked itinerary constrained by an illustrative total MMK budget.

    The destination ranking comes from the recommendation model. Cost estimates
    are seeded from destination budget tiers; transport is approximated from
    the selected origin and destination coordinates.
    """
    days = max(1, min(int(days), 14))
    places_per_day = max(1, min(int(places_per_day), 5))
    max_total_budget_mmk = max(0, int(max_total_budget_mmk))
    origin = origin if origin in ORIGIN_HUBS else "Yangon"

    empty = _empty_result(
        region, category, budget, origin, max_total_budget_mmk
    )
    if ranked_df is None or ranked_df.empty:
        return empty

    df = ranked_df.copy()
    filter_columns = [
        ("region", region),
        ("category", category),
        ("budget", budget),
    ]

    for column, selected_value in filter_columns:
        if selected_value == "All" or not selected_value:
            continue
        if column not in df.columns:
            return empty
        df = df[
            df[column].fillna("").astype(str).str.casefold()
            == str(selected_value).casefold()
        ]

    if df.empty:
        return empty

    if "match_score" in df.columns:
        df = df.sort_values("match_score", ascending=False, kind="stable")

    cost_columns = [
        "estimated_accommodation_per_night_mmk",
        "estimated_food_per_day_mmk",
        "estimated_entrance_fee_mmk",
        "estimated_local_transport_per_day_mmk",
        "estimated_other_per_day_mmk",
    ]
    for column in cost_columns:
        if column not in df.columns:
            df[column] = 0

    if "latitude" not in df.columns:
        df["latitude"] = pd.NA
    if "longitude" not in df.columns:
        df["longitude"] = pd.NA

    max_places = days * places_per_day
    candidates = df.head(max(100, max_places)).copy()
    selected_rows = []

    for _, row in candidates.iterrows():
        if len(selected_rows) >= max_places:
            break

        trial = pd.DataFrame(selected_rows + [row.to_dict()])
        trial_plan = _build_costed_plan(trial, days, places_per_day, origin)
        trial_total = trial_plan["estimated_total_mmk"]

        if max_total_budget_mmk <= 0 or trial_total <= max_total_budget_mmk:
            selected_rows.append(row.to_dict())

    if not selected_rows:
        result = dict(empty)
        result["budget_unavailable"] = max_total_budget_mmk > 0
        return result

    selected = pd.DataFrame(selected_rows)
    plan = _build_costed_plan(selected, days, places_per_day, origin)
    total = plan["estimated_total_mmk"]

    return {
        "days": plan["days"],
        "daily_breakdown": plan["daily_breakdown"],
        "total_places": len(selected),
        "estimated_total_mmk": total,
        "known_cost_places": len(selected),
        "missing_cost_places": 0,
        "remaining_budget_mmk": (
            max_total_budget_mmk - total
            if max_total_budget_mmk > 0 else None
        ),
        "budget_limit_mmk": max_total_budget_mmk,
        "origin": origin,
        "filters": {"region": region, "category": category, "budget": budget},
        "cost_breakdown": plan["cost_breakdown"],
        "estimate_note": (
            "Illustrative demo estimates only. Transport uses approximate "
            "straight-line distance with a road-distance multiplier; it is not live routing."
        ),
        "budget_unavailable": False,
    }
