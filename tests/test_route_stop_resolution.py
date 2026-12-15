"""Regression tests for route-stop ID resolution."""
import pandas as pd
import pytest
from fastapi import HTTPException

from backend.main import _selected_route_stops


def test_selected_route_stops_preserves_distinct_ids_at_shared_coordinates():
    data = pd.DataFrame([
        {
            "source_destination_id": "MM-STOP-001",
            "name": "Shared locality landmark",
            "latitude": 16.5,
            "longitude": 96.1,
            "region": "Yangon Region",
        },
        {
            "source_destination_id": "MM-STOP-002",
            "name": "Shared locality landmark",
            "latitude": 16.5,
            "longitude": 96.1,
            "region": "Bago Region",
        },
    ])

    selected = _selected_route_stops(data, ["MM-STOP-001", "MM-STOP-002"])

    assert set(selected["source_destination_id"]) == {"MM-STOP-001", "MM-STOP-002"}
    assert len(selected) == 2


def test_selected_route_stops_deduplicates_only_repeated_copies_of_same_id():
    data = pd.DataFrame([
        {"source_destination_id": "MM-STOP-001", "name": "Pagoda", "latitude": 16.5, "longitude": 96.1},
        {"source_destination_id": "MM-STOP-001", "name": "Pagoda", "latitude": 16.5, "longitude": 96.1},
    ])

    selected = _selected_route_stops(data, ["MM-STOP-001"])

    assert len(selected) == 1


def test_selected_route_stops_reports_unknown_ids():
    data = pd.DataFrame([{"source_destination_id": "MM-STOP-001", "name": "Pagoda"}])

    with pytest.raises(HTTPException) as exc:
        _selected_route_stops(data, ["MM-MISSING"])

    assert exc.value.status_code == 422
    assert "refresh the route suggestions" in exc.value.detail


def test_selected_route_stops_uses_destination_id_before_database_row_id():
    data = pd.DataFrame([
        {"source_destination_id": "", "destination_id": "MM-DEST-003", "id": 987, "name": "Museum"},
    ])

    selected = _selected_route_stops(data, ["MM-DEST-003"])

    assert len(selected) == 1
    assert selected.iloc[0]["destination_id"] == "MM-DEST-003"
