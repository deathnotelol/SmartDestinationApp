# Dataset enrichment and next-generation recommender plan

## Why this is a new data layer

The current 1,007-row catalogue is structurally complete, but its audit found substantial repeated template text and regional baseline enrichment. The source-backed pilot layer in `data/research/destination_source_verified_pilot.csv` is additive: it records independently researched facts, exact source URLs, what is and is not supported, and image status without silently overwriting existing fields.

## First research batch (2026-12-09)

This batch prioritizes the five pilot geographies and starts with destination IDs that already exist in the catalogue.

- Yangon: Shwedagon Pagoda (MM001), Sule Pagoda (MM002), Chaukhtatgyi Buddha Temple (MM003), Botahtaung Pagoda (MM004), Kandawgyi Lake (MM005).
- Mandalay: Mandalay Hill (MM029), Mahamuni Buddha Temple (MM030), Kuthodaw Pagoda (MM031).
- Bagan: Ananda Temple (MM020), Dhammayangyi Temple (MM022), Sulamani Temple (MM024).
- Naypyidaw: Uppatasanti Pagoda (MM076) retained as pending dedicated source verification.
- Taunggyi: Sulamuni Pagoda (MM1006) retained as pending dedicated source verification.

The Myanmar Ministry of Hotels and Tourism regional pages provide destination-specific descriptions for Yangon and Mandalay. UNESCO provides authoritative property-level context for Bagan. The Ministry's source describes the Mandalay Hill height and setting, Kuthodaw's 1868 construction and 729 inscribed marble slabs, and the Mahamuni image and devotional ritual. It describes Yangon landmarks and the urban setting around Sule Pagoda.

**Important distinction:** UNESCO's Bagan entry describes the whole World Heritage property and its 11th–13th century CE cultural context. It does not, by itself, verify every detailed claim about each individual temple. The Bagan temple rows therefore carry property-level context and are marked for further site-specific research.

## Data quality policy for the research layer

1. Preserve destination IDs and existing rows; do not fabricate destinations to fill a target count.
2. Store factual descriptions separately from model-generated recommendation copy.
3. Store source URLs and a verification date for every factual enrichment.
4. Do not infer opening hours, ticket prices, accessibility, safety, or current operational status from general tourism pages.
5. Keep existing coordinates marked as not re-surveyed until checked against a reliable attraction-level geospatial source.
6. A blank field means not verified yet, not zero or false.
7. Image assets must be stored locally under `data/images/<destination_id>/` with a manifest containing Commons file title, author, license, source page, attribution text, and retrieval date. Do not commit arbitrary hotlinked images or remove attribution metadata.

## Image collection

A Wikimedia Commons file page for Kuthodaw Pagoda has been identified:
https://commons.wikimedia.org/wiki/File:Kuthodaw_Pagoda.jpg

The Commons file's exact license and author metadata must be read from the file page/API before committing the binary. The current CSV marks this as an identified candidate, not as an already-downloaded local asset. Other destination images remain pending a destination-specific match and license check. A generic Myanmar collage is not an acceptable replacement for a destination-specific photo.

## Recommended learning architecture

The current Autoencoder + TF-IDF hybrid is a reasonable unsupervised/content-based baseline, but it does not learn user preference from real interaction labels. Adding algorithms is useful only when the dataset supports them.

Recommended staged architecture:

### Stage A — content representation (available with current catalogue)
- TF-IDF + cosine similarity for interpretable lexical matching.
- Multilingual SentenceTransformer embeddings for Burmese/English semantic query matching (optional runtime dependency).
- PyTorch denoising/sparse Autoencoder for compressed destination representations.
- K-Means clustering on normalized destination embeddings for coarse destination groups and diversity diagnostics.

### Stage B — supervised ranking (requires curated relevance labels)
- Build query–destination training pairs with human relevance grades 0–3.
- Train a gradient-boosted ranking model (LightGBM Ranker if installed; otherwise HistGradientBoostingRegressor/classifier baseline) using query match, semantic similarity, TF-IDF, Autoencoder similarity, city/category/budget/season fit, popularity, and diversity features.
- Evaluate with group-aware train/validation/test splits by query, and report nDCG@5, MAP@5, Precision@5, Recall@5 and coverage.
- Keep the current hybrid as fallback and compare ablations; do not choose weights from validation/test data.

### Stage C — personalization (requires real interaction events)
- Add explicit user–destination events: impression, click, save, itinerary-add, visited, rating, and dismiss.
- Use implicit-feedback BPR matrix factorization or ALS as a collaborative-filtering baseline.
- Add Neural Collaborative Filtering (NCF) only after there are enough users and interactions; combine user and item embeddings with content features for cold-start.
- Use sequence models only if timestamped ordered trip interactions become available. RNN/GRU is not justified by a static destination CSV alone.

### Suggested feature fusion after labels exist

A learned ranking model should combine signals rather than hard-code an assumed 65/35 split. Until relevance labels exist, keep the existing Autoencoder/TF-IDF blend as baseline, add multilingual semantic retrieval as an optional candidate generator, and use transparent filter/landmark priors as small reranking signals. Do not call any score a probability unless calibrated against judged outcomes.

## Training data extensions

The next dataset additions should be separate, versioned tables/files rather than adding many repeated free-text columns to every destination:

- `destination_sources.csv`: destination_id, field_name, field_value, source_url, source_title, retrieved_at, confidence, notes.
- `destination_media.csv`: destination_id, local_path, commons_file_title, author, license, attribution, source_page, width, height, verified_match.
- `query_relevance_labels.csv`: query_id, query_text, destination_id, relevance_grade, reviewer, review_date.
- `user_destination_events.csv`: pseudonymous_user_id, destination_id, event_type, event_timestamp, session_id, context. Use simulated data only for software demos and mark every row `is_synthetic=true`; never mix it with human-observed evaluation.
- `trip_sequences.csv`: pseudonymous_user_id, trip_id, sequence_index, destination_id, event_timestamp, is_synthetic.

## Research sources used in batch 1

- Myanmar Ministry of Hotels and Tourism, Yangon Region: https://tourism.gov.mm/en/regions/yangon
- Myanmar Ministry of Hotels and Tourism, Mandalay Region: https://tourism.gov.mm/en/regions/mandalay
- UNESCO World Heritage Centre, Bagan: https://whc.unesco.org/en/list/1588/
- UNESCO World Heritage Centre, Myanmar properties: https://whc.unesco.org/en/statesparties/mm/
- Wikimedia Commons, Kuthodaw Pagoda file page: https://commons.wikimedia.org/wiki/File:Kuthodaw_Pagoda.jpg
- Myanmar Ministry of Hotels and Tourism home page (regional context for Inle Lake, Bagan, Yangon, Mandalay): https://tourism.gov.mm/

## Immediate next work

1. Continue source-by-source research for the remaining high-priority destinations in the five pilot cities.
2. Find exact destination-specific Commons assets and preserve license/attribution metadata.
3. Merge only supported fields from the research layer into the main catalogue, retaining source metadata.
4. Retrain the content representation and compare retrieval results before introducing supervised ranker.
5. Create human-reviewed relevance labels; only then train and report supervised ranking metrics.
