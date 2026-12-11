# Smart Destination & Itinerary Recommender

AI Engineering Level 1 project for Myanmar travel discovery and itinerary planning.

## What the system does
- Search Myanmar destinations in English and Myanmar.
- Recommend destinations using a hybrid AI/ML pipeline.
- Enforce strict city/area matching when a city is named.
- Generate budget-aware illustrative itineraries.
- Expose the Python engine through FastAPI and a React (Vite) frontend.

## AI/ML methods
- TF-IDF text vectorization and cosine similarity for query relevance.
- PyTorch autoencoder for unsupervised destination representation learning (128-dimensional embeddings).
- Optional multilingual SentenceTransformer semantic matching.
- Hybrid metadata and intent-aware reranking with diversity controls.

The ranking score is not a probability. The autoencoder is unsupervised and is not trained on user-preference labels.

## React application features\n- Destination discovery homepage with popular destination cards and category filters.\n- Destination detail views using the existing SQLite destination catalogue and image manifest.\n- AI travel assistant panel and itinerary preferences.\n- Admin CRUD for destination records in the same SQLite database. Sign in at `/admin` with an administrator account; change the seeded demo password before any public deployment.\n\n## Quick start

### Backend
From the repository root:

```bash
python -m pip install -r backend/requirements.txt
python src/import_dataset.py
uvicorn backend.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs\n\nAdmin console access uses the signed-in account system. Open `/admin` and sign in with an administrator account; change the seeded demo password before any public deployment.

### React frontend
In another terminal:

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Open http://localhost:5173.

### Train / rebuild the ML model
```bash
python src/preprocessing.py
python ai_model/train.py
python ai_model/predict.py
python ai_model/evaluate.py --top_k 5
```

PyTorch is installed separately by the model-rebuild GitHub Actions workflow. Install it locally before running training.

## Geographic pilot
Reference CSVs for Yangon, Mandalay, Bagan, Naypyidaw and Taunggyi are in data/geography/. Internal geographic IDs are project identifiers, not official PCodes. Official PCode values remain blank until checked against the MIMU PCode Release 9.7 workbook.

Run the non-destructive mapping audit:

```bash
python scripts/audit_geographic_mapping.py
```

## Important limitations
- Some coordinates are township/locality-centre proxies, not exact attraction entrances.
- Cost, travel time and route distance are illustrative estimates, not live quotations or navigation.
- Current preference/visited fields are not model training labels.
- Nearby places are not added automatically to a named-city search.

### GitHub Codespaces note

When running in Codespaces, start the API with `uvicorn backend.main:app --host 0.0.0.0 --reload --port 8000`. In the Codespaces Ports tab, copy the forwarded port 8000 URL into frontend/.env as VITE_API_BASE_URL. Set SMARTDESTINATION_CORS_ORIGINS to the forwarded port 5173 URL before starting the API, because the default CORS list is for localhost development. Start the React dev server with `npm run dev` and make sure port 5173 is forwarded.


## Admin dashboard and destination photos

The React admin dashboard is a separate route: `/admin`. It uses the same SQLite database as the recommender.

- Initial login: `admin` / `password` (created once in the `admin_users` table).
- Change the initial password immediately from **Admin users → Change my password**.
- Passwords are stored as PBKDF2-HMAC-SHA256 hashes, not plaintext.
- Admin sessions expire after 7 days. Set `SMARTDESTINATION_SESSION_SECRET` to a long random secret in the backend environment. When it is unset locally, the backend persists a generated secret to a git-ignored file so a normal restart does not sign everyone out; deployed and multi-worker environments must set the environment variable.
- Admin users can be created, edited, disabled and deleted. Usernames must be unique; passwords must be at least 8 characters.

### Multiple destination image upload

Edit a destination and select multiple JPG, PNG or WEBP files (up to 5 MB each). The backend stores them under `data/images/` and links their URLs into the destination's `image_path` field in SQLite.

To commit uploads directly to this repository, configure these backend environment variables:
- `GITHUB_REPOSITORY=deathnotelol/SmartDestinationApp`
- `GITHUB_TOKEN` = fine-grained GitHub token with **Contents: Read and write** permission for this repository.
- `GITHUB_BRANCH=main` (optional; defaults to `main`).

Keep the token secret; never put it in frontend `.env`, source files, or commit it. Without a GitHub token the upload is saved to the backend's local `data/images/` directory only, which may be ephemeral on hosted deployments. The Admin page indicates the upload results through the API response.

### Frontend pages
- Home: `/`
- AI Assistant: full-screen three-column workspace (chat / scrollable destination results / map)
- Admin: `/admin`
- Reusable React components live in `frontend/src/components/`; page-level screens live in `frontend/src/pages/`.
