"""Budget-aware itinerary generation with geographically grouped illustrative MMK estimates."""

from typing import Any, Dict, List, Optional, Tuple
import math
import pandas as pd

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


def _number(value: Any, default: float = 0) -> float:
    try:
        if value is None or pd.isna(value):
            return default
        result = float(value)
        return result if math.isfinite(result) and result >= 0 else default
    except (TypeError, ValueError):
        return default


def _coordinates(row: pd.Series) -> Optional[Tuple[float, float]]:
    lat = _number(row.get("latitude"), -999)
    lon = _number(row.get("longitude"), -999)
    if lat == -999 or lon == -999 or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return lat, lon


def _haversine_km(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    value = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371.0 * 2 * math.atan2(math.sqrt(value), math.sqrt(max(0.0, 1 - value)))


def _distance_rows(a: Dict[str, Any], b: Dict[str, Any]) -> float:
    point_a, point_b = _coordinates(pd.Series(a)), _coordinates(pd.Series(b))
    if point_a is None or point_b is None:
        return float("inf")
    return _haversine_km(point_a, point_b)


def _transport_cost(start: Optional[Tuple[float, float]], end: Optional[Tuple[float, float]]) -> int:
    if start is None or end is None:
        return 0
    distance = _haversine_km(start, end) * ROAD_DISTANCE_FACTOR
    return int(round((distance * ILLUSTRATIVE_TRANSPORT_RATE_MMK_PER_KM) / 1000.0) * 1000)


def _centroid(group: List[Dict[str, Any]]) -> Optional[Tuple[float, float]]:
    points = [_coordinates(pd.Series(row)) for row in group]
    points = [point for point in points if point is not None]
    if not points:
        return None
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))


def _group_destinations(selected: pd.DataFrame, days: int, places_per_day: int, origin_point: Tuple[float, float]) -> List[List[Dict[str, Any]]]:
    """Merge geographically closest destinations while preserving requested day count."""
    rows = selected.to_dict("records")
    groups: List[List[Dict[str, Any]]] = [[row] for row in rows]
    target_days = min(days, len(rows))

    while len(groups) > target_days:
        best = None
        best_distance = float("inf")
        for i in range(len(groups)):
            if len(groups[i]) >= places_per_day:
                continue
            center_i = _centroid(groups[i])
            for j in range(i + 1, len(groups)):
                if len(groups[i]) + len(groups[j]) > places_per_day:
                    continue
                center_j = _centroid(groups[j])
                if center_i is None or center_j is None:
                    # If coordinates are missing, prefer destinations in the same
                    # region instead of silently leaving an extra itinerary day.
                    regions_i = {
                        str(row.get("region") or row.get("state") or "").strip().casefold()
                        for row in groups[i]
                    }
                    regions_j = {
                        str(row.get("region") or row.get("state") or "").strip().casefold()
                        for row in groups[j]
                    }
                    distance = 0.0 if regions_i & regions_j else 1_000_000.0
                else:
                    distance = _haversine_km(center_i, center_j)
                if best is None or distance < best_distance:
                    best_distance, best = distance, (i, j)
        if best is None:
            # With enough destinations and places_per_day capacity, a pair
            # should always be mergeable. Keep a safe fallback for unusual data.
            break
        i, j = best
        groups[i].extend(groups[j])
        groups.pop(j)

    # Visit nearby places in each day in nearest-neighbour order.
    ordered_groups = []
    for group in groups:
        remaining = group[:]
        current = origin_point
        ordered = []
        while remaining:
            def distance_from_current(row):
                point = _coordinates(pd.Series(row))
                return _haversine_km(current, point) if point is not None else float("inf")
            next_row = min(remaining, key=distance_from_current)
            ordered.append(next_row)
            remaining.remove(next_row)
            point = _coordinates(pd.Series(next_row))
            if point is not None:
                current = point
        ordered_groups.append(ordered)

    def group_distance(group):
        point = _coordinates(pd.Series(group[0]))
        return _haversine_km(origin_point, point) if point is not None else float("inf")

    return sorted(ordered_groups, key=group_distance)


def _build_costed_plan(selected: pd.DataFrame, days: int, places_per_day: int, origin: str) -> Dict[str, Any]:
    origin_point = ORIGIN_HUBS.get(origin, ORIGIN_HUBS["Yangon"])
    groups = _group_destinations(selected, days, places_per_day, origin_point)
    day_plan: Dict[str, List[Dict[str, Any]]] = {}
    daily_breakdown: Dict[str, Dict[str, int]] = {}
    totals = {key: 0 for key in ("transport_mmk", "accommodation_mmk", "food_mmk", "entrance_mmk", "local_transport_mmk", "other_mmk")}
    previous_day_end = origin_point

    for day_index, group in enumerate(groups):
        day_key = f"Day {day_index + 1}"
        first_point = _coordinates(pd.Series(group[0]))
        last_point = _coordinates(pd.Series(group[-1]))
        transport = _transport_cost(previous_day_end, first_point)
        if day_index == len(groups) - 1:
            transport += _transport_cost(last_point, origin_point)

        def average_cost(column):
            values = [_number(row.get(column)) for row in group]
            return int(round(sum(values) / max(1, len(values))))

        accommodation = average_cost("estimated_accommodation_per_night_mmk") if day_index < len(groups) - 1 else 0
        food = average_cost("estimated_food_per_day_mmk")
        entrance = int(sum(_number(row.get("estimated_entrance_fee_mmk")) for row in group))
        local_transport = average_cost("estimated_local_transport_per_day_mmk")
        other = average_cost("estimated_other_per_day_mmk")
        breakdown = {
            "transport_mmk": transport,
            "accommodation_mmk": accommodation,
            "food_mmk": food,
            "entrance_mmk": entrance,
            "local_transport_mmk": local_transport,
            "other_mmk": other,
        }
        breakdown["total_mmk"] = sum(breakdown.values())
        daily_breakdown[day_key] = breakdown
        for key in totals:
            totals[key] += breakdown[key]

        places = []
        for visit_order, row in enumerate(group, start=1):
            rec = dict(row)
            rec["day"] = day_index + 1
            rec["visit_order"] = visit_order
            rec["estimated_cost_mmk"] = int(_number(row.get("estimated_entrance_fee_mmk")))
            places.append(rec)
        day_plan[day_key] = places
        if last_point is not None:
            previous_day_end = last_point

    totals["total_mmk"] = sum(totals.values())
    return {"days": day_plan, "daily_breakdown": daily_breakdown, "cost_breakdown": totals, "estimated_total_mmk": totals["total_mmk"], "actual_days": len(groups)}


def _empty_result(region: str, category: str, budget: str, origin: str, budget_limit: int) -> Dict[str, Any]:
    return {
        "days": {}, "daily_breakdown": {}, "total_places": 0,
        "estimated_total_mmk": None, "known_cost_places": 0, "missing_cost_places": 0,
        "remaining_budget_mmk": None, "budget_limit_mmk": budget_limit, "origin": origin,
        "filters": {"region": region, "category": category, "budget": budget},
        "cost_breakdown": {},
        "estimate_note": "Illustrative demo estimates only. Destinations are grouped by geographic proximity; transport uses approximate straight-line distance with a road-distance multiplier, not live road routing.",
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
    """Create a budget-constrained itinerary from AI-ranked destinations."""
    days = max(1, min(int(days), 14))
    places_per_day = max(1, min(int(places_per_day), 5))
    max_total_budget_mmk = max(0, int(max_total_budget_mmk))
    origin = origin if origin in ORIGIN_HUBS else "Yangon"
    empty = _empty_result(region, category, budget, origin, max_total_budget_mmk)
    if ranked_df is None or ranked_df.empty:
        return empty

    df = ranked_df.copy()
    for column, selected_value in (("region", region), ("category", category), ("budget", budget)):
        if selected_value and selected_value != "All":
            if column not in df.columns:
                return empty
            df = df[df[column].fillna("").astype(str).str.casefold() == str(selected_value).casefold()]
    if df.empty:
        return empty

    if "match_score" in df.columns:
        df = df.sort_values("match_score", ascending=False, kind="stable")
    cost_columns = [
        "estimated_accommodation_per_night_mmk", "estimated_food_per_day_mmk",
        "estimated_entrance_fee_mmk", "estimated_local_transport_per_day_mmk",
        "estimated_other_per_day_mmk",
    ]
    for column in cost_columns:
        if column not in df.columns:
            df[column] = 0
        df[column] = pd.to_numeric(df[column], errors="coerce").fillna(0)
    for column in ("latitude", "longitude"):
        if column not in df.columns:
            df[column] = pd.NA

    max_places = days * places_per_day
    candidates = df.head(max(100, max_places)).copy()
    selected_rows = []
    for _, row in candidates.iterrows():
        if len(selected_rows) >= max_places:
            break
        trial = pd.DataFrame(selected_rows + [row.to_dict()])
        trial_total = _build_costed_plan(trial, days, places_per_day, origin)["estimated_total_mmk"]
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
        "days": plan["days"], "daily_breakdown": plan["daily_breakdown"],
        "total_places": len(selected), "estimated_total_mmk": total,
        "known_cost_places": len(selected), "missing_cost_places": 0,
        "remaining_budget_mmk": max_total_budget_mmk - total if max_total_budget_mmk > 0 else None,
        "budget_limit_mmk": max_total_budget_mmk, "origin": origin,
        "filters": {"region": region, "category": category, "budget": budget},
        "cost_breakdown": plan["cost_breakdown"],
        "estimate_note": empty["estimate_note"], "budget_unavailable": False,
    }
