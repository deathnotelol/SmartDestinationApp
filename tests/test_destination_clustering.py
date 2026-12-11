"""Offline tests for unsupervised destination clustering."""

import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from ai_model.cluster_destinations import build_cluster_outputs, select_best_clustering


class DestinationClusteringTests(unittest.TestCase):
    def test_selects_separated_embedding_groups(self):
        rng = np.random.default_rng(42)
        centers = np.eye(3, dtype=np.float32)
        embeddings = np.vstack([
            center + rng.normal(0, 0.01, size=(10, 3)).astype(np.float32)
            for center in centers
        ])
        labels, scores, selected_k = select_best_clustering(
            embeddings, k_values=[2, 3, 4], random_state=42
        )
        self.assertEqual(selected_k, 3)
        self.assertEqual(len(set(labels.tolist())), 3)
        self.assertGreater(scores["3"], scores["2"])

    def test_prefers_smaller_k_when_silhouette_scores_are_near_tied(self):
        embeddings = np.array([[1.0, 0.1]] * 10, dtype=np.float32)
        labels_k2 = np.array([0] * 5 + [1] * 5)
        labels_k3 = np.array([0] * 4 + [1] * 3 + [2] * 3)
        with patch(
            "ai_model.cluster_destinations.KMeans"
        ) as kmeans, unittest.mock.patch(
            "ai_model.cluster_destinations.silhouette_score",
            side_effect=[0.229, 0.230],
        ):
            kmeans.return_value.fit_predict.side_effect = [labels_k2, labels_k3]
            labels, scores, selected_k = select_best_clustering(
                embeddings, k_values=[2, 3], random_state=42
            )
        self.assertEqual(selected_k, 2)
        self.assertEqual(scores, {"2": 0.229, "3": 0.230})
        self.assertEqual(len(set(labels.tolist())), 2)

    def test_builds_cluster_assignments_and_profiles(self):
        embeddings = np.vstack([
            np.tile([1.0, 0.0], (5, 1)),
            np.tile([0.0, 1.0], (5, 1)),
        ]).astype(np.float32)
        ids = [f"MM{i:03d}" for i in range(10)]
        destinations = pd.DataFrame({
            "destination_id": ids,
            "destination_name": [f"Place {i}" for i in range(10)],
            "state_region": ["Yangon Region"] * 5 + ["Mandalay Region"] * 5,
            "category": ["Culture"] * 5 + ["Nature"] * 5,
        })
        id_frame = pd.DataFrame({"destination_id": ids})
        clustered, report = build_cluster_outputs(
            destinations, embeddings, id_frame, k_values=[2], random_state=42
        )
        self.assertEqual(len(clustered), 10)
        self.assertEqual(report["selected_k"], 2)
        self.assertEqual(sum(item["destination_count"] for item in report["clusters"]), 10)
        self.assertIn("cluster_id", clustered.columns)

    def test_rejects_mismatched_destination_order(self):
        embeddings = np.array([[1.0, 0.0], [0.0, 1.0], [0.9, 0.1]], dtype=np.float32)
        destinations = pd.DataFrame({
            "destination_id": ["A", "B", "C"],
            "destination_name": ["A", "B", "C"],
        })
        id_frame = pd.DataFrame({"destination_id": ["B", "A", "C"]})
        with self.assertRaises(ValueError):
            build_cluster_outputs(destinations, embeddings, id_frame, k_values=[2])


if __name__ == "__main__":
    unittest.main()
