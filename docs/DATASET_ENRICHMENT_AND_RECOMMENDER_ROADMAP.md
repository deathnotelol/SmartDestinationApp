# Dataset enrichment and next-generation recommender plan

## Why this is a new data layer

The current 1,007-row catalogue is structurally complete, but its audit found substantial repeated template text and regional baseline enrichment. The source-backed pilot layer in `data/research/destination_source_verified_pilot.csv` is additive: it records independently researched facts, exact source URLs, what is and is not supported, and image status without silently overwriting existing fields.

## First research batch (2026-12-09)

This batch prioritizes the five pilot geographies and starts with destination IDs that already exist in the catalogue.

- Yangon: Shwedagon Pagoda (MM001), Sule Pagoda (MM002), Chaukhtatgyi Buddha Temple (MM003), Botahtaung Pagoda (MM004), Kandawgyi Lake (MM005).
- Mandalay: Mandalay Hill (MM029), Mahamuni Buddha Temple (MM030), Kuthodaw Pagoda (MM031).
- Bagan: Ananda Temple (MM020), Dhammayangyi Temple (MM022), Sulamani Temple (MM024).
- Naypyidaw: Uppatasanti Pagoda (MM076) now has a source-backed description with a dated earthquake-repair caveat; National Museum (MM1004) added to the research overlay from the Department of Archaeology and National Museum portal.
- Taunggyi: Shan State Cultural Museum (MM197) now has a source-backed institutional description from the Department of Archaeology and National Museum portal. Sulamuni Pagoda (MM1006) remains pending dedicated site verification.

The Myanmar Ministry of Hotels and Tourism regional pages provide destination-specific descriptions for Yangon and Mandalay. UNESCO provides authoritative property-level context for Bagan. The Ministry's source describes the Mandalay Hill height and setting, Kuthodaw's 1868 construction and 729 inscribed marble slabs, and the Mahamuni image and devotional ritual. It describes Yangon landmarks and the urban setting around Sule Pagoda.

**Important distinction:** UNESCO's Bagan entry describes the whole World Heritage property and its 11th–13th century CE cultural context. It does not, by itself, verify every detailed claim about each individual temple. The Bagan temple rows therefore carry property-level context and are marked for further site-specific research.


## Research batch update (2026-12-09 — Naypyidaw and Taunggyi)

The pilot now includes four further existing catalogue records from the second research batch:

- **MM1004 — National Museum (Naypyidaw):** official museum portal supports its address/locality, opening date (15 July 2015), five-building layout and 13 exhibition galleries. Published hours and admission fees are dynamic visitor information and must be reconfirmed before travel.
- **MM197 — Shan State Cultural Museum (Taunggyi):** official museum portal identifies the Cultural Museum (Taunggyi), its Thit Taw Ward location, two-storey layout, four exhibition halls and establishment date (11 May 1974). The project catalogue label is mapped to the official portal listing.
- **MM028 — Mandalay Palace:** Ministry source supports its identity as the last royal palace built by Burmese kings, central Mandalay location and moat/wall setting.
- **MM032 — Shwenandaw Monastery:** Ministry source supports its carved teak architecture and gold-decorated history.
- **MM033 — Atumashi Monastery:** Ministry source supports its 1857 construction, 1890 fire and 1996 reconstruction.
- **MM331 — Bagan Archaeological Museum:** official museum portal supports the museum's location, historical development and 10 exhibition rooms.
- **MM076 — Uppatasanti Pagoda:** official reporting supports the 2006 groundbreaking and 440-pile foundation. A 2025 report documents earthquake-related damage and planned repairs. This is historical reporting, not proof of current repair completion or present access.
- **MM1006 — Sulamuni Pagoda (Taunggyi):** remains explicitly pending. Do not replace the pending row with generated details until an authoritative site-specific source is found.

New repeatable scripts:
- `scripts/audit_verified_destination_enrichment.py` checks overlay schema, destination-ID linkage, source URLs and review status.
- `scripts/merge_verified_destination_enrichment.py --dry-run` previews changes. Use `--apply` only after reviewing the report. The merge never overwrites coordinates, seasons, fees, hours, access or safety fields.
- CI now runs both checks and uploads their JSON reports.

Official sources for this batch:
- Department of Archaeology and National Museum, National Museum (Nay Pyi Taw): https://portal.museummyanmar.gov.mm/museums/national-museum-nay-pyi-taw
- Department of Archaeology and National Museum, Cultural Museum (Taunggyi): https://portal.museummyanmar.gov.mm/museums/cultural-museumtaunggyi
- Department of Archaeology and National Museum, Bagan Archaeological Museum: https://portal.museummyanmar.gov.mm/museums/bagan-archaeological-museum
- Ministry of Hotels and Tourism, Mandalay Region: https://tourism.gov.mm/en/regions/mandalay
- Ministry of Information, Uppatasanti Pagoda repair report: https://www.moi.gov.mm/moi%3Aeng/news/17574
- Myanmar Digital News, Uppatasanti Pagoda visit and 2006 construction context: https://mdn.gov.mm/en/president-republic-tatarstan-visits-uppatasanti-pagoda-construction-site-maravijaya-buddha-image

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


## Third research batch (2026-12-10)

Seven more existing catalogue records have been added to the source-backed research overlay:

- **MM006 — Inya Lake:** Ministry-supported description as one of Yangon’s major urban green spaces.
- **MM007 — National Museum of Myanmar:** limited Ministry-supported identification as a Yangon visitor attraction; collection and exhibition details remain unverified in this row.
- **MM008 — Bogyoke Aung San Market:** Ministry-supported market description, including more than 2,000 shops and broad merchandise categories.
- **MM019 — Bagan Archaeological Zone:** UNESCO property-level context: sacred landscape, eight components and 3,595 recorded monuments; this does not establish site-specific facts for every temple.
- **MM142 — Kyauktawgyi Pagoda (Mandalay):** Ministry-supported 1865 construction date and large Sagyin-marble Buddha image.
- **MM152 — Shwe Kyin Monastery:** Ministry-supported descriptive context for the teak monastery and its religious wall imagery.
- **MM317 — Zegyo Market:** Ministry-supported description as Mandalay’s central market and its broad merchandise range.

Sources:
- Ministry of Hotels and Tourism, Yangon Region: https://tourism.gov.mm/en/regions/yangon
- Ministry of Hotels and Tourism, Mandalay Region: https://tourism.gov.mm/en/regions/mandalay
- UNESCO World Heritage Centre, Bagan: https://whc.unesco.org/en/list/1588/
- UNESCO World Heritage Committee decision 43 COM 8B.20: https://whc.unesco.org/en/decisions/7380

The pilot overlay now contains 26 records: 25 source-backed descriptive records and one pending review record (MM1006). The audit confirms structure, ID linkage and provenance only; it does not independently prove factual truth. Existing coordinates remain unverified, and current operating details remain outside this batch.


## Five-city prominence and model-training pass (2026-12-10)

A single prominence pass was added for the existing catalogue records in Yangon, Mandalay's nearby cultural-travel catchment, Bagan, Naypyidaw and Taunggyi's nearby catchment. This adds `prominence_rank`, `prominence_score`, `prominence_tier` and `prominence_scope` to the main CSV and includes the numeric/categorical prominence fields in model preprocessing.

The ranking is an editorial recommendation prior informed by Ministry of Hotels and Tourism destination pages and UNESCO Bagan context; it is not represented as an official government ranking. Nearby attractions (for example Mingun, Amarapura and Kakku) are explicitly labelled as catchment scope, not city-centre attractions. Existing records are prioritized; no new attraction identities or unverified operating details are fabricated.

The model rebuild workflow now validates the five-city ordering and trains from the updated prominence-aware feature matrix. The runtime landmark reranker applies a stronger, explainable boost to these source-listed landmarks for famous-place intent and a smaller boost for general queries. Personal Like/Save reranking remains a separate user-specific layer.

Primary source pages:
- Yangon: https://tourism.gov.mm/en/regions/yangon
- Mandalay: https://tourism.gov.mm/en/regions/mandalay
- Bagan: https://whc.unesco.org/en/list/1588/
- Naypyidaw: https://tourism.gov.mm/en/regions/naypyitaw
- Shan / Taunggyi: https://tourism.gov.mm/en/regions/shan
- Kakku near Taunggyi: https://tourism.gov.mm/en/festivals/kakku-festival

The five-city audit reports catalogue identity, rank order and feature coverage; it does not certify every destination's factual details or present access conditions.
