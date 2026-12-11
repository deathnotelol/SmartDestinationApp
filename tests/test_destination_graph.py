"""Regression tests for the exploratory destination graph builder."""
import unittest

import numpy as np
import pandas as pd

from ai_model.build_destination_graph import build_destination_graph


class DestinationGraphTests(unittest.TestCase):
    def setUp(self):
        self.ids = ["A", "B", "C", "D"]
        self.destinations = pd.DataFrame({
            "destination_id": self.ids,
            "destination_name": ["Alpha", "Beta", "Gamma", "Delta"],
            "state_region": ["Yangon", "Yangon", "Mandalay", "Mandalay"],
            "town_or_area": ["Town 1", "Town 1", "Town 2", "Town 3"],
            "category": ["Culture", "Culture", "Nature", "Nature"],
            "latitude": [16.8, 16.81, 21.9, 21.91],
            "longitude": [96.1, 96.11, 96.0, 96.01],
        })
        self.embeddings = np.array([
            [1.0, 0.0], [0.99, 0.01], [0.0, 1.0], [0.01, 0.99],
        ], dtype=np.float32)
        self.id_frame = pd.DataFrame({"destination_id": self.ids})

    def test_builds_symmetric_edges_and_reports_coverage(self):
        edges, report = build_destination_graph(
            self.destinations, self.embeddings, self.id_frame, neighbors_per_node=1
        )
        self.assertGreater(len(edges), 0)
        self.assertEqual(report["total_destinations"], 4)
        self.assertEqual(report["total_undirected_edges"], len(edges))
        self.assertEqual(report["isolated_destinations"], 0)
        self.assertTrue((edges["source_destination_id"] < edges["target_destination_id"]).all())

    def test_same_locality_and_category_are_explicit_edge_features(self):
        edges, _ = build_destination_graph(
            self.destinations, self.embeddings, self.id_frame, neighbors_per_node=2
        )
        local_pair = edges[
            (edges["source_destination_id"] == "A")
            & (edges["target_destination_id"] == "B")
        ]
        self.assertEqual(len(local_pair), 1)
        self.assertTrue(bool(local_pair.iloc[0]["same_locality"]))
        self.assertTrue(bool(local_pair.iloc[0]["same_category"]))

    def test_rejects_embedding_id_order_mismatch(self):
        wrong_ids = pd.DataFrame({"destination_id": ["B", "A", "C", "D"]})
        with self.assertRaises(ValueError):
            build_destination_graph(
                self.destinations, self.embeddings, wrong_ids, neighbors_per_node=1
            )

    def test_rejects_invalid_coordinates(self):
        broken = self.destinations.copy()
        broken.loc[0, "latitude"] = 0
        with self.assertRaises(ValueError):
            build_destination_graph(
                broken, self.embeddings, self.id_frame, neighbors_per_node=1
            )


if __name__ == "__main__":
    unittest.main()
