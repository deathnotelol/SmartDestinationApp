"""On-demand Autoencoder embeddings for admin-created destinations.

The original preprocessor and Autoencoder are inference-only here. New rows are
transformed with the fitted vocabulary/scaler and encoded into the same latent
space; neither artifact is refitted or overwritten.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Dict, Iterable, Optional

import numpy as np
import pandas as pd

from src.preprocessing import (
    _build_feature_frame,
    load_saved_preprocessor,
    transform_new_destinations,
)

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "destination_autoencoder.pth"
CACHE_PATH = ROOT / "data" / "processed" / "runtime_destination_embeddings.npz"
BATCH_SIZE = 16
_CACHE_LOCK = threading.Lock()


def _destination_ids(frame: pd.DataFrame) -> pd.Series:
    """Return stable public IDs for database rows, including custom records."""
    if "source_destination_id" in frame.columns:
        values = frame["source_destination_id"].fillna("").astype(str).str.strip()
    elif "destination_id" in frame.columns:
        values = frame["destination_id"].fillna("").astype(str).str.strip()
    else:
        values = pd.Series("", index=frame.index, dtype="object")
    if "id" in frame.columns:
        fallback = "CUSTOM-" + frame["id"].astype(str)
        values = values.where(values.ne(""), fallback)
    return values


def _load_cache(path: Path) -> tuple[dict[str, str], dict[str, np.ndarray]]:
    if not path.exists():
        return {}, {}
    try:
        with np.load(path, allow_pickle=False) as stored:
            ids = stored["destination_ids"].astype(str).tolist()
            fingerprints = stored["fingerprints"].astype(str).tolist()
            vectors = np.asarray(stored["embeddings"], dtype=np.float32)
        if (
            vectors.ndim != 2
            or len(ids) != len(fingerprints)
            or len(ids) != len(vectors)
            or not np.isfinite(vectors).all()
            or len(set(ids)) != len(ids)
        ):
            return {}, {}
        return (
            dict(zip(ids, fingerprints)),
            {destination_id: vectors[i] for i, destination_id in enumerate(ids)},
        )
    except Exception as exc:
        print(f"Runtime embedding cache ignored: {exc}", flush=True)
        return {}, {}


def _save_cache(
    path: Path,
    fingerprints: dict[str, str],
    vectors: dict[str, np.ndarray],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ids = sorted(set(fingerprints) & set(vectors))
    if not ids:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        return
    matrix = np.vstack([vectors[item] for item in ids]).astype(np.float32)
    temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
    with open(temporary, "wb") as handle:
        np.savez_compressed(
            handle,
            destination_ids=np.asarray(ids, dtype=str),
            fingerprints=np.asarray([fingerprints[item] for item in ids], dtype=str),
            embeddings=matrix,
        )
    os.replace(temporary, path)


def _encode_features(features, model_path: Path = MODEL_PATH) -> np.ndarray:
    """Encode sparse feature rows with the saved PyTorch Autoencoder."""
    try:
        import torch
        import torch.nn as nn
        import torch.nn.functional as F
    except ImportError as exc:
        raise RuntimeError(
            "PyTorch is not installed; new destinations will use TF-IDF fallback."
        ) from exc
    try:
        checkpoint = torch.load(
            model_path, map_location="cpu", weights_only=True
        )
    except TypeError:
        checkpoint = torch.load(model_path, map_location="cpu")

    input_dim = int(checkpoint["input_dim"])
    hidden_dim = int(checkpoint["hidden_dim"])
    latent_dim = int(checkpoint["latent_dim"])
    if features.shape[1] != input_dim:
        raise ValueError(
            f"Frozen preprocessor returned {features.shape[1]} features; "
            f"the saved Autoencoder expects {input_dim}. Retrain both artifacts "
            "together before using this model."
        )

    class DestinationAutoencoder(nn.Module):
        def __init__(self):
            super().__init__()
            self.encoder = nn.Sequential(
                nn.Linear(input_dim, hidden_dim),
                nn.ReLU(),
                nn.Linear(hidden_dim, latent_dim),
            )
            self.decoder = nn.Sequential(
                nn.Linear(latent_dim, hidden_dim),
                nn.ReLU(),
                nn.Linear(hidden_dim, input_dim),
            )

        def encode(self, values):
            return self.encoder(values)

    model = DestinationAutoencoder()
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()
    batches = []
    with torch.no_grad():
        for start in range(0, features.shape[0], BATCH_SIZE):
            dense = features[start:start + BATCH_SIZE].toarray().astype(np.float32)
            tensor = torch.from_numpy(dense)
            encoded = F.normalize(model.encode(tensor), p=2, dim=1)
            batches.append(encoded.cpu().numpy())
    if not batches:
        return np.empty((0, latent_dim), dtype=np.float32)
    result = np.vstack(batches).astype(np.float32)
    if not np.isfinite(result).all():
        raise ValueError("Runtime Autoencoder produced NaN or infinite values.")
    return result


def build_runtime_embedding_map(
    destinations: Optional[pd.DataFrame],
    base_destination_ids: Optional[Iterable[str]] = None,
    cache_path: Optional[Path] = None,
) -> Dict[str, np.ndarray]:
    """Return current custom-destination vectors in the trained latent space.

    Only IDs absent from the committed training embedding matrix are handled
    here. Per-row feature fingerprints refresh changed custom records and
    deleted custom records disappear from the runtime cache.
    """
    if destinations is None or destinations.empty:
        return {}
    frame = destinations.copy().reset_index(drop=True)
    ids = _destination_ids(frame)
    valid = ids.ne("")
    frame = frame.loc[valid].reset_index(drop=True)
    ids = ids.loc[valid].reset_index(drop=True)
    base_ids = {str(value).strip() for value in (base_destination_ids or [])}
    custom_mask = ~ids.isin(base_ids)
    if not custom_mask.any():
        return {}

    custom_frame = frame.loc[custom_mask].reset_index(drop=True)
    custom_ids = ids.loc[custom_mask].reset_index(drop=True)
    feature_frame = _build_feature_frame(custom_frame)
    row_fingerprints = pd.util.hash_pandas_object(
        feature_frame, index=False
    ).astype(str).tolist()
    current_fingerprints = dict(zip(custom_ids.tolist(), row_fingerprints))
    active_ids = set(current_fingerprints)
    path = Path(cache_path) if cache_path else CACHE_PATH

    with _CACHE_LOCK:
        cached_fingerprints, cached_vectors = _load_cache(path)
        cached_fingerprints = {
            key: value for key, value in cached_fingerprints.items()
            if key in active_ids
        }
        cached_vectors = {
            key: value for key, value in cached_vectors.items()
            if key in active_ids
        }
        missing_rows = [
            index for index, destination_id in enumerate(custom_ids)
            if (
                destination_id not in cached_vectors
                or cached_fingerprints.get(destination_id) != row_fingerprints[index]
            )
        ]
        for index in missing_rows:
            destination_id = custom_ids.iloc[index]
            cached_vectors.pop(destination_id, None)
            cached_fingerprints.pop(destination_id, None)

        if missing_rows:
            pending = custom_frame.iloc[missing_rows].reset_index(drop=True)
            pending_ids = custom_ids.iloc[missing_rows].reset_index(drop=True)
            try:
                preprocessor = load_saved_preprocessor()
                features = transform_new_destinations(
                    pending, preprocessor=preprocessor
                )
                encoded = _encode_features(features)
                if encoded.shape[0] != len(pending_ids):
                    raise ValueError(
                        "Runtime embedding count does not match new destinations."
                    )
                for index, destination_id in enumerate(pending_ids):
                    cached_vectors[str(destination_id)] = encoded[index]
                    cached_fingerprints[str(destination_id)] = row_fingerprints[
                        missing_rows[index]
                    ]
            except Exception as exc:
                print(f"Could not encode new destination rows: {exc}", flush=True)

        _save_cache(path, cached_fingerprints, cached_vectors)
        return {
            destination_id: vector.copy()
            for destination_id, vector in cached_vectors.items()
            if destination_id in active_ids
        }
