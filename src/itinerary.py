"""Travel-feasible, budget-aware itinerary planning using destination coordinates and visit metadata.

Travel durations are illustrative estimates derived from straight-line distance. They are
not live road, ferry, flight, traffic, or timetable data.
"""
from typing import Any, Dict, List, Optional, Tuple
import math
import re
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
AVERAGE_ROAD_SPEED_KMH = 55.0
LOCAL_ROAD_SPEED_KMH = 22.0
DAILY_TRAVEL_LIMIT_HOURS = 10.0
# Keep a single day's estimated driving burden reasonable, including the return leg.
MAX_DAILY_TRAVEL_HOURS = 6.0
MAX_DAILY_ROUTE_DISTANCE_KM = 250.0
TRANSFER_BUFFER_HOURS = 0.5


def _number(value: Any, default: float = 0) -> float:
    try:
        if value is None or pd.isna(value):
            return default
        result = float(value)
        return result if math.isfinite(result) and result >= 0 else default
    except (TypeError, ValueError):
        return default


def _coordinates(row: Any) -> Optional[Tuple[float, float]]:
    if not isinstance(row, (dict, pd.Series)):
        return None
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


def _leg_metrics(start: Optional[Tuple[float, float]], end: Optional[Tuple[float, float]]) -> Tuple[float, float]:
    if start is None or end is None:
        return float("inf"), float("inf")
    straight_km = _haversine_km(start, end)
    if straight_km < 1:
        return straight_km, 0.1
    road_km = straight_km * ROAD_DISTANCE_FACTOR
    speed = LOCAL_ROAD_SPEED_KMH if road_km <= 35 else AVERAGE_ROAD_SPEED_KMH
    hours = road_km / speed + TRANSFER_BUFFER_HOURS
    return road_km, hours


def _transport_cost(start: Optional[Tuple[float, float]], end: Optional[Tuple[float, float]]) -> int:
    """Estimate one-way transport using distance bands and a realistic intercity floor.

    For intercity journeys (100 km+), use at least 50,000 MMK per leg.
    Short local transfers use a separate lower per-km estimate.
    """
    road_km, _ = _leg_metrics(start, end)
    if not math.isfinite(road_km) or road_km <= 0:
        return 0
    if road_km >= 100:
        estimate = max(50000, road_km * 170)
        return int(math.ceil(estimate / 5000) * 5000)
    estimate = max(5000, road_km * 1200)
    return int(math.ceil(estimate / 1000) * 1000)


def _visit_duration(row: Dict[str, Any]) -> float:
    hours = _number(row.get("recommended_duration_hours"), 0)
    if hours > 0:
        return min(hours, 10.0)
    raw = str(row.get("recommended_duration") or "")
    match = re.search(r"(\d+(?:\.\d+)?)", raw)
    return float(match.group(1)) if match else 1.5


def _origin_point(origin: str) -> Tuple[float, float]:
    return ORIGIN_HUBS.get(origin, ORIGIN_HUBS["Yangon"])


def _build_costed_plan(selected: pd.DataFrame, days: int, places_per_day: int, origin: str) -> Dict[str, Any]:
    """Build a sequential day-by-day route and reject plans exceeding daily time limits."""
    remaining = selected.to_dict("records")
    current_point = _origin_point(origin)
    groups: List[List[Dict[str, Any]]] = []
    group_metrics: List[Dict[str, float]] = []

    for day_index in range(days):
        group: List[Dict[str, Any]] = []
        day_hours = 0.0
        day_travel_hours = 0.0
        day_visit_hours = 0.0
        day_distance = 0.0

        # Spread a smaller selected set across the requested days instead
        # of filling the first days and leaving later days empty.
        days_left = max(1, days - day_index)
        daily_place_limit = min(
            places_per_day,
            max(1, math.ceil(len(remaining) / days_left)),
        )

        while remaining and len(group) < daily_place_limit:
            feasible = []
            for row in remaining:
                point = _coordinates(row)
                leg_km, leg_hours = _leg_metrics(current_point, point)
                visit_hours = _visit_duration(row)
                if not math.isfinite(leg_hours):
                    continue
                # Long intercity legs are costed as transfers but are not
                # treated as local sightseeing time within the day plan.
                local_leg_hours = 0.0 if leg_km > MAX_DAILY_ROUTE_DISTANCE_KM else leg_hours
                if day_hours + local_leg_hours + visit_hours > DAILY_TRAVEL_LIMIT_HOURS:
                    continue
                score = _number(row.get("match_score"), 0)
                # Balance AI relevance with proximity from the actual current city/location.
                remaining_scores = [_number(item.get("match_score"), 0) for item in remaining]
                max_score = max(remaining_scores, default=1.0) or 1.0
                normalized_score = score / max_score
                # Use the full transfer distance for origin-aware ranking even
                # when a long intercity leg is excluded from local-day limits.
                proximity_score = 1.0 / (1.0 + leg_hours / 2.0)
                utility = (0.55 * normalized_score) + (0.45 * proximity_score)
                feasible.append((utility, -leg_hours, row, point, leg_km, leg_hours, visit_hours))

            if not feasible:
                break

            feasible.sort(key=lambda item: (item[0], item[1]), reverse=True)
            _, _, chosen_row, point, leg_km, leg_hours, visit_hours = feasible[0]
            chosen = dict(chosen_row)
            chosen["estimated_leg_travel_hours"] = round(leg_hours, 1)
            chosen["estimated_visit_duration_hours"] = round(visit_hours, 1)
            chosen["travel_feasibility_status"] = "Estimated feasible"
            chosen["travel_feasibility_note"] = "Fits the illustrative daily travel-time limit"
            group.append(chosen)
            remaining.remove(chosen_row)
            local_leg_hours = 0.0 if leg_km > MAX_DAILY_ROUTE_DISTANCE_KM else leg_hours
            day_hours += local_leg_hours + visit_hours
            day_travel_hours += local_leg_hours
            day_visit_hours += visit_hours
            if local_leg_hours > 0:
                day_distance += leg_km
            current_point = point

        if group:
            # Reject a day that is technically under the 10-hour total limit but
            # still requires an excessive amount of travel or distance.
            if (
                day_travel_hours > MAX_DAILY_TRAVEL_HOURS
                or day_distance > MAX_DAILY_ROUTE_DISTANCE_KM
            ):
                return {"feasible": False, "days": {}, "daily_breakdown": {}, "cost_breakdown": {}, "estimated_total_mmk": None, "unplanned_places": len(remaining)}
            groups.append(group)
            group_metrics.append({"travel_hours": day_travel_hours, "visit_hours": day_visit_hours, "route_distance_km": day_distance})

        if not remaining:
            break

    if remaining or not groups:
        return {"feasible": False, "days": {}, "daily_breakdown": {}, "cost_breakdown": {}, "estimated_total_mmk": None, "unplanned_places": len(remaining)}

    # Include the return leg in the final day. If it exceeds the day limit, reject the plan.
    final_group = groups[-1]
    final_point = _coordinates(final_group[-1])
    return_km, return_hours = _leg_metrics(final_point, _origin_point(origin))
    if not math.isfinite(return_hours):
        return {"feasible": False, "days": {}, "daily_breakdown": {}, "cost_breakdown": {}, "estimated_total_mmk": None, "unplanned_places": 0}
    # A long return leg is an intercity transfer estimate. Its cost is
    # included below, but it is not counted as local sightseeing travel time.
    if return_km <= MAX_DAILY_ROUTE_DISTANCE_KM:
        group_metrics[-1]["travel_hours"] += return_hours
        group_metrics[-1]["route_distance_km"] += return_km
    if (
        group_metrics[-1]["travel_hours"] + group_metrics[-1]["visit_hours"] > DAILY_TRAVEL_LIMIT_HOURS
        or group_metrics[-1]["travel_hours"] > MAX_DAILY_TRAVEL_HOURS
        or group_metrics[-1]["route_distance_km"] > MAX_DAILY_ROUTE_DISTANCE_KM
    ):
        return {"feasible": False, "days": {}, "daily_breakdown": {}, "cost_breakdown": {}, "estimated_total_mmk": None, "unplanned_places": 0}

    day_plan: Dict[str, List[Dict[str, Any]]] = {}
    daily_breakdown: Dict[str, Dict[str, Any]] = {}
    totals = {key: 0 for key in ("transport_mmk", "accommodation_mmk", "food_mmk", "entrance_mmk", "local_transport_mmk", "other_mmk")}

    for day_index, group in enumerate(groups):
        day_key = f"Day {day_index + 1}"
        start_point = _origin_point(origin) if day_index == 0 else _coordinates(groups[day_index - 1][-1])
        first_point = _coordinates(group[0])
        last_point = _coordinates(group[-1])
        transport = _transport_cost(start_point, first_point)
        # Include every transfer between destinations on the same day.
        for previous_place, next_place in zip(group, group[1:]):
            transport += _transport_cost(
                _coordinates(previous_place), _coordinates(next_place)
            )
        if day_index == len(groups) - 1:
            transport += _transport_cost(last_point, _origin_point(origin))

        def average_cost(column: str) -> int:
            values = [_number(row.get(column)) for row in group]
            return int(round(sum(values) / max(1, len(values))))

        # Overnight accommodation is charged once per night, using the final
        # destination of the day as the estimated overnight stop.
        accommodation = (
            int(_number(group[-1].get("estimated_accommodation_per_night_mmk")))
            if day_index < len(groups) - 1
            else 0
        )
        food = average_cost("estimated_food_per_day_mmk")
        entrance = int(sum(_number(row.get("estimated_entrance_fee_mmk")) for row in group))
        local_transport = average_cost("estimated_local_transport_per_day_mmk")
        other = average_cost("estimated_other_per_day_mmk")
        metrics = group_metrics[day_index]
        breakdown = {
            "transport_mmk": transport,
            "accommodation_mmk": accommodation,
            "food_mmk": food,
            "entrance_mmk": entrance,
            "local_transport_mmk": local_transport,
            "other_mmk": other,
            "travel_hours": round(metrics["travel_hours"], 1),
            "visit_hours": round(metrics["visit_hours"], 1),
            "total_time_hours": round(metrics["travel_hours"] + metrics["visit_hours"], 1),
            "route_distance_km": round(metrics["route_distance_km"]),
        }
        breakdown["total_mmk"] = sum(breakdown[key] for key in totals)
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

    totals["total_mmk"] = sum(totals.values())
    return {
        "feasible": True, "days": day_plan, "daily_breakdown": daily_breakdown,
        "cost_breakdown": totals, "estimated_total_mmk": totals["total_mmk"],
        "actual_days": len(groups), "unplanned_places": 0,
    }


def _empty_result(region: str, category: str, budget: str, origin: str, budget_limit: int) -> Dict[str, Any]:
    return {
        "days": {}, "daily_breakdown": {}, "total_places": 0,
        "estimated_total_mmk": None, "known_cost_places": 0, "missing_cost_places": 0,
        "remaining_budget_mmk": None, "budget_limit_mmk": budget_limit, "origin": origin,
        "filters": {"region": region, "category": category, "budget": budget},
        "cost_breakdown": {},
        "estimate_note": "Travel time and transport cost are illustrative estimates from straight-line coordinates (road multiplier and average speed). Long intercity transfer legs are costed separately from local sightseeing-day limits. They are not live road routes, traffic, ferry, flight, or timetable data. Daily local limit: 10 hours including visits, with an additional 6-hour / 250-km estimated local travel cap per day.",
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
    """Select AI-ranked destinations only when the sequential travel plan is time-feasible."""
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
    for column in ("latitude", "longitude", "recommended_duration_hours"):
        if column not in df.columns:
            df[column] = pd.NA

    # Destinations without coordinates cannot be safely scheduled in this version.
    df = df[df.apply(lambda row: _coordinates(row.to_dict()) is not None, axis=1)].copy()
    if df.empty:
        result = dict(empty)
        result["travel_data_unavailable"] = True
        return result

    max_places = min(5, days * places_per_day)
    # Keep highly ranked AI results while also considering destinations nearest to
    # the selected origin, so changing the starting city changes the actual route.
    origin_coords = _origin_point(origin)
    distance_frame = df.copy()
    distance_frame["_origin_distance_km"] = distance_frame.apply(
        lambda row: _leg_metrics(origin_coords, _coordinates(row.to_dict()))[0],
        axis=1,
    )
    ranked_candidates = distance_frame.head(150)
    nearby_candidates = distance_frame.sort_values(
        "_origin_distance_km", ascending=True, kind="stable"
    ).head(150)
    candidates = pd.concat([ranked_candidates, nearby_candidates]).drop_duplicates(
        subset=["name", "latitude", "longitude"] if {"name", "latitude", "longitude"}.issubset(distance_frame.columns)
        else None
    ).head(250).copy()
    selected_rows: List[Dict[str, Any]] = []
    best_plan = None
    feasible_but_over_budget = False

    for _, row in candidates.iterrows():
        if len(selected_rows) >= max_places:
            break
        trial_rows = selected_rows + [row.to_dict()]
        trial_plan = _build_costed_plan(pd.DataFrame(trial_rows), days, places_per_day, origin)
        if not trial_plan.get("feasible"):
            continue
        if max_total_budget_mmk > 0 and trial_plan["estimated_total_mmk"] > max_total_budget_mmk:
            feasible_but_over_budget = True
            continue
        selected_rows = trial_rows
        best_plan = trial_plan

    if not selected_rows or best_plan is None:
        result = dict(empty)
        result["travel_feasibility_unavailable"] = not feasible_but_over_budget
        result["budget_unavailable"] = feasible_but_over_budget
        return result

    total = best_plan["estimated_total_mmk"]
    return {
        "days": best_plan["days"], "daily_breakdown": best_plan["daily_breakdown"],
        "total_places": len(selected_rows), "estimated_total_mmk": total,
        "known_cost_places": len(selected_rows), "missing_cost_places": 0,
        "remaining_budget_mmk": max_total_budget_mmk - total if max_total_budget_mmk > 0 else None,
        "budget_limit_mmk": max_total_budget_mmk, "origin": origin,
        "filters": {"region": region, "category": category, "budget": budget},
        "cost_breakdown": best_plan["cost_breakdown"],
        "estimate_note": empty["estimate_note"], "budget_unavailable": False,
        "travel_feasibility_unavailable": False,
        "planned_days": best_plan["actual_days"],
        "requested_days": days,
        "daily_time_limit_hours": DAILY_TRAVEL_LIMIT_HOURS,
        "daily_travel_limit_hours": MAX_DAILY_TRAVEL_HOURS,
        "daily_route_distance_limit_km": MAX_DAILY_ROUTE_DISTANCE_KM,
    }

def generate_itinerary_options(
    ranked_df: pd.DataFrame,
    days: int = 3,
    places_per_day: int = 2,
    max_total_budget_mmk: int = 0,
    origin: str = "Yangon",
    max_options: int = 5,
    region: str = "All",
    category: str = "All",
    budget: str = "All",
) -> List[Dict[str, Any]]:
    """Create regional trip alternatives with a five-place cap and budget guidance.

    The minimum budget is calculated from the lowest-cost feasible plan found for
    that region and requested duration. All travel and price values remain illustrative.
    """
    if ranked_df is None or ranked_df.empty:
        return []

    days = max(1, min(int(days), 14))
    max_total_budget_mmk = max(0, int(max_total_budget_mmk))
    # The planner targets up to five places in total, distributed across the trip days.
    target_places = 5
    per_day = max(1, math.ceil(target_places / days))
    per_day = min(per_day, target_places)

    working = ranked_df.copy()
    for column, selected_value in (("region", region), ("category", category), ("budget", budget)):
        if selected_value and selected_value != "All" and column in working.columns:
            working = working[working[column].fillna("").astype(str).str.casefold() == str(selected_value).casefold()]
    if "region" not in working.columns or working.empty:
        return []

    if "match_score" in working.columns:
        working = working.sort_values("match_score", ascending=False, kind="stable")

    options: List[Dict[str, Any]] = []
    for region_name, region_df in working.groupby("region", dropna=True, sort=False):
        region_name = str(region_name).strip()
        if not region_name or region_name.lower() in {"nan", "none", "null"}:
            continue

        # First calculate the minimum estimated cost for the best feasible plan,
        # without applying the user's budget ceiling.
        minimum_plan = generate_itinerary(
            ranked_df=region_df,
            days=days,
            places_per_day=per_day,
            max_total_budget_mmk=0,
            origin=origin,
        )
        if minimum_plan.get("total_places", 0) <= 0:
            continue

        minimum_budget = int(minimum_plan["estimated_total_mmk"])
        selected_plan = minimum_plan

        # If the complete target plan exceeds the budget, try a smaller
        # combination that actually fits. The selected plan's displayed
        # budget status must be based on its own total, not the full-plan
        # minimum estimate.
        if max_total_budget_mmk > 0 and minimum_budget > max_total_budget_mmk:
            affordable_plan = generate_itinerary(
                ranked_df=region_df,
                days=days,
                places_per_day=per_day,
                max_total_budget_mmk=max_total_budget_mmk,
                origin=origin,
            )
            if affordable_plan.get("total_places", 0) > 0:
                selected_plan = affordable_plan

        selected_total = int(selected_plan.get("estimated_total_mmk") or 0)
        budget_sufficient = (
            max_total_budget_mmk <= 0 or selected_total <= max_total_budget_mmk
        )

        selected_plan["option_id"] = len(options) + 1
        selected_plan["option_title"] = f"{origin} → {region_name} → {origin}"
        selected_plan["destination_region"] = region_name
        selected_plan["minimum_budget_mmk"] = minimum_budget
        selected_plan["budget_sufficient"] = budget_sufficient
        selected_plan["budget_shortfall_mmk"] = (
            max(0, selected_total - max_total_budget_mmk)
            if max_total_budget_mmk > 0 else 0
        )
        selected_plan["full_plan_budget_shortfall_mmk"] = (
            max(0, minimum_budget - max_total_budget_mmk)
            if max_total_budget_mmk > 0 else 0
        )
        selected_plan["minimum_plan_places"] = minimum_plan["total_places"]
        selected_plan["minimum_plan_days"] = minimum_plan.get("planned_days", days)
        selected_plan["remaining_budget_mmk"] = (
            max_total_budget_mmk - selected_plan["estimated_total_mmk"]
            if max_total_budget_mmk > 0 and selected_plan.get("budget_sufficient", True)
            else None
        )
        selected_plan["option_summary"] = (
            f"{selected_plan['total_places']} places · "
            f"{selected_plan.get('planned_days', days)} days · "
            f"{selected_plan['estimated_total_mmk']:,.0f} MMK"
        )
        options.append(selected_plan)

    # Put plans that fit the entered budget first, then show the most useful alternatives.
    options.sort(
        key=lambda item: (
            not item.get("budget_sufficient", True),
            -item.get("total_places", 0),
            item.get("estimated_total_mmk", float("inf")),
        )
    )
    limit = max(1, min(int(max_options), 5))
    for index, option in enumerate(options[:limit], start=1):
        option["option_id"] = index
    return options[:limit]
