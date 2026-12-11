"""Optional OpenStreetMap road-routing adapter for Myanmar itineraries.

The provider is disabled unless JUSTROUTING_API_KEY is configured. A single
matrix request covers the shortlisted route candidates; no per-leg request
fan-out is performed. Failures are surfaced as a coordinate-estimate fallback.
"""
from __future__ import annotations

from collections import OrderedDict
import math
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, Optional, Tuple

Coordinate = Tuple[float, float]  # latitude, longitude
PairKey = Tuple[Coordinate, Coordinate]
RouteMetric = Tuple[float, float]  # road km, travel hours

_CACHE_TTL_SECONDS = 60 * 60
_FAILURE_CACHE_TTL_SECONDS = 60
_CACHE_MAX_ENTRIES = 24
_MAX_MATRIX_COORDINATES = 100
_CACHE: "OrderedDict[Tuple[Coordinate, ...], Tuple[float, Dict[str, Any]]]" = OrderedDict()
_CACHE_LOCK = threading.Lock()
_DAILY_REQUEST_DATE = None
_DAILY_REQUEST_COUNT = 0
_DAILY_REQUEST_LOCK = threading.Lock()


def route_api_configured() -> bool:
    """Return whether the optional free-tier routing API key is configured."""
    return bool(os.getenv("JUSTROUTING_API_KEY", "").strip())


def _coordinate_key(point: Coordinate) -> Coordinate:
    return round(float(point[0]), 6), round(float(point[1]), 6)


def _valid_myanmar_coordinate(point: Coordinate) -> bool:
    lat, lon = point
    return math.isfinite(lat) and math.isfinite(lon) and 9 <= lat <= 29 and 92 <= lon <= 102


def _reserve_daily_request_slot() -> bool:
    """Keep a safety margin below the provider's advertised 100-call free quota."""
    global _DAILY_REQUEST_DATE, _DAILY_REQUEST_COUNT
    configured_limit = os.getenv("JUSTROUTING_DAILY_REQUEST_LIMIT", "80")
    try:
        limit = max(1, min(int(configured_limit), 95))
    except ValueError:
        limit = 80
    today = datetime.now(timezone.utc).date()
    with _DAILY_REQUEST_LOCK:
        if _DAILY_REQUEST_DATE != today:
            _DAILY_REQUEST_DATE = today
            _DAILY_REQUEST_COUNT = 0
        if _DAILY_REQUEST_COUNT >= limit:
            return False
        _DAILY_REQUEST_COUNT += 1
        return True


def get_road_distance_matrix(
    points: Iterable[Coordinate],
    *,
    timeout_seconds: float = 8.0,
) -> Dict[str, Any]:
    """Fetch one road-distance/time matrix for up to 100 Myanmar coordinates.

    Input and returned pair keys use (latitude, longitude). The provider SDK
    receives [longitude, latitude] as required by GeoJSON/OSRM conventions.
    """
    api_key = os.getenv("JUSTROUTING_API_KEY", "").strip()
    if not api_key:
        return {
            "available": False,
            "provider": "coordinate_estimate",
            "message": "JUSTROUTING_API_KEY is not configured; using coordinate estimates.",
            "matrix": {},
            "cache_hit": False,
        }

    unique = []
    seen = set()
    for point in points:
        try:
            key = _coordinate_key(point)
        except (TypeError, ValueError, IndexError):
            continue
        if _valid_myanmar_coordinate(key) and key not in seen:
            unique.append(key)
            seen.add(key)
        if len(unique) >= _MAX_MATRIX_COORDINATES:
            break

    if len(unique) < 2:
        return {
            "available": False,
            "provider": "coordinate_estimate",
            "message": "Not enough distinct valid Myanmar coordinates for a road matrix.",
            "matrix": {},
            "cache_hit": False,
        }

    cache_key = tuple(unique)
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _CACHE.get(cache_key)
        if cached and cached[0] > now:
            _CACHE.move_to_end(cache_key)
            value = dict(cached[1])
            value["cache_hit"] = True
            return value
        if cached:
            _CACHE.pop(cache_key, None)

    if not _reserve_daily_request_slot():
        result = {
            "available": False,
            "provider": "coordinate_estimate",
            "message": "The app's daily road-routing safety limit was reached; using coordinate estimates.",
            "matrix": {},
            "cache_hit": False,
        }
        with _CACHE_LOCK:
            _CACHE[cache_key] = (time.monotonic() + _FAILURE_CACHE_TTL_SECONDS, result)
            _CACHE.move_to_end(cache_key)
        return dict(result)

    try:
        import justrouting

        client = justrouting.Client(api_key, max_retries=0)
        request = justrouting.MatrixRequest(
            coordinates=[[lon, lat] for lat, lon in unique],
            annotations=["distance", "duration"],
        )
        response = client.matrix.get(request, timeout=timeout_seconds)
        matrix: Dict[PairKey, RouteMetric] = {}
        for i, start in enumerate(unique):
            for j, end in enumerate(unique):
                if i == j:
                    continue
                distance_m = response.distance(i, j)
                duration_s = response.duration(i, j)
                if distance_m is None or duration_s is None:
                    continue
                distance_km = float(distance_m) / 1000.0
                duration_hours = float(duration_s) / 3600.0
                if (
                    math.isfinite(distance_km)
                    and math.isfinite(duration_hours)
                    and distance_km >= 0
                    and duration_hours >= 0
                ):
                    matrix[(start, end)] = (distance_km, duration_hours)

        result = {
            "available": bool(matrix),
            "provider": "JustRouting / OpenStreetMap",
            "message": (
                "Road-network distance and duration matrix returned."
                if matrix else
                "The road provider returned no routable pairs; coordinate estimates are used."
            ),
            "matrix": matrix,
            "cache_hit": False,
            "attribution": "Routing: JustRouting; map data © OpenStreetMap contributors (ODbL).",
        }
        ttl = _CACHE_TTL_SECONDS if matrix else _FAILURE_CACHE_TTL_SECONDS
    except Exception as exc:  # provider outage, quota, timeout, invalid key, etc.
        result = {
            "available": False,
            "provider": "coordinate_estimate",
            "message": f"Road routing unavailable ({type(exc).__name__}); using coordinate estimates.",
            "matrix": {},
            "cache_hit": False,
        }
        ttl = _FAILURE_CACHE_TTL_SECONDS

    with _CACHE_LOCK:
        _CACHE[cache_key] = (time.monotonic() + ttl, result)
        _CACHE.move_to_end(cache_key)
        while len(_CACHE) > _CACHE_MAX_ENTRIES:
            _CACHE.popitem(last=False)
    return dict(result)
