"""Regression tests for generic itinerary destination-city scoping."""
import unittest

import pandas as pd

from src.ai_assistant import _detect_region, _filter_recommendation_candidates, detect_city_scope
from src.language_mapping import normalize_query_to_english


class GenericItineraryCityScopeTests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame([
            {"name": "Monywa Pagoda", "town_or_area": "Monywa", "state_region": "Sagaing Region"},
            {"name": "Thanboddhay Pagoda", "town_or_area": "Monywa", "state_region": "Sagaing Region"},
            {"name": "Mandalay Palace", "town_or_area": "Mandalay", "state_region": "Mandalay Region"},
            {"name": "Ananda Temple", "town_or_area": "Bagan", "state_region": "Mandalay Region"},
        ])

    def test_any_catalogue_locality_can_be_a_strict_destination_scope(self):
        filtered = _filter_recommendation_candidates(self.frame, "top places in Monywa")
        self.assertEqual(set(filtered["town_or_area"]), {"Monywa"})
        self.assertEqual(detect_city_scope("top places in Monywa", self.frame), "Monywa")

    def test_region_query_is_not_narrowed_to_its_capital_city(self):
        filtered = _filter_recommendation_candidates(self.frame, "Mandalay Region")
        # Region selection is handled by the separate region filter; this
        # helper must simply avoid narrowing the region request to Mandalay city.
        self.assertEqual(len(filtered), len(self.frame))
        self.assertEqual(detect_city_scope("Mandalay Region", self.frame), "")

    def test_ayeyarwady_region_is_detected_from_burmese_query(self):
        frame = pd.DataFrame([
            {"name": "Chaung Tha Beach", "town_or_area": "Chaung Tha", "state_region": "Ayeyarwady Region"},
            {"name": "Ngwe Saung Beach", "town_or_area": "Ngwe Saung", "state_region": "Ayeyarwady Region"},
            {"name": "Ngapali Beach", "town_or_area": "Thandwe", "state_region": "Rakhine State"},
        ])
        self.assertEqual(_detect_region(frame, "ဧရာဝတီတိုင်း"), "Ayeyarwady Region")

    def test_burmese_chaung_tha_name_normalizes_to_catalogue_locality(self):
        self.assertIn("Chaung Tha", normalize_query_to_english("ချောင်းသာ"))

    def test_burmese_chaung_tha_query_keeps_recommendations_in_chaung_tha(self):
        frame = pd.DataFrame([
            {"name": "Chaung Tha Beach", "town_or_area": "Chaung Tha", "state_region": "Ayeyarwady Region"},
            {"name": "Chaung Tha White Sand Island", "town_or_area": "Chaung Tha", "state_region": "Ayeyarwady Region"},
            {"name": "Ngapali Beach", "town_or_area": "Thandwe", "state_region": "Rakhine State"},
        ])
        filtered = _filter_recommendation_candidates(frame, "ချောင်းသာ")
        self.assertEqual(set(filtered["town_or_area"]), {"Chaung Tha"})
        self.assertEqual(detect_city_scope("ချောင်းသာ", frame), "Chaung Tha")


if __name__ == "__main__":
    unittest.main()
