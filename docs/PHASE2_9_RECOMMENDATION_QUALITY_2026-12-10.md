# Phase 2.9 — AI Recommendation Quality Improvement

**Date:** 2026-12-10
**Scope:** Accuracy, relevance, ranking and language understanding of the existing
recommendation system. Windows 10/11, repo-local `.venv` — Python 3.13.2,
`torch 2.15.0+cpu`, `scikit-learn 1.10.0`, `numpy 2.5.5`. The optional
Sentence-Transformer semantic branch is **not installed** and stays **off** by
default.

**Approach:** inspect first, reuse the existing architecture
(`src/recommender.py`, `src/ai_assistant.py`, `src/language_mapping.py`,
`backend/main.py`), fix only genuine defects, and measure everything against a
frozen bilingual query battery. No new datasets, models or labels were invented.

---

## 1. Existing recommendation architecture (as inspected, then reused)

There are **two ranking entry points** and they share the same scoring core.

### 1.1 Search / query processing

| Layer | File | Behaviour |
|---|---|---|
| Language normalisation | `src/language_mapping.py` | `normalize_query_to_english()` maps Burmese/English terms to English using SQLite tables `destination_aliases` + `term_translations`, plus built-in `DEFAULT_TERM_TRANSLATIONS` / `DEFAULT_QUERY_SYNONYMS`. |
| Intent detection | `src/ai_assistant.py` | `_find_destination`, `_detect_requested_area`, `_detect_region`, `_detect_category`, `_detect_budget`, `_detect_season`; intents `similar_intent`, `list_intent`, `info_intent`, `itinerary_intent`. |
| Scoring + filtering | `src/recommender.py` | `rank_destinations(df, category, region, budget, season, keyword, top_n, family_friendly, db_path, knowledge_context)`. |
| API | `backend/main.py` | `/api/recommendations`, `/api/destinations`, `/api/chat`, `/api/itinerary`, `/api/model-info`, `/api/health`. |

### 1.2 Similarity / embedding stack

- **TF-IDF** — `TfidfVectorizer(max_features=15000)` built over a cached corpus
  (`_build_tfidf_index`, `lru_cache`). Used for free-form queries and as the
  text-overlap term in the hybrid score.
- **Autoencoder embeddings** — `1007 × 128`, L2-normalised
  (`data/processed/destination_embeddings.npy`). Decoder: `3215 → 512 → 128 →
  512 → 3215`, seed 42.
- **Hybrid scoring**
  - Destination-to-destination: `0.65 × autoencoder_cosine + 0.35 × tfidf_cosine`
    → label `"Autoencoder + TF-IDF (65/35)"`.
  - Free-form (when explicitly enabled): `0.70 × semantic + 0.30 × tfidf`.
  - Semantic branch gated by `SMARTDESTINATION_SEMANTIC_SEARCH` (default **off**).

### 1.3 Filters and ranking signals

- **Hard constraints** (row must match exactly): `region`, `category`, `budget`.
- **Soft masks**: `season` (month-range suitability), `family_friendly`.
- **Additive ranking signals on top of `similarity_score`** (this is what makes
  ranking *not* similarity-only):
  - category match `+0.25`
  - region match `+0.25`
  - budget match `+0.10`
  - season match `+0.10`
  - profile match `_metadata_match_bonus` (category/attraction/landscape/activity/
    style/indoor weighted, destination-to-destination only)
  - rating `= rating/5 × 0.15`
  - intent/family/nature `_intent_preference_bonus`
  - tie-break by `rating`.
- **Diversity** — `_select_diverse_recommendations` (max 2 per category unless a
  destination-to-destination comparison is requested).

This architecture was **kept**; Phase 2.9 added one recovery helper and fixed
three defects inside it.

---

## 2. §2 Query understanding — findings and fixes

All five spec example queries were run and inspected. Intent detection is
rule-based and now correct for them.

| Query (as given in spec) | Detected intent | Result |
|---|---|---|
| မန္တလေးက နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ။ | `region=Mandalay Region` | 5/5 Mandalay landmarks |
| ပုဂံမှာ ဘုရားတွေ ဘယ်နေရာတွေရှိလဲ။ | `region=Mandalay Region; category=Religious` | 5/5 Bagan pagodas/temples |
| ရှမ်းပြည်နယ်မှာ သဘာဝရှုခင်းလှတဲ့နေရာတွေ ပြပေးပါ။ | `region=Shan State; category=Nature` | 5/5 Shan nature |
| Yangon မှာ cultural places recommend လုပ်ပေးပါ။ | `region=Yangon Region; category=Culture` | 5/5 Yangon culture |
| Recommend nature destinations under my budget. | `category=Nature; budget=Low` | 5/5 Nature, Low budget |

### Defects found and fixed

**Fix 1 — category intent never matched real labels.**
`_detect_category` mapped aliases to labels that do not exist in the dataset
(`"Cultural"`, `"Historical"`), so cultural/historical queries silently fell
back to `category="All"`. The dataset labels are `Culture`, `History`,
`Shopping`, `Adventure`, `Food and drink` (plus `Nature`, `Religious`, `Beach`,
`Entertainment`, `Education`). Aliases now map to the **real** labels.

**Fix 2 — substring false positives in term matching.**
`"sea"` matched inside `"season"`, and the Burmese alias `တော` (forest) matched
inside `နေပြည်တော်` (Naypyidaw), wrongly forcing `category=Nature`. Added a
word-boundary matcher `_term_present()` for ASCII terms and replaced bare
`တော`/`တောင်` with longer forms (`သစ်တော`, `တောင်တန်း`, `တောအုပ်`).
Verified: `နေပြည်တော်မှာ နေရာတွေ ပြပါ` now detects only
`region=Naypyidaw Union Territory` and returns a mixed list (pagodas, zoo, lake).

**Fix 3 — "under my budget" not understood.**
`_detect_budget` did not recognise budget phrasings. Added
`"under my budget"`, `"within my budget"`, `"in my budget"`, `"affordable"`
(plus earlier `low-cost`, `budget-friendly`, `on a budget`). Verified: the spec
query `Recommend nature destinations under my budget.` now detects `budget=Low`.

---

## 3. §3 Recommendation ranking

Ranking was **not** changed to be similarity-only; the existing layered signals
above already combine destination relevance, region/township match, category/
activity match, budget suitability, season suitability and rating. Phase 2.9
verified each signal is present and that category/region/budget remain hard
constraints while season/family are masks.

The concrete ranking-behaviour change this phase is the fallback path (§4):
strict filters run first, and a relaxed retry only happens when the strict
result is **empty**. Nothing was padded into a non-empty list.

---

## 4. §4 Recommendation quality

| Reported issue | Finding | Resolution |
|---|---|---|
| Irrelevant recommendations | Traced to wrong category intent (Fix 1/2) and off-intent padding | Fixed category mapping; padding removed |
| Repeated destinations | Already suppressed by `_select_diverse_recommendations` | Confirmed; duplicate rate 0.0 across all 33 eval queries |
| Similarity score `0.000` | Zero similarity happens for legitimate low-overlap rows; it is not a bug. Ranking still places matches first via metadata bonuses | Documented as expected; scoring unchanged |
| Incorrect city/region results | Metric artefact: one record is stored as `"Mawlamyine area"`, not a scope leak — returned rows were all in Mawlamyine | Normalised `"<city> area"` → `"<city>"` in the eval scripts |
| Empty search results | Strict city scope returns 0 when a named city has no record | Added same-area fallback + honest note (below) |
| Incorrect category filtering | Same root cause as Fix 1/2 | Fixed |
| Mismatched recommendations | Caused by earlier "pad to N" idea | Designed out — relaxation only on empty results |

### Meaningful fallback (new)

`_rank_with_fallback()` in `src/ai_assistant.py`:

1. Run the strict, hard-constraint search.
2. **Only if it returns nothing**, relax soft filters one at a time in the order
   `season → budget → category`, stopping the moment any same-area result
   appears. The requested **geography is never widened** while an exact-area
   result exists.
3. **Only if the precise area still returns nothing**, widen to the surrounding
   region (`widened_area=True`).
4. Append `_fallback_note()` so the user is told — in Burmese or English —
   that results were broadened, instead of it being presented as an exact match.

This satisfies "provide meaningful fallback recommendations when exact matches
are unavailable" without creating off-intent recommendations.

> Note: the FastAPI `/api/recommendations` endpoint intentionally keeps strict
> city scope (`scope_policy: "strict_city_match"`, no nearby-city fallback) and
> returns `{"count": 0, "results": []}`. The fallback above applies to the chat
> assistant. Mirroring it into the API was **not** done to avoid changing the
> endpoint contract.

---

## 5. §5 Evaluation — dataset, method and limitations

Three separate, complementary checks exist. **All labels are rule-based or
structural — none are human relevance judgments.**

### 5.1 Query-constraint evaluation — `scripts/evaluate_recommendation_queries.py`

- **Dataset:** 33 frozen bilingual queries (15 Burmese, 18 English) with the
  constraints the user explicitly stated.
- **Label source:** *"User-stated query constraints (region/city/category/
  budget/season). Rule-based, NOT human semantic relevance and NOT
  personalization accuracy."* (verbatim from the summary JSON).
- **Metrics:** coverage, duplicate rate, region/city/category/budget/season
  accuracy (averaged only over queries that stated that constraint),
  **Precision@5** (fraction of top-5 rows satisfying *all* stated constraints)
  and **NDCG@5** (graded by the number of stated constraints satisfied).
- **Outputs:** `reports/query_intent_quality_by_query.csv`,
  `reports/query_intent_quality_summary.json`.

### 5.2 Realistic query battery — `scripts/phase2_9_query_battery.py`

- **Dataset:** 37 realistic queries (22 Burmese, 15 English), including the five
  spec examples, spanning regions, categories, budgets and both languages.
- **Recorded per query:** expected intent, detected intent, returned count,
  rank 1–5 names, and rule-based `problems` flags (`empty_result`,
  `unknown_names`, `duplicate_recommendation`, `constraint_mismatch`,
  `thin_result:N`, `fallback_used`).
- **Outputs:** `reports/phase2_9_query_test_battery.csv` / `.json`.

### 5.3 Destination-to-destination relevance — `ai_model/evaluate_recommendation_quality.py`

- Requires a human-reviewed `data/processed/evaluation/relevance_judgments.csv`
  file; computes Precision@K / Recall@K / NDCG@K.
- **No such human judgment file exists**, so **no Precision/Recall/NDCG numbers
  are claimed from this script.** The stored earlier summary
  (`mean_precision 0.9111`, label_source *"AI-assisted preliminary … not
  independently human-verified"*) is **not** treated as ground truth here.
- Structural hard-filter checks live in `scripts/audit_recommendation_quality.py`
  (10 cases, exit 1 on failure).

### 5.4 Limitations (explicit)

1. Relevance = "matches the constraints the user stated", **not** human-judged
   topical relevance and **not** personalization accuracy.
2. The database has **no** observed user preference, click or visit-history
   labels, so true Recall@5 / NDCG@5 against ground truth **cannot be measured**.
3. Accuracy fields are averaged only over the queries that stated that
   constraint; low-`n` fields (budget n=3, season n=1) are indicative only.
4. A named city with no records returns empty by design (strict city scope).
5. Semantic branch is off → the evaluation is deterministic and reproducible.

---

## 6. §6 Test battery results

`python scripts/phase2_9_query_battery.py --k 5` → **37 queries (22 my / 15 en),
7 flagged, all `thin_result`.**

| Query | Returned | Flag |
|---|---|---|
| ရခိုင်ပြည်နယ်မှာ ကမ်းခြေတွေ ပြပါ (Rakhine · Beach) | Ngapali Beach | thin_result:1 |
| မွန်ပြည်နယ်မှာ ရေတံခွန်တွေ ပြပါ (Mon · Nature) | 4 nature spots | thin_result:4 |
| ဧရာဝတီတိုင်းမှာ ကမ်းခြေတွေ ပြပါ (Ayeyarwady · Beach) | 3 beaches | thin_result:3 |
| shopping places in Yangon | 2 shops | thin_result:2 |
| historical sites in Mandalay | Mandalay Palace | thin_result:1 |
| adventure destinations in Kachin State | Putao Trekking Gateway | thin_result:1 |
| food and drink places in Yangon | Yangon Chinatown (19th Street) | thin_result:1 |

**Interpretation:** all seven are genuine **dataset coverage limits**, not bugs —
the filters are intentional hard constraints (e.g. Yangon holds only 1
`Food and drink` and Bago/Mandalay only a handful of `History` records). No
`empty_result`, `unknown_names`, `duplicate_recommendation` or
`constraint_mismatch` remained after the fixes. (`Mawlamyine` correctly returns
5 religious sites; `Pyin Oo Lwin` now returns 5.)

### Before / after (33-query constraint evaluation, `--k 5`)

Baseline = before fixes; After = current code.

| Metric | Before | After |
|---|---|---|
| Coverage | 1.0000 | 1.0000 |
| Duplicate rate | 0.0000 | 0.0000 |
| Region accuracy | 1.0000 | 1.0000 |
| City accuracy | 1.0000 | 1.0000 |
| **Category accuracy** | **0.8522** | **1.0000** |
| Budget accuracy | 1.0000 | 1.0000 |
| Season accuracy | 1.0000 | 1.0000 |
| **Precision@5** | **0.8061** | **0.8788** |
| **NDCG@5** | **0.9364** | **1.0000** |

By language:

| | Burmese cat-acc | Burmese P@5 | Burmese NDCG | English cat-acc | English P@5 | English NDCG |
|---|---|---|---|---|---|---|
| Before | 0.9400 | 0.9067 | 0.9765 | 0.7846 | 0.7222 | 0.9029 |
| After | 1.0000 | 0.9333 | 1.0000 | 1.0000 | 0.8333 | 1.0000 |

The English category-accuracy jump (0.78 → 1.0) is the direct effect of Fix 1/2.

### Structural audit (regression check)

`python scripts/audit_recommendation_quality.py --k 5` → **10/10 PASSED, exit 0**
(hard filters hold; no repeats; no category over-concentration).

---

## 7. Changed / added files

| File | Change |
|---|---|
| `src/ai_assistant.py` | `_term_present()`; `_detect_category` real labels + word-boundary; `_detect_budget` phrasings; `_rank_with_fallback` / `_merge_unique` / `_fallback_note` helpers integrated into `ask_about_destination`; true result-count in the filter branch. |
| `scripts/evaluate_recommendation_queries.py` | `"<city> area"` normalisation in `value_matches`. |
| `scripts/phase2_9_query_battery.py` | **New** 37-query battery + reports. |
| `reports/query_intent_quality_by_query.csv`, `..._summary.json` | Regenerated (after). |
| `reports/query_intent_quality_*_baseline*.json` | **New** frozen baselines (before). |
| `reports/phase2_9_query_test_battery.csv` / `.json` | **New**. |
| `docs/PHASE2_9_RECOMMENDATION_QUALITY_2026-12-10.md` | **New** — this report. |

No model artifact, dataset or DB schema was changed. Nothing was pushed or
deployed.

---

## 8. Remaining limitations

1. Relevance labels are **rule-based**, not human semantic judgments.
2. **No** Recall@5 / NDCG@5 against human ground truth — the DB has no
   preference/visit labels.
3. Low-`n` accuracy fields (budget n=3, season n=1) are not statistically
   meaningful.
4. `thin_result` cases are dataset-coverage limits; adding destinations (a data
   task) is required to fix them, not code.
5. The API `/api/recommendations` does not use the chat-level fallback (strict
   contract preserved).
6. Semantic model off → Burmese synonym recall beyond the alias tables is
   limited (documented, not faked).

---

## 9. Next steps

Phase 2.9 is complete. **Phase 2.10 has not been started** and will not be until
explicitly approved. All changes remain local.
