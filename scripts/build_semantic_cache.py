"""Build a reusable multilingual semantic embedding cache for the destination catalogue.

Run once after updating the destination database:
    python scripts/build_semantic_cache.py

The generated NPZ is intentionally stored under data/processed so it can be
committed with the project and reused by Streamlit without a cold 1,000-row
embedding pass on the first user query.
"""
import os
import sys
import time

import numpy as np

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src.database import get_all_destinations
from src.recommender import (
    SEMANTIC_CACHE_PATH,
    _load_semantic_model,
    _semantic_corpus_fingerprint,
    _semantic_model_name,
    build_combined_text,
)


def main() -> None:
    started = time.perf_counter()
    df = get_all_destinations()
    if df is None or df.empty:
        raise SystemExit("No destination records found in the database.")

    corpus = tuple(build_combined_text(df.reset_index(drop=True)).fillna("").astype(str))
    model = _load_semantic_model()
    if model is None:
        raise SystemExit(
            "Semantic model is unavailable. Install requirements-semantic.txt "
            "and check SMARTDESTINATION_SEMANTIC_SEARCH."
        )

    print(f"Encoding {len(corpus)} destinations with {_semantic_model_name()}...")
    vectors = model.encode(
        list(corpus),
        batch_size=32,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    vectors = np.asarray(vectors, dtype=np.float32)
    if vectors.ndim != 2 or vectors.shape[0] != len(corpus):
        raise SystemExit(f"Unexpected embedding shape: {vectors.shape}")
    if not np.isfinite(vectors).all():
        raise SystemExit("Generated embeddings contain NaN or Inf.")

    os.makedirs(os.path.dirname(SEMANTIC_CACHE_PATH), exist_ok=True)
    temporary_path = SEMANTIC_CACHE_PATH + ".tmp"
    with open(temporary_path, "wb") as cache_file:
        np.savez_compressed(
            cache_file,
            corpus_fingerprint=np.asarray(_semantic_corpus_fingerprint(corpus)),
            model_name=np.asarray(_semantic_model_name()),
            embeddings=vectors,
        )
    os.replace(temporary_path, SEMANTIC_CACHE_PATH)

    size_mb = os.path.getsize(SEMANTIC_CACHE_PATH) / (1024 * 1024)
    print("SEMANTIC CACHE CREATED")
    print(f"Destinations: {len(corpus)}")
    print(f"Embedding shape: {vectors.shape}")
    print(f"File: {SEMANTIC_CACHE_PATH}")
    print(f"Size: {size_mb:.2f} MB")
    print(f"Elapsed: {time.perf_counter() - started:.2f}s")


if __name__ == "__main__":
    main()
