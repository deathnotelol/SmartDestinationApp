# Smart Destination & Itinerary Recommender — AI Engineering Level 1

## Project objective
Recommend Myanmar destinations from a structured catalogue, explain why they fit a query, and build an illustrative budget-aware itinerary. This is an educational prototype, not a live booking or navigation service.

## AI/ML concepts demonstrated
1. **Data preprocessing** — numeric imputation/scaling, categorical one-hot encoding, text normalization and TF-IDF vectorization.
2. **Information retrieval** — TF-IDF weighted text vectors and cosine similarity for query-to-destination relevance.
3. **Neural networks / representation learning** — a PyTorch autoencoder compresses sparse destination features into 128-dimensional latent embeddings; reconstruction loss is used for training and validation.
4. **Unsupervised clustering** — K-Means groups normalized autoencoder embeddings; candidate K values are compared with cosine silhouette scores, and cluster profiles summarize region/category composition. Cluster IDs are exploratory, not human-labelled travel themes.
5. **Hybrid recommendation** — lexical relevance, optional multilingual SentenceTransformer semantic similarity, autoencoder embeddings for destination-to-destination similarity, and transparent metadata/intent boosts.
6. **Ranking and evaluation** — top-K ordering, diversity controls, strict city-scope checks, catalogue audits, embedding integrity checks and clustering silhouette reports.
7. **Route optimization** — a bounded exhaustive permutation search orders up to five selected stops under daily time, distance, intercity-transfer and budget constraints. This is combinatorial optimization, not a neural network.
8. **Explainable landmark prior** — a small rule-based reranking boost for 14 pilot-linked landmark candidates. The levels are curated demo priors, not verified national rankings or learned labels.
9. **Hybrid OSM routing** — an optional JustRouting matrix provider can supply Myanmar road distances/times when a project-owned free API key is configured; coordinate estimates remain the fallback.
10. **API engineering** — FastAPI exposes the existing Python recommendation pipeline to a React client.

## Important model boundaries
- The autoencoder is an unsupervised representation-learning component. It does not learn human preference labels or predict a probability that a traveller will like a destination.
- Current user_preference_label and visited_label fields are not used as model targets.
- Similarity/ranking scores are relative ranking signals, not calibrated probabilities.
- Destination graph edge weights combine embedding similarity, straight-line proximity, locality and category as heuristic signals; they are not probabilities or road-network links.
- The graph builder only connects candidate pairs within its configured straight-line geographic radius (300 km by default); a destination with no nearby candidate remains isolated rather than receiving a distant edge.
- CI compares graph neighbors with the existing embedding top-k baseline in `scripts/audit_destination_graph_quality.py`. The current artifact showed limited overlap, so graph reranking remains disabled/offline; similarity overlap is diagnostic and not a real-user relevance metric.
- K-Means cluster IDs are arbitrary. Silhouette score is an internal geometric measure, not proof that clusters match traveller intent or tourism categories.
- Landmark boosts are an explainable presentation heuristic from the separate pilot catalogue. Rows remain candidate_pending_verification and must not be described as independently verified or as a trained ranking model.
- Semantic search is optional and must fall back cleanly to TF-IDF when unavailable.
- Itinerary distances, durations and MMK amounts are illustrative estimates unless a returned leg is explicitly labelled as OSM road-network data. OSM routing is not live traffic or public-transport schedule data.
- The visit-order optimizer only optimizes the order of the already selected stops; it does not prove a globally optimal nationwide itinerary.
- Coordinates can represent approximate township/locality centres rather than attraction entrances.

## Runtime architecture
React (Vite) -> FastAPI -> existing Python AI modules -> SQLite destination catalogue + generated model artifacts.

## Local run
Terminal 1 (repository root):
```bash
python -m pip install -r backend/requirements.txt
python src/import_dataset.py
uvicorn backend.main:app --reload --port 8000
```

Terminal 2:
```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Open http://localhost:5173. API documentation is at http://localhost:8000/docs.

## Model training workflow
```bash
python src/preprocessing.py
python ai_model/train.py
python ai_model/predict.py
python ai_model/evaluate.py --top_k 5
python ai_model/cluster_destinations.py
```
GitHub Actions installs CPU PyTorch separately and rebuilds generated artifacts.

## Geographic policy
Strict City Match is applied before ranking when a supported city/area is named. Nearby areas are excluded unless explicitly requested. Unknown township/PCode values remain blank/pending instead of being guessed.

## Data provenance
The pilot administrative reference uses MIMU PCode Release 9.7 as the source to cross-check. Internal geo_id values are project keys, not official PCodes. Tourism search areas are project-level search scopes, not official boundary polygons. Bagan's UNESCO World Heritage property and buffer zone are not interchangeable with the broader tourism area.

### GitHub Codespaces note

When running in Codespaces, start the API with `uvicorn backend.main:app --host 0.0.0.0 --reload --port 8000`. In the Codespaces Ports tab, copy the forwarded port 8000 URL into frontend/.env as VITE_API_BASE_URL. Set SMARTDESTINATION_CORS_ORIGINS to the forwarded port 5173 URL before starting the API, because the default CORS list is for localhost development. Start the React dev server with `npm run dev` and make sure port 5173 is forwarded.
