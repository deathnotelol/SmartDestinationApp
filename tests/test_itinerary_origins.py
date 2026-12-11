"""Tests for dataset-derived itinerary starting locations."""
# Keep this module runnable with the backend dependency set alone.

import unittest

import pandas as pd

from src.itinerary import _origin_point, build_origin_catalogue


class ItineraryOriginCatalogueTests(unittest.TestCase):
    def test_builds_one_origin_per_area_and_region(self):
        frame = pd.DataFrame([
            {"state_region": "Yangon Region", "town_or_area": "Yangon", "latitude": 16.80, "longitude": 96.15},
            {"state_region": "Yangon Region", "town_or_area": "Yangon", "latitude": 16.82, "longitude": 96.17},
            {"state_region": "Mandalay Region", "town_or_area": "Amarapura", "latitude": 21.90, "longitude": 96.05},
        ])

        origins = build_origin_catalogue(frame)
        by_value = {item["value"]: item for item in origins}

        self.assertEqual(set(by_value), {
            "Yangon, Yangon Region",
            "Amarapura, Mandalay Region",
        })
        self.assertAlmostEqual(by_value["Yangon, Yangon Region"]["latitude"], 16.81)
        self.assertEqual(by_value["Yangon, Yangon Region"]["destination_count"], 2)

    def test_uses_dataset_coordinates_for_selected_origin(self):
        self.assertEqual(
            _origin_point("Amarapura, Mandalay Region", (21.90, 96.05)),
            (21.90, 96.05),
        )

    def test_empty_when_coordinate_columns_are_missing(self):
        frame = pd.DataFrame([
            {"state_region": "Yangon Region", "town_or_area": "Yangon"}
        ])
        self.assertEqual(build_origin_catalogue(frame), [])


if __name__ == "__main__":
    unittest.main()
