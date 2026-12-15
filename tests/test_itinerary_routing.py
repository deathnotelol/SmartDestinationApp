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

    def test_intercity_transfer_uses_separate_outbound_and_return_days(self):
        plan = _build_costed_plan(
            self.selected, 3, 1, "Test origin",
            origin_coordinates=self.origin,
            route_matrix=self.matrix,
        )
        self.assertTrue(plan["feasible"])
        day = plan["daily_breakdown"]["Day 1"]
        self.assertEqual(plan["actual_days"], 3)
        self.assertEqual(plan["days"]["Day 1"], [])
        self.assertEqual(day["intercity_transfer_hours"], 4.0)
        self.assertEqual(day["intercity_transfer_distance_km"], 300)
        self.assertEqual(day["outbound_leg_route_source"], "Estimated intercity transfer")
        self.assertEqual(len(plan["days"]["Day 2"]), 1)
        self.assertEqual(plan["days"]["Day 3"], [])

    def test_long_transfer_is_given_a_separate_travel_day(self):
        slow_matrix = {
            (_route_coordinate_key(self.origin), _route_coordinate_key(self.destination)): (500.0, 9.0),
        }
        selected = self.selected.copy()
        selected.loc[0, "recommended_duration_hours"] = 2.0
        plan = _build_costed_plan(
            selected, 1, 1, "Test origin",
            origin_coordinates=self.origin,
            route_matrix=slow_matrix,
            return_to_origin=False,
        )
        self.assertTrue(plan["feasible"])
        self.assertEqual(plan["actual_days"], 2)
        self.assertEqual(plan["days"]["Day 1"], [])
        self.assertEqual(len(plan["days"]["Day 2"]), 1)


    def test_very_long_transfer_is_split_across_multiple_days(self):
        far_origin = (16.8661, 96.1951)
        far_destination = (21.1717, 94.8585)
        slow_matrix = {
            (_route_coordinate_key(far_origin), _route_coordinate_key(far_destination)): (900.0, 18.0),
        }
        far_row = self.selected.copy()
        far_row.loc[0, "latitude"] = far_destination[0]
        far_row.loc[0, "longitude"] = far_destination[1]
        plan = _build_costed_plan(
            far_row, 3, 1, "Yangon",
            origin_coordinates=far_origin,
            route_matrix=slow_matrix,
            return_to_origin=False,
        )
        self.assertTrue(plan["feasible"])
        self.assertEqual(plan["actual_days"], 3)
        self.assertEqual(plan["days"]["Day 1"], [])
        self.assertEqual(plan["days"]["Day 2"], [])
        self.assertEqual(len(plan["days"]["Day 3"]), 1)
        self.assertEqual(plan["daily_breakdown"]["Day 1"]["intercity_transfer_distance_km"], 450.0)
        self.assertEqual(plan["daily_breakdown"]["Day 2"]["intercity_transfer_distance_km"], 450.0)

    def test_700_km_intercity_leg_is_one_travel_day(self):
        far_origin = (16.8661, 96.1951)
        far_destination = (21.1717, 94.8585)
        route_matrix = {
            (_route_coordinate_key(far_origin), _route_coordinate_key(far_destination)): (700.0, 11.0),
        }
        selected = self.selected.copy()
        selected.loc[0, "latitude"] = far_destination[0]
        selected.loc[0, "longitude"] = far_destination[1]
        plan = _build_costed_plan(
            selected, 2, 1, "Yangon",
            origin_coordinates=far_origin,
            route_matrix=route_matrix,
            return_to_origin=False,
        )
        self.assertTrue(plan["feasible"])
        self.assertEqual(plan["actual_days"], 2)
        self.assertEqual(plan["days"]["Day 1"], [])
        self.assertEqual(plan["daily_breakdown"]["Day 1"]["route_distance_km"], 700.0)
        self.assertEqual(len(plan["days"]["Day 2"]), 1)

    def test_yangon_to_bagan_coordinate_estimate_gets_a_reachable_arrival_day(self):
        yangon = (16.8661, 96.1951)
        bagan = (21.1717, 94.8585)
        bagan_row = self.selected.copy()
        bagan_row.loc[0, "latitude"] = bagan[0]
        bagan_row.loc[0, "longitude"] = bagan[1]
        plan = _build_costed_plan(
            bagan_row, 3, 1, "Yangon",
            origin_coordinates=yangon,
            return_to_origin=False,
        )
        self.assertTrue(plan["feasible"])
        self.assertEqual(plan["actual_days"], 2)
        self.assertEqual(plan["days"]["Day 1"], [])
        self.assertGreater(plan["daily_breakdown"]["Day 1"]["intercity_transfer_distance_km"], 500)
        self.assertLessEqual(plan["daily_breakdown"]["Day 1"]["intercity_transfer_distance_km"], 800)
        self.assertEqual(len(plan["days"]["Day 2"]), 1)

    def test_round_trip_reserves_a_return_day_to_a_custom_town(self):
        return_point = (19.0, 97.0)
        route_matrix = {
            (_route_coordinate_key(self.origin), _route_coordinate_key(self.destination)): (700.0, 11.0),
            (_route_coordinate_key(self.destination), _route_coordinate_key(return_point)): (500.0, 8.0),
        }
        selected = self.selected.copy()
        selected.loc[0, "latitude"] = self.destination[0]
        selected.loc[0, "longitude"] = self.destination[1]
        plan = _build_costed_plan(
            selected, 3, 1, "Test origin",
            origin_coordinates=self.origin,
            route_matrix=route_matrix,
            return_to_origin=True,
            return_coordinates=return_point,
        )
        self.assertTrue(plan["feasible"])
        self.assertEqual(plan["actual_days"], 3)
        self.assertEqual(plan["days"]["Day 1"], [])
        self.assertEqual(len(plan["days"]["Day 2"]), 1)
        self.assertEqual(plan["days"]["Day 3"], [])
        self.assertEqual(plan["daily_breakdown"]["Day 3"]["route_distance_km"], 500.0)
        self.assertEqual(plan["daily_breakdown"]["Day 3"]["intercity_transfer_hours"], 8.0)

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
        self.assertEqual(plan["actual_days"], 2)
        self.assertEqual(plan["days"]["Day 1"], [])
        self.assertEqual(len(plan["days"]["Day 2"]), 1)
        day = plan["daily_breakdown"]["Day 1"]
        self.assertEqual(day["intercity_transfer_hours"], 4.0)
        self.assertEqual(day["intercity_transfer_distance_km"], 300.0)
        self.assertEqual(day["total_time_hours"], 4.0)
        self.assertEqual(day["route_distance_km"], 300.0)

    def test_long_outbound_transfer_gets_its_own_day(self):
        slow_matrix = {
            (_route_coordinate_key(self.origin), _route_coordinate_key(self.destination)): (500.0, 9.0),
            (_route_coordinate_key(self.destination), _route_coordinate_key(self.origin)): (500.0, 9.0),
        }
        selected = self.selected.copy()
        selected.loc[0, "recommended_duration_hours"] = 2.0
        plan = _build_costed_plan(
            selected, 2, 1, "Test origin",
            origin_coordinates=self.origin,
            route_matrix=slow_matrix,
            return_to_origin=False,
        )

        self.assertTrue(plan["feasible"])
        self.assertEqual(plan["actual_days"], 2)
        self.assertEqual(plan["days"]["Day 1"], [])
        self.assertEqual(len(plan["days"]["Day 2"]), 1)
        self.assertEqual(plan["daily_breakdown"]["Day 1"]["intercity_transfer_hours"], 9.0)
        self.assertEqual(plan["daily_breakdown"]["Day 1"]["intercity_transfer_distance_km"], 500.0)
        self.assertEqual(plan["daily_breakdown"]["Day 2"]["visit_hours"], 2.0)
        self.assertGreater(plan["daily_breakdown"]["Day 1"]["transport_mmk"], 0)

    def test_selected_outbound_stops_are_additive_and_preserve_destination_visit(self):
        origin = (16.8661, 96.1951)
        stop_a = (17.1, 97.0)
        stop_b = (18.0, 98.0)
        destination = (19.0, 99.0)
        home_matrix = {
            (_route_coordinate_key(origin), _route_coordinate_key(stop_a)): (50.0, 1.0),
            (_route_coordinate_key(stop_a), _route_coordinate_key(stop_b)): (60.0, 1.0),
            (_route_coordinate_key(stop_b), _route_coordinate_key(destination)): (70.0, 1.5),
            (_route_coordinate_key(destination), _route_coordinate_key(origin)): (500.0, 8.0),
        }
        base_destination = self.selected.copy()
        base_destination.loc[0, "name"] = "Original Bagan attraction"
        base_destination.loc[0, "town_or_area"] = "Bagan"
        base_destination.loc[0, "latitude"] = destination[0]
        base_destination.loc[0, "longitude"] = destination[1]
        outbound_stops = pd.DataFrame([
            {
                "source_destination_id": "VIA-1",
                "name": "Route stop A",
                "latitude": stop_a[0],
                "longitude": stop_a[1],
                "recommended_duration_hours": 1.0,
                "estimated_accommodation_per_night_mmk": 0,
                "estimated_food_per_day_mmk": 0,
                "estimated_entrance_fee_mmk": 1000,
                "estimated_local_transport_per_day_mmk": 0,
                "estimated_other_per_day_mmk": 0,
            },
            {
                "source_destination_id": "VIA-2",
                "name": "Route stop B",
                "latitude": stop_b[0],
                "longitude": stop_b[1],
                "recommended_duration_hours": 1.0,
                "estimated_accommodation_per_night_mmk": 0,
                "estimated_food_per_day_mmk": 0,
                "estimated_entrance_fee_mmk": 1000,
                "estimated_local_transport_per_day_mmk": 0,
                "estimated_other_per_day_mmk": 0,
            },
        ])
        plan = _build_costed_plan(
            base_destination, 3, 2, "Yangon",
            origin_coordinates=origin,
            route_matrix=home_matrix,
            outbound_stops=outbound_stops,
        )
        self.assertTrue(plan["feasible"])
        self.assertEqual([p["name"] for p in plan["days"]["Day 1"]], ["Route stop A", "Route stop B"])
        self.assertEqual([p["name"] for p in plan["days"]["Day 2"]], ["Original Bagan attraction"])
        self.assertEqual(plan["days"]["Day 3"], [])
        self.assertEqual(plan["daily_breakdown"]["Day 1"]["overnight_stop"], "Bagan")


    def test_yangon_bagan_stopover_uses_one_outbound_transfer_day(self):
        origin = (16.8661, 96.1951)
        stop = (17.0, 96.2)
        bagan = (21.1717, 94.8585)
        matrix = {
            (_route_coordinate_key(origin), _route_coordinate_key(stop)): (32.0, 0.5),
            (_route_coordinate_key(stop), _route_coordinate_key(bagan)): (602.0, 12.6),
            (_route_coordinate_key(bagan), _route_coordinate_key(origin)): (602.0, 12.6),
        }
        selected = self.selected.copy()
        selected.loc[0, "name"] = "Bagan attraction"
        selected.loc[0, "latitude"] = bagan[0]
        selected.loc[0, "longitude"] = bagan[1]
        stopovers = pd.DataFrame([{
            "source_destination_id": "VIA-TAUKKYAN",
            "name": "Taukkyan War Cemetery",
            "latitude": stop[0],
            "longitude": stop[1],
            "recommended_duration_hours": 1.0,
        }])
        plan = _build_costed_plan(
            selected, 3, 1, "Yangon",
            origin_coordinates=origin,
            route_matrix=matrix,
            return_to_origin=True,
            outbound_stops=stopovers,
        )
        self.assertTrue(plan["feasible"])
        self.assertEqual([p["name"] for p in plan["days"]["Day 1"]], ["Taukkyan War Cemetery"])
        self.assertEqual(plan["days"]["Day 2"], [])
        self.assertAlmostEqual(plan["daily_breakdown"]["Day 2"]["intercity_transfer_hours"], 12.6)
        self.assertEqual([p["name"] for p in plan["days"]["Day 3"]], ["Bagan attraction"])
        self.assertEqual(plan["days"]["Day 4"], [])
        self.assertAlmostEqual(plan["daily_breakdown"]["Day 4"]["intercity_transfer_hours"], 12.6)

    def test_long_intercity_leg_to_selected_stopover_is_split_across_travel_days(self):
        origin = (16.8661, 96.1951)
        stop = (21.1717, 94.8585)
        destination = stop
        matrix = {
            (_route_coordinate_key(origin), _route_coordinate_key(stop)): (900.0, 18.0),
            (_route_coordinate_key(destination), _route_coordinate_key(origin)): (900.0, 18.0),
        }
        selected = self.selected.copy()
        selected.loc[0, "latitude"] = destination[0]
        selected.loc[0, "longitude"] = destination[1]
        stopovers = pd.DataFrame([{
            "source_destination_id": "VIA-LONG",
            "name": "Long-route stopover",
            "latitude": stop[0],
            "longitude": stop[1],
            "recommended_duration_hours": 1.0,
        }])
        plan = _build_costed_plan(
            selected, 3, 1, "Yangon",
            origin_coordinates=origin,
            route_matrix=matrix,
            return_to_origin=False,
            outbound_stops=stopovers,
        )
        self.assertTrue(plan["feasible"])
        self.assertEqual(plan["days"]["Day 1"], [])
        self.assertEqual([p["name"] for p in plan["days"]["Day 2"]], ["Long-route stopover"])
        self.assertEqual([p["name"] for p in plan["days"]["Day 3"]], ["Test destination"])
        self.assertAlmostEqual(plan["daily_breakdown"]["Day 1"]["intercity_transfer_hours"], 9.0)
        self.assertAlmostEqual(plan["daily_breakdown"]["Day 2"]["intercity_transfer_hours"], 9.0)
    def test_yangon_bagan_outbound_stopovers_use_brief_visit_windows(self):
        origin = (16.8661, 96.1951)
        stop_a = (17.5, 96.7)
        stop_b = (19.0, 96.5)
        bagan = (21.1717, 94.8585)
        route_matrix = {
            (_route_coordinate_key(origin), _route_coordinate_key(stop_a)): (120.0, 2.0),
            (_route_coordinate_key(stop_a), _route_coordinate_key(stop_b)): (180.0, 3.0),
            (_route_coordinate_key(stop_b), _route_coordinate_key(bagan)): (250.0, 4.2),
            (_route_coordinate_key(bagan), _route_coordinate_key(origin)): (700.0, 11.0),
        }
        destination = self.selected.copy()
        destination.loc[0, "name"] = "Bagan attraction"
        destination.loc[0, "latitude"] = bagan[0]
        destination.loc[0, "longitude"] = bagan[1]
        stops = pd.DataFrame([
            {"source_destination_id": "VIA-A", "name": "Stop A",
             "latitude": stop_a[0], "longitude": stop_a[1],
             "recommended_duration_hours": 2.0},
            {"source_destination_id": "VIA-B", "name": "Stop B",
             "latitude": stop_b[0], "longitude": stop_b[1],
             "recommended_duration_hours": 3.0},
        ])
        plan = _build_costed_plan(
            destination, 3, 2, "Yangon",
            origin_coordinates=origin,
            route_matrix=route_matrix,
            outbound_stops=stops,
        )
        self.assertTrue(plan["feasible"])
        self.assertEqual([p["name"] for p in plan["days"]["Day 1"]], ["Stop A"])
        self.assertEqual([p["name"] for p in plan["days"]["Day 2"]], ["Stop B"])
        self.assertEqual(plan["days"]["Day 3"], [])
        self.assertEqual([p["name"] for p in plan["days"]["Day 4"]], ["Bagan attraction"])
        self.assertEqual(plan["days"]["Day 5"], [])
        self.assertEqual(plan["daily_breakdown"]["Day 1"]["visit_hours"], 0.5)
        self.assertEqual(plan["daily_breakdown"]["Day 2"]["visit_hours"], 0.5)


    def test_yangon_bagan_mandalay_with_stopovers_spread_across_days(self):
        yangon = (16.8661, 96.1951)
        stop_a = (17.5, 96.7)
        stop_b = (19.0, 96.5)
        bagan = (21.1717, 94.8585)
        mandalay = (21.9588, 96.0891)
        matrix = {
            (_route_coordinate_key(yangon), _route_coordinate_key(stop_a)): (120.0, 2.0),
            (_route_coordinate_key(stop_a), _route_coordinate_key(stop_b)): (500.0, 8.0),
            (_route_coordinate_key(stop_b), _route_coordinate_key(bagan)): (250.0, 4.0),
            (_route_coordinate_key(bagan), _route_coordinate_key(mandalay)): (450.0, 7.0),
        }
        destination = self.selected.copy()
        destination.loc[0, "name"] = "Bagan attraction"
        destination.loc[0, "latitude"] = bagan[0]
        destination.loc[0, "longitude"] = bagan[1]
        stops = pd.DataFrame([
            {"source_destination_id": "VIA-A", "name": "Stop A",
             "latitude": stop_a[0], "longitude": stop_a[1],
             "recommended_duration_hours": 1.5},
            {"source_destination_id": "VIA-B", "name": "Stop B",
             "latitude": stop_b[0], "longitude": stop_b[1],
             "recommended_duration_hours": 2.0},
        ])
        plan = _build_costed_plan(
            destination, 5, 2, "Yangon",
            origin_coordinates=yangon,
            route_matrix=matrix,
            return_to_origin=True,
            return_coordinates=mandalay,
            outbound_stops=stops,
        )
        self.assertTrue(plan["feasible"])
        self.assertEqual([p["name"] for p in plan["days"]["Day 1"]], ["Stop A"])
        self.assertEqual([p["name"] for p in plan["days"]["Day 2"]], ["Stop B"])
        self.assertEqual(plan["days"]["Day 3"], [])
        self.assertEqual([p["name"] for p in plan["days"]["Day 4"]], ["Bagan attraction"])
        self.assertEqual(plan["days"]["Day 5"], [])
        self.assertEqual(plan["daily_breakdown"]["Day 5"]["intercity_transfer_distance_km"], 450.0)

if __name__ == "__main__":
    unittest.main()
