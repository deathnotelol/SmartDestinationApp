# Phase 2.8 — Dataset Audit Report

**Date:** 2026-12-10
**Scope:** Fresh, read-first audit of all supporting datasets in the current local project.
**Method:** Direct inspection with the repo-local `.venv` (Python 3.13.2, pandas 2.x, numpy 2.5.5, scikit-learn 1.10.0). All checks were re-run against the current files; no previous audit result was assumed valid.
**Changes to data:** None. This report did not modify, correct, or fabricate any dataset row.

---

## 1. What was audited

| Dataset / store | Path | Size |
|---|---|---|
| Main destination catalogue | `data/myanmar_1000_tourist_destinations_enriched.csv` | 1007 rows × 51 cols |
| SQLite database | `database/travel_project.db` | table `destinations` 1007 rows × 65 cols |
| Destination image manifest | `data/supporting/destination_images.csv` | 1007 rows × 13 cols |
| Language / alias mapping template | `data/destination_language_mapping_template.csv` | 1002 rows × 7 cols |
| Runtime alias store (DB) | `destination_aliases` table | 1004 rows |
| Runtime term translations (DB) | `term_translations` table | 28 rows |
| Geographic coordinate reference | `data/geographic_coordinate_reference.csv` | 41 rows |
| Geographic reference set | `data/geography/*.csv` | landmark 66, units 12, aliases 24, relationships 12, admin coverage 4, tourism areas 5 |
| Accommodation | `data/supporting/hotels.csv` | 1018 rows |
| Food | `data/supporting/restaurants.csv` | 1010 rows |
| Transport | `data/supporting/transportation.csv` | 1000 rows |
| FAQ / knowledge base | `data/supporting/reviews_faq_knowledge_base.csv` | 5000 rows |
| Visitor reviews (template) | `data/supporting/visitor_reviews_template.csv` | 0 rows (empty schema) |
| Image candidates / review | `data/supporting/destination_image_candidates.csv`, `..._demo_selection.csv`, `..._review.csv` | supporting |
| Research pilot | `data/research/destination_source_verified_pilot.csv` | 26 rows |
| Demo / synthetic events | `data/demo/synthetic_user_destination_events.csv` | 1428 rows |

---

## 2. Main destination catalogue

**Structure**
- 1007 rows, 51 columns.
- Duplicate `destination_id`: **0**. Duplicate `destination_name`: **0**.
- Blank required fields: **0** (`destination_name`, `state_region`, `town_or_area`, `category`, `description`, `activity_details`, `data_confidence`, `source_group`).
- Coordinates: **0 missing, 0 outside the broad Myanmar bounding box** (lat 9–29, lon 92–102). This is a bounds check only — it does not prove an attraction-level location.

**Missing values**

| Column | Blank / missing |
|---|---|
| `user_preference_label` | 1007 (all rows) |
| `visited_label` | 1007 (all rows) |
| `prominence_rank` | 941 |
| `prominence_scope` | 941 |
| `user_rating` | 7 |
| `review_count` | 7 |

**Distribution**

- Category: Nature 285, Religious 257, Culture 219, Shopping 162, History 58, Beach 12, Food and drink 7, Adventure 4, Entertainment 2, Education 1.
- Region (15): Mandalay 123, Shan 123, Yangon 83, Sagaing 82, Mon 68, Bago 68, Rakhine 62, Magway 61, Ayeyarwady 61, Tanintharyi 58, Kachin 55, Kayin 47, Chin 46, Naypyidaw 35, Kayah 35.
- Distinct `town_or_area`: 174. **0 towns map to more than one region** (no region/town contradiction detected).
- `source_group`: expanded_regional_catalog 544, additional_curated_seed 197, expanded_curated_real 154, previous_100_dataset 81, source_verified_research_pilot 25, curated_major_city_supplement 6.
- `data_confidence`: enriched baseline 797; approximate township/locality-centre proxy 165; source-backed description 25; official-source checked 14; approximate city-centre 6.

**Repeated / generic content (confirmed)**
- **Descriptions:** 164 rows share one of 14 distinct duplicated description strings. The single most common string, *"Traditional wooden monastery preserving Buddhist scriptures and local woodcarving art"*, appears on **135 rows**. **195 descriptions contain the word "verify"** (placeholder wording).
- **Activity tags:** 55 distinct values. The top template *"Sightseeing;Nature walk;Photography"* covers **278 rows**; the top 5 templates cover ~937 rows.
- **Base-name near-duplicates:** 2 rows (e.g. two distinct ids both normalise to "kyauktawgyi pagoda"). 59 destination names contain parenthetical qualifiers.

**Other confirmed data quirks**
- Duration outliers: `MM072` (Myeik Archipelago) = 32 h; `MM099` (Putao) = 40 h. Both exceed a single-visit duration; the itinerary helper caps visit duration, which hides rather than fixes the source value.
- `budget_level` uses 3 values (Low 754 / Medium 246 / High 7) while `estimated_cost_tier` uses only 2 (Low-to-medium 976 / Medium 31) — the two fields do not share granularity.
- Historical audit flags still current: 165 approximate coordinate proxies, 968 records with unverified `data_confidence`, 962 rule-based/generated enrichment records, only **39 source-backed descriptive records**, 540 generated-name-pattern review flags.

**Previously reported geographic error — re-checked and now fixed**
- The 2026-12-06 audit reported 8 Sagaing records (Kanbalu / Ye-U) whose coordinates sat in the Naypyidaw box. In the current catalogue these are corrected and region-plausible: Kanbalu records at `23.20305, 95.51886`, Ye-U records at `22.76914, 95.43049`. The Naypyidaw coordinate box now contains only 10 rows, **all labelled Naypyidaw**. This issue is resolved.

---

## 3. SQLite database

- `destinations`: **1007 rows, 65 columns**; 0 blank `destination_name`; 0 blank `state_region`; 766 blank `image_path`.
- CSV ↔ DB reconciliation: **1007 / 1007 matched by `source_destination_id`, 0 CSV ids missing from DB, 0 DB-only records**. No hidden duplicate rows.
- Tables present: `destinations`, `destination_aliases` (1004), `term_translations` (28), plus runtime tables `admin_users`, `live_user_events`, and `sqlite_sequence`.
- Cost columns (`estimated_accommodation_per_night_mmk`, `estimated_food_per_day_mmk`, `estimated_entrance_fee_mmk`, `estimated_local_transport_per_day_mmk`, `estimated_other_per_day_mmk`) are filled for 1007/1007 rows, but with **illustrative demo estimates** — the `cost_estimate_basis` column states *"Illustrative demo estimate with 50,000 MMK lodging floor; not a verified market price"*. Completeness here does **not** mean researched prices.
- Legacy `est_cost_mmk` is `0` for all 1007 rows. This is handled, not broken: `src/recommender.py` coerces `est_cost_mmk <= 0` to `NaN`, and `src/ai_assistant.py` falls back to `estimated_cost_tier` text when the value is not positive.

---

## 4. Destination image manifest

- 1007 rows. **264 have an image (26.22%)**, 743 have none.
- `is_primary`: 1 → 264, 0 → 743.
- `image_status`: `missing_real_photo` 743, `candidate_selected` 177, `manual_upload` 64, `commons_geotagged_photo` 19, `commons_remote_verified` 4.
- Attribution completeness: **242 rows have full source/photographer/license/attribution**; **22 rows have an image file but blank attribution fields** (a known license/attribution gap). This coverage report was regenerated and re-verified as current this phase (264 / 743 / 26.22%).

---

## 5. Language / alias mappings

- **Template file** `destination_language_mapping_template.csv`: 1002 rows covering **1000 unique `source_destination_id`** (two rows have a blank source id: Bagan and Inle Lake, matched by DB id). Every row is `review_status = needs_review`. `english_name` and `myanmar_name` are never blank.
- **Gap:** catalogue ids **MM1001 – MM1007 are absent** from the template.
- **Runtime store** is the SQLite `destination_aliases` table, *not* the template file. It holds 1004 Myanmar aliases over 1001 distinct source ids (plus Bagan/Inle Lake rows linked by DB id). `resolve_destination_name` / `normalize_query_to_english` read these tables plus built-in `DEFAULT_TERM_TRANSLATIONS` and `DEFAULT_QUERY_SYNONYMS`. Because the template file is not the runtime source, its gaps do **not** currently break the app; the practical effect is that the newest ~7 destinations have no seeded Burmese alias and are reachable by English name only.

---

## 6. Geographic reference data

- `data/geographic_coordinate_reference.csv`: 41 rows (`town_or_area`, `latitude`, `longitude`, `coordinate_reference`, `coordinate_type`, `confidence_note`); 0 invalid coordinates; `coordinate_type` = township center 39, town center 1, city-center proxy 1. It covers **41 of the catalogue's 174 towns**.
- `data/geography/landmark_master_catalogue.csv`: 66 landmarks, all linked to a destination id (exact or alias).
- Geographic mapping audit (fresh): 1007 records, **matched 114, unmatched 893, region/area mismatch 0**. Unmatched rows are expected — only the 5 pilot areas (Bagan, Mandalay, Naypyidaw, Taunggyi, Yangon) are mapped.

---

## 7. Accommodation / food / transport / cost supporting data

| File | Rows | Record provenance |
|---|---|---|
| `hotels.csv` | 1018 | `illustrative_placeholder` 1000 (`demo_only_not_a_real_business`), `directory_listed_real_business` 18 (`listed_not_live_verified`) |
| `restaurants.csv` | 1010 | `illustrative_placeholder` 1000, `directory_listed_real_business` 10 |
| `transportation.csv` | 1000 | `destination_dataset_context` 1000, `unverified_no_route_or_fare_claim` (no route/fare claim) |
| `reviews_faq_knowledge_base.csv` | 5000 | `dataset_derived_not_independently_verified` (generated from catalogue fields, not independent facts) |
| `visitor_reviews_template.csv` | 0 | empty schema; no fabricated reviews |

Cost data therefore comes from two illustrative sources only (the catalogue's `estimated_cost_tier` text and the DB's seeded demo MMK estimates). Neither is a verified market price.

---

## 8. Corrected issues (dataset)

| # | Issue | Action |
|---|---|---|
| — | No dataset row was changed or fabricated this phase. | — |

Confirmed-and-fixed items from prior phases that remain valid in the current files:
- Destination-image coverage report was regenerated and now reflects the current catalogue (264 with image / 743 missing / 26.22%).
- The previously reported Ye-U/Kanbalu → Naypyidaw coordinate error is no longer present (already corrected upstream).

---

## 9. Unresolved issues (dataset)

1. **No supervised labels** — `user_preference_label` and `visited_label` are empty for all 1007 rows. Supervised personalization is not possible without real (or explicitly synthetic) interaction data.
2. **Generic / template content** — 937 rows use one of 5 repeated activity templates; 164 rows share 14 duplicated descriptions (one string ×135); 195 descriptions carry placeholder "verify" wording.
3. **Provenance** — only 39 records are source-backed descriptions; 968 have unverified `data_confidence`; 962 are rule-based/generated enrichment.
4. **Coordinates** — 165 records use approximate township/locality-centre proxies (attraction-level position not verified). Correcting them needs trustworthy geocoding, not guessing.
5. **Costs** — all accommodation/food/transport/entrance figures are illustrative demo estimates, not verified prices.
6. **Tier inconsistency** — `budget_level` (3 values) and `estimated_cost_tier` (2 values) do not match granularity.
7. **Duration outliers** — `MM072` (32 h), `MM099` (40 h).
8. **Missing ratings** — `user_rating` / `review_count` blank on 7 rows; `prominence_rank` / `prominence_scope` blank on 941 rows.
9. **Language mapping template** — MM1001–MM1007 absent; 2 rows lack a source id; all 1002 rows are `needs_review`. Runtime aliases for the newest ~7 destinations are not seeded.
10. **Images** — 743 destinations have no photo; 22 images have no attribution/license metadata.
11. **Geographic mapping** — 893/1007 destinations are outside the 5 mapped pilot areas.
12. **Historical relevance metrics** are stale — the stored `recommendation_quality_summary.json` (P@5 0.911 / R@5 0.540 / nDCG@5 0.751) is a 1000-record, AI-assisted, non-human-verified result and must not be shown as current.

---

## 10. Dataset audit test results

| Check / script | Result |
|---|---|
| Fresh main-catalogue structural checks (inline) | PASS — 0 dup ids, 0 dup names, 0 out-of-bbox coords |
| Language / geography / supporting / cost inspection (inline) | PASS — figures above |
| `scripts/audit_destination_catalogue_quality.py` | PASS (exit 0) |
| `scripts/audit_geographic_coordinates.py` | PASS (exit 0) |
| `scripts/audit_geographic_mapping.py` | PASS (exit 0) — 0 region mismatches |
| `scripts/audit_landmark_catalogue.py` | PASS (exit 0) — all landmarks linked |
| `scripts/audit_destination_image_coverage.py` | PASS (exit 0) — 264 / 743 / 26.22% |
| `scripts/audit_database.py` | PASS (exit 0) — 1007/1007 CSV↔DB |
| `scripts/audit_city_search.py` | PASS — 10/10 |
| `scripts/smoke_test_api.py` | PASS |

---

## 11. Dataset follow-ups for Phase 2.9 (recommendations, not started)

1. Correct and source-verify high-priority destinations first (the 5 pilot areas), replacing template content with destination-specific, sourced descriptions, activities and attraction-level coordinates.
2. Complete the language-mapping template for MM1001–MM1007 and review the `needs_review` rows (Myanmar names must be sourced, not invented).
3. Extend image coverage / attribution only with destination-specific, correctly licensed photos.
4. Reconcile `budget_level` vs `estimated_cost_tier`, and resolve MM072/MM099 duration units from the source meaning.
5. Build a human-reviewed relevance set before quoting any recommendation-quality metric.

*All checks were read-only. No dataset was modified; no destination fact or evaluation number was fabricated.*
