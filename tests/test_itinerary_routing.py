"""Tests for road-matrix integration and transfer-time accounting."""

import unittest

import pandas as pd

from src.itinerary import _build_costed_plan, _leg_metrics_full, _route_coordinate_key


class ItineraryRoadMatrixTests(unittest.TestCase):
    def setUp(self):
        self.origin = (16.8661, 96.1951)
        self.destination = (17.1, 99.0)
        self.matrix = {
            (_route_coordinate_key(self.origin), _route_coordinate_key(self.destination)): (300.0, 4.0),
            (_route_coordinate_key(self.destination), _route_coordinate_key(self.origin)): (300.0, 4.0),
        }
        self.selected = pd.DataFrame([{
            "name": "Test destination",
            "latitude": self.destination[0],
            "longitude": self.destination[1],
            "match_score": 0.9,
            "recommended_duration_hours": 1.0,
            "estimated_accommodation_per_night_mmk": 25000,
            "estimated_food_per_day_mmk": 12000,
            "estimated_entrance_fee_mmk": 1000,
            "estimated_local_transport_per_day_mmk": 5000,
            "estimated_other_per_day_mmk": 3000,
        }])

    def test_leg_uses_road_matrix_metrics(self):
        _, distance_km, duration_hours = _leg_metrics_full(
            self.origin, self.destination, self.matrix
        )
        self.assertEqual(distance_km, 300.0)
        self.assertEqual(duration_hours, 4.0)

    def test_intercity_transfer_is_visible_and_counts_toward_daily_total(self):
        plan = _build_costed_plan(
            self.selected, 1, 1, "Test origin",
            origin_coordinates=self.origin,
            route_matrix=self.matrix,
        )
        self.assertTrue(plan["feasible"])
        day = plan["daily_breakdown"]["Day 1"]
        self.assertEqual(day["intercity_transfer_hours"], 8.0)
        self.assertEqual(day["intercity_transfer_distance_km"], 600)
        self.assertEqual(day["total_time_hours"], 9.0)
        place = plan["days"]["Day 1"][0]
        self.assertEqual(place["estimated_leg_route_source"], "OSM road network")

    def test_long_transfer_that_exceeds_daily_limit_is_rejected(self):
        slow_matrix = {
            (_route_coordinate_key(self.origin), _route_coordinate_key(self.destination)): (300.0, 6.0),
            (_route_coordinate_key(self.destination), _route_coordinate_key(self.origin)): (300.0, 6.0),
        }
        plan = _build_costed_plan(
            self.selected, 1, 1, "Test origin",
            origin_coordinates=self.origin,
            route_matrix=slow_matrix,
        )
        self.assertFalse(plan["feasible"])


    def test_one_way_origin_to_destination_does_not_add_return_leg(self):
        selected = self.selected.copy()
        matrix = {
            (_route_coordinate_key(self.origin), _route_coordinate_key(self.destination)): (300.0, 4.0),
            (_route_coordinate_key(self.destination), _route_coordinate_key(self.origin)): (300.0, 4.0),
        }
        plan = _build_costed_plan(
            selected, 1, 1, "Test origin",
            origin_coordinates=self.origin,
            route_matrix=matrix,
            return_to_origin=False,
        )

        self.assertTrue(plan["feasible"])
        self.assertEqual(plan["actual_days"], 1)
        day = plan["daily_breakdown"]["Day 1"]
        self.assertEqual(day["intercity_transfer_hours"], 4.0)
        self.assertEqual(day["intercity_transfer_distance_km"], 300.0)
        self.assertEqual(day["total_time_hours"], 5.0)
        self.assertEqual(day["route_distance_km"], 300.0)

    def test_long_outbound_transfer_gets_its_own_day(self):
        slow_matrix = {
            (_route_coordinate_key(self.origin), _route_coordinate_key(self.destination)): (500.0, 9.0),
            (_route_coordinate_key(self.destination), _route_coordinate_key(self.origin)): (500.0, 9.0),
        }
        selected = self.selected.copy()
        selected.loc[0, "recommended_duration_hours"] = 2.0
        plan = _build_costed_plan(
            selected, 3, 1, "Test origin",
            origin_coordinates=self.origin,
            route_matrix=slow_matrix,
        )

        self.assertTrue(plan["feasible"])
        self.assertEqual(plan["actual_days"], 3)
        self.assertEqual(plan["days"]["Day 1"], [])
        self.assertEqual(len(plan["days"]["Day 2"]), 1)
        self.assertEqual(plan["days"]["Day 3"], [])
        self.assertEqual(plan["daily_breakdown"]["Day 1"]["intercity_transfer_hours"], 9.0)
        self.assertEqual(plan["daily_breakdown"]["Day 2"]["visit_hours"], 2.0)
        self.assertEqual(plan["daily_breakdown"]["Day 3"]["intercity_transfer_hours"], 9.0)
        self.assertGreater(plan["daily_breakdown"]["Day 1"]["transport_mmk"], 0)
        self.assertGreater(plan["daily_breakdown"]["Day 3"]["transport_mmk"], 0)

if __name__ == "__main__":
    unittest.main()
