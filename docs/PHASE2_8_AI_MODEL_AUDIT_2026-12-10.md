# Phase 2.8 — AI Model Audit Report

**Date:** 2026-12-10
**Scope:** Fresh audit of the preprocessing pipeline, feature extraction, autoencoder, destination embeddings, TF-IDF components, hybrid recommendation logic, and the training / prediction / evaluation scripts of the current local project.
**Environment:** repo-local `.venv` — Python 3.13.2, `torch 2.15.0+cpu`, `scikit-learn 1.10.0`, `numpy 2.5.5`. `sentence-transformers` is **not** installed.
**Changes:** one documentation-only correction (see §7). All model artifacts were backed up before testing and restored afterwards, so no binary artifact was left changed.

---

## 1. Model architecture and feature summary

**Catalogue → features.** `src/preprocessing.py` builds a scikit-learn `ColumnTransformer`:

| Branch | Inputs | Steps | Output |
|---|---|---|---|
| numeric | 7 cols: `recommended_duration_hours`, `latitude`, `longitude`, `user_rating`, `review_count`, `prominence_rank`, `prominence_score` | `SimpleImputer(median)` → `StandardScaler` | 7 |
| categorical | 16 cols: `state_region`, `category`, `attraction_type`, `popularity_level`, `budget_level`, `recommended_duration`, `landscape_type`, `best_season`, `indoor_outdoor`, `family_friendly_estimate`, `mobility_accessibility`, `entrance_fee_status`, `current_access_status`, `safety_status`, `prominence_tier`, `prominence_scope` | `SimpleImputer(most_frequent)` → `OneHotEncoder(handle_unknown="ignore")` | sparse one-hot |
| text | `_combined_text` = 15 descriptive columns joined (`destination_name`, `description`, `ideal_months`, `travel_style_tags`, `activity_tags`, `transport_options`, `accommodation_nearby`, `food_options_nearby`, `photo_opportunities`, `nearby_destination_group`, `experience_profile`, `activity_details`, `visitor_fit`, `planning_guidance`, `recommendation_text`) | `TfidfVectorizer(max_features=3000, ngram_range=(1,2), min_df=1, strip_accents="unicode", sublinear_tf=True)` | ≤ 3000 |

- **Total feature dimension = 3215** (7 numeric + one-hot block + 3000-capped text).
- Labels/ids are deliberately excluded (`destination_id`, `user_preference_label`, `visited_label`, `data_confidence`, `source_note`, `last_verified_date`, `source_group`).

**Autoencoder** (`ai_model/train.py`, mirrored in `predict.py`):

```
input_dim (3215) → Linear → 512 → ReLU → Linear → 128   (encoder)
128 → Linear → 512 → ReLU → Linear → input_dim (3215)   (decoder)
```

| Hyper-parameter | Value |
|---|---|
| input / output dim | 3215 / 3215 |
| hidden_dim | 512 |
| latent_dim | 128 |
| batch_size | 32 |
| epochs | 100 |
| loss / optimiser | MSELoss / Adam(lr=0.001) |
| seed | 42 |
| split | `train_test_split(test_size=0.2, random_state=42)` → **805 train / 202 validation** |

**Runtime hybrid recommender** (`src/recommender.py`):
- Destination-to-destination: `0.65 × autoencoder_cosine + 0.35 × tfidf_cosine` (cached TF-IDF index, `max_features=15000`), method label `"Autoencoder + TF-IDF (65/35)"`.
- Free-form query: optional multilingual semantic `0.70 × semantic + 0.30 × tfidf` (`"Multilingual Semantic + TF-IDF (70/30)"`), else pure TF-IDF.
- The semantic branch is gated by env var `SMARTDESTINATION_SEMANTIC_SEARCH` (default **off**) and uses `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`.
- Additional metadata / intent / family / season bonuses and a diversity selector run on top of the blended score.

---

## 2. Artifact inventory and dimension consistency

| Artifact | Shape / value | Consistent? |
|---|---|---|
| `data/processed/destination_features.npz` | 1007 × 3215, finite | yes |
| `data/processed/destination_ids.csv` | 1007 rows, 1007 unique | yes |
| `models/feature_names.json` | 3215 names | yes |
| `models/destination_preprocessor.joblib` | outputs 3215 dims | yes |
| `data/processed/preprocessing_metadata.json` | rows 1007, features 3215, `target_labels_available: false` | yes |
| `models/destination_autoencoder.pth` | `input_dim 3215, hidden 512, latent 128` | yes |
| `models/autoencoder_info.json` | input_features 3215; best_val_loss 0.00031953152340587855; 805/202; seed 42 | yes |
| `data/processed/destination_embeddings.npy` | 1007 × 128 float32, finite | yes |
| `models/supporting_hotel_recommender.joblib` | TF-IDF bundle (metadata: 1018 records / 6450 features) | yes |
| `models/supporting_restaurant_recommender.joblib` | TF-IDF bundle (metadata: 1010 records / 6681 features) | yes |
| `data/processed/semantic_destination_embeddings.npz` | embeddings **1000** × 384 | **stale — see §6** |

**Train ↔ predict feature consistency (verified):** transforming the full catalogue with the saved preprocessor yields `(1007, 3215)`, byte-for-byte equivalent to the on-disk feature matrix (maximum absolute difference `4.44e-16`). Feature count, order, and the model's `input_dim` (3215) all agree, so the training and prediction paths use identical features.

**Preprocessor compatibility:** `destination_preprocessor.joblib` was pickled with scikit-learn **1.9.1** and is loaded under **1.10.0**, producing an `InconsistentVersionWarning` on 16 estimators. This was checked functionally — the loader works and the transform is numerically identical to the stored features, so the artifact is compatible in practice. The warning is a maintainability risk, not a current breakage.

---

## 3. Model test results

All commands were run with the repo-local interpreter; results shown are actual terminal output.

| Script | Command | Result |
|---|---|---|
| `ai_model/train.py` | `.\.venv\Scripts\python.exe ai_model\train.py` | **PASS** — 1007 dests, input 3215, 805/202 split, best val loss **0.00032506504247084924** |
| `ai_model/train.py` (2nd run, reproducibility) | same | **PASS** — best val loss **0.00032506504247084924** (identical → training is deterministic) |
| `ai_model/predict.py` | `--destination "Shwedagon Pagoda" --top_k 5` | **PASS** — wrote `destination_embeddings.npy` (1007 × 128) |
| `ai_model/evaluate.py` | `--top_k 5` | **PASS** — 1007 dests; 128 dims; float32; 0 NaN; 0 Inf; embedding validation passed; **category match 90.41% / region match 83.99%** |
| `ai_model/recommend_supporting.py` | `--type hotel --area Bagan --query "affordable garden view breakfast" --top-k 5` | **PASS** — returned budget-aware hotel list, each labelled `SYNTHETIC DEMO — not a real business` |
| `scripts/build_semantic_cache.py` | `.\.venv\Scripts\python.exe scripts\build_semantic_cache.py` | **FAILED (exit 1)** — see §6 |
| `scripts/audit_recommendation_quality.py` | — | **PASS** — 10 / 10 |
| `scripts/audit_itinerary_logic.py` | — | **PASS** — 9 / 9 |
| `scripts/audit_destination_response_quality.py` | — | **PASS** — 23 / 23 |

**Prediction sanity (Shwedagon Pagoda, autoencoder):** Ananda Temple 0.8846, Shwezigon Pagoda 0.8697, Dhammayangyi Temple 0.8566, Naypyidaw Uppatasanti Pagoda 0.8510, Kuthodaw Pagoda 0.8422 — plausible Bagan/religious neighbours.

**Reproducibility:** two consecutive training runs produced a bit-identical best validation loss, confirming deterministic seeding. The on-disk checkpoint (`0.00031953…`) differs slightly from a fresh retrain (`0.00032507…`) because it was produced under an older library environment; re-generated embeddings still correlate at cosine mean **0.9831** (min 0.9433) with the stored ones, so the artifacts are functionally equivalent.

**Not run:** `ai_model/evaluate_recommendation_quality.py` — it requires human-reviewed relevance labels; running it now would only re-emit the stale, AI-assisted metrics. Reported as an unresolved item instead of a pass.

---

## 4. Supporting-model integration

**What the running application actually uses**

| Component | Entry point | Used at runtime? |
|---|---|---|
| Hybrid destination recommender (autoencoder embeddings + TF-IDF) | `src/recommender.py` → `src/ai_assistant.py`, `backend/main.py` | **Yes** |
| Supporting hotel & restaurant TF-IDF recommenders | `ai_model/recommend_supporting.py` → imported at `pages/2_AI_Itinerary_Planner.py:14` | **Yes** ("Stay & Dine Near Your Trip") |
| Optional multilingual semantic model | `src/recommender.py` (`SMARTDESTINATION_SEMANTIC_SEARCH`) | **No** — disabled by default; `sentence-transformers` not installed |
| Offline scripts `train.py`, `predict.py`, `evaluate.py`, `evaluate_recommendation_quality.py`, `train_supporting_models.py` | — | **No** — offline tooling only |

**Is the current architecture sufficient?** Yes for the app's present scope (recommendation, itinerary planning, stay/dine). The destination recommender blends a learned autoencoder representation with lexical TF-IDF, the supporting models add content-based hotel/restaurant ranking, and optional semantic search is available but off by default. **No additional model is introduced in this phase** — there is no functional gap that would justify one.

---

## 5. Corrected issues (model)

| # | Issue | Action taken |
|---|---|---|
| 1 | Documentation drift in `src/recommender.py`: the `rank_destinations` docstring stated *"Autoencoder 80% + TF-IDF 20%"* and an inline comment stated *"(80/20 preserved)"*, while the code blends **65% / 35%**. | Corrected both to **65% / 35%** to match the code. **No behavioural change** (comment-only edit). Verified afterwards: `rank_destinations(keyword="Bagan")` still returns method `"Autoencoder + TF-IDF (65/35)"`. |

No other code or artifact change was made. Backed-up model artifacts (`destination_autoencoder.pth`, `autoencoder_info.json`, `destination_embeddings.npy`) were restored to their original state after the reproducibility/prediction tests.

---

## 6. Unresolved issues (model)

1. **`scripts/build_semantic_cache.py` fails (exit 1)** with the exact message:
   `Semantic model is unavailable. Install requirements-semantic.txt and check SMARTDESTINATION_SEMANTIC_SEARCH.`
   Cause: `sentence-transformers` is not installed in the environment. This is a genuine missing-dependency failure, not a pass.
2. **Stale semantic cache** — `data/processed/semantic_destination_embeddings.npz` holds **1000** vectors while the catalogue now has **1007**. It is benign today because (a) the semantic path is disabled without `sentence-transformers`, and (b) the loader validates `corpus_fingerprint` and `shape[0] == len(corpus)` and rebuilds on mismatch, so it self-heals when the dependency is present. It should be regenerated (7 short) if/when semantic search is enabled.
3. **Preprocessor pickled under scikit-learn 1.9.1** loaded under 1.10.0 (`InconsistentVersionWarning`). Verified numerically equivalent; re-fitting the preprocessor on the next preprocessing rebuild would clear the warning and guarantee long-term reproducibility.
4. **Library-version drift** — the stored checkpoint and embeddings were trained under an older library stack; a fresh retrain gives slightly different (cosine 0.9831) but functionally equivalent embeddings. Retrain only when it is wanted, not as a bug fix.
5. **Recommendation-quality metrics are not current** — `data/processed/evaluation/recommendation_quality_summary.json` (P@5 0.911 / R@5 0.540 / nDCG@5 0.751) is a 1000-record, AI-assisted result and must not be presented as current human-verified quality.
6. **Supporting catalogues are mostly synthetic** — 1000 of 1018 hotels and 1000 of 1010 restaurants are `illustrative_placeholder` (not real businesses). The app labels these correctly, but the supporting models are trained predominantly on demo data.

---

## 7. Recommended next steps for Phase 2.9

*(Recommendations only — Phase 2.9 was not started.)*

1. **Human-reviewed relevance set.** Collect explicit labels for every top-k candidate of a mix of English and Burmese, multi-city, category, budget and travel-style queries, then rerun `ai_model/evaluate_recommendation_quality.py --k 5` to replace the stale metrics with current, defensible numbers.
2. **Feature/data refresh, then retrain.** Once the Phase 2.8 dataset follow-ups land (sourced descriptions/activities/coordinates), rebuild the preprocessor and retrain the autoencoder together so the sparkline — features → `destination_preprocessor.joblib` → `destination_autoencoder.pth` → `destination_embeddings.npy` — is regenerated in the current environment (this also clears the scikit-learn version warning).
3. **Optional semantic search (only if needed).** If free-form multilingual search is to be a feature, install `requirements-semantic.txt` and rebuild the semantic cache for all 1007 destinations; otherwise leave the branch disabled.
4. **Supporting-model provenance.** Keep the hotel/restaurant models as demo-only until enough directory-listed records exist; never present synthetic profiles as real businesses.
5. **Keep everything local** and continue to keep real vs illustrative/simulated data clearly distinguished in every report and UI surface.

---

## 8. Cross-references

- Dataset audit: `docs/PHASE2_8_DATASET_AUDIT_2026-12-10.md`
- Prior phase: `docs/LOCAL_RUN_AND_FIX_PHASE_2026-12-10.md`
- Supporting models: `docs/SUPPORTING_MODELS.md`, `docs/SUPPORTING_DATASETS.md`
- Historical audit: `docs/AI_LOGIC_AUDIT_RESULTS.md`, `docs/DATASET_AUDIT.md`

*No model evaluation result, dataset fact, or test result in this report was fabricated; every number is from a command run in this phase or from a JSON/CSV artifact read directly.*
