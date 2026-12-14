import numpy as np
import pandas as pd
from scipy import sparse

from src import runtime_embeddings


def _catalogue_row(destination_id="CUSTOM-1008", description="Ancient pagoda"):
    return {
        "id": 1008,
        "source_destination_id": destination_id,
        "destination_name": "New Pagoda",
        "name": "New Pagoda",
        "state_region": "Naypyidaw",
        "region": "Naypyidaw",
        "category": "Religious",
        "description": description,
        "latitude": 19.7,
        "longitude": 96.1,
    }


def test_new_destination_uses_frozen_transform_and_is_cached(tmp_path, monkeypatch):
    calls = {"transform": 0, "encode": 0}

    class FakePreprocessor:
        pass

    monkeypatch.setattr(runtime_embeddings, "load_saved_preprocessor", lambda: FakePreprocessor())

    def fake_transform(frame, preprocessor=None):
        calls["transform"] += 1
        assert isinstance(preprocessor, FakePreprocessor)
        return sparse.csr_matrix([[float(len(frame)), 2.0]])

    def fake_encode(features, model_path=runtime_embeddings.ENCODER_WEIGHTS_PATH):
        calls["encode"] += 1
        return np.asarray([[0.6, 0.8]], dtype=np.float32)

    monkeypatch.setattr(runtime_embeddings, "transform_new_destinations", fake_transform)
    monkeypatch.setattr(runtime_embeddings, "_encode_features", fake_encode)
    catalogue = pd.DataFrame([_catalogue_row()])
    cache = tmp_path / "runtime_embeddings.npz"

    first = runtime_embeddings.build_runtime_embedding_map(
        catalogue, base_destination_ids={"MM001"}, cache_path=cache
    )
    second = runtime_embeddings.build_runtime_embedding_map(
        catalogue, base_destination_ids={"MM001"}, cache_path=cache
    )

    assert list(first) == ["CUSTOM-1008"]
    np.testing.assert_allclose(first["CUSTOM-1008"], [0.6, 0.8])
    np.testing.assert_allclose(second["CUSTOM-1008"], [0.6, 0.8])
    assert calls == {"transform": 1, "encode": 1}


def test_changed_custom_destination_is_reembedded(tmp_path, monkeypatch):
    calls = {"transform": 0, "encode": 0}
    monkeypatch.setattr(runtime_embeddings, "load_saved_preprocessor", lambda: object())

    def fake_transform(frame, preprocessor=None):
        calls["transform"] += 1
        return sparse.csr_matrix([[1.0, 2.0]])

    def fake_encode(features, model_path=runtime_embeddings.ENCODER_WEIGHTS_PATH):
        calls["encode"] += 1
        return np.asarray([[0.0, 1.0]], dtype=np.float32)

    monkeypatch.setattr(runtime_embeddings, "transform_new_destinations", fake_transform)
    monkeypatch.setattr(runtime_embeddings, "_encode_features", fake_encode)
    cache = tmp_path / "runtime_embeddings.npz"
    original = pd.DataFrame([_catalogue_row(description="Old description")])
    updated = pd.DataFrame([_catalogue_row(description="Updated description")])

    runtime_embeddings.build_runtime_embedding_map(original, {"MM001"}, cache)
    result = runtime_embeddings.build_runtime_embedding_map(updated, {"MM001"}, cache)

    assert calls == {"transform": 2, "encode": 2}
    np.testing.assert_allclose(result["CUSTOM-1008"], [0.0, 1.0])


def test_seeded_destination_embeddings_are_not_recomputed(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("seeded destination should use its trained embedding")

    monkeypatch.setattr(runtime_embeddings, "load_saved_preprocessor", fail)
    monkeypatch.setattr(runtime_embeddings, "transform_new_destinations", fail)
    catalogue = pd.DataFrame([_catalogue_row(destination_id="MM001")])

    result = runtime_embeddings.build_runtime_embedding_map(
        catalogue, base_destination_ids={"MM001"},
        cache_path=tmp_path / "runtime_embeddings.npz",
    )
    assert result == {}


def test_numpy_encoder_matches_expected_relu_and_l2_normalization(tmp_path):
    weights_path = tmp_path / "encoder_weights.npz"
    np.savez_compressed(
        weights_path,
        encoder_0_weight=np.asarray([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32),
        encoder_0_bias=np.zeros(2, dtype=np.float32),
        encoder_2_weight=np.asarray([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32),
        encoder_2_bias=np.zeros(2, dtype=np.float32),
    )
    features = sparse.csr_matrix([[1.0, 2.0], [1.0, -2.0]])

    result = runtime_embeddings._encode_features(features, weights_path)

    np.testing.assert_allclose(result[0], [1.0 / np.sqrt(5.0), 2.0 / np.sqrt(5.0)], rtol=1e-6)
    np.testing.assert_allclose(result[1], [1.0, 0.0], atol=1e-6)
