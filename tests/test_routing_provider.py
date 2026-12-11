"""Offline tests for the optional OSM routing provider."""

import os
import sys
import types
import unittest
from unittest.mock import patch

from src.routing import get_road_distance_matrix


class FakeMatrixResponse:
    def distance(self, i, j):
        return 0 if i == j else 125000

    def duration(self, i, j):
        return 0 if i == j else 7200


class FakeClient:
    def __init__(self, api_key, max_retries=0):
        self.api_key = api_key
        self.max_retries = max_retries
        self.matrix = self

    def get(self, request, timeout=8):
        self.request = request
        self.timeout = timeout
        return FakeMatrixResponse()


class RoutingProviderTests(unittest.TestCase):
    def test_missing_api_key_uses_coordinate_fallback_without_network(self):
        with patch.dict(os.environ, {"JUSTROUTING_API_KEY": ""}):
            result = get_road_distance_matrix([(16.8, 96.1), (21.9, 96.0)])
        self.assertFalse(result["available"])
        self.assertEqual(result["provider"], "coordinate_estimate")
        self.assertEqual(result["matrix"], {})

    def test_matrix_uses_lon_lat_and_returns_km_hours(self):
        fake_module = types.SimpleNamespace(
            Client=FakeClient,
            MatrixRequest=lambda **kwargs: types.SimpleNamespace(**kwargs),
        )
        with patch.dict(os.environ, {"JUSTROUTING_API_KEY": "test-key"}):
            with patch.dict(sys.modules, {"justrouting": fake_module}):
                result = get_road_distance_matrix([(16.8, 96.1), (21.9, 96.0)])
        self.assertTrue(result["available"])
        self.assertEqual(
            result["matrix"][((16.8, 96.1), (21.9, 96.0))],
            (125.0, 2.0),
        )

    def test_ignores_invalid_and_out_of_myanmar_coordinates(self):
        with patch.dict(os.environ, {"JUSTROUTING_API_KEY": "test-key"}):
            result = get_road_distance_matrix([
                (16.8, 96.1), (40.7, -74.0), (float("nan"), 96.0)
            ])
        self.assertFalse(result["available"])
        self.assertEqual(result["matrix"], {})


if __name__ == "__main__":
    unittest.main()
