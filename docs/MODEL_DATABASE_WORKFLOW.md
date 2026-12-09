# Model and Database Workflow

This document describes how the current SmartDestinationApp code connects the CSV dataset, SQLite database, Autoencoder, TF-IDF recommender, and itinerary planner.

## 1. The two data paths

The enriched CSV is the dataset source of truth. The app uses it through two separate paths.

### A. CSV to SQLite to Streamlit

```text
data/myanmar_1000_tourist_destinations_enriched.csv
                  |
                  | python src/import_dataset.py
                  v
       database/travel_project.db
          destinations table
                  |
                  | get_all_destinations()
                  v
               app.py
```

- `src/import_dataset.py` reads the CSV and inserts/updates records using `source_destination_id` as the unique key.
- It uses SQLite UPSERT, so importing the same CSV again updates existing records rather than creating duplicate rows.
- `src/database.py:get_all_destinations()` calls `init_db()` and reads SQLite. `init_db()` creates/migrates the schema and seeds illustrative cost estimates; it does **not** import the CSV.
- `app.py` loads destinations from SQLite. Therefore, changing the CSV on GitHub does not by itself update the database used by a running app.
- After importing, restart/reload the Streamlit process. The app caches destination data for 60 seconds.

### B. CSV to features to Autoencoder embeddings

```text
CSV dataset
   |
   | python src/preprocessing.py
   v
data/processed/destination_features.npz
data/processed/destination_ids.csv
models/destination_preprocessor.joblib
   |
   | python ai_model/train.py
   v
models/destination_autoencoder.pth
   |
   | python ai_model/predict.py
   v
data/processed/destination_embeddings.npy
```

- `src/preprocessing.py` converts numeric fields (including latitude/longitude), categorical fields, and combined descriptive text into model-ready features.
- `ai_model/train.py` trains an unsupervised Autoencoder to reconstruct those feature vectors. The current script uses a 128-dimensional latent representation, a 512-unit hidden layer, 100 epochs, and an 80/20 train/validation split.
- `ai_model/predict.py` runs the trained encoder over all destinations and saves one normalized embedding per destination.
- `data/processed/destination_ids.csv` preserves the row-to-`destination_id` mapping. Its row order must match the embedding matrix.
- `src/recommender.py` loads the embedding file and ID file and maps each embedding to its source destination ID.

## 2. How recommendation works at runtime

`rank_destinations()` loads destination rows from SQLite (or accepts a DataFrame passed by the app).

For a destination-to-destination query, it:
1. Resolves the input destination name/alias to its `source_destination_id`.
2. Builds a weighted text corpus from category, attraction type, landscape, activities, region, budget, season, name, and description.
3. Calculates TF-IDF cosine similarity.
4. If a matching Autoencoder embedding exists, calculates embedding cosine similarity and combines the two:
   - Autoencoder: 65%
   - TF-IDF: 35%
5. Adds metadata/filter/rating bonuses and sorts candidates by the resulting match score.

If the embedding files are absent, invalid, or the query does not resolve to a destination ID, the recommender falls back to TF-IDF and metadata scoring. The model is not trained automatically when a user opens the app.

## 3. How itinerary planning works

The itinerary planner first receives AI-ranked candidates. It then uses destination metadata from the database, including:
- latitude and longitude,
- recommended visit duration,
- estimated accommodation, food, entrance, local transport, and other costs,
- origin, selected region/category/budget, and number of days.

It filters candidates without usable coordinates, applies the planner's budget and day constraints, and selects/orders a small set of destinations. The current distance estimate is based on straight-line geographic distance with a road-distance multiplier; it is not a live road-network route, transport timetable, or traffic prediction. Cost figures are illustrative estimates, not live market prices.

## 4. What to do after changing the CSV

For the current coordinate correction and future changes to model input fields, refresh both runtime data paths:

```bash
# 1. Update SQLite from the revised CSV (creates/updates records by source ID)
python src/import_dataset.py

# 2. Rebuild model-ready features and the fitted preprocessing artifact
python src/preprocessing.py

# 3. Retrain the Autoencoder
python ai_model/train.py

# 4. Regenerate the destination embeddings used by the recommender
python ai_model/predict.py

# 5. Check the embedding recommendations/evaluation
python ai_model/evaluate.py
```

The training and prediction scripts require PyTorch (`torch`). Install it in the training environment if it is not already available. The Streamlit app does not retrain the model on startup.

After these commands, restart Streamlit so the app reloads the refreshed SQLite data and embedding files. For deployment, ensure the refreshed database and model artifacts are included or generated in the deployment environment; do not assume a GitHub CSV edit automatically updates the deployed app's local SQLite file or model files.

## 5. Coordinate correction caveat

The 165 coordinate changes documented in `GEOGRAPHIC_AUDIT.md` use township/locality-center proxies, not attraction entrance coordinates. The latitude/longitude fields are model inputs, so rebuilding preprocessing, training, and embeddings is appropriate; however, the model will learn the approximate area-level coordinates as features. It does not turn those proxy points into verified attraction locations.

## 6. React and FastAPI application path

The new web client uses a separate API layer without duplicating the AI logic:

```text
React + Vite (frontend/)
        |
        | HTTP / JSON
        v
FastAPI (backend/main.py)
        |
        +--> src/ai_assistant.py
        +--> src/recommender.py
        +--> src/itinerary.py
        +--> src/database.py
```

The API exposes health, model information, destination search, recommendations, chat and itinerary endpoints. The React client uses Leaflet with OpenStreetMap tiles for the map. The original Streamlit app remains available as a legacy/demo interface while the React client is brought up and tested.
