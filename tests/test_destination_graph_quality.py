import pandas as pd
import pytest

from scripts.audit_destination_graph_quality import audit_graph_quality


def test_graph_audit_compares_graph_neighbors_with_baseline():
    edges = pd.DataFrame([
        {"source_destination_id": "A", "target_destination_id": "B", "edge_weight": .9,
         "embedding_similarity": .8, "geographic_distance_km": 2.0, "same_locality": True,
         "same_category": True},
        {"source_destination_id": "B", "target_destination_id": "C", "edge_weight": .7,
         "embedding_similarity": .6, "geographic_distance_km": 5.0, "same_locality": False,
         "same_category": False},
    ])
    baseline = pd.DataFrame([
        {"source_destination_id": "A", "recommended_destination_id": "B", "rank": 1,
         "similarity_score": .9, "same_category": True, "same_region": True},
        {"source_destination_id": "A", "recommended_destination_id": "C", "rank": 2,
         "similarity_score": .8, "same_category": True, "same_region": False},
        {"source_destination_id": "B", "recommended_destination_id": "C", "rank": 1,
         "similarity_score": .9, "same_category": False, "same_region": True},
    ])
    result = audit_graph_quality(edges, baseline, top_k=2)
    assert result["baseline_comparison"]["sources_shared_with_graph"] == 2
    assert result["baseline_comparison"]["mean_top_k_overlap_fraction"] == .75
    assert result["baseline_comparison"]["baseline_top1_present_in_graph_fraction"] == 1.0
    assert result["decision"]["online_reranking"] == "DO_NOT_ENABLE"


def test_graph_audit_rejects_missing_columns():
    with pytest.raises(ValueError, match="Graph edges missing columns"):
        audit_graph_quality(pd.DataFrame(), pd.DataFrame())
