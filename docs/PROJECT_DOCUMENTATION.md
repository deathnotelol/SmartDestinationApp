# Smart Destination & Itinerary Recommender
## Final Project Documentation | နောက်ဆုံး Project မှတ်တမ်း

**Repository:** [deathnotelol/SmartDestinationApp](https://github.com/deathnotelol/SmartDestinationApp)  
**Web application:** https://app.moha.gov.mm  
**Project type:** AI-assisted Myanmar travel discovery and itinerary planning platform  
**Clients:** React web application and React Native Android application  
**Backend:** FastAPI / Python  
**Data store:** SQLite

---

## 1. Executive Summary

Smart Destination & Itinerary Recommender is a travel discovery and planning platform focused on destinations in Myanmar. It combines a destination catalogue, AI-assisted conversational discovery, hybrid destination ranking, multi-day itinerary planning, supporting hotel/restaurant directory lookup, user accounts, saved destinations, and administration tools.

The project provides a shared backend for the web and Android clients. The Android application is a native React Native/Expo client; it does not maintain a separate catalogue or recommendation engine.

The system is an AI-assisted information and planning product. It is not a travel booking platform, live navigation service, or source of guaranteed travel prices.

## 2. Objectives

- Make Myanmar destination information easier to search and explore.
- Use machine-learning and text similarity to rank related destinations.
- Support natural-language travel questions through an AI Assistant.
- Generate multi-day itineraries based on origin, destination, return journey, duration, interests, region, category and budget.
- Present itinerary schedules, photos, estimated journey details and expense breakdowns.
- Provide a consistent experience across web and Android.
- Maintain a documented data/model workflow and automated quality checks.

## 3. Application Features

### 3.1 Destination discovery
- Search and browse destinations in the catalogue.
- Filter or explore by region, category and destination attributes.
- Open destination details and view available photos.
- Use image fallback behaviour when a preferred image source is unavailable.

### 3.2 AI Assistant
- Accept travel-related natural-language questions.
- Resolve destination names and supported aliases.
- Return destination recommendations and related information.
- Present suggestions in the web and Android clients.

### 3.3 AI Itinerary Planner
- Accept trip origin, destination, return destination, travel duration and planning preferences.
- Consider region, category, budget, season, interests, traveller count and budget cap where supported by the client/API.
- Organize selected destinations into a day-by-day plan.
- Include transfer/route-stopover days where required by the route.
- Present estimated visit time, journey distance/time and daily/total costs.
- Provide a cost breakdown for transport, accommodation, food, entrance fees, local transport and other estimated expenses.
- Offer source-listed hotel and restaurant directory information near itinerary stops.

### 3.4 Accounts and administration
- User login and registration.
- Secure token storage in the Android client.
- Saved destinations for signed-in users.
- Admin-only destination and image management.
- Persistent production image storage separate from application code.

## 4. System Architecture

| Component | Implementation | Responsibility |
|---|---|---|
| Web frontend | React + Vite | Browser experience |
| Android client | React Native + Expo | Native mobile experience |
| Backend API | FastAPI + Uvicorn | Application and AI service endpoints |
| Database | SQLite | Destination catalogue and application records |
| Data processing | Pandas, NumPy, SciPy | Cleaning and feature preparation |
| ML / ranking | PyTorch, scikit-learn | Autoencoder, TF-IDF and similarity |
| Automation | GitHub Actions | Tests, builds, Android APK release |
| Production web serving | Apache + systemd on Linux | Static frontend and API reverse proxy |

### Request flow

```text
                 ┌─────────────────────┐
                 │   React Web Client  │
                 └──────────┬──────────┘
                            │
                 ┌──────────▼──────────┐
                 │   FastAPI Backend   │
                 └──────────┬──────────┘
                            │
       ┌────────────────────┼────────────────────┐
       │                    │                    │
┌──────▼──────┐     ┌───────▼────────┐   ┌───────▼────────┐
│ SQLite Data │     │ AI / Ranking   │   │ Itinerary      │
│ Catalogue   │     │ Services       │   │ Planner        │
└─────────────┘     └────────────────┘   └────────────────┘
                            ▲
                 ┌──────────┴──────────┐
                 │ React Native / Expo│
                 │ Android Client     │
                 └────────────────────┘
```

Important source paths:
- `backend/main.py`: FastAPI application.
- `frontend/src/`: React web client.
- `mobile/App.js`: Android app interface and client logic.
- `src/recommender.py`: hybrid recommendation logic.
- `src/itinerary.py`: itinerary generation and route planning logic.
- `src/preprocessing.py`: model feature preprocessing.
- `ai_model/`: model training, prediction and evaluation.
- `data/`: catalogue and supporting data.
- `models/`: trained model and preprocessing artifacts.
- `scripts/`: audit, maintenance and deployment utilities.

## 5. Dataset and Data Management

The primary catalogue is `data/myanmar_1000_tourist_destinations_enriched.csv`. The project documentation and December 2026 research workflow record approximately 1,000 records, including a 1,007-row catalogue baseline. The exact current count should be taken from the current CSV and audit output rather than copied from an older report.

The catalogue contains destination identity, administrative location, categories, descriptions, tags, budget/duration fields, geographic coordinates and supporting travel information.

SQLite is used by the application at runtime. The CSV, SQLite database and ML feature/model artifacts are separate data products:

1. CSV is the source dataset used by the import workflow.
2. `src/import_dataset.py` imports or updates destination records in SQLite.
3. `src/preprocessing.py` creates model-ready features and destination ID mappings.
4. `ai_model/train.py` trains the Autoencoder.
5. `ai_model/predict.py` generates destination embeddings.
6. The recommender loads the database records and matching model artifacts.

A CSV change alone does not update an existing database or embedding files. The import and model refresh steps must be run intentionally in a development/research environment. Normal production code deployment must not overwrite production SQLite data, uploaded images or secrets.

## 6. AI and Machine-Learning Method

### 6.1 Feature preparation
Destination text and structured attributes are converted into numerical representations. Numeric, categorical and text fields are processed for model use. Geographic coordinates are among the catalogue attributes used by downstream planning and may also be included in model features depending on the current preprocessing configuration.

### 6.2 Autoencoder
The project uses a PyTorch Autoencoder trained with an unsupervised reconstruction objective. The encoder compresses destination feature vectors into a lower-dimensional latent representation. The documented embedding dimension is 128.

The Autoencoder learns structure in the feature data. It is not trained using real traveller click, preference or booking labels.

### 6.3 TF-IDF similarity
TF-IDF represents destination descriptions and associated text as weighted term vectors. Cosine similarity compares the text representation of destinations or queries.

### 6.4 Hybrid ranking
The documented current hybrid weighting is:
- Autoencoder embedding similarity: **65%**
- TF-IDF similarity: **35%**

Metadata, intent detection, category/region constraints, budget/season signals, rating and diversity logic may further affect the final ordering. If embeddings are missing or a query cannot be resolved to a catalogue ID, the system can use text and metadata fallback logic.

The score is a relative ranking signal. It is not a probability, verified relevance label or user-satisfaction measure.

### 6.5 Evaluation
Model reconstruction and embedding diagnostics are different from recommendation relevance evaluation. Precision@K, Recall@K and NDCG@K require human-reviewed query/candidate relevance judgments. Category/region match rates and embedding-space similarity preservation are diagnostics, not human recommendation accuracy.

See [Recommendation relevance evaluation](RECOMMENDATION_EVALUATION.md).

## 7. Itinerary Planning

The planner creates a multi-day schedule from the user's trip inputs and destination catalogue. It considers geographic coordinates, visit durations, available cost fields, route direction, daily feasibility and return travel.

The UI can present:
- Trip summary and route overview.
- Day-by-day destination cards and photos.
- Transfer/stopover information.
- Estimated distance and journey/visit duration.
- Daily and total expense estimates.
- Cost categories including transport, accommodation, food, entrance fees, local transport and other expenses.
- Supporting hotel and restaurant directory entries.

### Estimation limitations
- Some coordinates are township/locality-centre proxies rather than exact attraction entrances.
- A coordinate-based distance or road-distance multiplier is not equivalent to a verified road route.
- Estimated journey times and costs depend on assumptions and may differ substantially from actual conditions.
- Unless a live provider is explicitly configured and its route source is displayed, the application must not claim live traffic, road directions, bus/train/ferry/flight schedules or current fares.
- Directory-listed hotels and restaurants are not confirmed reservations or endorsements.

## 8. Web and Android Clients

### Web
The React/Vite client provides the browser interface, destination discovery, AI Assistant, AI Plan, maps/views, account features and admin dashboard.

### Android
The React Native/Expo client includes:
- Explore and destination detail views.
- Burmese-first AI Assistant.
- AI Plan with visual daily schedules, images, transfer information and cost summaries.
- Hotel and restaurant directory lookup.
- Saved destinations and Account screens.

Both clients call the same FastAPI backend. Android release builds are generated by GitHub Actions. The workflow validates the Expo project, exports the JavaScript bundle, builds a release APK and verifies the bundle is included in the APK before release publication.

## 9. Security, Persistence and Deployment

The self-hosted production web application is served at `https://app.moha.gov.mm`. The deployment script creates immutable code releases and switches the active release after preflight/health checks.

Production state is kept separately from versioned application code:
- SQLite database.
- Uploaded destination images.
- Destination image manifest.
- Environment variables and session secrets.

Run the deployment command as the `moha` user:

```bash
smartdestination-deploy
```

Do not deploy by manually running `git pull`, `git reset` or `git clean` inside the live release. Do not run CSV import or model training as part of a normal code-only deployment. See [Production deployment](PRODUCTION_DEPLOYMENT.md).

Image upload details and persistent storage are documented in [Image upload storage](IMAGE_UPLOAD_STORAGE.md).

## 10. Automated Testing and Delivery

GitHub Actions provides automated validation for applicable code changes:
- Backend checks and Python tests.
- Itinerary routing and feasibility/cost audits.
- Frontend dependency installation, build and browser tests.
- Expo configuration and Android JavaScript bundle export.
- Android release APK build and APK contents verification.
- GitHub Release publication after the required main-branch workflow succeeds.

A green pull-request workflow confirms the checks that actually ran. It does not guarantee an external hosting provider's deployment is successful. Check the relevant provider deployment status separately.

## 11. Known Limitations

1. The catalogue has mixed levels of source verification; populated fields are not necessarily authoritative or current.
2. Some geographic coordinates are approximate proxies.
3. The project does not contain a complete, ground-truth dataset of real traveller preferences or visited labels.
4. Recommendation scores are ranking signals, not calibrated probabilities.
5. Route, travel-time and cost outputs are estimates unless an explicitly identified live source is used.
6. Hotel and restaurant directory entries do not represent availability or booking confirmation.
7. Image availability and third-party image URLs may change; fallback UI is used when images cannot load.
8. Production Android distribution needs managed signing and release practices before Play Store publication.

## 12. Reproducible Development Commands

Run from the repository root with the appropriate virtual environment and dependencies:

```bash
# Backend dependencies
python -m pip install -r backend/requirements.txt

# Local API
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000

# Web client (separate terminal)
cd frontend
npm install
npm run dev

# Android client (separate terminal)
cd mobile
npm install
npx expo start
```

Intentional dataset/model refresh:

```bash
python src/import_dataset.py
python src/preprocessing.py
python ai_model/train.py
python ai_model/predict.py
python ai_model/evaluate.py
```

Do not run the data/model refresh sequence on production as a routine deployment step.

## 13. Conclusion

SmartDestinationApp brings together Myanmar destination discovery, AI-assisted travel queries, hybrid content-based recommendation, itinerary planning, supporting directory lookup and cross-platform user interfaces. Its strongest technical contribution is the integration of structured destination data, unsupervised neural embeddings, text similarity, metadata-aware ranking and route-aware itinerary generation in one web/mobile system.

The application is functional and deployable, while its outputs remain subject to catalogue provenance, approximate geography and estimation limitations. Future quality improvements should prioritize source-backed destination data, human relevance judgments, verified geographic references and clearly identified routing/cost data sources.

---

# မြန်မာဘာသာဖြင့် Project မှတ်တမ်း

## ၁။ Project အကြောင်းအကျဉ်း

**Smart Destination & Itinerary Recommender** သည် မြန်မာနိုင်ငံအတွင်းရှိ ခရီးသွားနေရာများကို ရှာဖွေခြင်း၊ AI ဖြင့် အကြံပြုခြင်းနှင့် ရက်အလိုက် ခရီးစဉ်အစီအစဉ် ရေးဆွဲခြင်းတို့ကို ကူညီပေးသော Web နှင့် Android Platform ဖြစ်သည်။

React Web Application၊ React Native Android Application၊ FastAPI Backend၊ SQLite Database နှင့် AI/ML Recommendation Engine တို့ကို ပေါင်းစပ်တည်ဆောက်ထားသည်။ Web နှင့် Android နှစ်ခုလုံးသည် Backend API တူညီစွာ အသုံးပြုသည်။

ဤ Project သည် ခရီးသွားနေရာ ရှာဖွေရေးနှင့် ခရီးစဉ်စီစဉ်ရေး အထောက်အကူပြုစနစ်ဖြစ်ပြီး လက်မှတ်ဘွတ်ကင်စနစ် သို့မဟုတ် Live Navigation စနစ် မဟုတ်ပါ။

## ၂။ Project ရည်ရွယ်ချက်များ

- မြန်မာနိုင်ငံရှိ ခရီးသွားနေရာများကို လွယ်ကူစွာ ရှာဖွေလေ့လာနိုင်ရန်။
- Machine Learning နှင့် Text Similarity ကို အသုံးပြုပြီး ဆင်တူသောနေရာများ အကြံပြုရန်။
- AI Assistant မှတစ်ဆင့် သဘာဝဘာသာစကားဖြင့် ခရီးသွားမေးခွန်းများ မေးမြန်းနိုင်ရန်။
- စတင်မည့်မြို့၊ သွားမည့်နေရာ၊ ပြန်မည့်နေရာ၊ ရက်အရေအတွက်၊ စိတ်ဝင်စားမှုနှင့် Budget တို့အပေါ် မူတည်၍ Multi-day Itinerary ဖန်တီးရန်။
- နေ့အလိုက် ခရီးစဉ်၊ ဓာတ်ပုံ၊ ခန့်မှန်းအချိန်၊ အကွာအဝေးနှင့် ကုန်ကျစရိတ်များ ပြသရန်။
- Web နှင့် Android တွင် Feature များ တူညီစွာ အသုံးပြုနိုင်ရန်။

## ၃။ အဓိကလုပ်ဆောင်ချက်များ

### Destination Explore
- Destination ရှာဖွေခြင်းနှင့် အမျိုးအစားအလိုက် ကြည့်ရှုခြင်း။
- နေရာတစ်ခုချင်းစီ၏ အချက်အလက်နှင့် ရရှိနိုင်သော ဓာတ်ပုံများ ပြသခြင်း။

### AI Assistant
- ခရီးသွားမေးခွန်းများကို စာသားဖြင့် မေးမြန်းခြင်း။
- Destination အမည်များနှင့် Alias များကို ရှာဖွေဖြေရှင်းခြင်း။
- သင့်လျော်သော ခရီးသွားနေရာများ အကြံပြုခြင်း။

### AI Itinerary Planner
- Starting City၊ Destination၊ Return Destination နှင့် ရက်အရေအတွက် သတ်မှတ်ခြင်း။
- Region၊ Category၊ Budget၊ Season၊ Interest နှင့် Traveller အရေအတွက်တို့ကို အသုံးပြုခြင်း။
- နေ့အလိုက် ခရီးစဉ်များ စီစဉ်ပေးခြင်း။
- လမ်းခရီးအတွင်း ဝင်ရောက်လည်ပတ်မည့် Stopover များ ထည့်သွင်းခြင်း။
- ခန့်မှန်းအကွာအဝေး၊ သွားလာချိန်၊ လည်ပတ်ချိန်နှင့် ကုန်ကျစရိတ် ပြသခြင်း။
- Hotel နှင့် Restaurant Directory အချက်အလက်များ ရှာဖွေခြင်း။

### Account နှင့် Admin
- Login / Register။
- Saved Destinations။
- Admin Dashboard မှ Destination နှင့် ဓာတ်ပုံများ စီမံခန့်ခွဲခြင်း။

## ၄။ အသုံးပြုထားသော နည်းပညာများ

| အပိုင်း | နည်းပညာ |
|---|---|
| Web Frontend | React, Vite |
| Android | React Native, Expo |
| Backend | Python, FastAPI, Uvicorn |
| Database | SQLite |
| Data Processing | Pandas, NumPy, SciPy |
| Machine Learning | PyTorch, Scikit-learn |
| Automation | GitHub Actions |
| Production | Linux, Apache, systemd |

## ၅။ AI Recommendation Model

ပထမဦးစွာ Destination များ၏ Text နှင့် Structured Data များကို Preprocessing ပြုလုပ်သည်။ ထို့နောက် PyTorch Autoencoder ဖြင့် Feature များကို 128-dimensional Embedding အဖြစ် သင်ယူစေသည်။

TF-IDF သည် Destination Description များ၏ Text Similarity ကို တွက်ချက်ပေးသည်။ နောက်ဆုံးတွင် Autoencoder Similarity 65% နှင့် TF-IDF Similarity 35% ကို ပေါင်းစပ်ထားသော Hybrid Ranking ကို အသုံးပြုသည်။ Category၊ Region၊ Budget၊ Season နှင့် အခြား Metadata များကလည်း Ranking ကို သက်ရောက်စေနိုင်သည်။

Autoencoder သည် Unsupervised Learning ဖြစ်ပြီး အသုံးပြုသူများ၏ အမှန်တကယ် စိတ်ကြိုက်ရွေးချယ်မှု Label များဖြင့် လေ့ကျင့်ထားခြင်း မဟုတ်ပါ။ ထို့ကြောင့် Similarity Score သည် Probability သို့မဟုတ် Recommendation မှန်ကန်မှု ရာခိုင်နှုန်း မဟုတ်ပါ။

## ၆။ AI Itinerary Planner

Planner သည် User ထည့်သွင်းသော ခရီးစဉ်အချက်အလက်များ၊ Destination Coordinates၊ ခန့်မှန်းလည်ပတ်ချိန်နှင့် Cost Fields များကို အသုံးပြုပြီး Day-by-Day Schedule တည်ဆောက်ပေးသည်။

ပြသပေးနိုင်သော အချက်အလက်များမှာ -
- နေ့အလိုက် Destination နှင့် ဓာတ်ပုံ။
- Transfer Day နှင့် Route Stopover။
- ခန့်မှန်းခရီးအကွာအဝေးနှင့် သွားလာချိန်။
- Daily Cost နှင့် Total Cost။
- Transport၊ Accommodation၊ Food၊ Entrance Fee နှင့် အခြားကုန်ကျစရိတ်များ။

**ကန့်သတ်ချက်:** Coordinate အချို့သည် မြို့နယ်/ဒေသအလယ်ဗဟိုကို ကိုယ်စားပြုသော ခန့်မှန်းတည်နေရာများ ဖြစ်နိုင်သည်။ ထို့ကြောင့် ခရီးအကွာအဝေး၊ အချိန်နှင့် ကုန်ကျစရိတ်များသည် ခန့်မှန်းချက်များသာ ဖြစ်သည်။ Live Traffic၊ သယ်ယူပို့ဆောင်ရေးအချိန်ဇယားနှင့် လက်ရှိဈေးနှုန်းများဟု မယူဆသင့်ပါ။

## ၇။ Data နှင့် Model Workflow

အဓိက Dataset သည် `data/myanmar_1000_tourist_destinations_enriched.csv` ဖြစ်သည်။ CSV၊ SQLite Database နှင့် Model Artifacts တို့သည် သီးခြားစီဖြစ်သည်။

1. `src/import_dataset.py` ဖြင့် CSV ကို SQLite ထဲသို့ ထည့်သွင်းသည်။
2. `src/preprocessing.py` ဖြင့် Model Features များ ဖန်တီးသည်။
3. `ai_model/train.py` ဖြင့် Autoencoder ကို Train လုပ်သည်။
4. `ai_model/predict.py` ဖြင့် Destination Embeddings ထုတ်လုပ်သည်။
5. `ai_model/evaluate.py` ဖြင့် Model Diagnostic များ စစ်ဆေးသည်။

CSV ပြင်လိုက်ရုံဖြင့် SQLite နှင့် Model အလိုအလျောက် မပြောင်းလဲပါ။ ထို Workflow များကို လိုအပ်သည့်အခါ Development Environment တွင်သာ ရည်ရွယ်ချက်ရှိရှိ လုပ်ဆောင်ရမည်။ Production Code Deploy လုပ်ရာတွင် Database နှင့် User Upload များကို မထိခိုက်စေရပါ။

## ၈။ Testing နှင့် Deployment

GitHub Actions တွင် Backend Tests၊ Frontend Build/Test၊ Itinerary Routing Checks နှင့် Android Release APK Build/Bundle Verification များကို အလိုအလျောက် စစ်ဆေးသည်။

Production Web Application ကို `https://app.moha.gov.mm` တွင် အသုံးပြုနိုင်သည်။ Production Server တွင် Code Release များကို သီးခြားထားပြီး Database၊ Uploaded Images နှင့် Environment Configuration များကို Persistent Storage ထဲတွင် ထိန်းသိမ်းထားသည်။

Deploy လုပ်ရန် Production Server ၌ `moha` User ဖြင့် အောက်ပါ Command ကို အသုံးပြုသည်။

```bash
smartdestination-deploy
```

Live Release Directory ထဲတွင် `git pull`၊ `git reset` သို့မဟုတ် `git clean` ဖြင့် Deploy မလုပ်ရပါ။

## ၉။ နိဂုံးချုပ်

SmartDestinationApp သည် Myanmar Destination Discovery၊ AI Assistant၊ Hybrid Recommendation၊ Multi-day Itinerary Planning နှင့် Web/Android Interface များကို Backend တစ်ခုတည်းဖြင့် ပေါင်းစပ်ထားသော AI-assisted Travel Platform ဖြစ်သည်။

Project ၏ အဓိကနည်းပညာပိုင်းဆိုင်ရာ အားသာချက်မှာ Structured Destination Data၊ Unsupervised Neural Embedding၊ TF-IDF Text Similarity၊ Metadata-aware Ranking နှင့် Itinerary Planning တို့ကို ပေါင်းစပ်အသုံးပြုထားခြင်း ဖြစ်သည်။ နောင်တိုးတက်စေရန် Source-backed Dataset၊ Human Relevance Evaluation၊ Verified Coordinates နှင့် လက်တွေ့ကျသော Route/Cost Data များကို ဦးစားပေးသင့်သည်။
