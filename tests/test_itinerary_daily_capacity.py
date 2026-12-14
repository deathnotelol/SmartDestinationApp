"""Regression test for the per-day itinerary capacity setting."""

import pandas as pd

from src.itinerary import generate_itinerary


def test_five_day_trip_can_schedule_fifteen_places_with_five_per_sightseeing_day(monkeypatch):
    # Disable the optional provider so this test exercises the documented
    # coordinate-estimate fallback deterministically.
    monkeypatch.setattr("src.itinerary.route_api_configured", lambda: False)

    rows = []
    for index in range(15):
        rows.append({
            "id": index + 1,
            "source_destination_id": f"TEST-{index + 1:03d}",
            "name": f"Naypyidaw attraction {index + 1}",
            "destination_name": f"Naypyidaw attraction {index + 1}",
            "region": "Naypyidaw Union Territory",
            "state_region": "Naypyidaw Union Territory",
            "category": "Religious",
            "budget": "Medium",
            "latitude": 19.75 + index * 0.0003,
            "longitude": 96.10 + index * 0.0003,
            "match_score": 1.0 - index * 0.001,
            "recommended_duration_hours": 0.5,
            "estimated_accommodation_per_night_mmk": 30000,
            "estimated_food_per_day_mmk": 10000,
            "estimated_entrance_fee_mmk": 1000,
            "estimated_local_transport_per_day_mmk": 3000,
            "estimated_other_per_day_mmk": 1000,
        })

    plan = generate_itinerary(
        ranked_df=pd.DataFrame(rows),
        days=5,
        places_per_day=5,
        origin="Yangon",
        origin_coordinates=(16.8661, 96.1951),
        return_to_origin=True,
        return_coordinates=(16.8661, 96.1951),
    )

    assert plan["feasible"] is True
    assert plan["total_places"] == 15
    assert plan["requested_days"] == 5
    assert plan["planned_days"] == 5
    assert [len(plan["days"][f"Day {day}"]) for day in range(1, 6)] == [0, 5, 5, 5, 0]
