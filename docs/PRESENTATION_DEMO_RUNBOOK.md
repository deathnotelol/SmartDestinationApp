# Smart Destination & Itinerary Recommender — Presentation Demo Runbook

## Project story

This project is an AI-assisted Myanmar destination discovery and itinerary planning
prototype. The strongest presentation angle is the complete AI workflow:
catalogue data → preprocessing → learned destination embeddings → hybrid
recommendation → itinerary planning → evaluation.

Do not present it as a production-grade travel booking platform or as a
supervised model trained on real traveller behaviour.

## 1. Dataset

- Main catalogue: 1,007 Myanmar destination records.
- Current preprocessed feature matrix: 1,007 × 3,215.
- Catalogue has unique destination IDs and required identity/descriptive fields.
- Five additional Shan State records (MM046, MM047, MM049, MM051 and MM242) have now
  had their source-backed descriptive fields applied to the main catalogue. The research
  overlay remains the provenance record; coordinates and dynamic operating details were
  deliberately not changed.
- 165 coordinates are approximate township/locality proxies.
- User-preference and visited labels are not populated. The model is therefore
  content-based / unsupervised, not supervised from user behaviour.
- Cost fields are illustrative demo estimates, not verified market prices.

Useful files:
- `data/myanmar_1000_tourist_destinations_enriched.csv`
- `docs/DATASET_AUDIT.md`
- `data/research/destination_source_verified_pilot.csv`

## 2. Python preprocessing

Run from the repository root in the project virtual environment:

```bash
python src/preprocessing.py
```

The preprocessing pipeline creates the sparse feature matrix, stable destination
ID mapping, feature metadata and supporting model inputs. The current matrix
contains 3,215 features per destination.

## 3. Neural network training

The current Autoencoder configuration recorded in the model metadata:

- Input features: 3,215
- Hidden layer: 512
- Latent representation: 128 dimensions
- Training epochs: 100
- Train / validation rows: 805 / 202
- Random seed: 42

Training command (only when intentionally retraining):

```bash
python ai_model/train.py
```

Do not retrain as part of a live Production deployment. Model artifacts must be
evaluated and versioned together with the exact feature matrix and destination
ID order.

## 4. Testing and model evaluation

Run:

```bash
python ai_model/evaluate.py
python ai_model/evaluate_embedding_quality.py
python scripts/audit_recommender_feature_ablation.py
python scripts/build_human_relevance_review_template.py
```

Latest CI embedding diagnostics on 1,007 destinations:

| Metric | Result |
|---|---:|
| Pairwise cosine Pearson | 0.890 |
| Pairwise cosine Spearman | 0.864 |
| Top-5 neighbour overlap | 86.30% |
| Top-10 neighbour overlap | 84.69% |
| Active latent dimensions | 128 / 128 |
| Effective latent rank | 28.72 |
| Same-category rate among top-5 neighbours | 90.39% |
| Same-region rate among top-5 neighbours | 84.13% |

These metrics show how well the embedding space preserves the original
preprocessed feature-space relationships. They are not human recommendation
accuracy or user satisfaction scores.

## 5. Hybrid recommendation

The current recommendation system combines:

- Autoencoder cosine similarity: 65%
- TF-IDF text similarity: 35%
- Additional explicit category, region, season, budget and destination-profile
  signals, applied as separate ranking bonuses or hard filters.

For free-form thematic queries, an optional multilingual Sentence Transformer
can be used when configured; TF-IDF remains the fallback.

The feature-ablation audit removes generated enrichment text from rows without
source-backed provenance and compares ranking sensitivity. Its current labels
are AI-assisted preliminary judgments, and only one of nine query cases has
complete top-five label coverage. CI exports a deduplicated human-review worksheet;
all human-grade cells are intentionally blank. Do not present preliminary metrics
as human-verified results or adjust production weights from them alone.

## 6. Burmese / English search demo

Suggested demonstration queries:

- Burmese: `အင်းလေးကန်`
- English: `Inle Lake`
- Burmese region: `ရှမ်းပြည်နယ်`
- English region: `Shan State`
- City scope: `မန္တလေး` / `Mandalay`
- Unknown place: `Atlantis` (should not return unrelated destinations)

The intended behaviour is exact name / alias resolution, partial-name search,
city and region scoping, duplicate prevention, and a clear empty result for
unknown place names. Do not invent Burmese aliases where a reviewed mapping is
not available. Browser-level Playwright checks cover a Burmese query submitted
through the homepage search form and verify that the result card renders.

## 7. AI Itinerary Planner demo

Suggested demo:
1. Choose a starting locality and a return locality.
2. Enter a destination such as Bagan.
3. Set trip duration, places per day, travellers, interests and a budget cap.
4. Generate the itinerary and inspect the day-by-day route, visit durations and
   cost breakdown.
5. If useful, select optional stops along the route and regenerate.

The planner uses the recommendation ranker to select candidate destinations,
then a bounded route-order optimizer checks daily time, transfer distance,
return travel and budget constraints.

Routing limits to explain:
- OpenStreetMap road routes are used only when the optional routing provider
  returns a route.
- Missing routes use coordinate-based estimates.
- Live traffic and bus, train, ferry, flight or timetable data are not included.
- Accommodation, food, entrance, local transport and other costs are illustrative
  demo estimates.

The itinerary audit covers 19 catalogue localities across Myanmar, including
Pathein, Chaung Tha and Ngwe Saung in Ayeyarwady Region, plus Mon, Tanintharyi,
Rakhine, Kachin, Bago, Kayin, Sagaing, Kayah and other regions. It checks budget,
daily time, route distance, duplicate stops, destination count and cost arithmetic. A Playwright UI test submits a Bagan
trip request and verifies the itinerary output and its coordinate-estimate
method note. These browser tests mock the API contract; backend API and logic
audits are separate CI checks, not live traffic tests.

## 8. Regression checks before the final demo

```bash
python scripts/audit_destination_catalogue_quality.py
python scripts/audit_city_search.py
python scripts/audit_bilingual_search.py
python scripts/audit_recommendation_quality.py --k 5
python scripts/audit_recommender_feature_ablation.py
python scripts/audit_itinerary_logic.py
python -m pytest tests -q
```

Run the repository's full GitHub Actions workflow as the final CI gate. Confirm
both frontend build and backend audit jobs pass before requesting the single
consolidated Production deployment.

## Presentation wording to prefer

- "Unsupervised Autoencoder learns a compact representation of destination
  features."
- "Hybrid ranking combines learned embeddings with text similarity and explicit
  travel constraints."
- "Evaluation checks embedding neighbourhood preservation and structural
  recommendation behaviour."
- "Human-reviewed recommendation relevance is a next validation step."

Avoid claiming:
- supervised learning from real user preferences;
- human-grounded Precision@K / Recall@K / nDCG@K;
- live traffic or public transport timetable optimization;
- verified current prices or attraction-level coordinates for every row.


## Official source shortlist for the researched Shan State demo

- Ministry of Hotels and Tourism — [Shan State](https://tourism.gov.mm/en/regions/shan)
- Ministry of Hotels and Tourism — [Inle Lake ecotourism site](https://tourism.gov.mm/en/tourism-categories/ecotourism)
- Ministry of Hotels and Tourism — [Inle brochure (PDF)](https://admin.tourism.gov.mm/storage/Brochures%20and%20Pamphlets/210x135mm_Inlay_Brochure.pdf)
- Ministry of Hotels and Tourism — [Phaung Daw Oo Pagoda Festival](https://tourism.gov.mm/en/festivals/Phaung-Daw-Oo%20festival)

The researched descriptions are staged in the separate pilot overlay. They do
not verify coordinates, current access, safety, fees, hours or transport schedules.
