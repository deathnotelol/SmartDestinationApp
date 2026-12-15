# SmartDestinationApp
### Smart Destination & Itinerary Recommender

An AI-assisted Myanmar travel discovery and itinerary-planning platform. The project combines a React web application, a React Native Android app, a FastAPI backend, an SQLite destination catalogue, and a hybrid machine-learning recommendation engine.

**Live web app:** https://app.moha.gov.mm  
**Repository:** https://github.com/deathnotelol/SmartDestinationApp  
**Android releases:** https://github.com/deathnotelol/SmartDestinationApp/releases

---

## Contents
- [Overview](#overview)
- [Features](#features)
- [Architecture](#architecture)
- [AI and recommendation approach](#ai-and-recommendation-approach)
- [Data and model workflow](#data-and-model-workflow)
- [Run locally](#run-locally)
- [Android app](#android-app)
- [Testing and CI](#testing-and-ci)
- [Production deployment](#production-deployment)
- [Limitations and responsible use](#limitations-and-responsible-use)
- [Documentation](#documentation)
- [မြန်မာဘာသာဖြင့် အကျဉ်းချုပ်](#မြန်မာဘာသာဖြင့်-အကျဉ်းချုပ်)

## Overview

SmartDestinationApp helps users discover places in Myanmar and plan multi-day trips. It is an AI-assisted travel information and planning project, not a booking or live-navigation service.

The project has two main user experiences:
1. **Destination discovery and AI Assistant** — search destinations, ask travel questions, and receive ranked suggestions.
2. **AI Itinerary Planner** — build a multi-day route with daily stops, transfer days, estimated travel time/distance, and an itemized budget.

The web and Android clients use the same backend services and destination catalogue.

## Features

### Web application
- Destination discovery, search, categories, and destination detail views.
- AI Assistant with conversational travel queries and destination recommendations.
- AI itinerary planning with origin, destination, return journey, duration, preferences, and budget inputs.
- Day-by-day schedules, route stopovers, estimated distance/time, and cost breakdowns.
- Supporting hotel and restaurant directory recommendations.
- User authentication, saved destinations, and personalization features.
- Admin dashboard for destination and image management.

### Android application
- Explore screen with destination search, image cards, and destination details.
- Burmese-first AI Assistant.
- AI Plan with multi-day itinerary presentation, photos, transfer-day cards, distance/time estimates, and cost breakdowns.
- Hotel and restaurant directory lookup.
- Saved destinations and account login/registration.
- Uses the same API as the web app; it does not maintain a separate destination database.

## Architecture

| Layer | Technology | Responsibility |
|---|---|---|
| Web client | React, Vite | Browser UI and interactive maps/views |
| Android client | React Native, Expo | Native mobile experience |
| API | Python, FastAPI, Uvicorn | Authentication, destination, assistant, recommendation, itinerary, admin APIs |
| Data store | SQLite | Destination catalogue, accounts and application records |
| AI / data | Python, Pandas, NumPy, scikit-learn, SciPy, PyTorch | Preprocessing, text similarity, embeddings and ranking |
| Delivery | GitHub Actions | Tests, frontend build, Android release APK and validation |
| Production web/API | Self-hosted Linux, Apache, systemd | Serve frontend and reverse-proxy API |

High-level request flow:

```text
React Web ───────┐
                 ├── FastAPI ─── SQLite catalogue / application data
React Native ────┘       │
                         ├── Destination search and AI Assistant
                         ├── Hybrid recommendation engine
                         └── Itinerary planner and supporting directory
```

Important source locations:
- `backend/main.py` — FastAPI application and API routes.
- `frontend/` — React + Vite web client.
- `mobile/` — Expo / React Native Android client.
- `src/` — destination data, preprocessing, recommendation, language mapping and itinerary logic.
- `ai_model/` — model training, prediction and evaluation scripts.
- `data/` — source catalogue, supporting data and generated processing inputs.
- `models/` — model artifacts used by the recommender.
- `scripts/` — audits, maintenance and deployment scripts.
- `database/` — local/demo SQLite database location; production data is stored separately.

## AI and recommendation approach

The recommendation pipeline uses content and destination metadata rather than a labelled dataset of real traveller preferences.

1. **Preprocessing:** destination text, categorical attributes and numeric attributes are transformed into model features.
2. **Autoencoder:** an unsupervised neural network learns a compact destination representation. The documented latent size is 128 dimensions.
3. **TF-IDF:** destination descriptions and related text are vectorized for lexical similarity.
4. **Hybrid ranking:** the current documented recommender combines Autoencoder similarity (65%) and TF-IDF similarity (35%), with additional intent, category, region, budget, season, rating, filtering and diversity logic where applicable.
5. **Fallback:** if model embeddings are unavailable or a query cannot be resolved to a catalogue destination, text/metadata ranking can still be used.

Similarity and ranking scores are relative ranking signals, **not probabilities** and not guaranteed relevance or user satisfaction scores. The Autoencoder is unsupervised; it is not trained on real user-preference labels.

The itinerary planner is a separate planning service. It uses destination candidates and catalogue attributes to construct a feasible estimated schedule; it does not claim that a route is a live navigation route.

## Data and model workflow

The main enriched catalogue is:
`data/myanmar_1000_tourist_destinations_enriched.csv`

The latest project research/run documentation records a catalogue of approximately 1,000 destinations (the documented December 2026 run contains 1,007 records). Always check the current CSV and audit output before quoting an exact live count.

Typical local data/model refresh:

```bash
# 1. Import catalogue changes into the local SQLite database
python src/import_dataset.py

# 2. Rebuild model features
python src/preprocessing.py

# 3. Train the Autoencoder (only when intentionally retraining)
python ai_model/train.py

# 4. Generate destination embeddings
python ai_model/predict.py

# 5. Evaluate model diagnostics
python ai_model/evaluate.py
```

Run these commands from the repository root and use the project's Python environment. Model training requires PyTorch; install the dependencies required by the training workflow before running it.

**Important:** updating a CSV does not automatically update an existing SQLite database or the model artifacts. Import, preprocessing and model refresh are separate steps. Do not run data-import or model-training commands against production as part of a normal code deployment.

## Run locally

### Requirements
- Python 3.10+ (use the version supported by the current CI workflow).
- Node.js 20+ and npm.
- Git.
- Android development tooling is optional unless building/running the native app locally.

### 1. Clone and prepare the backend

```bash
git clone https://github.com/deathnotelol/SmartDestinationApp.git
cd SmartDestinationApp

python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell
# .venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
```

If the local/demo SQLite database needs to be initialized from the catalogue:

```bash
python src/import_dataset.py
```

Start the API:

```bash
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

API documentation: http://localhost:8000/docs

### 2. Start the web frontend

Open a second terminal:

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Open http://localhost:5173. Configure `VITE_API_BASE_URL` in `frontend/.env` if the API is not running at the frontend's configured default.

### 3. Run the Android app locally

```bash
cd mobile
npm install
npx expo start
```

Set `EXPO_PUBLIC_API_BASE_URL` when using a non-production API. The default API endpoint is `https://app.moha.gov.mm`.

For Codespaces, bind the API to `0.0.0.0`, forward the API and frontend ports, set `VITE_API_BASE_URL` to the forwarded API URL, and include the frontend origin in `SMARTDESTINATION_CORS_ORIGINS`.

## Android app

GitHub Actions builds the Android release APK. The workflow validates the Expo configuration, exports the JavaScript bundle, builds the Android release package, and checks that the bundle is packaged inside the APK.

- Public APK downloads are available from the repository's GitHub Releases page when the repository and release are public.
- Install the APK from the latest successful release, not an intermediate CI artifact or an old debug build.
- The repository's current test distribution signing setup is not a substitute for a managed Play Store signing and publishing process. Configure a protected production keystore and GitHub secrets before Play Store distribution.
- If an installed build is signed with a different key from the new APK, Android may require uninstalling the old app before installing the new one. Back up anything stored only on the device first; server-side account data remains on the server.

## Testing and CI

GitHub Actions workflows validate applicable backend, frontend and Android changes. Depending on changed paths, CI can run:
- Python compilation and backend tests.
- Itinerary routing and feasibility/cost audits.
- Frontend dependency installation, build and browser tests.
- Expo configuration and Android JS bundle export.
- Android release APK build and packaged-bundle verification.
- Release publication after the required main-branch build succeeds.

Run relevant checks locally before submitting changes. Check the Actions tab for the authoritative status of each workflow; a successful PR check does not automatically mean an external hosting provider's deployment succeeded.

## Production deployment

The self-hosted production application is served at https://app.moha.gov.mm.

Production deployment uses the repository's deployment script and immutable code releases. Run it as the `moha` deploy user on the production server:

```bash
smartdestination-deploy
```

Do not run `git pull`, `git reset` or `git clean` in the live release directory. Production SQLite data, uploaded images, image manifest and environment configuration are persistent and stored outside immutable code releases. Normal code-only deployment must not overwrite them.

A change limited to the Android client normally requires a new Android APK release, not a production web/API deployment. A web/backend change may require the production deployment process.

See [Production deployment guide](docs/PRODUCTION_DEPLOYMENT.md) before operating the production server.

## Limitations and responsible use

- Destination catalogue descriptions, ratings, fees, opening hours, access and safety fields may have different levels of source verification. Do not assume every field is current or independently verified.
- Some coordinates are township/locality-centre proxies rather than exact attraction entrances.
- Estimated road distance, journey duration and trip costs are planning estimates. They are not live traffic, navigation, transport timetables, ticket availability or confirmed prices.
- User preference and visited labels are not a complete supervised training dataset. Do not describe the model as trained on actual traveller behaviour.
- Recommendation metrics based on category/region matching or embedding reconstruction are diagnostics, not human relevance accuracy. Human relevance evaluation requires reviewed labels.
- Respect third-party content, image licences, attribution and API terms. Do not scrape copyrighted travel sites or use restricted content for model training.

## Documentation
- [Backend & AI Code Guide (မြန်မာဘာသာ)](docs/BACKEND_AI_CODE_GUIDE_MY.md) — Backend API, database, recommendation engine, Autoencoder, Assistant, itinerary logic ကို code module အလိုက် ရှင်းပြထားသည်.

The `docs/` folder is intentionally kept small. Start here:
- [Final project documentation (English and Myanmar)](docs/PROJECT_DOCUMENTATION.md)
- [Production deployment and persistent data](docs/PRODUCTION_DEPLOYMENT.md)
- [Destination image upload and storage](docs/IMAGE_UPLOAD_STORAGE.md)
- [Recommendation relevance evaluation](docs/RECOMMENDATION_EVALUATION.md)
- [Source-backed destination enrichment](docs/VERIFIED_DESTINATION_ENRICHMENT_WORKFLOW.md)
- [External travel content policy](docs/EXTERNAL_TRAVEL_DATA_POLICY.md)

## မြန်မာဘာသာဖြင့် အကျဉ်းချုပ်

**SmartDestinationApp** သည် မြန်မာနိုင်ငံအတွင်းရှိ ခရီးသွားနေရာများကို ရှာဖွေခြင်း၊ AI ဖြင့် အကြံပြုခြင်းနှင့် ရက်အလိုက် ခရီးစဉ်အစီအစဉ် ရေးဆွဲခြင်းတို့ကို ကူညီပေးသော Web နှင့် Android Application ဖြစ်သည်။

### အဓိကလုပ်ဆောင်ချက်များ
- **Explore:** ခရီးသွားနေရာများ ရှာဖွေခြင်း၊ အမျိုးအစားအလိုက် ကြည့်ရှုခြင်းနှင့် အသေးစိတ်အချက်အလက်များ ဖတ်ရှုခြင်း။
- **AI Assistant:** မြန်မာ/အင်္ဂလိပ်ဘာသာဖြင့် ခရီးသွားမေးခွန်းများ မေးမြန်းပြီး သင့်လျော်သောနေရာများ အကြံပြုရယူခြင်း။
- **AI Plan:** စတင်မည့်မြို့၊ သွားမည့်နေရာ၊ ပြန်မည့်နေရာ၊ ရက်အရေအတွက်၊ စိတ်ဝင်စားမှုနှင့် ဘတ်ဂျက်တို့အပေါ် မူတည်၍ Day-by-Day ခရီးစဉ် ရေးဆွဲခြင်း။
- **Hotel / Restaurant:** ခရီးစဉ်အနီးရှိ Directory အချက်အလက်များ ရှာဖွေခြင်း။
- **Saved / Account:** နေရာများ သိမ်းဆည်းခြင်းနှင့် Account ဝင်ရောက်အသုံးပြုခြင်း။
- **Admin:** Destination အချက်အလက်နှင့် ဓာတ်ပုံများ စီမံခန့်ခွဲခြင်း။

### အသုံးပြုထားသော နည်းပညာများ
- Frontend — React, Vite
- Android — React Native, Expo
- Backend — Python, FastAPI
- Database — SQLite
- AI/ML — PyTorch Autoencoder, TF-IDF, Cosine Similarity, Hybrid Ranking
- CI/CD — GitHub Actions

### AI Model အကြောင်း
Autoencoder သည် Destination Feature များကို 128-dimensional embedding အဖြစ် သင်ယူသော Unsupervised Neural Network ဖြစ်သည်။ TF-IDF နှင့် ပေါင်းစပ်ပြီး Destination များကို အဆင့်သတ်မှတ် အကြံပြုသည်။ လက်ရှိမှတ်တမ်းတင်ထားသော Hybrid Weight သည် Autoencoder 65% နှင့် TF-IDF 35% ဖြစ်ပြီး Metadata နှင့် Filter များကလည်း ရလဒ်ကို သက်ရောက်နိုင်သည်။

ဤ Score များသည် Probability မဟုတ်သလို အသုံးပြုသူ၏ အကြိုက်ကို အမှန်တကယ် သင်ကြားထားသော Supervised Accuracy လည်း မဟုတ်ပါ။

### အရေးကြီးသော ကန့်သတ်ချက်
ခရီးအကွာအဝေး၊ အချိန်နှင့် ကုန်ကျစရိတ်များသည် ခန့်မှန်းချက်များသာ ဖြစ်သည်။ Live Traffic၊ Bus/Train/Ferry/Flight အချိန်ဇယားနှင့် လက်ရှိဈေးနှုန်းများကို အာမခံမပေးပါ။ ခရီးမထွက်မီ လက်ရှိအခြေအနေကို ထပ်မံစစ်ဆေးပါ။

### Local စတင်အသုံးပြုရန်

Backend:
```bash
python -m pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

Frontend:
```bash
cd frontend
npm install
npm run dev
```

Android:
```bash
cd mobile
npm install
npx expo start
```

အသေးစိတ် Project Documentation နှင့် Production Deployment လမ်းညွှန်များကို အပေါ်ရှိ Documentation လင့်ခ်များတွင် ဖတ်ရှုနိုင်ပါသည်။
