"""Regression tests for multi-day intercity return transfers."""
import unittest
from unittest.mock import patch

import pandas as pd

from src.itinerary import _build_costed_plan


class MultiDayReturnTransferTests(unittest.TestCase):
    def test_return_leg_moves_to_spare_day_instead_of_rejecting_trip(self):
        destination = {
            "name": "Test destination",
            "latitude": 21.0,
            "longitude": 95.0,
            "match_score": 1.0,
            "recommended_duration_hours": 1.0,
            "estimated_accommodation_per_night_mmk": 30000,
            "estimated_food_per_day_mmk": 10000,
            "estimated_entrance_fee_mmk": 5000,
            "estimated_local_transport_per_day_mmk": 5000,
            "estimated_other_per_day_mmk": 2000,
        }

        # Model a long intercity road leg that is feasible as a travel day,
        # but cannot be combined with sightseeing on the return day.
        def route_metrics(start, end, route_matrix=None):
            if start == end:
                return (0.0, 0.0, 0.1)
            return (400.0, 500.0, 6.0)

        with patch("src.itinerary._leg_metrics_full", side_effect=route_metrics):
            plan = _build_costed_plan(
                selected=pd.DataFrame([destination]),
                days=3,
                places_per_day=1,
                origin="Yangon",
            )

        self.assertTrue(plan["feasible"])
        self.assertEqual(plan["actual_days"], 3)
        self.assertEqual(plan["days"]["Day 1"], [])
        self.assertEqual(len(plan["days"]["Day 2"]), 1)
        self.assertEqual(plan["days"]["Day 3"], [])
        self.assertEqual(plan["daily_breakdown"]["Day 3"]["intercity_transfer_hours"], 6.0)
        self.assertGreater(plan["daily_breakdown"]["Day 3"]["transport_mmk"], 0)
        self.assertEqual(plan["daily_breakdown"]["Day 3"]["overnight_stop"], None)

    def test_still_rejects_return_transfer_when_no_day_is_available(self):
        destination = {
            "name": "Test destination",
            "latitude": 21.0,
            "longitude": 95.0,
            "match_score": 1.0,
            "recommended_duration_hours": 1.0,
        }
        with patch(
            "src.itinerary._leg_metrics_full",
            return_value=(400.0, 500.0, 6.0),
        ):
            plan = _build_costed_plan(
                selected=pd.DataFrame([destination]),
                days=1,
                places_per_day=1,
                origin="Yangon",
            )
        self.assertTrue(plan["feasible"])
        self.assertEqual(plan["actual_days"], 3)
        self.assertEqual(plan["days"]["Day 1"], [])
        self.assertEqual(len(plan["days"]["Day 2"]), 1)
        self.assertEqual(plan["days"]["Day 3"], [])


if __name__ == "__main__":
    unittest.main()
