"""Tests for the bounded itinerary visit-order optimizer."""

import unittest

import pandas as pd

from src.itinerary import (
    _build_costed_plan,
    _optimize_selected_route,
    _route_coordinate_key,
)


class VisitOrderOptimizerTests(unittest.TestCase):
    def test_permutation_search_reduces_route_distance(self):
        origin = (16.0, 96.0)
        a = (16.0, 96.2)
        b = (16.0, 96.3)
        c = (16.0, 96.4)
        points = [origin, a, b, c]
        distances = {
            (0, 1): 22, (0, 2): 33, (0, 3): 44,
            (1, 2): 11, (1, 3): 22, (2, 3): 11,
        }
        matrix = {}
        for i, start in enumerate(points):
            for j, end in enumerate(points):
                if i == j:
                    distance = 0.0
                else:
                    distance = float(distances.get((min(i, j), max(i, j))))
                matrix[(_route_coordinate_key(start), _route_coordinate_key(end))] = (
                    distance, distance / 25.0
                )

        rows = [
            {"name": "C", "latitude": c[0], "longitude": c[1], "match_score": 0.9, "recommended_duration_hours": 0.5},
            {"name": "A", "latitude": a[0], "longitude": a[1], "match_score": 0.8, "recommended_duration_hours": 0.5},
            {"name": "B", "latitude": b[0], "longitude": b[1], "match_score": 0.7, "recommended_duration_hours": 0.5},
        ]
        baseline = _build_costed_plan(
            pd.DataFrame(rows), 1, 3, "Test origin",
            origin_coordinates=origin, route_matrix=matrix, fixed_order=True,
        )
        self.assertTrue(baseline["feasible"])

        optimized, metadata = _optimize_selected_route(
            rows, 1, 3, "Test origin", 1, set(), origin, matrix, baseline
        )
        baseline_distance = baseline["daily_breakdown"]["Day 1"]["route_distance_km"]
        optimized_distance = optimized["daily_breakdown"]["Day 1"]["route_distance_km"]

        self.assertTrue(optimized["feasible"])
        self.assertLess(optimized_distance, baseline_distance)
        self.assertEqual(metadata["permutations_tested"], 6)
        self.assertEqual(metadata["method"], "exhaustive permutation search")


if __name__ == "__main__":
    unittest.main()
