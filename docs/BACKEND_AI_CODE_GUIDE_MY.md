# Backend API နှင့် AI Logic Code လမ်းညွှန်
## Smart Destination & Itinerary Recommender

ဤစာတမ်းသည် repository ထဲရှိ Python backend, API, database layer, AI recommendation logic, model training နှင့် itinerary planning code များကို ဖိုင်အလိုက်၊ လုပ်ဆောင်ချက်အလိုက် နားလည်စေရန် ရေးသားထားသော မြန်မာဘာသာ Developer Guide ဖြစ်သည်။

> **ဖတ်ရှုရန် အရေးကြီးချက်** — ဤစာတမ်းသည် source code ၏ architecture နှင့် အဓိက function များကို ရှင်းပြထားခြင်းဖြစ်သည်။ Code line တစ်ကြောင်းချင်းကို အစားထိုးထားခြင်း မဟုတ်ပါ။ Implementation ပြောင်းလဲလာပါက source code ကို အဓိကအတည်ပြုချက်အဖြစ် ယူပါ။

---

# 1. Project တစ်ခုလုံး၏ အလုပ်လုပ်ပုံ

Project ကို အလွှာ ၄ ခုဖြင့် နားလည်နိုင်သည်။

1. **Client** — Web နှင့် Android app များ။ User ထံမှ ရှာဖွေမှု၊ စိတ်ဝင်စားမှု၊ ခရီးစဉ်သတ်မှတ်ချက်များကို လက်ခံပြီး API ကို ခေါ်သည်။
2. **Backend API** — `backend/main.py` ထဲရှိ FastAPI server။ Request ကို စစ်ဆေးပြီး သက်ဆိုင်ရာ Python module များကို ခေါ်ကာ JSON ပြန်ပေးသည်။
3. **Business Logic / Data Layer** — `src/` နှင့် `backend/` ထဲရှိ module များ။ Database ဖတ်/ရေးခြင်း၊ ရှာဖွေခြင်း၊ AI ranking၊ itinerary တွက်ချက်ခြင်းတို့ကို လုပ်ဆောင်သည်။
4. **AI Model Pipeline** — `src/preprocessing.py`, `ai_model/`, `models/` နှင့် `data/processed/`။ Dataset ကို feature ပြောင်း၊ Autoencoder train လုပ်၊ embedding ထုတ်ပြီး recommendation မှာ အသုံးပြုသည်။

အခြေခံ Request Flow ဥပမာ —

```text
User ရှာဖွေမှု
   |
   v
Frontend / Android
   |
   | HTTP POST /api/recommendations
   v
backend/main.py
   |
   +--> src/destination_search.py
   |       |-- Burmese / English alias ရှာဖွေခြင်း
   |       |-- Exact / Partial / Area / Semantic အဆင့်လိုက်ရှာခြင်း
   |
   +--> src/recommender.py
           |-- Dataset ကို normalize လုပ်ခြင်း
           |-- TF-IDF / Semantic / Autoencoder score တွက်ခြင်း
           |-- Category / Region / Budget / Season bonus
           |-- match_score ဖြင့် အစဉ်လိုက်စီခြင်း
   |
   v
JSON Response
   |
   v
Frontend မှာ Result ပြသခြင်း
```

---

# 2. Backend API — `backend/main.py`

ဒီဖိုင်ဟာ Project ရဲ့ API Entry Point ဖြစ်တယ်။ FastAPI app ကို ဖန်တီးပြီး HTTP request တွေကို လက်ခံတယ်။ Recommendation, destination, itinerary, login, personalization, admin စတဲ့ API တွေကို ဒီဖိုင်မှာ စုစည်းထားတယ်။

## 2.1 Server စတင်ခြင်း

```bash
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

- `backend.main:app` — backend/main.py ထဲက FastAPI instance ကို ဆိုလိုတယ်။
- `--reload` — Development အတွက် code ပြောင်းလဲလျှင် server ပြန်စတင်စေတယ်။ Production မှာ မသုံးသင့်ဘူး။
- `--port 8000` — API server ရဲ့ port ဖြစ်တယ်။
- API documentation ကို `/docs` မှာ ကြည့်နိုင်တယ်။

## 2.2 App စတင်ချိန်လုပ်ဆောင်ချက်များ

- `FastAPI(...)` ဖြင့် API application ဖန်တီးတယ်။
- CORS middleware က ခွင့်ပြုထားတဲ့ frontend origin များမှ request လက်ခံစေတယ်။ Default origin များအပြင် `SMARTDESTINATION_CORS_ORIGINS` environment variable ဖြင့် ထပ်ထည့်နိုင်တယ်။
- `/media/images` ကို image directory နဲ့ ချိတ်ထားတယ်။
- Startup handler က database/business catalogue ကို စစ်ဆေးပြီး လိုအပ်လျှင် image manifest မှ image link များ ပြန်ချိတ်တယ်။ ရှိပြီးသား image data ကို အလိုအလျောက် overwrite လုပ်ရန် မရည်ရွယ်ထားဘူး။
- Session secret ကို `SMARTDESTINATION_SESSION_SECRET` မှ ယူတယ်။ Production မှာ တည်ငြိမ်တဲ့ secret ကို environment variable အဖြစ် သတ်မှတ်ထားသင့်တယ်။

## 2.3 Request Model များ

FastAPI မှာ Pydantic `BaseModel` ကို သုံးပြီး request body ကို validate လုပ်တယ်။

| Model | အဓိက Field | အသုံးပြုပုံ |
|---|---|---|
| `RecommendationRequest` | query, limit, category, region, budget, season, family_friendly | Destination recommendation |
| `InteractionRequest` | destination_id, event_type, rating | Like / Save / Click စတဲ့ event သိမ်းခြင်း |
| `PersonalizationRequest` | user_id, limit | User-specific result တောင်းခြင်း |
| `ChatRequest` | question | AI Assistant မေးခွန်း |
| `ItineraryRequest` | origin, return_destination, days, places_per_day, budget, interests, via_stop_ids | ခရီးစဉ်စီစဉ်ခြင်း |
| `SupportingRecommendationsRequest` | area, region, hotel_query, restaurant_query | Hotel / Restaurant အကြံပြုခြင်း |

ဥပမာ — Recommendation request

```json
{
  "query": "ပုဂံမှာ သွားလည်စရာ နေရာများ",
  "limit": 5,
  "category": "All",
  "region": "All",
  "budget": "All",
  "season": "All",
  "family_friendly": false
}
```

Pydantic validation ကြောင့် limit အလွန်ကြီးခြင်း၊ query အလွတ်ဖြစ်ခြင်း၊ မမှန်ကန်သော event type ပို့ခြင်းတို့ကို API အဆင့်မှာ ကန့်သတ်နိုင်တယ်။

## 2.4 အဓိက API Endpoint များ

### Health နှင့် Model

| Method | Endpoint | လုပ်ဆောင်ချက် |
|---|---|---|
| GET | `/` | API အမည်၊ docs နှင့် health URL ပြန်ပေးခြင်း |
| GET | `/api/health` | Database record နှင့် public unique destination အရေအတွက် စစ်ခြင်း |
| GET | `/api/model-info` | Autoencoder artifact, embedding, semantic search အခြေအနေ ပြခြင်း |

`/api/health` က database record count နဲ့ user မြင်နိုင်တဲ့ unique destination count ကို ခွဲပြတယ်။ Database row အားလုံးဟာ public destination တစ်ခုစီ မဟုတ်နိုင်တဲ့အတွက် အရေအတွက်နှစ်ခု မတူနိုင်တယ်။

### Destination နှင့် Recommendation

| Method | Endpoint | လုပ်ဆောင်ချက် |
|---|---|---|
| GET | `/api/destinations` | Destination catalogue ကို ရယူခြင်း၊ q ဖြင့် စစ်ထုတ်ခြင်း |
| GET | `/api/destinations/{destination_id}` | Destination တစ်ခု၏ detail ရယူခြင်း |
| POST | `/api/recommendations` | Query အပေါ် မူတည်၍ အကြံပြုချက်များ ရယူခြင်း |
| GET | `/api/destinations/engagement` | Like စုစုပေါင်းနှင့် login user ၏ active state ကြည့်ခြင်း |

`/api/recommendations` ၏ အဓိကအဆင့်များ —

1. `_catalogue()` မှ SQLite ထဲရှိ destination data ကို DataFrame အဖြစ်ယူတယ်။
2. Query ထဲက မြို့/မြို့နယ် scope ကို သိရှိရန် `detect_city_scope()` ကို ခေါ်တယ်။
3. `search_destinations()` က မြန်မာ/အင်္ဂလိပ် အမည်နှင့် alias များကို အဆင့်လိုက် ရှာတယ်။
4. Search module က result မပေးနိုင်လျှင် fallback အဖြစ် `_filter_recommendation_candidates()` နှင့် `rank_destinations()` ကို အသုံးပြုတယ်။
5. နာမည်ကြီးနေရာ ရှာလိုသော intent ရှိလျှင် `apply_landmark_priority()` ကို ထပ်သုံးနိုင်တယ်။
6. Result ကို JSON record များအဖြစ် ပြန်ပေးတယ်။

**Strict City Match** ဆိုတာ User က မြို့တစ်မြို့ကို အတိအကျ ရှာတဲ့အခါ အခြားမြို့က မသက်ဆိုင်တဲ့ result တွေကို အစားထိုးပြသခြင်း မလုပ်ဖို့ ရည်ရွယ်ထားတဲ့ စည်းမျဉ်းဖြစ်တယ်။

### AI Assistant နှင့် Itinerary

| Method | Endpoint | လုပ်ဆောင်ချက် |
|---|---|---|
| POST | `/api/chat` | User မေးခွန်းကို AI Assistant logic သို့ ပို့ခြင်း |
| GET | `/api/itinerary/origins` | စတင်ထွက်ခွာနိုင်သည့် မြို့/နေရာများ ပြခြင်း |
| POST | `/api/itinerary/route-suggestions` | လမ်းကြောင်းပေါ်ရှိ stopover နေရာများ အကြံပြုခြင်း |
| POST | `/api/itinerary` | Multi-day itinerary တည်ဆောက်ခြင်း |
| POST | `/api/supporting-recommendations` | Hotel နှင့် Restaurant အကြံပြုခြင်း |

Itinerary endpoint သည် origin/return location ကို coordinate ပါရှိသည့်နေရာအဖြစ် resolve လုပ်ပြီးမှ Planner ကို ခေါ်တယ်။ Location မတွေ့ပါက မမှန်ကန်တဲ့ route တစ်ခုကို တိတ်တဆိတ် မဖန်တီးဘဲ validation error ပြန်ပေးတယ်။

### User Authentication နှင့် Personalization

| Method | Endpoint | လုပ်ဆောင်ချက် |
|---|---|---|
| POST | `/api/auth/register` | User account အသစ်ဖန်တီးခြင်း |
| POST | `/api/auth/login` | User login |
| GET | `/api/auth/me` | လက်ရှိ session user ကို ကြည့်ခြင်း |
| POST | `/api/personalization/event` | User interaction သိမ်းခြင်း |
| GET | `/api/personalization/summary` | User interaction အကျဉ်းချုပ် |
| GET | `/api/personalization/saved` | Save လုပ်ထားသော destination များ |
| POST | `/api/personalization/reset` | Personalization history ကို reset လုပ်ခြင်း |
| GET | `/api/personalization/profile` | User preference profile |
| POST | `/api/personalization/recommendations` | Personalization ပါသော recommendation |

လုံခြုံရေးအတွက် `Depends(_require_session)` ကဲ့သို့ dependency များဖြင့် session စစ်ဆေးတယ်။ Admin API များမှာ `_require_admin`၊ ပိုမိုအခွင့်အာဏာရှိသည့်လုပ်ဆောင်ချက်များမှာ `_require_superadmin` ကို သုံးတယ်။ Interaction request ထဲက user_id ကို မယုံကြည်ဘဲ authenticated session မှ user ID ကို ယူတာက အရေးကြီးတဲ့ security rule ဖြစ်တယ်။

### Admin API

Admin endpoint များတွင် user စီမံခန့်ခွဲခြင်း၊ password ပြောင်းခြင်း၊ image upload၊ database backup၊ destination CRUD၊ business CRUD နှင့် interaction analytics တို့ ပါဝင်တယ်။ Admin လုပ်ဆောင်ချက်တွေဟာ public endpoint မဟုတ်ဘဲ သက်ဆိုင်ရာ permission dependency ဖြတ်သန်းရတယ်။

---

# 3. Destination Data နှင့် Database Layer

## 3.1 `src/database.py`

ဒီဖိုင်က SQLite နဲ့ အလုပ်လုပ်တဲ့ အဓိက Data Access Layer ဖြစ်တယ်။

အရေးကြီးသော path များ —

- `DB_PATH` — လက်ရှိအသုံးပြုမည့် SQLite database။ Environment variable ဖြင့် ပြောင်းနိုင်တယ်။
- `SEED_DB_PATH` — Repository ထဲက seed database။
- `CSV_PATH` — Destination CSV dataset။
- `IMAGES_DIR` — Destination image များ။
- `IMAGE_MANIFEST_PATH` — Image metadata manifest။

အရေးကြီးသော function များ —

- `ensure_database()` — Live database မရှိသေးလျှင် seed database မှ စတင်ဖန်တီးတယ်။ ရှိပြီးသား live database ကို overwrite မလုပ်ဘူး။
- `get_connection()` — SQLite connection ဖွင့်ပြီး row များကို column name ဖြင့် ဖတ်နိုင်အောင် သတ်မှတ်တယ်။
- `init_db()` — Table/schema များကို စတင်ပြင်ဆင်တယ်။
- `get_all_destinations()` — Destination catalogue ကို DataFrame အဖြစ် ရယူတယ်။
- `get_destination_by_id()` — ID တစ်ခုအလိုက် record ရှာတယ်။
- `create_destination()`, `update_destination()`, `delete_destination()` — Destination CRUD လုပ်ဆောင်ချက်များ။
- `get_destination_cost_coverage()` — ခရီးစရိတ် field များ ပြည့်စုံမှုကို စစ်တယ်။

Database layer က API response ကို တိုက်ရိုက်မရေးဘဲ data ကို ဖတ်/ရေးပေးတဲ့ တာဝန်ကိုသာ အဓိကယူတယ်။

## 3.2 `src/import_dataset.py`

CSV dataset ကို SQLite ထဲသို့ import လုပ်တဲ့ script ဖြစ်တယ်။ CSV ထဲက destination field များကို database schema နဲ့ ကိုက်ညီအောင် ပြောင်းပြီး destination record များကို ထည့်သွင်း/ပြင်ဆင်တယ်။

Dataset ပြင်ပြီးနောက် CSV ပြောင်းတာနဲ့ Production database အလိုအလျောက် မပြောင်းဘူး။ Import workflow ကို သီးခြား run လုပ်ရတယ်။ Production မှာ database က persistent data ဖြစ်တဲ့အတွက် backup နှင့် deployment policy ကို မလိုက်နာဘဲ seed DB ကို အစားထိုးခြင်း မလုပ်သင့်ဘူး။

## 3.3 `src/language_mapping.py`

မြန်မာအမည်၊ English name၊ alias နှင့် common term များကို တစ်နေရာတည်းသို့ normalize/resolve လုပ်ဖို့ အသုံးပြုတယ်။

အဓိက function များ —

- `normalize_text()` — စာသားကို ရှာဖွေရလွယ်အောင် normalize လုပ်တယ်။
- `resolve_destination_name()` — User ပေးတဲ့ destination အမည်ကို canonical destination နဲ့ ချိတ်တယ်။
- `normalize_query_to_english()` — မြန်မာ query ကို mapping ရှိသည့်အတိုင်း English search term သို့ ပြောင်းတယ်။
- `create_destination_alias()` — Destination alias အသစ်ထည့်တယ်။
- `seed_default_language_mappings()` — Default mapping များ ဖြည့်တယ်။

ဥပမာ User က “ရွှေတိဂုံ” ဟု ရှာလျှင် alias mapping က “Shwedagon Pagoda” နဲ့ တူညီသော destination ဖြစ်ကြောင်း ရှာဖွေရေးစနစ်ကို ကူညီပေးတယ်။ Mapping မရှိသေးတဲ့ စာလုံးတိုင်းကို ဘာသာပြန်နိုင်တဲ့ machine translation system မဟုတ်ဘူး။

## 3.4 `src/destination_search.py`

ဒါဟာ Bilingual Destination Search Engine ဖြစ်တယ်။ Search ကို အဆင့်လိုက် လုပ်တယ် —

1. Exact destination name / canonical name
2. Known alias match
3. Partial phrase match
4. Township / city / region scope match
5. သင့်လျော်သည့်အခါ semantic relevance

အဓိက function `search_destinations()` က query, category, region, budget, season, family-friendly filter များကို လက်ခံပြီး result နှင့် match summary ကို ပြန်ပေးတယ်။ `add_alias()` က search index ထဲ alias ထည့်တယ်။ `clear_destination_search_cache()` က cache ရှင်းတယ်။

ဒီနည်းလမ်းက “နာမည်အတိအကျ ရှာတာ” နဲ့ “အဓိပ္ပာယ်နီးစပ်တာ ရှာတာ” ကို မရောထွေးစေဖို့ ရည်ရွယ်ထားတယ်။

---

# 4. AI Recommendation Engine — `src/recommender.py`

ဒီဖိုင်က Destination ranking အတွက် အဓိက logic ဖြစ်တယ်။ User query တစ်ခုအတွက် ဘယ်နေရာတွေက ပိုသင့်တော်သလဲဆိုတာ score တွက်ပြီး အစဉ်လိုက်စီတယ်။

## 4.1 Catalogue ပြင်ဆင်ခြင်း

- `_normalize_destination_columns()` — Dataset column name မတူညီမှုတွေကို တစ်ပုံစံတည်းဖြစ်အောင် ပြင်တယ်။
- `_combined_text_from_normalized()` / `build_combined_text()` — Name, category, tags, description စတဲ့ text field များကို စုစည်းတယ်။
- `prepare_catalogue()` — Recommendation အတွက် သုံးမည့် catalogue ကို ပြင်ဆင်ပြီး cache လုပ်တယ်။
- `_frame_fingerprint()` — Data ပြောင်းလဲမှုရှိ/မရှိ ခွဲခြားဖို့ fingerprint တည်ဆောက်တယ်။

## 4.2 TF-IDF ဆိုတာဘာလဲ

TF-IDF (Term Frequency–Inverse Document Frequency) က စာသားတစ်ခုထဲမှာ ဘယ်စကားလုံးတွေက အရေးပါသလဲဆိုတာကို ကိန်းဂဏန်း vector အဖြစ် ပြောင်းပေးတဲ့နည်းလမ်းဖြစ်တယ်။

ဥပမာ —
- Query: “lake mountain nature”
- Destination A description: “freshwater lake, mountain scenery”
- Destination B description: “ancient pagoda, religious heritage”

TF-IDF vector များရဲ့ cosine similarity ကို တွက်တဲ့အခါ A က query နဲ့ စာသားပိုင်းဆိုင်ရာ နီးစပ်နိုင်တယ်။

Code ထဲမှာ —
- `_build_tfidf_index()` — Catalogue text မှ TF-IDF index တည်ဆောက်တယ်။
- `calculate_tfidf_scores()` — Query နဲ့ destination တစ်ခုချင်း similarity တွက်တယ်။

Cosine similarity သည် vector နှစ်ခု၏ ဦးတည်ရာနီးစပ်မှုကို တိုင်းတာခြင်းဖြစ်ပြီး လူကြိုက်နှုန်း probability မဟုတ်ဘူး။

## 4.3 Multilingual Semantic Search

Optional SentenceTransformer model ရှိပြီး `SMARTDESTINATION_SEMANTIC_SEARCH` ကို ဖွင့်ထားလျှင် free-form query များအတွက် semantic similarity ကို တွက်နိုင်တယ်။

- `_load_semantic_model()` — SentenceTransformer model ကို load လုပ်တယ်။
- `_encode_semantic_corpus()` — Catalogue description များကို embedding ပြောင်းတယ်။
- `calculate_semantic_scores()` — Query embedding နဲ့ destination embedding တို့ကို နှိုင်းယှဉ်တယ်။

လက်ရှိ code အရ free-form query branch မှာ semantic score 70% + TF-IDF score 30% ကို ပေါင်းသုံးတယ်။ Optional model မရနိုင်လျှင် TF-IDF ကို fallback အဖြစ် ဆက်သုံးနိုင်တယ်။

## 4.4 Autoencoder Embedding

Autoencoder က input feature များကို ပိုသေးငယ်တဲ့ latent representation အဖြစ် encode လုပ်ပြီး ပြန်လည်တည်ဆောက်ရန် သင်ယူတဲ့ Neural Network ဖြစ်တယ်။

Project ထဲမှာ —
- Encoder — Feature vector ကို 128-dimensional latent vector အဖြစ် ချုံ့တယ်။
- Decoder — Latent vector မှ မူလ feature vector ကို ပြန်တည်ဆောက်တယ်။
- Training — Input နဲ့ reconstructed output တို့ရဲ့ Mean Squared Error (MSE) ကို လျှော့ချတယ်။

Destination တစ်ခုချင်းစီကို embedding vector ဖြင့် ကိုယ်စားပြုနိုင်လာပြီး vector များ၏ cosine similarity ဖြင့် profile ဆင်တူမှုကို နှိုင်းယှဉ်နိုင်တယ်။

လက်ရှိ `rank_destinations()` implementation အရ named destination-to-destination recommendation တွင် Autoencoder score 65% + TF-IDF score 35% ကို ပေါင်းသုံးတယ်။ ဥပမာ “Inle Lake နဲ့ ဆင်တူတဲ့နေရာများ” လို query ဖြစ်တယ်။ Autoencoder artifact မရှိလျှင် TF-IDF fallback ကို သုံးနိုင်တယ်။

**သတိပြုရန်** — Autoencoder သည် User preference ကို supervised learning ဖြင့် သင်ယူထားသော model မဟုတ်ဘူး။ Dataset feature pattern များကို compressed representation အဖြစ် သင်ယူထားခြင်းဖြစ်တယ်။

## 4.5 Metadata နှင့် Intent Bonus

Similarity score တစ်ခုတည်းနဲ့ result မဆုံးဖြတ်ဘူး။ `rank_destinations()` က အောက်ပါ signal များကို ထပ်ပေါင်းတယ် —

- Category တူညီမှု
- Region တူညီမှု
- Budget ကိုက်ညီမှု
- Season ကိုက်ညီမှု
- Query destination နဲ့ profile field တူညီမှု
- Rating bonus
- Family-friendly / activity / travel intent bonus

လက်ရှိ code ထဲမှာ Category/Region/Budget/Season bonus များကို သတ်မှတ်ထားတဲ့ weight အတိုင်း ထည့်တယ်။ နောက်ဆုံး `match_score` ကို အမြင့်ဆုံးမှ အနိမ့်ဆုံးအလိုက် sort လုပ်ပြီး rating ကို tie-breaker အဖြစ် သုံးတယ်။

အရေးကြီးဆုံးအချက် — `match_score` သည် relative ranking score ဖြစ်တယ်။ “User က ဒီနေရာကို 85% ကြိုက်မယ်” ဆိုတဲ့ probability မဟုတ်ဘူး။

## 4.6 `rank_destinations()` ၏ အဆင့်လိုက် Flow

1. Database မှ catalogue ရယူတယ်။
2. Column name နှင့် text များ normalize လုပ်တယ်။
3. Region / Category / Budget / Season / Family filter များကို အသုံးပြုတယ်။
4. Query က destination တစ်ခုကို အမည်တပ်ထားသလား စစ်တယ်။
5. Query text သို့မဟုတ် destination profile ကို TF-IDF input အဖြစ် သုံးတယ်။
6. လိုအပ်လျှင် Semantic score တွက်တယ်။
7. Named destination comparison ဖြစ်ပြီး embedding ရှိလျှင် Autoencoder + TF-IDF score တွက်တယ်။
8. Metadata, rating, intent bonus များ ထည့်တယ်။
9. Query ကိုယ်တိုင်နှင့် alias duplicate ကို result မှ ဖယ်တယ်။
10. `match_score` ဖြင့် sort လုပ်ပြီး category diversity ကို ထိန်းတယ်။

---

# 5. Neural Network Training Pipeline

AI model training အတွက် အဓိကဖိုင် ၃ ခုက `src/preprocessing.py`, `ai_model/train.py`, `ai_model/predict.py` ဖြစ်တယ်။

## 5.1 Preprocessing — `src/preprocessing.py`

Raw CSV ထဲက data ကို Neural Network နားလည်နိုင်တဲ့ numeric feature matrix အဖြစ် ပြောင်းတယ်။

### Feature အမျိုးအစားများ

- Numeric — latitude, longitude, rating ကဲ့သို့ ကိန်းဂဏန်း field များ။
- Categorical — category, region, budget စတဲ့ အုပ်စုအမည် field များ။
- Text — description, tags, travel style, activity information စတဲ့ စာသားများ။

### Transformer

- Numeric pipeline — Missing value ကို median ဖြင့် ဖြည့်ပြီး StandardScaler ဖြင့် scale လုပ်တယ်။
- Categorical pipeline — Missing value ကို most frequent value ဖြင့် ဖြည့်ပြီး OneHotEncoder ဖြင့် vector ပြောင်းတယ်။
- Text pipeline — TF-IDF Vectorizer ဖြင့် text ကို vector ပြောင်းတယ်။
- ColumnTransformer — Pipeline သုံးမျိုးကို feature matrix တစ်ခုတည်းအဖြစ် ပေါင်းတယ်။

Output များ —

- `data/processed/destination_features.npz` — Sparse feature matrix
- `data/processed/destination_ids.csv` — Feature row နဲ့ destination ID ဆက်စပ်မှု
- `data/processed/preprocessing_metadata.json` — Feature/row metadata
- `models/destination_preprocessor.joblib` — နောက်ပိုင်း data အသစ်ကို တူညီတဲ့ rule နဲ့ transform လုပ်ရန်
- `models/feature_names.json` — Feature အမည်များ

Sparse matrix သုံးခြင်းက One-Hot နှင့် TF-IDF လို zero များတဲ့ matrix ကို memory သက်သာစွာ သိမ်းနိုင်ဖို့ ဖြစ်တယ်။

## 5.2 Model Train — `ai_model/train.py`

`DestinationAutoencoder` class က PyTorch Neural Network ဖြစ်တယ်။

```text
Input Feature Vector
        |
        v
Linear(input_dim -> hidden_dim)
        |
       ReLU
        |
        v
Linear(hidden_dim -> 128)
        |
        v
  Latent Embedding
        |
        v
Linear(128 -> hidden_dim)
        |
       ReLU
        |
        v
Linear(hidden_dim -> input_dim)
        |
        v
Reconstructed Feature Vector
```

Training လုပ်ပုံ —

1. Preprocessed sparse matrix ကို load လုပ်တယ်။
2. Train/Validation sample ခွဲတယ်။
3. Batch အလိုက် model ထဲ ထည့်တယ်။
4. Model output နဲ့ original input ကြား MSE loss တွက်တယ်။
5. Adam optimizer ဖြင့် weight များ update လုပ်တယ်။
6. Validation loss အနည်းဆုံးရတဲ့ model state ကို သိမ်းတယ်။
7. `models/destination_autoencoder.pth` နဲ့ training metadata ကို save လုပ်တယ်။

Training loss လျော့ခြင်းက input ကို ပြန်တည်ဆောက်နိုင်မှု ကောင်းလာခြင်းကို ပြတာဖြစ်ပြီး ခရီးသွား recommendation ကောင်းမွန်ကြောင်း တစ်ခုတည်းနဲ့ သက်သေမပြနိုင်ဘူး။ Recommendation quality ကို သီးခြား evaluation လုပ်ရတယ်။

## 5.3 Embedding ထုတ်ခြင်း — `ai_model/predict.py`

1. Trained model checkpoint ကို load လုပ်တယ်။
2. Feature matrix ကို batch အလိုက် ဖတ်တယ်။
3. `model.encode()` ဖြင့် encoder output ထုတ်တယ်။
4. L2 normalization လုပ်တယ်။
5. Embedding matrix ကို `data/processed/destination_embeddings.npy` အဖြစ် save လုပ်တယ်။

ဒီ embedding matrix ကို Recommendation engine က destination-to-destination similarity တွက်ရာမှာ အသုံးပြုတယ်။

## 5.4 Evaluation

- `ai_model/evaluate.py` — Embedding validity, similarity နှင့် recommendation sample များကို စစ်ဆေးတယ်။
- `ai_model/evaluate_embedding_quality.py` — Embedding quality ဆိုင်ရာ စစ်ဆေးမှု။
- `ai_model/evaluate_recommendation_quality.py` — Recommendation output quality စစ်ဆေးမှု။
- `scripts/audit_recommendation_quality.py` — Recommendation audit။
- `scripts/evaluate_recommendation_queries.py` — Query အစုလိုက် စမ်းသပ်မှု။

Training loss, embedding similarity, recommendation relevance တို့ဟာ မတူညီတဲ့ metric များဖြစ်တယ်။ တစ်ခုအောင်မြင်တာနဲ့ အခြားတစ်ခုလည်း အောင်မြင်တယ်လို့ မဆိုနိုင်ဘူး။

---

# 6. AI Assistant — `src/ai_assistant.py`

ဒီ module က User ရဲ့ natural-language travel question ကို နားလည်ဖို့ rule-based intent detection, location detection, filtering နှင့် recommendation engine ကို ချိတ်ဆက်ပေးတယ်။

အရေးကြီးသော function များ —

- `_clean_text()` — Query စာသားကို normalize လုပ်တယ်။
- `_find_destination()` — မေးခွန်းထဲမှာ destination အမည် ပါ/မပါ ရှာတယ်။
- `detect_city_scope()` — မေးခွန်းက ဘယ်မြို့/မြို့နယ်ကို ရည်ညွှန်းသလဲ သိတယ်။
- `_detect_region()` — Region ကို ခွဲခြားတယ်။
- `_detect_category()` — Nature, Cultural စတဲ့ category intent ကို ခွဲတယ်။
- `_detect_budget()` — Budget intent ကို ခွဲတယ်။
- `_detect_season()` — သွားရောက်မည့်ရာသီကို ခွဲတယ်။
- `_detect_language()` — Burmese / English output language ကို ခွဲတယ်။
- `_filter_recommendation_candidates()` — Scope နှင့် ကိုက်ညီတဲ့ candidate များကို ရွေးတယ်။
- `_rank_with_fallback()` — အဓိက recommendation engine မရနိုင်တဲ့အခါ fallback ကို စီမံတယ်။
- `ask_about_destination()` — Assistant ရဲ့ အဓိက entry function ဖြစ်တယ်။

Assistant ရဲ့ အလုပ်လုပ်ပုံ —

1. User question ကို လက်ခံတယ်။
2. Language, city, region, category, budget, season, named destination တို့ကို detect လုပ်တယ်။
3. သက်ဆိုင်ရာ destination များကို scope/filter လုပ်တယ်။
4. Recommendation engine ကို ခေါ်တယ်။
5. Result များကို Burmese သို့မဟုတ် English ဖြင့် ဖော်ပြတယ်။
6. မသေချာတဲ့ query ကို မသက်ဆိုင်တဲ့မြို့တစ်မြို့နဲ့ အစားထိုးမပြသဖို့ fallback note ထည့်နိုင်တယ်။

ဒီ module ကို Large Language Model တစ်ခုတည်းက အဖြေအားလုံးကို ဖန်တီးပေးတဲ့စနစ်လို့ မယူဆသင့်ဘူး။ လက်ရှိ implementation ရဲ့ အဓိကအပိုင်းက Python rule, search, ranking နှင့် template-based response composition ဖြစ်တယ်။

---

# 7. Itinerary Planner — `src/itinerary.py`

Itinerary Planner က AI ranking ရလာတဲ့ destination များထဲက ခရီးစဉ်အဖြစ် တကယ်သွားနိုင်မယ့် နေရာများကို အချိန်၊ အကွာအဝေး၊ နေ့စဉ် capacity၊ Budget တို့နဲ့ စစ်ပြီး ရွေးတယ်။

## 7.1 အဓိက Function များ

- `_coordinates()` — Destination ရဲ့ latitude/longitude ကို စစ်ပြီး coordinate tuple ထုတ်တယ်။
- `_haversine_km()` — ကမ္ဘာ့မျက်နှာပြင်ပေါ်ရှိ coordinate နှစ်ခုကြား straight-line distance ကို တွက်တယ်။
- `_leg_metrics_full()` / `_leg_metrics()` — Route leg တစ်ခုရဲ့ distance/time estimate ကို တွက်တယ်။
- `_transport_cost()` — Intercity transport cost estimate တွက်တယ်။
- `_visit_duration()` — နေရာတစ်ခုမှာ လည်ပတ်ရန် ကြာချိန် ခန့်မှန်းတယ်။
- `_interest_boost()` — User ရဲ့ စိတ်ဝင်စားမှု tag နဲ့ ကိုက်ညီရင် score အနည်းငယ် တိုးပေးတယ်။
- `_origin_point()` — Starting point coordinate ကို resolve လုပ်တယ်။
- `build_origin_catalogue()` — စတင်ထွက်ခွာနိုင်တဲ့ နေရာများစာရင်း တည်ဆောက်တယ်။
- `_build_costed_plan()` — Day-by-day route, time, distance, cost ကို တွက်တယ်။
- `_optimize_selected_route()` — ရွေးပြီးသား stop များ၏ အစီအစဉ်ကို ပိုကောင်းအောင် စမ်းသပ်တယ်။
- `generate_itinerary()` — Planner ရဲ့ အဓိက function ဖြစ်တယ်။
- `generate_itinerary_options()` — Alternative itinerary များ ဖန်တီးတယ်။

## 7.2 Planner ရဲ့ အဆင့်များ

1. User ရွေးထားတဲ့ origin, return point, days, places/day, travelers, interests, budget ကို လက်ခံတယ်။
2. Destination များကို region/category/budget filter လုပ်တယ်။
3. AI `match_score` နှင့် interest tag များအပေါ် မူတည်ပြီး candidate များ စီတယ်။
4. Coordinate မရှိတဲ့ destination ကို route calculation မှာ မသုံးဘူး။
5. AI ranking မြင့်တဲ့နေရာများနှင့် origin နီးတဲ့နေရာများကို shortlist ပေါင်းတယ်။
6. Route provider ကို configure လုပ်ထားလျှင် road distance matrix တောင်းတယ်။ မရှိလျှင် coordinate-based estimate ကို သုံးတယ်။
7. Candidate တစ်ခုချင်း ထပ်ထည့်ပြီး trial plan တည်ဆောက်တယ်။
8. နေ့စဉ်ခရီးသွားချိန်၊ လည်ပတ်ချိန်၊ distance limit နှင့် budget ကို မကျော်မှသာ candidate ကို ထည့်တယ်။
9. Return trip အပါအဝင် feasible ဖြစ်တဲ့ plan ကို ပြန်ပေးတယ်။

## 7.3 Required Stop / Stopover

User ကိုယ်တိုင်ရွေးထားတဲ့ via-stop များဟာ ပုံမှန် AI candidate များနဲ့ မတူဘူး။ Planner က required stop ID များကို သီးခြား resolve လုပ်ပြီး outbound route အစီအစဉ်ထဲ ထည့်တယ်။ ရွေးထားတဲ့ stop မတွေ့ခြင်း၊ coordinate မရှိခြင်း၊ နေ့စဉ် limit မဖြစ်နိုင်ခြင်းတို့ရှိလျှင် status ကို response ထဲ ပြန်ပေးတယ်။

## 7.4 Distance နှင့် Time ကန့်သတ်ချက်

- Haversine distance သည် coordinate နှစ်ခုကြား တည့်တည့်အကွာအဝေးဖြစ်တယ်။
- Road routing provider ရှိပြီး route pair ရနိုင်လျှင် road distance/time ကို သုံးနိုင်တယ်။
- Road routing မရလျှင် code ထဲရှိ fixed multiplier ဖြင့် ခန့်မှန်းထားတဲ့ route distance/time ကို သုံးတယ်။
- Live traffic, ferry/train/flight timetable အားလုံးကို အလိုအလျောက် ရယူနေတဲ့စနစ် မဟုတ်ဘူး။

## 7.5 Cost Calculation

Planner က accommodation/night, food/day, entrance fee, local transport/day, other/day စတဲ့ field များကို အသုံးပြုတယ်။ Traveler အရေအတွက်အလိုက် per-person cost များကို scale လုပ်ပြီး accommodation ကို room sharing rule နဲ့ တွက်တယ်။ Intercity transport estimate က traveler တစ်ဦးချင်းစီအလိုက် မတိုးနိုင်တဲ့ cost အမျိုးအစားအဖြစ် သတ်မှတ်ထားတယ်။

ကုန်ကျစရိတ်များသည် database ထဲက estimate များဖြစ်ပြီး အမှန်တကယ် လက်ရှိရောင်းဈေး/booking price အာမခံချက် မဟုတ်ဘူး။

---

# 8. Personalization — `backend/personalization.py`

ဒီ module က User တစ်ဦးချင်းစီရဲ့ interaction history ကို အခြေခံပြီး baseline recommendation ကို ပြန်စီတယ်။

## 8.1 Event အမျိုးအစား

Project မှာ search, click, like, save, visited, rating, itinerary_add, dismiss စတဲ့ event များကို မှတ်တမ်းတင်နိုင်တယ်။

`record_event()` က event သိမ်းတယ်။ `toggle_event()` က Like/Save/Not-interested ကဲ့သို့ state ပြောင်းတဲ့ event များကို ထပ်ခါထပ်ခါ duplicate မဖြစ်စေဘဲ toggle လုပ်တယ်။ `saved_destinations()` က User Save လုပ်ထားတဲ့နေရာများ ပြန်ယူတယ်။

## 8.2 User Profile Ranking

Personalization logic က အောက်ပါ signal များကို သုံးတယ် —

- User Like/Save/Visited စတဲ့ positive interaction များ
- Dismiss စတဲ့ negative signal များ
- User ကြိုက်နှစ်သက်တဲ့ township
- Category နှင့် region
- Travel style, activity, landscape tag
- Destination description အပေါ် TF-IDF similarity
- မူလ AI baseline score

Code ထဲမှာ content similarity, categorical preference, direct interaction, location tier နှင့် baseline AI score တို့ကို weight ပေးပြီး `_personal_score` တွက်တယ်။ Like/Save လုပ်ထားတဲ့ destination များကိုလည်း အပေါ်ပိုင်းမှာ ထိန်းထားတယ်။

**အရေးကြီးချက်** — ဒီဟာက user-specific content-based reranking ဖြစ်တယ်။ Collaborative Filtering သို့မဟုတ် Neural Collaborative Filtering model ကို user အများအပြားရဲ့ preference label နဲ့ train လုပ်ထားတာ မဟုတ်ဘူး။

---

# 9. Supporting Recommendation နှင့် အခြား Module များ

| ဖိုင် | တာဝန် |
|---|---|
| `backend/business_catalog.py` | Hotel/Restaurant business catalogue ကို SQLite ဖြင့် သိမ်း၊ ရှာ၊ စီမံခြင်း |
| `ai_model/recommend_supporting.py` | Hotel/Restaurant အတွက် area, type, budget fit အပေါ် မူတည်ပြီး rank လုပ်ခြင်း |
| `ai_model/train_supporting_models.py` | Supporting recommendation model များ train လုပ်ခြင်း |
| `src/landmark_ranking.py` | နာမည်ကြီး landmark များကို သတ်မှတ်ထားတဲ့အခါ priority ပေးခြင်း |
| `src/runtime_embeddings.py` | Runtime မှာ destination feature အသစ်များကို saved preprocessor/model နဲ့ embedding ထုတ်ခြင်း |
| `src/routing.py` | Road distance matrix provider ကို ခေါ်ခြင်း၊ cache နှင့် request limit ကို ထိန်းခြင်း |
| `src/knowledge_store.py` | Destination နဲ့ဆိုင်တဲ့ web evidence/knowledge ကို သိမ်းခြင်း၊ confidence/verification state ထိန်းခြင်း |
| `src/web_retrieval.py` | ပြင်ပ web information ရယူရေးအတွက် helper logic |
| `src/image_storage.py` | Destination image များကို persistent storage သို့ upload/save လုပ်ခြင်း |
| `backend/github_images.py` | GitHub image storage integration |
| `backend/image_recovery.py` | Image manifest မှ database image link များ ပြန်လည်ချိတ်ဆက်ခြင်း |

## 9.1 Runtime Embedding နှင့် Model Retraining ကွာခြားချက်

Destination အသစ်တစ်ခု ထည့်လိုက်တာနဲ့ အမြဲ Autoencoder ကို ပြန် train လုပ်ရမယ်လို့ မဆိုလိုဘူး။

- **Runtime transform** — Saved preprocessor ကို အသုံးပြုပြီး destination အသစ်ရဲ့ feature ကို တူညီတဲ့ feature space ထဲ ပြောင်းတယ်။ ရှိပြီးသား model ကို သုံးပြီး embedding ထုတ်နိုင်တယ်။
- **Full retraining** — Dataset distribution, feature vocabulary, category/text pattern များ သိသိသာသာ ပြောင်းလာလျှင် preprocessor ကို ပြန် fit လုပ်၊ model ပြန် train လုပ်၊ embedding အားလုံး ပြန်ထုတ်ဖို့ လိုနိုင်တယ်။

Feature dimension နှင့် column mapping မကိုက်ညီဘဲ model ဟောင်းကို သုံးခြင်းက မမှန်ကန်တဲ့ output ဖြစ်စေနိုင်တယ်။

---

# 10. Dataset မှ AI Recommendation အထိ Workflow

```text
CSV Dataset
   |
   v
src/import_dataset.py
   |
   v
SQLite Database
   |
   v
src/preprocessing.py
   |
   +--> destination_features.npz
   +--> destination_ids.csv
   +--> destination_preprocessor.joblib
   |
   v
ai_model/train.py
   |
   v
destination_autoencoder.pth
   |
   v
ai_model/predict.py
   |
   v
destination_embeddings.npy
   |
   v
src/recommender.py
   |
   v
FastAPI Recommendation / Assistant / Itinerary
```

Dataset ပြောင်းလဲမှုကို production app က CSV ကို တိုက်ရိုက်ဖတ်ပြီး အလိုအလျောက် model update လုပ်တာ မဟုတ်ဘူး။ Database import, preprocessing, model/embedding refresh တို့ကို စနစ်တကျ run လုပ်ရတယ်။

## 10.1 Local Model Refresh Command များ

Repository root မှာ Python environment ကို activate လုပ်ပြီး လိုအပ်သလို အောက်ပါ command များ run လုပ်နိုင်တယ် —

```bash
python scripts/audit_geographic_coordinates.py
python src/import_dataset.py
python scripts/audit_database.py
python src/preprocessing.py
python ai_model/train.py
python ai_model/predict.py
python ai_model/evaluate.py
```

ဒီ workflow ကို production database ပေါ်မှာ မစမ်းသပ်ဘဲ တိုက်ရိုက် run မလုပ်ပါနှင့်။ Production DB သည် persistent state ဖြစ်ပြီး backup/maintenance plan လိုအပ်တယ်။ Model refresh ပြီးရင် artifact များကို version နှင့်အတူ စစ်ဆေးပြီးမှ deploy လုပ်သင့်တယ်။

---

# 11. Tests နှင့် Quality Audit

`tests/` ထဲမှာ API/business logic ကို ကာကွယ်ဖို့ regression test များ ရှိတယ်။

အဓိက test group များ —

- Itinerary — `test_itinerary_*.py`: နေ့စဉ် capacity, multi-day return, origin, route, optimizer စမ်းသပ်ခြင်း။
- Routing — `test_routing_provider.py`: Road routing provider behavior စမ်းသပ်ခြင်း။
- Destination Graph — `test_destination_graph*.py`: Graph structure နှင့် quality စစ်ခြင်း။
- Personalization — `test_destination_engagement.py`: User interaction ranking နှင့် engagement စမ်းသပ်ခြင်း။
- Runtime Embedding — `test_runtime_embeddings.py`: Feature အသစ်များ embedding ထုတ်နိုင်မှု စမ်းသပ်ခြင်း။
- Persistence — `test_db_persistence.py`, image manifest tests: Database နှင့် image state မပျောက်စေရန် စစ်ခြင်း။
- Security — `test_security_and_recovery.py`: Security/recovery behavior စစ်ခြင်း။
- Deployment — `test_production_deploy_script.py`: Deploy script အပြုအမူ စစ်ခြင်း။

Test အားလုံး pass ဖြစ်ခြင်းက စမ်းသပ်ထားတဲ့ scenario များ အောင်မြင်တယ်လို့ ဆိုလိုတယ်။ လက်တွေ့လမ်းပန်းဆက်သွယ်ရေး၊ ခရီးစရိတ်နှင့် destination data အားလုံး မှန်ကန်ကြောင်း အာမခံတာ မဟုတ်ဘူး။

---

# 12. Debug လုပ်ရာတွင် ဘယ်ဖိုင်ကို ကြည့်မလဲ

| ပြဿနာ | စတင်စစ်ဆေးရန် |
|---|---|
| API မတက်ခြင်း | `backend/main.py`, server logs, `/api/health` |
| Destination မပေါ်ခြင်း | `src/database.py`, `src/import_dataset.py`, `/api/destinations` |
| မြန်မာအမည်နဲ့ မရှာနိုင်ခြင်း | `src/language_mapping.py`, `src/destination_search.py` |
| Recommendation မသက်ဆိုင်ခြင်း | `src/recommender.py`, `src/ai_assistant.py`, evaluation scripts |
| Similar destination မမှန်ခြင်း | `ai_model/train.py`, `ai_model/predict.py`, embeddings |
| Itinerary နေရာမရွေးနိုင်ခြင်း | `src/itinerary.py`, coordinate fields, cost fields, routing config |
| Return journey မတွက်နိုင်ခြင်း | `backend/main.py` itinerary endpoint နှင့် `src/itinerary.py` |
| User preference မပြောင်းခြင်း | `backend/personalization.py`, personalization API |
| Image ပျောက်ခြင်း | `src/image_storage.py`, `backend/image_recovery.py`, manifest path |
| Hotel/Restaurant မပေါ်ခြင်း | `backend/business_catalog.py`, `ai_model/recommend_supporting.py` |

Debug လုပ်တဲ့အခါ အရင်ဆုံး API request/response နဲ့ server log ကို စစ်ပါ။ ပြီးမှ သက်ဆိုင်ရာ module function ထဲကို လိုက်ကြည့်ပါ။ Frontend ကို အရင်ပြင်ခြင်းထက် backend က မှန်ကန်တဲ့ data ပြန်ပေးနေ/မပေးနေကို အတည်ပြုခြင်းက ပိုထိရောက်တယ်။

---

# 13. နည်းပညာဆိုင်ရာ ကန့်သတ်ချက်များ

1. Autoencoder သည် feature reconstruction အတွက် unsupervised representation learning ဖြစ်ပြီး real traveller preference ကို တိုက်ရိုက်သင်ယူထားတာ မဟုတ်ဘူး။
2. Recommendation score သည် relative ranking signal ဖြစ်ပြီး probability မဟုတ်ဘူး။
3. Semantic search သည် optional dependency/model ရှိမှ အလုပ်လုပ်နိုင်တယ်။ မရှိလျှင် TF-IDF fallback ရှိတယ်။
4. Personalization သည် content-based reranking ဖြစ်ပြီး collaborative filtering မဟုတ်ဘူး။
5. Coordinate အချို့သည် attraction entrance တိတိကျကျ မဟုတ်ဘဲ township/locality center proxy ဖြစ်နိုင်တယ်။
6. Itinerary distance, travel time နှင့် cost များသည် provider ရရှိမှုနှင့် dataset quality အပေါ် မူတည်တဲ့ estimate များဖြစ်တယ်။
7. Live traffic, transport timetable, confirmed booking price များကို အမြဲရယူနေတဲ့ service မဟုတ်ဘူး။
8. Dataset, database, preprocessor နှင့် model artifacts တို့ဟာ တစ်ခုနဲ့တစ်ခု ကိုက်ညီဖို့ လိုတယ်။

---

# 14. အကြံပြုဖတ်ရှုရမည့်အစီအစဉ်

Code ကို စတင်လေ့လာမည့်သူအတွက် အောက်ပါအစီအစဉ်က အလွယ်ဆုံးဖြစ်တယ် —

1. `backend/main.py` — API request ဘယ်လိုဝင်သလဲ။
2. `src/database.py` — Data ဘယ်ကလာသလဲ။
3. `src/destination_search.py` နှင့် `src/language_mapping.py` — Search ဘယ်လိုလုပ်သလဲ။
4. `src/recommender.py` — AI ranking ဘယ်လိုတွက်သလဲ။
5. `src/preprocessing.py` — Dataset ကို model input ဘယ်လိုပြောင်းသလဲ။
6. `ai_model/train.py` နှင့် `ai_model/predict.py` — Neural Network ဘယ်လို train/encode လုပ်သလဲ။
7. `src/ai_assistant.py` — Natural-language question ကို ဘယ်လိုခွဲခြားသလဲ။
8. `src/itinerary.py` — Recommendation ကို ခရီးစဉ်အဖြစ် ဘယ်လိုပြောင်းသလဲ။
9. `backend/personalization.py` — User behavior ကို ဘယ်လိုအသုံးချသလဲ။
10. `tests/` — Logic မှန်/မမှန် ဘယ်လိုစမ်းသပ်ထားသလဲ။

**အနှစ်ချုပ်** — SmartDestinationApp ရဲ့ AI စနစ်ဟာ Search + Hybrid Recommendation + Autoencoder Representation + Rule-based Travel Planning + User-specific Reranking တို့ ပေါင်းစပ်ထားတဲ့ system ဖြစ်တယ်။ Backend API က အဲဒီ module တွေကို ချိတ်ဆက်ပြီး Web နဲ့ Android app နှစ်ခုစလုံးကို တူညီတဲ့ service ပေးတယ်။
