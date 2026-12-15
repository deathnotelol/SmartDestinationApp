"""Travel-feasible, budget-aware itinerary planning with optional OSM road metrics.

When the optional provider is unavailable, travel durations fall back to clearly
labelled coordinate estimates. No live traffic or public-transport schedules are used.
"""
from typing import Any, Dict, Iterable, List, Optional, Tuple
import math
import re
from itertools import permutations
import pandas as pd

from src.routing import get_road_distance_matrix, route_api_configured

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
INTERCITY_ROAD_SPEED_KMH = 65.0
LOCAL_ROAD_SPEED_KMH = 22.0
DAILY_TRAVEL_LIMIT_HOURS = 10.0
# Keep a single day's estimated driving burden reasonable, including the return leg.
MAX_DAILY_TRAVEL_HOURS = 6.0
MAX_DAILY_ROUTE_DISTANCE_KM = 250.0
MAX_DAILY_INTERCITY_DISTANCE_KM = 800.0
# A single long intercity transfer (e.g. Yangon–Bagan) may be planned as
# one extended travel day; only longer legs are split into multiple days.
MAX_SINGLE_INTERCITY_TRANSFER_HOURS = 14.0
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


def _route_coordinate_key(point: Tuple[float, float]) -> Tuple[float, float]:
    return round(float(point[0]), 6), round(float(point[1]), 6)


def _leg_metrics_full(
    start: Optional[Tuple[float, float]],
    end: Optional[Tuple[float, float]],
    route_matrix: Optional[Dict[Any, Tuple[float, float]]] = None,
) -> Tuple[float, float, float]:
    """Return (straight_line_km, road_distance_km, hours) for a single leg.

    The straight-line value is the raw haversine distance between coordinates.
    A matching OSM matrix entry is preferred; otherwise a coordinate-based
    road-distance proxy and average speed are used.
    """
    if start is None or end is None:
        return float("inf"), float("inf"), float("inf")
    straight_km = _haversine_km(start, end)
    if route_matrix:
        road_metric = route_matrix.get(
            (_route_coordinate_key(start), _route_coordinate_key(end))
        )
        if road_metric is not None:
            return straight_km, float(road_metric[0]), float(road_metric[1])
    if straight_km < 1:
        return straight_km, straight_km, 0.1
    road_km = straight_km * ROAD_DISTANCE_FACTOR
    speed = (
        LOCAL_ROAD_SPEED_KMH if road_km <= 35
        else INTERCITY_ROAD_SPEED_KMH if road_km > MAX_DAILY_ROUTE_DISTANCE_KM
        else AVERAGE_ROAD_SPEED_KMH
    )
    hours = road_km / speed + TRANSFER_BUFFER_HOURS
    return straight_km, road_km, hours


def _leg_metrics(
    start: Optional[Tuple[float, float]],
    end: Optional[Tuple[float, float]],
    route_matrix: Optional[Dict[Any, Tuple[float, float]]] = None,
) -> Tuple[float, float]:
    """Backwards-compatible (road_distance_km, hours) helper."""
    _, road_km, hours = _leg_metrics_full(start, end, route_matrix)
    return road_km, hours


def _transport_cost(
    start: Optional[Tuple[float, float]],
    end: Optional[Tuple[float, float]],
    route_matrix: Optional[Dict[Any, Tuple[float, float]]] = None,
) -> int:
    """Estimate one-way transport using distance bands and a realistic intercity floor.

    For intercity journeys (100 km+), use at least 50,000 MMK per leg.
    Short local transfers use a separate lower per-km estimate.
    """
    road_km, _ = _leg_metrics(start, end, route_matrix)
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


def _interest_boost(row: Any, interests: Optional[Iterable[str]]) -> float:
    """Count how many requested interest keywords appear in a destination's tags."""
    if not interests:
        return 0.0
    columns = ("category", "attraction_type", "landscape_type", "travel_style_tags",
               "activity_tags", "experience_profile")
    haystack = " ".join(str(row.get(column) or "") for column in columns).casefold()
    return float(sum(
        1 for token in interests
        if str(token).strip() and str(token).strip().casefold() in haystack
    ))


def _destination_key(row: Any) -> str:
    """Resolve a destination's stable id using the same order as the app.

    The enriched catalogue stores the identifier in ``source_destination_id``
    (for example ``MM001``); ``destination_id`` is present but empty, and ``id``
    is the SQLite row id. This mirrors backend/personalization.py.
    """
    for column in ("source_destination_id", "destination_id", "id"):
        value = row.get(column)
        if value is not None and str(value).strip() not in ("", "nan", "none", "None"):
            return str(value).strip()
    return ""


def _origin_point(
    origin: str,
    origin_coordinates: Optional[Tuple[float, float]] = None,
) -> Tuple[float, float]:
    """Resolve a dataset-backed township/city origin, with legacy hub fallback."""
    if origin_coordinates is not None:
        return float(origin_coordinates[0]), float(origin_coordinates[1])
    return ORIGIN_HUBS.get(origin, ORIGIN_HUBS["Yangon"])


def build_origin_catalogue(data: pd.DataFrame) -> List[Dict[str, Any]]:
    """Build selectable origins from every valid region/township in the catalogue.

    Coordinates are medians of destination coordinates within the locality. They
    are approximate locality-centre proxies, not surveyed town-centre positions.
    """
    if data is None or data.empty:
        return []
    frame = data.copy()
    region_col = "region" if "region" in frame.columns else "state_region"
    area_col = "town_or_area" if "town_or_area" in frame.columns else (
        "township" if "township" in frame.columns else None
    )
    if region_col not in frame.columns or not {"latitude", "longitude"}.issubset(frame.columns):
        return []
    if area_col is None:
        frame["_origin_area"] = frame[region_col]
    else:
        frame["_origin_area"] = frame[area_col].fillna("").astype(str).str.strip()
        frame.loc[frame["_origin_area"].eq(""), "_origin_area"] = frame[region_col]
    frame["_origin_region"] = frame[region_col].fillna("").astype(str).str.strip()
    frame["_lat"] = pd.to_numeric(frame.get("latitude"), errors="coerce")
    frame["_lon"] = pd.to_numeric(frame.get("longitude"), errors="coerce")
    frame = frame[
        frame["_origin_region"].ne("")
        & frame["_origin_area"].ne("")
        & frame["_lat"].between(9, 29)
        & frame["_lon"].between(92, 102)
    ]
    if frame.empty:
        return []
    grouped = frame.groupby(["_origin_area", "_origin_region"], sort=True)
    origins: List[Dict[str, Any]] = []
    for (area, region), rows in grouped:
        label = f"{area}, {region}"
        origins.append({
            "value": label,
            "label": label,
            "area": str(area),
            "region": str(region),
            "latitude": float(rows["_lat"].median()),
            "longitude": float(rows["_lon"].median()),
            "destination_count": int(len(rows)),
            "coordinate_basis": "median destination coordinate; approximate locality proxy",
        })
    return origins


def _build_costed_plan(
    selected: pd.DataFrame,
    days: int,
    places_per_day: int,
    origin: str,
    travelers: int = 1,
    preferred_ids: Optional[set] = None,
    origin_coordinates: Optional[Tuple[float, float]] = None,
    route_matrix: Optional[Dict[Any, Tuple[float, float]]] = None,
    fixed_order: bool = False,
    return_to_origin: bool = True,
    return_coordinates: Optional[Tuple[float, float]] = None,
    outbound_stops: Optional[pd.DataFrame] = None,
) -> Dict[str, Any]:
    """Build a sequential day-by-day route and reject plans exceeding daily time limits.

    Explicit route stopovers are scheduled, in corridor order, on the outbound
    travel day. They do not consume the destination sightseeing quota.
    """
    travelers = max(1, int(travelers))
    # A twin room per two travellers keeps extra guests cheap but realistic.
    rooms = max(1, math.ceil(travelers / 2))
    preferred_ids = set(preferred_ids or ())
    remaining = selected.to_dict("records")
    current_point = _origin_point(origin, origin_coordinates)
    groups: List[List[Dict[str, Any]]] = []
    group_metrics: List[Dict[str, Any]] = []
    outbound_arrival_key = None

    day_index = 0
    # Schedule explicit corridor stops in sequential travel-day groups.
    # Stops remain additive waypoints and are split across days when needed,
    # rather than rejecting the entire plan because all stops do not fit in one day.
    if outbound_stops is not None and not outbound_stops.empty:
        outbound_group: List[Dict[str, Any]] = []
        outbound_travel = outbound_intercity = outbound_visit = 0.0
        outbound_intercity_distance = outbound_local_distance = outbound_straight = 0.0

        def flush_outbound_group() -> None:
            nonlocal outbound_group, outbound_travel, outbound_intercity
            nonlocal outbound_visit, outbound_intercity_distance
            nonlocal outbound_local_distance, outbound_straight
            if not outbound_group:
                return
            groups.append(outbound_group)
            group_metrics.append({
                "travel_hours": outbound_travel,
                "intercity_transfer_hours": outbound_intercity,
                "intercity_transfer_distance_km": outbound_intercity_distance,
                "visit_hours": outbound_visit,
                "route_distance_km": outbound_local_distance + outbound_intercity_distance,
                "local_route_distance_km": outbound_local_distance,
                "straight_line_km": outbound_straight,
                "end_point": current_point,
                "outbound_route_stops": True,
                "outbound_leg_route_source": "OSM road network" if route_matrix else "Coordinate estimate fallback",
                "overnight_place": outbound_group[-1],
            })
            outbound_group = []
            outbound_travel = outbound_intercity = outbound_visit = 0.0
            outbound_intercity_distance = outbound_local_distance = outbound_straight = 0.0

        for _, stop_row in outbound_stops.iterrows():
            stop = stop_row.to_dict()
            point = _coordinates(stop)
            if point is None:
                return {"feasible": False, "days": {}, "daily_breakdown": {}, "cost_breakdown": {}, "estimated_total_mmk": None, "unplanned_places": len(remaining)}
            straight_km, leg_km, leg_hours = _leg_metrics_full(current_point, point, route_matrix)
            display_straight_km, display_leg_km, display_leg_hours = straight_km, leg_km, leg_hours
            visit_hours = min(_visit_duration(stop), 0.5)
            # Split an overlong intercity leg into explicit transfer days.
            # The selected stopover remains on the final arrival day.
            if leg_hours > MAX_SINGLE_INTERCITY_TRANSFER_HOURS or leg_km > MAX_DAILY_INTERCITY_DISTANCE_KM:
                if outbound_group:
                    flush_outbound_group()
                segment_count = max(
                    int(math.ceil(leg_hours / DAILY_TRAVEL_LIMIT_HOURS)),
                    int(math.ceil(leg_km / MAX_DAILY_INTERCITY_DISTANCE_KM)),
                    1,
                )
                full_straight_km, full_leg_km, full_leg_hours = straight_km, leg_km, leg_hours
                segment_hours = full_leg_hours / segment_count
                segment_km = full_leg_km / segment_count
                segment_straight = full_straight_km / segment_count
                segment_start = current_point
                for segment_index in range(segment_count - 1):
                    fraction = (segment_index + 1) / segment_count
                    segment_end = (
                        current_point[0] + (point[0] - current_point[0]) * fraction,
                        current_point[1] + (point[1] - current_point[1]) * fraction,
                    )
                    groups.append([])
                    group_metrics.append({
                        "travel_hours": 0.0,
                        "intercity_transfer_hours": segment_hours,
                        "intercity_transfer_distance_km": segment_km,
                        "visit_hours": 0.0,
                        "route_distance_km": segment_km,
                        "local_route_distance_km": 0.0,
                        "straight_line_km": segment_straight,
                        "outbound_transfer": True,
                        "outbound_leg_route_source": "Estimated intercity transfer",
                        "transfer_from": segment_start,
                        "transfer_to": segment_end,
                        "end_point": segment_end,
                    })
                    segment_start = segment_end
                current_point = segment_start
                straight_km, leg_km, leg_hours = segment_straight, segment_km, segment_hours
                is_intercity = True
            else:
                is_intercity = leg_km > MAX_DAILY_ROUTE_DISTANCE_KM
            next_travel = outbound_travel + (0.0 if is_intercity else leg_hours)
            next_intercity = outbound_intercity + (leg_hours if is_intercity else 0.0)
            next_local_distance = outbound_local_distance + (0.0 if is_intercity else leg_km)
            next_total = next_travel + next_intercity + outbound_visit + visit_hours

            # Split before a leg would exceed the daily total, local driving,
            # or local route-distance allowance. The next day starts at this stop.
            if outbound_group and (
                next_total > DAILY_TRAVEL_LIMIT_HOURS
                or next_travel > MAX_DAILY_TRAVEL_HOURS
                or next_local_distance > MAX_DAILY_ROUTE_DISTANCE_KM
            ):
                flush_outbound_group()
                is_intercity = leg_km > MAX_DAILY_ROUTE_DISTANCE_KM
                next_travel = 0.0 if is_intercity else leg_hours
                next_intercity = leg_hours if is_intercity else 0.0
                next_local_distance = 0.0 if is_intercity else leg_km
                next_total = leg_hours + visit_hours

            if not math.isfinite(leg_hours) or (next_total > (MAX_SINGLE_INTERCITY_TRANSFER_HOURS if is_intercity else DAILY_TRAVEL_LIMIT_HOURS)):
                return {"feasible": False, "days": {}, "daily_breakdown": {}, "cost_breakdown": {}, "estimated_total_mmk": None, "unplanned_places": len(remaining), "route_stops_exceed_daily_limit": True}

            stop["is_route_stopover"] = True
            stop["estimated_leg_travel_hours"] = round(display_leg_hours, 1)
            stop["estimated_leg_straight_line_km"] = round(display_straight_km, 1)
            stop["estimated_leg_road_distance_km"] = round(display_leg_km, 1)
            stop["estimated_leg_route_source"] = (
                "OSM road network"
                if route_matrix and (_route_coordinate_key(current_point), _route_coordinate_key(point)) in route_matrix
                else ("Coordinate estimate fallback (no OSM path)" if route_matrix else "Coordinate estimate fallback")
            )
            stop["estimated_visit_duration_hours"] = round(visit_hours, 1)
            stop["travel_feasibility_status"] = "Estimated feasible"
            stop["travel_feasibility_note"] = "Selected outbound route stop; transfer and visit time are included"
            outbound_group.append(stop)
            outbound_travel = next_travel
            outbound_intercity = next_intercity
            outbound_visit += visit_hours
            if is_intercity:
                outbound_intercity_distance += leg_km
            else:
                outbound_local_distance = next_local_distance
            outbound_straight += straight_km
            current_point = point

        # Complete the final stopover-to-destination leg. If it does not fit,
        # make it a separate transfer-only day instead of discarding the route.
        arrival_row = selected.iloc[0].to_dict() if not selected.empty else None
        arrival_point = _coordinates(arrival_row) if arrival_row else None
        if arrival_point is not None:
            straight_km, leg_km, leg_hours = _leg_metrics_full(current_point, arrival_point, route_matrix)
            if not math.isfinite(leg_hours):
                return {"feasible": False, "days": {}, "daily_breakdown": {}, "cost_breakdown": {}, "estimated_total_mmk": None, "unplanned_places": len(remaining), "route_stops_exceed_daily_limit": True}
            if leg_hours > MAX_SINGLE_INTERCITY_TRANSFER_HOURS or leg_km > MAX_DAILY_INTERCITY_DISTANCE_KM:
                if outbound_group:
                    flush_outbound_group()
                segment_count = max(
                    int(math.ceil(leg_hours / DAILY_TRAVEL_LIMIT_HOURS)),
                    int(math.ceil(leg_km / MAX_DAILY_INTERCITY_DISTANCE_KM)),
                    1,
                )
                segment_hours = leg_hours / segment_count
                segment_km = leg_km / segment_count
                segment_straight = straight_km / segment_count
                segment_start = current_point
                for segment_index in range(segment_count - 1):
                    fraction = (segment_index + 1) / segment_count
                    segment_end = (
                        current_point[0] + (arrival_point[0] - current_point[0]) * fraction,
                        current_point[1] + (arrival_point[1] - current_point[1]) * fraction,
                    )
                    groups.append([])
                    group_metrics.append({
                        "travel_hours": 0.0,
                        "intercity_transfer_hours": segment_hours,
                        "intercity_transfer_distance_km": segment_km,
                        "visit_hours": 0.0,
                        "route_distance_km": segment_km,
                        "local_route_distance_km": 0.0,
                        "straight_line_km": segment_straight,
                        "outbound_transfer": True,
                        "outbound_leg_route_source": "Estimated intercity transfer",
                        "transfer_from": segment_start,
                        "transfer_to": segment_end,
                        "end_point": segment_end,
                    })
                    segment_start = segment_end
                current_point = segment_start
                straight_km, leg_km, leg_hours = segment_straight, segment_km, segment_hours
            is_intercity = leg_km > MAX_DAILY_ROUTE_DISTANCE_KM
            total_with_arrival = outbound_travel + outbound_intercity + outbound_visit + leg_hours
            if outbound_group and (
                not math.isfinite(leg_hours)
                or total_with_arrival > DAILY_TRAVEL_LIMIT_HOURS
                or (not is_intercity and outbound_travel + leg_hours > MAX_DAILY_TRAVEL_HOURS)
                or (not is_intercity and outbound_local_distance + leg_km > MAX_DAILY_ROUTE_DISTANCE_KM)
            ):
                flush_outbound_group()
            if not math.isfinite(leg_hours) or leg_hours > MAX_SINGLE_INTERCITY_TRANSFER_HOURS:
                return {"feasible": False, "days": {}, "daily_breakdown": {}, "cost_breakdown": {}, "estimated_total_mmk": None, "unplanned_places": len(remaining), "route_stops_exceed_daily_limit": True}
            if not outbound_group:
                # A transfer-only day to reach the first planned destination.
                groups.append([])
                group_metrics.append({
                    "travel_hours": 0.0 if is_intercity else leg_hours,
                    "intercity_transfer_hours": leg_hours if is_intercity else 0.0,
                    "intercity_transfer_distance_km": leg_km if is_intercity else 0.0,
                    "visit_hours": 0.0,
                    "route_distance_km": leg_km,
                    "local_route_distance_km": 0.0 if is_intercity else leg_km,
                    "straight_line_km": straight_km,
                    "outbound_transfer": True,
                    "outbound_leg_route_source": "OSM road network" if route_matrix else "Coordinate estimate fallback",
                    "transfer_from": current_point,
                    "transfer_to": arrival_point,
                    "end_point": arrival_point,
                    "overnight_place": arrival_row,
                })
            else:
                outbound_travel += 0.0 if is_intercity else leg_hours
                outbound_intercity += leg_hours if is_intercity else 0.0
                outbound_intercity_distance += leg_km if is_intercity else 0.0
                outbound_local_distance += 0.0 if is_intercity else leg_km
                outbound_straight += straight_km
                outbound_group[-1]["estimated_leg_to_destination_hours"] = round(leg_hours, 1)
                flush_outbound_group()
                if group_metrics:
                    group_metrics[-1]["overnight_place"] = arrival_row
            outbound_arrival_key = _destination_key(arrival_row)
            current_point = arrival_point
        elif outbound_group:
            flush_outbound_group()

        day_index = len(groups)
    # Leave capacity for at least one sightseeing day after outbound transfers
    # and a dedicated return day when the selected return town is intercity.
    if return_to_origin:
        days = max(days, len(groups) + 2)
    planning_day_limit = max(1, days - 1) if return_to_origin else max(days, len(groups) + 1)
    while day_index < planning_day_limit:
        group: List[Dict[str, Any]] = []
        day_hours = 0.0
        day_travel_hours = 0.0
        day_intercity_transfer_hours = 0.0
        day_intercity_distance = 0.0
        day_intercity_straight = 0.0
        day_visit_hours = 0.0
        day_distance = 0.0
        day_straight = 0.0

        # Spread a smaller selected set across the requested days instead
        # of filling the first days and leaving later days empty.
        days_left = max(1, planning_day_limit - day_index)
        daily_place_limit = min(
            places_per_day,
            max(1, math.ceil(len(remaining) / days_left)),
        )

        while remaining and len(group) < daily_place_limit:
            feasible = []
            candidate_rows = remaining[:1] if fixed_order else remaining
            if outbound_arrival_key is not None:
                arrival_candidate = next(
                    (item for item in remaining if _destination_key(item) == outbound_arrival_key),
                    None,
                )
                if arrival_candidate is not None:
                    candidate_rows = [arrival_candidate]
            for row in candidate_rows:
                point = _coordinates(row)
                straight_km, leg_km, leg_hours = _leg_metrics_full(current_point, point, route_matrix)
                visit_hours = _visit_duration(row)
                if not math.isfinite(leg_hours):
                    continue
                # Keep the first substantial intercity leg on its own travel day.
                if day_index == 0 and not groups and not group and leg_km > MAX_DAILY_ROUTE_DISTANCE_KM:
                    continue
                # Intercity transfers are tracked separately from local sightseeing
                # travel, but still count toward the overall daily time budget.
                is_intercity = leg_km > MAX_DAILY_ROUTE_DISTANCE_KM
                local_leg_hours = 0.0 if is_intercity else leg_hours
                intercity_leg_hours = leg_hours if is_intercity else 0.0
                if day_hours + leg_hours + visit_hours > DAILY_TRAVEL_LIMIT_HOURS + 0.25:
                    continue
                score = _number(row.get("match_score"), 0)
                # Balance AI relevance with proximity from the actual current city/location.
                remaining_scores = [_number(item.get("match_score"), 0) for item in remaining]
                max_score = max(remaining_scores, default=1.0) or 1.0
                normalized_score = score / max_score
                # Use the full transfer distance for origin-aware ranking even
                # when a long intercity leg is excluded from local-day limits.
                proximity_score = 1.0 / (1.0 + leg_hours / 2.0)
                # Saved destinations are a soft nudge only; they never bypass
                # the time, distance, or budget feasibility checks below.
                preferred_bonus = 0.12 if _destination_key(row) in preferred_ids else 0.0
                utility = (0.55 * normalized_score) + (0.45 * proximity_score) + preferred_bonus
                feasible.append((utility, -leg_hours, row, point, straight_km, leg_km, leg_hours, visit_hours))

            if not feasible:
                break

            feasible.sort(key=lambda item: (item[0], item[1]), reverse=True)
            _, _, chosen_row, point, straight_km, leg_km, leg_hours, visit_hours = feasible[0]
            chosen = dict(chosen_row)
            chosen["estimated_leg_travel_hours"] = round(leg_hours, 1)
            chosen["estimated_leg_straight_line_km"] = round(straight_km, 1)
            chosen["estimated_leg_road_distance_km"] = round(leg_km, 1)
            chosen["estimated_leg_route_source"] = (
                "OSM road network"
                if route_matrix and (
                    _route_coordinate_key(current_point), _route_coordinate_key(point)
                ) in route_matrix
                else (
                    "Coordinate estimate fallback (no OSM path)"
                    if route_matrix else "Coordinate estimate fallback"
                )
            )
            chosen["estimated_visit_duration_hours"] = round(visit_hours, 1)
            chosen["travel_feasibility_status"] = "Estimated feasible"
            chosen["travel_feasibility_note"] = "Travel time includes the estimated transfer and visit duration"
            group.append(chosen)
            remaining.remove(chosen_row)
            if outbound_arrival_key is not None and _destination_key(chosen_row) == outbound_arrival_key:
                outbound_arrival_key = None
            is_intercity = leg_km > MAX_DAILY_ROUTE_DISTANCE_KM
            local_leg_hours = 0.0 if is_intercity else leg_hours
            intercity_leg_hours = leg_hours if is_intercity else 0.0
            day_hours += leg_hours + visit_hours
            day_travel_hours += local_leg_hours
            day_intercity_transfer_hours += intercity_leg_hours
            day_visit_hours += visit_hours
            if is_intercity:
                day_intercity_distance += leg_km
                day_intercity_straight += straight_km
            else:
                day_distance += leg_km
                day_straight += straight_km
            current_point = point

        if not group and remaining and not groups and day_index == 0:
            # For long intercity journeys, create transfer-only travel days.
            # This prevents a distant requested destination from being rejected
            # merely because one estimated leg exceeds a single day's limit.
            outbound_options = []
            remaining_scores = [_number(item.get("match_score"), 0) for item in remaining]
            max_score = max(remaining_scores, default=1.0) or 1.0
            for row in remaining:
                point = _coordinates(row)
                straight_km, leg_km, leg_hours = _leg_metrics_full(current_point, point, route_matrix)
                if not math.isfinite(leg_hours):
                    continue
                visit_hours = _visit_duration(row)
                if leg_km <= MAX_DAILY_ROUTE_DISTANCE_KM and leg_hours <= 8.0 and leg_hours + visit_hours <= DAILY_TRAVEL_LIMIT_HOURS + 0.25:
                    continue
                score = _number(row.get("match_score"), 0) / max_score
                utility = (0.55 * score) + (0.45 / (1.0 + leg_hours / 2.0))
                outbound_options.append((utility, -leg_hours, row, point, straight_km, leg_km, leg_hours))
            if outbound_options:
                outbound_options.sort(key=lambda item: (item[0], item[1]), reverse=True)
                _, _, arrival_row, arrival_point, straight_km, leg_km, leg_hours = outbound_options[0]
                transfer_days = max(1, int(math.ceil(leg_km / MAX_DAILY_INTERCITY_DISTANCE_KM)))
                # Keep at least one day for the requested destination. If needed,
                # the plan transparently grows beyond the requested duration.
                days = max(
                    days,
                    day_index + transfer_days + (2 if return_to_origin else 1),
                )
                planning_day_limit = max(1, days - 1) if return_to_origin else days
                source = "Estimated intercity transfer"
                segment_start = current_point
                for segment_index in range(transfer_days):
                    fraction = (segment_index + 1) / transfer_days
                    segment_end = (
                        current_point[0] + (arrival_point[0] - current_point[0]) * fraction,
                        current_point[1] + (arrival_point[1] - current_point[1]) * fraction,
                    )
                    segment_hours = leg_hours / transfer_days
                    segment_km = leg_km / transfer_days
                    segment_straight = straight_km / transfer_days
                    groups.append([])
                    group_metrics.append({
                        "travel_hours": 0.0,
                        "intercity_transfer_hours": segment_hours,
                        "intercity_transfer_distance_km": segment_km,
                        "visit_hours": 0.0,
                        "route_distance_km": segment_km,
                        "local_route_distance_km": 0.0,
                        "straight_line_km": segment_straight,
                        "outbound_transfer": True,
                        "outbound_leg_route_source": source,
                        "transfer_from": segment_start,
                        "transfer_to": segment_end,
                        "end_point": segment_end,
                    })
                    segment_start = segment_end
                current_point = arrival_point
                outbound_arrival_key = _destination_key(arrival_row)
                day_index += transfer_days
                continue

        if group:
            # Reject a day that is technically under the 10-hour total limit but
            # still requires an excessive amount of travel or distance.
            if (
                day_hours > DAILY_TRAVEL_LIMIT_HOURS
                or day_travel_hours > MAX_DAILY_TRAVEL_HOURS
                or day_distance > MAX_DAILY_ROUTE_DISTANCE_KM
            ):
                return {"feasible": False, "days": {}, "daily_breakdown": {}, "cost_breakdown": {}, "estimated_total_mmk": None, "unplanned_places": len(remaining)}
            groups.append(group)
            group_metrics.append({
                "travel_hours": day_travel_hours,
                "intercity_transfer_hours": day_intercity_transfer_hours,
                "intercity_transfer_distance_km": day_intercity_distance,
                "visit_hours": day_visit_hours,
                "route_distance_km": day_distance + day_intercity_distance,
                "local_route_distance_km": day_distance,
                "straight_line_km": day_straight + day_intercity_straight,
                "end_point": current_point,
            })

        if not remaining:
            break
        day_index += 1

    if remaining or not groups:
        return {"feasible": False, "days": {}, "daily_breakdown": {}, "cost_breakdown": {}, "estimated_total_mmk": None, "unplanned_places": len(remaining)}

    if return_to_origin:
        # Prefer a separate return-transfer day when the final sightseeing day
        # cannot also accommodate the journey home. This supports genuine multi-day
        # trips (for example, Yangon -> Bagan -> Yangon) instead of rejecting them
        # solely because the return leg does not fit on the last visit day.
        final_group = groups[-1]
        final_point = _coordinates(final_group[-1])
        home_point = return_coordinates or _origin_point(origin, origin_coordinates)
        return_straight_km, return_km, return_hours = _leg_metrics_full(final_point, home_point, route_matrix)
        if not math.isfinite(return_hours):
            return {"feasible": False, "days": {}, "daily_breakdown": {}, "cost_breakdown": {}, "estimated_total_mmk": None, "unplanned_places": 0}
        return_source = (
            "OSM road network"
            if route_matrix and (_route_coordinate_key(final_point), _route_coordinate_key(home_point)) in route_matrix
            else ("Coordinate estimate fallback (no OSM path)" if route_matrix else "Coordinate estimate fallback")
        )
        final_metrics = group_metrics[-1]
        return_is_intercity = return_km > MAX_DAILY_ROUTE_DISTANCE_KM
        return_fits_final_day = (
            not return_is_intercity
            and final_metrics["travel_hours"] + return_hours <= MAX_DAILY_TRAVEL_HOURS
            and final_metrics["travel_hours"] + final_metrics["intercity_transfer_hours"] + return_hours + final_metrics["visit_hours"] <= DAILY_TRAVEL_LIMIT_HOURS
            and (return_is_intercity or final_metrics["local_route_distance_km"] + return_km <= MAX_DAILY_ROUTE_DISTANCE_KM)
        )
        if return_fits_final_day:
            final_metrics["return_leg_route_source"] = return_source
            if return_is_intercity:
                final_metrics["intercity_transfer_hours"] += return_hours
                final_metrics["intercity_transfer_distance_km"] += return_km
            else:
                final_metrics["travel_hours"] += return_hours
                final_metrics["local_route_distance_km"] += return_km
            final_metrics["route_distance_km"] += return_km
            final_metrics["straight_line_km"] += return_straight_km
        elif len(groups) < days:
            # Empty day = transfer-only day; no destination is duplicated.
            groups.append([])
            group_metrics.append({
                "travel_hours": 0.0 if return_is_intercity else return_hours,
                "intercity_transfer_hours": return_hours if return_is_intercity else 0.0,
                "intercity_transfer_distance_km": return_km if return_is_intercity else 0.0,
                "visit_hours": 0.0,
                "route_distance_km": return_km,
                "local_route_distance_km": 0.0 if return_is_intercity else return_km,
                "straight_line_km": return_straight_km,
                "return_leg_route_source": return_source,
            })
        else:
            return {"feasible": False, "days": {}, "daily_breakdown": {}, "cost_breakdown": {}, "estimated_total_mmk": None, "unplanned_places": 0}
    
    day_plan: Dict[str, List[Dict[str, Any]]] = {}
    daily_breakdown: Dict[str, Dict[str, Any]] = {}
    totals = {key: 0 for key in ("transport_mmk", "accommodation_mmk", "food_mmk", "entrance_mmk", "local_transport_mmk", "other_mmk")}

    for day_index, group in enumerate(groups):
        day_key = f"Day {day_index + 1}"
        previous_metrics = group_metrics[day_index - 1] if day_index > 0 else {}
        previous_group = groups[day_index - 1] if day_index > 0 else []
        start_point = (
            _origin_point(origin, origin_coordinates)
            if day_index == 0
            else (
                previous_metrics.get("end_point", _coordinates(previous_group[-1]))
                if previous_group
                else previous_metrics.get("end_point", _origin_point(origin, origin_coordinates))
            )
        )
        metrics = group_metrics[day_index]
        if group:
            first_point = _coordinates(group[0])
            last_point = _coordinates(group[-1])
            transport = _transport_cost(start_point, first_point, route_matrix)
            # Include every transfer between destinations on the same day.
            for previous_place, next_place in zip(group, group[1:]):
                transport += _transport_cost(
                    _coordinates(previous_place), _coordinates(next_place), route_matrix
                )
            if metrics.get("outbound_route_stops") and metrics.get("end_point") is not None:
                transport += _transport_cost(_coordinates(group[-1]), metrics["end_point"], route_matrix)
            if return_to_origin and day_index == len(groups) - 1:
                transport += _transport_cost(last_point, return_coordinates or _origin_point(origin, origin_coordinates), route_matrix)
        else:
            # Transfer-only days contain no sightseeing stop or overnight charge.
            last_point = start_point
            if metrics.get("outbound_transfer"):
                transport = _transport_cost(metrics["transfer_from"], metrics["transfer_to"], route_matrix)
            else:
                transport = _transport_cost(start_point, return_coordinates or _origin_point(origin, origin_coordinates), route_matrix)

        def average_cost(column: str) -> int:
            values = [_number(row.get(column)) for row in group]
            return int(round(sum(values) / max(1, len(values))))

        # Overnight accommodation is charged once per night, using the final
        # destination of the day as the estimated overnight stop. A twin room is
        # assumed, so extra travellers add rooms rather than full hotel costs.
        overnight_row = metrics.get("overnight_place") or (group[-1] if group else {})
        accommodation = (
            int(_number(overnight_row.get("estimated_accommodation_per_night_mmk"))) * rooms
            if (group or metrics.get("overnight_place")) and day_index < len(groups) - 1
            else 0
        )
        # Food, entrance fees, local transport and other costs are per-person;
        # the intercity vehicle transfer is not, so it stays unscaled.
        food = average_cost("estimated_food_per_day_mmk") * travelers
        entrance = int(sum(_number(row.get("estimated_entrance_fee_mmk")) for row in group)) * travelers
        local_transport = average_cost("estimated_local_transport_per_day_mmk") * travelers
        other = average_cost("estimated_other_per_day_mmk") * travelers
        last = metrics.get("overnight_place") or (group[-1] if group else {})
        breakdown = {
            "transport_mmk": transport,
            "accommodation_mmk": accommodation,
            "food_mmk": food,
            "entrance_mmk": entrance,
            "local_transport_mmk": local_transport,
            "other_mmk": other,
            "travel_hours": round(metrics["travel_hours"], 1),
            "intercity_transfer_hours": round(metrics.get("intercity_transfer_hours", 0), 1),
            "intercity_transfer_distance_km": round(metrics.get("intercity_transfer_distance_km", 0)),
            "visit_hours": round(metrics["visit_hours"], 1),
            "total_time_hours": round(
                metrics["travel_hours"]
                + metrics.get("intercity_transfer_hours", 0)
                + metrics["visit_hours"], 1
            ),
            "route_distance_km": round(metrics["route_distance_km"]),
            "local_route_distance_km": round(metrics.get("local_route_distance_km", 0)),
            "straight_line_distance_km": round(metrics.get("straight_line_km", 0)),
            "return_leg_route_source": metrics.get("return_leg_route_source"),
            "outbound_leg_route_source": metrics.get("outbound_leg_route_source"),
            # Overnight lodging is based in the locality, not inside the
            # last attraction visited that day (for example, Sulamani Temple).
            "overnight_stop": (
                str(last.get("town_or_area") or last.get("township") or last.get("area")
                    or last.get("region") or last.get("state_region") or "")
                if day_index < len(groups) - 1 else None
            ),
            "overnight_place_id": (
                str(last.get("destination_id") or "")
                if day_index < len(groups) - 1 else None
            ),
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
        "travelers": travelers, "rooms": rooms,
    }


def _optimize_selected_route(
    selected_rows: List[Dict[str, Any]],
    days: int,
    places_per_day: int,
    origin: str,
    travelers: int,
    preferred_ids: set,
    origin_coordinates: Optional[Tuple[float, float]],
    route_matrix: Optional[Dict[Any, Tuple[float, float]]],
    baseline_plan: Dict[str, Any],
    max_total_budget_mmk: int = 0,
    return_to_origin: bool = True,
    return_coordinates: Optional[Tuple[float, float]] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Optimize the order of the already-selected sightseeing stops.

    The recommendation model selects the stop set; this bounded combinatorial
    search only improves visit order. It evaluates feasibility using the same
    daily time, local-travel, intercity-transfer, and budget rules as planning.
    """
    rows = [dict(row) for row in selected_rows]
    if len(rows) <= 1:
        return baseline_plan, {
            "method": "single-stop order",
            "permutations_tested": 1,
            "objective": "feasible daily time, then route distance",
        }

    def objective(plan: Dict[str, Any]) -> Tuple[float, float]:
        daily = list(plan.get("daily_breakdown", {}).values())
        total_hours = sum(_number(day.get("total_time_hours")) for day in daily)
        total_distance = sum(_number(day.get("route_distance_km")) for day in daily)
        return total_hours, total_distance

    best_plan = baseline_plan
    best_score = objective(baseline_plan)
    tested = 0
    for ordered_rows in permutations(rows):
        if tested >= 120:
            break
        tested += 1
        trial = _build_costed_plan(
            pd.DataFrame(ordered_rows),
            days,
            places_per_day,
            origin,
            travelers,
            preferred_ids,
            origin_coordinates,
            route_matrix,
            fixed_order=True,
            return_to_origin=return_to_origin,
            return_coordinates=return_coordinates,
        )
        if not trial.get("feasible"):
            continue
        if max_total_budget_mmk > 0 and trial.get("estimated_total_mmk", 0) > max_total_budget_mmk:
            continue
        score = objective(trial)
        if score < best_score:
            best_plan = trial
            best_score = score

    return best_plan, {
        "method": "exhaustive permutation search",
        "permutations_tested": tested,
        "objective": "minimize total estimated daily time, then total route distance",
        "optimized": True,
    }


def _empty_result(
    region: str, category: str, budget: str, origin: str, budget_limit: int,
    travelers: int = 1, interests: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    return {
        "feasible": False,
        "days": {}, "daily_breakdown": {}, "total_places": 0,
        "estimated_total_mmk": None, "known_cost_places": 0, "missing_cost_places": 0,
        "remaining_budget_mmk": None, "budget_limit_mmk": budget_limit, "origin": origin,
        "filters": {"region": region, "category": category, "budget": budget},
        "travelers": max(1, int(travelers)), "rooms": max(1, math.ceil(max(1, int(travelers)) / 2)),
        "interests": [str(item).strip() for item in (interests or []) if str(item).strip()],
        "cost_breakdown": {},
        "estimate_note": "Road-network estimates are used only when an optional OSM routing provider is configured and returns a route. Missing or unavailable road routes fall back to clearly labelled coordinate estimates. No live traffic, ferry, train, bus, flight, or timetable data is included. Intercity transfer time is counted separately from local sightseeing travel and still counts toward the daily total-time limit.",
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
    travelers: int = 1,
    interests: Optional[Iterable[str]] = None,
    preferred_ids: Optional[Iterable[str]] = None,
    origin_coordinates: Optional[Tuple[float, float]] = None,
    use_road_routing: bool = True,
    return_to_origin: bool = True,
    return_coordinates: Optional[Tuple[float, float]] = None,
    required_stop_ids: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Select AI-ranked destinations only when the sequential travel plan is time-feasible.

    ``interests`` nudges tag-matching destinations up the ranking and
    ``preferred_ids`` (for example the user's saved destinations) applies a soft
    selection bonus. Neither bypasses the time, distance, or budget limits.
    """
    days = max(1, min(int(days), 14))
    places_per_day = max(1, min(int(places_per_day), 5))
    max_total_budget_mmk = max(0, int(max_total_budget_mmk))
    travelers = max(1, min(int(travelers), 10))
    origin = str(origin or "Yangon").strip() or "Yangon"
    interest_tokens = [str(item).strip() for item in (interests or []) if str(item).strip()]
    preferred_set = {str(item).strip() for item in (preferred_ids or []) if str(item).strip()}
    empty = _empty_result(region, category, budget, origin, max_total_budget_mmk, travelers, interest_tokens)
    if ranked_df is None or ranked_df.empty:
        return empty

    original_df = ranked_df.copy()
    required_ids = {str(value).strip() for value in (required_stop_ids or []) if str(value).strip()}
    required_frame = original_df[
        original_df.apply(lambda row: _destination_key(row) in required_ids, axis=1)
    ].copy() if required_ids else original_df.iloc[0:0].copy()
    df = ranked_df.copy()
    if required_ids:
        # Route stopovers are scheduled separately on the outbound day.
        df = df.loc[~df.apply(lambda row: _destination_key(row) in required_ids, axis=1)].copy()
    for column, selected_value in (("region", region), ("category", category), ("budget", budget)):
        if selected_value and selected_value != "All":
            if column not in df.columns:
                return empty
            df = df[df[column].fillna("").astype(str).str.casefold() == str(selected_value).casefold()]
    if df.empty:
        return empty

    if "match_score" not in df.columns:
        df["match_score"] = 0.0
    df["match_score"] = pd.to_numeric(df["match_score"], errors="coerce").fillna(0)
    # Blend travels interests into the AI match score, capped at +15% of the
    # best available score so relevance ordering is nudged, not overridden.
    if interest_tokens:
        max_score = float(df["match_score"].max() or 1.0) or 1.0
        boosts = df.apply(lambda row: _interest_boost(row, interest_tokens), axis=1)
        df["match_score"] = df["match_score"] + (boosts / max(1, len(interest_tokens))) * 0.15 * max_score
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
    required_frame = required_frame[
        required_frame.apply(lambda row: _coordinates(row.to_dict()) is not None, axis=1)
    ].copy()
    if required_ids:
        found_required = {_destination_key(row) for _, row in required_frame.iterrows()}
        if found_required != required_ids:
            result = dict(empty)
            result["required_stops_unavailable"] = sorted(required_ids - found_required)
            return result
        for column in ("estimated_accommodation_per_night_mmk", "estimated_food_per_day_mmk",
                       "estimated_entrance_fee_mmk", "estimated_local_transport_per_day_mmk",
                       "estimated_other_per_day_mmk"):
            if column not in required_frame.columns:
                required_frame[column] = 0
            required_frame[column] = pd.to_numeric(required_frame[column], errors="coerce").fillna(0)
    if df.empty:
        result = dict(empty)
        result["travel_data_unavailable"] = True
        return result

    # Reserve one day for the return leg. Any outbound transfer days are
    # accounted for by _build_costed_plan, which reduces the sightseeing days
    # actually available. Do not cap the whole trip at five destinations.
    max_places = max(1, days - 1) * places_per_day
    # Keep highly ranked AI results while also considering destinations nearest to
    # the selected origin, so changing the starting city changes the actual route.
    origin_coords = _origin_point(origin, origin_coordinates)
    distance_frame = df.copy()
    distance_frame["_origin_distance_km"] = distance_frame.apply(
        lambda row: _leg_metrics(origin_coords, _coordinates(row.to_dict()))[0],
        axis=1,
    )
    ranked_candidates = distance_frame.head(200)
    nearby_candidates = distance_frame.sort_values(
        "_origin_distance_km", ascending=True, kind="stable"
    ).head(150)
    candidates = pd.concat([ranked_candidates, nearby_candidates]).drop_duplicates(
        subset=["name", "latitude", "longitude"] if {"name", "latitude", "longitude"}.issubset(distance_frame.columns)
        else None
    ).head(400).copy()
    # Saved destinations get a small ordering nudge so they are considered
    # ahead of equally-ranked alternatives, without guaranteeing inclusion.
    if preferred_set:
        max_candidate = float(pd.to_numeric(candidates["match_score"], errors="coerce").fillna(0).max() or 1.0) or 1.0
        preferred_flag = candidates.apply(lambda row: _destination_key(row), axis=1).isin(preferred_set).astype(float)
        candidates = candidates.assign(
            _priority=(pd.to_numeric(candidates["match_score"], errors="coerce").fillna(0) / max_candidate) + 0.10 * preferred_flag
        ).sort_values("_priority", ascending=False, kind="stable")

    # A single matrix request covers the origin plus a balanced shortlist of
    # AI-ranked and origin-near destinations. This stays within the free plan's
    # 100-coordinate matrix cap and avoids one network request per route leg.
    route_provider_result: Dict[str, Any] = {
        "available": False,
        "provider": "coordinate_estimate",
        "message": "Road routing is not configured; using coordinate estimates.",
        "matrix": {},
        "cache_hit": False,
    }
    route_matrix: Dict[Any, Tuple[float, float]] = {}
    if use_road_routing and route_api_configured():
        route_shortlist = pd.concat([
            ranked_candidates.head(60),
            nearby_candidates.head(39),
        ]).drop_duplicates(
            subset=["name", "latitude", "longitude"]
            if {"name", "latitude", "longitude"}.issubset(distance_frame.columns)
            else None
        ).head(max(1, 98 - len(required_frame))).copy()
        if preferred_set and not route_shortlist.empty:
            max_shortlist_score = float(route_shortlist["match_score"].max() or 1.0) or 1.0
            saved_flag = route_shortlist.apply(
                lambda row: _destination_key(row), axis=1
            ).isin(preferred_set).astype(float)
            route_shortlist = route_shortlist.assign(
                _priority=(route_shortlist["match_score"] / max_shortlist_score)
                + 0.10 * saved_flag
            ).sort_values("_priority", ascending=False, kind="stable")
        route_points = [origin_coords]
        if return_coordinates is not None:
            route_points.append((float(return_coordinates[0]), float(return_coordinates[1])))
        for _, stop in required_frame.iterrows():
            stop_point = _coordinates(stop.to_dict())
            if stop_point is not None:
                route_points.append(stop_point)
        for _, candidate in route_shortlist.iterrows():
            point = _coordinates(candidate.to_dict())
            if point is not None:
                route_points.append(point)
        route_provider_result = get_road_distance_matrix(route_points)
        if route_provider_result.get("available"):
            route_matrix = route_provider_result.get("matrix", {})
            candidates = route_shortlist

    selected_rows: List[Dict[str, Any]] = []
    best_plan = None
    feasible_but_over_budget = False
    for _, row in candidates.iterrows():
        if len(selected_rows) >= max_places:
            break
        if _destination_key(row) in required_ids:
            continue
        trial_rows = selected_rows + [row.to_dict()]
        trial_plan = _build_costed_plan(
            pd.DataFrame(trial_rows), days, places_per_day, origin,
            travelers, preferred_set, origin_coordinates, route_matrix,
            return_to_origin=return_to_origin,
            return_coordinates=return_coordinates,
            outbound_stops=required_frame,
        )
        if not trial_plan.get("feasible"):
            continue
        if max_total_budget_mmk > 0 and trial_plan["estimated_total_mmk"] > max_total_budget_mmk:
            feasible_but_over_budget = True
            continue
        selected_rows = trial_rows
        best_plan = trial_plan

    if not selected_rows or best_plan is None:
        result = dict(empty)
        if required_ids:
            result["route_stops_exceed_daily_limit"] = bool(
                best_plan is None and required_frame is not None and not required_frame.empty
            )
        result["travel_feasibility_unavailable"] = not feasible_but_over_budget
        result["budget_unavailable"] = feasible_but_over_budget
        result["preferred_ids_requested"] = len(preferred_set)
        result["routing"] = {
            "provider": route_provider_result.get("provider", "coordinate_estimate"),
            "road_network_used": bool(route_matrix),
            "message": route_provider_result.get("message", ""),
            "cache_hit": bool(route_provider_result.get("cache_hit")),
            "attribution": route_provider_result.get("attribution"),
        }
        return result

    if required_ids:
        # Route stopovers are already fixed in corridor order on the outbound
        # day. Re-running the legacy destination-only optimizer would discard
        # those waypoints, so preserve the validated stopover-aware plan.
        route_optimization = {
            "applied": False,
            "reason": "Selected outbound route stopovers are kept in corridor order.",
        }
    else:
        best_plan, route_optimization = _optimize_selected_route(
            selected_rows,
            days,
            places_per_day,
            origin,
            travelers,
            preferred_set,
            origin_coordinates,
            route_matrix,
            best_plan,
            max_total_budget_mmk,
            return_to_origin,
            return_coordinates,
        )
    total = best_plan["estimated_total_mmk"]
    used_ids = [_destination_key(row) for row in selected_rows]
    preferred_used = [pid for pid in used_ids if pid in preferred_set]
    return {
        "feasible": True,
        "days": best_plan["days"], "daily_breakdown": best_plan["daily_breakdown"],
        "total_places": len(selected_rows) + len(required_ids), "estimated_total_mmk": total,
        "known_cost_places": len(selected_rows), "missing_cost_places": 0,
        "remaining_budget_mmk": max_total_budget_mmk - total if max_total_budget_mmk > 0 else None,
        "budget_limit_mmk": max_total_budget_mmk, "origin": origin,
        "filters": {"region": region, "category": category, "budget": budget},
        "cost_breakdown": best_plan["cost_breakdown"],
        "estimate_note": empty["estimate_note"], "budget_unavailable": False,
        "route_optimization": route_optimization,
        "routing": {
            "provider": route_provider_result.get("provider", "coordinate_estimate"),
            "road_network_used": bool(route_matrix),
            "message": route_provider_result.get("message", ""),
            "cache_hit": bool(route_provider_result.get("cache_hit")),
            "attribution": route_provider_result.get("attribution"),
        },
        "travel_feasibility_unavailable": False,
        "planned_days": best_plan["actual_days"],
        "requested_days": days,
        "travelers": best_plan.get("travelers", travelers),
        "rooms": best_plan.get("rooms", max(1, math.ceil(travelers / 2))),
        "interests": interest_tokens,
        "preferred_ids_requested": len(preferred_set),
        "preferred_ids_included": preferred_used,
        "preferred_ids_omitted": sorted(preferred_set - set(preferred_used)),
        "cost_basis_note": (
            "Per-person fields (food, entrance fees, local transport, other) scale with travellers; "
            "accommodation is charged per night for one twin room per two travellers; the intercity "
            "vehicle transport estimate is not multiplied by travellers."
        ),
        "distance_basis_note": (
            "Road distance and duration use the JustRouting OpenStreetMap matrix where a route is available; "
            "unavailable pairs fall back to a clearly labelled coordinate estimate. Straight-line distance "
            "remains raw haversine distance. No live traffic or public-transport timetable data is included."
            if route_matrix else
            "straight_line_distance_km is raw haversine distance between coordinates; route_distance_km "
            "uses a fixed 1.35x coordinate multiplier and is an illustrative estimate, not a live road route."
        ),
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
            use_road_routing=False,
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
                use_road_routing=False,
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
