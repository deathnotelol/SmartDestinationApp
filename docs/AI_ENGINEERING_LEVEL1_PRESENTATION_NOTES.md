# AI Engineering Level 1 — Presentation Notes

## Project
**Smart Destination & Itinerary Recommender**

An AI-assisted travel discovery prototype for Myanmar. It retrieves relevant destinations from a 1,007-record catalogue, applies geographic scope and transparent ranking rules, and creates illustrative itineraries.

## Six-step presentation story

### 1. Dataset
- Source file: data/myanmar_1000_tourist_destinations_enriched.csv
- Current records: 1,007 destinations.
- Structured fields include destination identity, state/region, town/area, category, attraction type, popularity, budget, season, activities, visitor fit, planning information, ratings and coordinates.
- Separate pilot reference tables hold geographic units, aliases, relationships, tourism areas and landmark candidates.
- Administrative coverage counts are based on MIMU PCode Release 9.7. Internal geo_id values are project keys; exact township-level official PCodes remain pending row-level workbook extraction and are not guessed.
- Important caveat: some descriptive and cost fields are illustrative or rule-enriched; coordinates can be township/locality-centre proxies.

### 2. Python environment and libraries
- Python 3.11
- pandas: tabular dataset loading and transformation
- NumPy / SciPy: numerical arrays and sparse feature matrices
- scikit-learn: preprocessing, TF-IDF, cosine similarity and evaluation utilities
- PyTorch: neural-network autoencoder training and embedding generation
- FastAPI / Uvicorn: HTTP backend API
- React / Vite: interactive frontend
- Leaflet / OpenStreetMap: destination map without a Google Maps API key

### 3. Preprocessing
Latest model build:
- 1,007 destination rows
- 3,203 model input features
- 5 numeric columns
- 14 categorical columns
- 15 text columns
- Numeric data is imputed/scaled, categorical data is one-hot encoded, and descriptive fields are combined into text features.
- The feature matrix is stored sparsely to reduce memory use.
- Destination IDs are saved separately to preserve the row-to-destination mapping.

### 4. Neural-network training
The project uses an **unsupervised Autoencoder** for representation learning.

Architecture:
- Input: 3,203 features
- Encoder hidden layer: 512 units
- Latent embedding: 128 dimensions
- Decoder hidden layer: 512 units
- Output: reconstructed 3,203 features

Training configuration:
- Train / validation split: 805 / 202 rows (80 / 20)
- Epochs: 100
- Optimizer: Adam
- Learning rate: 0.001
- Loss: Mean Squared Error (MSE)
- Best validation reconstruction loss from the latest run: 0.0002752

The model learns compressed destination feature representations. It is not a supervised model trained on user ratings or personal preference labels.

### 5. Testing and evaluation
Latest automated checks:
- Dataset validation: 1,007 records passed.
- SQLite import and record verification: passed.
- Strict City Match audit: 10 / 10 test queries passed.
- API integration smoke test: health, model-info, recommendations, landmark reranking, chat and itinerary passed.
- React production build: passed.
- Geographic pilot mapping: 114 / 1,007 records matched one of the five pilot scopes by exact area alias and state/region check; 893 remain outside the pilot mapping or unmatched, with 0 region/area mismatches.
- Landmark catalogue mapping: 14 / 15 pilot candidates linked to a unique destination ID; one candidate (Maravijaya Buddha) is not currently in the destination catalogue.

Latest embedding consistency evaluation:
- Embedding matrix: 1,007 × 128
- NaN values: 0
- Infinite values: 0
- Average similarity in the evaluation sample: 0.8433
- Category match rate: 92.17%
- Region match rate: 84.71%

**Evaluation limitation:** these similarity and metadata consistency checks do not prove personalized recommendation quality. Human relevance labels and user feedback are future evaluation data.

### 6. Prediction and application
- Destination-to-destination recommendations combine Autoencoder similarity (65%) and TF-IDF similarity (35%) when a matching embedding exists.
- Free-form queries use multilingual SentenceTransformer similarity (70%) plus TF-IDF (30%) only when optional semantic search is enabled and available; otherwise the system falls back to TF-IDF.
- Metadata filters and intent-aware ranking adjust category, region, budget, season and family suitability.
- A small explainable landmark prior helps famous-place queries. It is a curated presentation heuristic, not a learned ranking model; catalogue entries remain marked as candidate pending independent verification.
- FastAPI serves the Python recommendation logic to React.
- The itinerary planner uses candidate ranking, coordinates, duration and illustrative cost estimates. It does not use live traffic, transport timetables or route-provider APIs.

## Demo sequence
1. Search: “မန္တလေးက နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ”
2. Show top-5 recommendations and explain strict city matching.
3. Ask the AI Assistant about a destination.
4. Generate a 2–3 day itinerary with an origin and budget.
5. Show the map and explain approximate coordinate limitations.
6. Open /docs on FastAPI to demonstrate API endpoints.

## Claims to avoid
- Do not say the autoencoder predicts whether a user will like a place.
- Do not present similarity scores as probabilities.
- Do not claim every destination description, cost or coordinate is independently verified.
- Do not call the landmark candidate list an official ranking.
- Do not claim the itinerary is a live road route or booking plan.

## Course-topic alignment

This project demonstrates the AI Engineering topics that naturally fit a recommender: Python data engineering, feature engineering, information retrieval, cosine similarity, representation learning, neural networks, deep learning, model evaluation and API deployment. OCR and face recognition are not forced into the travel-recommender workflow because they do not solve a core project requirement; adding unrelated models would weaken rather than improve the project explanation.
