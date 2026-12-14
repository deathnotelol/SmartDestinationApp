# Runtime embeddings for admin-created destinations

Admin-created destinations are stored in SQLite and become searchable in the live
catalogue immediately. The runtime embedding path also makes them eligible for the
Autoencoder portion of destination-to-destination recommendations without
retraining the model for every CRUD operation.

## Inference workflow

1. Read the current SQLite destination catalogue.
2. Keep the committed training embedding matrix unchanged.
3. Identify custom destination IDs absent from the training ID file.
4. Transform only those rows with the already-fitted
   `models/destination_preprocessor.joblib` via
   `transform_new_destinations()`. The scaler, one-hot vocabulary and TF-IDF
   vocabulary are not refitted; unknown categories/tokens are handled by the
   saved transformer.
5. Encode the transformed rows with the NumPy-exported encoder weights at
   `models/destination_encoder_weights.npz` (exported from the same saved
   `models/destination_autoencoder.pth`) and
   L2-normalize the resulting 128-dimensional vectors.
6. Merge those vectors into the in-memory ID-to-embedding map used by the
   existing 65% Autoencoder / 35% TF-IDF comparison.
7. Cache runtime vectors in
   `data/processed/runtime_destination_embeddings.npz`, keyed by stable
   destination ID and a fingerprint of model input features. Changed custom
   records are re-encoded; deleted custom records are dropped from the cache.

The original `destination_embeddings.npy`, fitted preprocessor, trained
weights and exported encoder weights are never overwritten by this runtime path.
The production API performs encoder inference with NumPy, so PyTorch is needed
only by the model build/training workflow, not by each API worker. Admin CRUD cache invalidation
causes the catalogue/embedding map to refresh on the next recommendation request.

## Fallback and retraining

If the exported encoder weights, preprocessor, or compatible model artifacts are unavailable, the
catalogue and TF-IDF search remain available; the new record simply has no
Autoencoder score until inference becomes available. A feature-dimension mismatch
is treated as an artifact compatibility error, not silently padded or refitted.

Retrain the preprocessor and Autoencoder together only when the feature schema,
training vocabulary, or model architecture intentionally changes, or as a planned
periodic model refresh. Do not refit the preprocessor for each admin-created row.

## Operational note

The runtime cache is generated on the application host under `data/processed/`.
Keep this directory writable by the backend service account and persistent if
runtime embedding reuse across deployments/restarts is desired.
