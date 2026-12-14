# Dataset Audit — Smart Destination & Itinerary Recommender

**Audit date:** 2026-12-06  
**Branch reviewed:** `main`  
**CSV:** `data/myanmar_1000_tourist_destinations_enriched.csv`  
**CSV blob:** `f8cc4a64cec776ab23eb5b6558bf1a5dff4a3915`  
**Scope:** Read-only structural and plausibility audit. No source CSV, database, or model files were changed.

## 1. Executive summary

| Item | Finding |
|---|---:|
| CSV records | 1,000 |
| CSV columns | 39 |
| Blank required identity fields | 0 |
| Duplicate destination IDs | 0 |
| Duplicate destination names | 0 |
| Coordinate pairs outside broad Myanmar bounding box | 0 |
| Exact duplicate coordinate pairs | 0 |
| Missing user preference labels | 1,000 / 1,000 |
| Missing visited labels | 1,000 / 1,000 |
| Invalid visit-duration values | 2 |
| Distinct region/state values | 15 |
| Distinct town/area values | 174 |

The application database was previously observed to contain **1,002 destination rows**, while the CSV contains 1,000. The two-row difference must be reconciled by comparing database rows with non-null `source_destination_id` against CSV `destination_id`; the exact two unmatched database records were not independently identified in this read-only GitHub file inspection.

**Main conclusion:** CSV completeness is high at the text-field level, but this does not mean the information is accurate or verified. The most serious confirmed issue is geographic: some destinations labelled as being in Ye-U and Kanbalu have coordinates clustered around Naypyidaw. These coordinates make origin-aware itinerary calculations materially wrong. Do not retrain the recommender or trust itinerary distances until geographic data is corrected and validated.

## 2. Current fields: what exists and what it is useful for

| Field group | Existing CSV fields | Current state | Use |
|---|---|---|---|
| Identity | `destination_id`, `destination_name` | 1,000/1,000 populated; unique | Record identity and joins |
| Administrative location | `state_region`, `town_or_area` | 1,000/1,000 populated | Region/town filtering; values need normalization and validation |
| Classification | `category`, `attraction_type`, `landscape_type`, `indoor_outdoor` | Populated | Recommendation features |
| Preference/content | `description`, `travel_style_tags`, `activity_tags`, `popularity_level` | Populated | TF-IDF/content similarity and ranking |
| Budget/duration | `budget_level`, `estimated_cost_tier`, `recommended_duration`, `recommended_duration_hours` | Populated, but 2 duration anomalies | Recommendation and schedule constraints |
| Geography | `latitude`, `longitude`, `nearby_destination_group` | Populated and inside broad bounds; geographic correctness fails spot checks | Distance, proximity, itinerary grouping |
| Trip logistics | `transport_options`, `accommodation_nearby`, `food_options_nearby`, `mobility_accessibility` | Text exists for all rows | Context only; not route-network or verified service data |
| Visitor information | `best_season`, `ideal_months`, `opening_hours`, `entrance_fee_status` | Populated | Useful if sourced and kept current; currently not proven current |
| Safety/access | `current_access_status`, `safety_status` | Populated | Must be treated as unverified and time-sensitive |
| Ratings | `user_rating`, `review_count` | Populated | Potential ranking feature only after provenance is checked |
| Personal labels | `user_preference_label`, `visited_label` | Both empty in all 1,000 CSV rows | Not usable as supervised labels |
| Provenance | `data_confidence`, `source_note`, `last_verified_date`, `source_group` | Present, but several values are generic or shared | Insufficient row-level evidence of verification |

## 3. Confirmed missing data

### 3.1 User interaction / supervised-learning labels

- `user_preference_label`: 1,000/1,000 blank.
- `visited_label`: 1,000/1,000 blank.

Therefore, the current CSV does not contain observed user-preference or visit-history labels. Do not describe the model as trained on actual user histories or personalized feedback. The current content-based/hybrid recommendation approach can still use descriptive features, but supervised personalization requires real interaction data or a clearly labelled synthetic demonstration set.

### 3.2 Route-planning fields not present as structured data

The CSV has coordinates and free-text transport/accommodation descriptions, but it does not provide structured, verified values for:

- road-network distance between destination pairs;
- realistic travel time by road, ferry, rail, or flight;
- transport mode availability on a specific route;
- current ticket fares and timetable;
- overnight stop / accommodation capacity and verified nightly price;
- structured daily opening/closing times and closure days;
- source URL, evidence date, and verification status per operational fact.

These are important for a reliable itinerary optimizer. Text such as “taxi, bus, or private car” is not equivalent to a route or timetable record.

## 4. Confirmed or high-risk suspicious data

### 4.1 Critical: wrong coordinates for Ye-U and Kanbalu

The following records are labelled as Sagaing Region / Ye-U or Kanbalu, but their coordinates are around latitude 19.75–19.78 and longitude 96.06–96.09 — the Naypyidaw coordinate area:

| ID | Destination | Town in CSV | Latitude | Longitude |
|---|---|---|---:|---:|
| MM503 | Kanbalu Shwezigon Pagoda | Kanbalu | 19.7650 | 96.0899 |
| MM504 | Ye-U Shwezigon Pagoda | Ye-U | 19.7782 | 96.0608 |
| MM638 | Kanbalu Myoma Central Market | Kanbalu | 19.7564 | 96.0861 |
| MM639 | Ye-U Myoma Central Market | Ye-U | 19.7811 | 96.0845 |
| MM773 | Kanbalu Heritage Monastery | Kanbalu | 19.7721 | 96.0906 |
| MM774 | Ye-U Heritage Monastery | Ye-U | 19.7578 | 96.0793 |
| MM908 | Kanbalu Hilltop Viewpoint | Kanbalu | 19.7637 | 96.0839 |
| MM909 | Ye-U Hilltop Viewpoint | Ye-U | 19.7468 | 96.0740 |

This is not a minor rounding issue. It explains why the itinerary planner can incorrectly treat these Sagaing destinations as only a few kilometres from Naypyidaw. The coordinate values must be researched and corrected from trustworthy location sources; do not “fix” them by guessing or shifting coordinates.

### 4.2 Visit-duration anomalies

- `MM072`: `recommended_duration_hours = 32`
- `MM099`: `recommended_duration_hours = 40`

These values exceed a normal single-destination visit duration. The itinerary helper currently caps a visit duration at 10 hours, which hides rather than resolves the source-data error. Verify whether these should represent hours, multiple days, or incorrect values.

### 4.3 Generic values presented as if row-level data

The CSV has no blank values in many descriptive fields, but completeness is partly achieved through broad regional/site-level baseline text. For example, `data_confidence` and `source_note` do not provide unique evidence for each destination, and `last_verified_date` has only one distinct value across the dataset.

Treat these as enrichment notes, not proof that all 1,000 destinations were individually checked on that date. Current access, safety, opening hours, fees, accommodation and food availability need source-level verification before they are presented as live facts.

### 4.4 Cost-tier inconsistency

`budget_level` has three values (Low, Medium, High), while `estimated_cost_tier` has only two distinct values. The two fields should be reconciled or one should be removed from the model feature set if it adds no independent information.

### 4.5 Ratings and review counts need provenance

Ratings and review counts are populated, but the CSV does not provide a per-row rating source, review URL, or collection date. Do not assume these are current platform ratings until provenance is established.

## 5. Database schema review

The current `src/database.py` declares:

- 39 CSV/enriched columns in `CSV_COLUMN_TYPES`;
- 6 illustrative cost columns in `COST_COLUMN_TYPES`;
- `source_destination_id` for linking imported CSV rows;
- legacy/application columns such as `name`, `region`, `category`, `budget`, `rating`, `description`, and `image_path`;
- SQLite internal `id`.

There are overlapping semantic fields between the imported dataset and the legacy app schema:

| Enriched CSV field | Legacy/app field | Audit note |
|---|---|---|
| `destination_name` | `name` | Two names for destination identity |
| `state_region` | `region` | Region is duplicated |
| `category` | `category` | Shared field |
| `budget_level` | `budget` | Two budget representations |
| `user_rating` | `rating` | Two rating representations |
| `description` | `description` | Shared field |
| `recommended_duration` | `recommended_days` | Different units/meaning; do not map blindly |

The cost columns are not in the CSV. `_seed_destination_cost_estimates()` fills them in the database with illustrative demo estimates. The code explicitly states these are not verified market prices. Thus, a database coverage result of 100% cost fields means values have been generated, not that all destination costs have been researched.

The current database initializer adds missing columns and runs cost seeding; it does not import the CSV. CSV import is handled separately by `src/import_dataset.py`. That importer maps CSV `destination_id` to DB `source_destination_id` and uses an upsert, but it does not delete database-only rows that are absent from the CSV. Therefore, the two extra DB records may remain after a re-import; they must be explicitly listed and classified rather than assumed to be duplicates. The importer also derives legacy `recommended_days` from the first number in the human-readable duration string, so this compatibility field should not be treated as a reliable multi-day itinerary label.

## 6. Fields required for the target system

Priority definitions:

- **P0 — Must fix before itinerary trust / model retraining:** wrong or unverified coordinates, stable IDs, region/town consistency, valid visit duration, source provenance.
- **P1 — Needed for useful itinerary estimates:** route distance/time by mode, transport availability, accommodation price/night, food/local transport estimates, opening hours, entrance fees, overnight-stop information.
- **P2 — Improves recommendation quality:** normalized descriptions/tags, verified ratings/popularity, seasonality, accessibility, family suitability.
- **P3 — Only needed for supervised personalization:** real user preference, clicks/saves, itinerary selection, visits/ratings, consent-aware interaction history.

| Required field | Current state | Priority | Action |
|---|---|---|---|
| Stable destination ID | Present in CSV | P0 | Preserve and enforce unique ID |
| Region + township | Present | P0 | Validate against trusted geographic reference |
| Latitude + longitude | Present but known wrong records | P0 | Verify each coordinate; add coordinate source and confidence |
| Visit duration (hours) | Present; 2 anomalies | P0 | Validate units and plausible range |
| Nearby group / locality | Present | P0 | Rebuild only after coordinates and township are validated |
| Data source URL + checked date | Incomplete evidence | P0 | Record provenance per destination and per volatile fact |
| Route distance/time by transport mode | Missing | P1 | Add only where reliable data can be obtained |
| Transport mode / service availability | Free text only | P1 | Normalize into structured values; distinguish generic options from verified services |
| Accommodation price/night | Illustrative DB estimate only | P1 | Keep clearly labelled as estimate or replace with sourced ranges |
| Food/local transport/other costs | Illustrative DB estimate only | P1 | Keep estimate basis and date; do not present as actual quote |
| Entrance fee | Text + generated DB estimate | P1 | Store local/foreign fee separately with source/date |
| Opening hours / closure days | Text only | P1 | Normalize and verify |
| Seasonal suitability | Present as generic text | P2 | Normalize by month/season and verify |
| Tags and description | Present | P2 | Normalize duplicates and improve factual specificity |
| Rating/review count | Present, source unclear | P2 | Add source and captured date or exclude |
| User interaction labels | Missing | P3 | Collect real feedback; do not fabricate labels |

## 7. Recommended next steps (in order)

1. **Geographic correction first.** Audit all 1,000 coordinate pairs against region/town names, starting with the confirmed Ye-U/Kanbalu errors and other expanded regional records. Keep an explicit `coordinate_status` such as `verified`, `needs_review`, or `unverified`; never silently substitute guessed coordinates.
2. **Reconcile the 1,002-row database.** Match CSV `destination_id` to DB `source_destination_id`; list the two unmatched DB records and decide whether they are valid manual destinations or stale duplicates.
3. **Validate duration and field consistency.** Fix MM072/MM099 only after checking the intended meaning; normalize budget and category vocabularies.
4. **Add provenance and route data incrementally.** Do not pretend broad regional text is verified route data. Clearly separate sourced facts from illustrative estimates.
5. **Then rebuild the dataset and retrain the recommender.** Retrain only after feature values or labels have materially changed.
6. **Build itinerary planning as a route-optimization layer, not a second ML model yet.** The current dataset has destination attributes, not labelled multi-stop trip histories. Use validated coordinates, route constraints, budget and time to optimize routes. Evaluate this separately from recommendation relevance.

## 8. Audit limitations

- This audit parsed the GitHub CSV and inspected the current schema/itinerary source code. It did not modify or execute the deployed app.
- Broad coordinate bounds only detect obviously out-of-country values; they do not prove a coordinate is the correct site location.
- No external geocoding or live transport-price verification was performed.
- The 1,002 database-row count is from the previously observed project runtime; the exact unmatched rows still need a fresh query against the active Codespace database.
- Cost completeness refers to generated illustrative values, not verified prices.

**Decision:** Do not retrain the model yet. Correct and validate the location data first, reconcile CSV/database identity, then decide which features need enrichment and retraining.


## Geographic audit follow-up (2026-12-07)

The separate [Geographic Audit](GEOGRAPHIC_AUDIT.md) identified a systematic coordinate-template issue: 165 of 544 `expanded_regional_catalog` rows fall in a tight Naypyidaw coordinate box despite being labelled as distant townships. These rows are flagged for verification, not automatically corrected. The owner also confirmed DB internal IDs 1 and 2 are original manual records, not CSV duplicates; preserve them pending inspection and a separate decision.

## Current catalogue refresh (2026-12-14)

This section supersedes the older 2026-12-06 record counts above. It reflects the
latest committed catalogue-quality report on `main` (commit
`b3f580cd134757e9e613b53973d3757da630ec51`). The GitHub Actions run for this
commit completed successfully, including the full destination catalogue quality
audit, source-backed enrichment validation, recommendation regression audit,
itinerary audit, autoencoder embedding integrity evaluation, and geographic
mapping audit.

| Item | Latest committed audit |
|---|---:|
| Catalogue records | 1,007 |
| Columns | 51 |
| Unique destination IDs | 1,007 |
| Blank required descriptive/identity fields | 0 |
| Invalid coordinates / outside broad Myanmar bounds | 0 / 0 |
| Approximate township/locality coordinate proxies | 165 |
| Rule-based or generated enrichment records | 962 |
| Generic experience-profile records | 962 |
| Records matching repeated activity templates | 937 |
| Source-backed descriptive records in the catalogue audit | 39 |
| User-preference / visited target labels available | No |

The separate source-backed research overlay contains 26 pilot rows: 25 marked
source-backed and one pending review. Its structural/provenance audit passes.
This validates IDs, required fields, HTTPS source presence, dates and limitation
notes; it does **not** independently prove every factual statement or make the
overlay equivalent to user-preference ground truth.

### Interpretation and decisions

1. The 1,007-row catalogue is structurally complete, but its factual depth is
   uneven. Generated text is not independent evidence. Do not describe all
   1,007 rows as individually researched or verified.
2. Keep the 165 approximate coordinate proxies explicitly labelled as
   approximate. The earlier Ye-U/Kanbalu-to-Naypyidaw cluster was addressed by
   the geographic correction work, but the latest 1,007-row catalogue must
   continue to be checked against township references; broad Myanmar bounds
   alone do not prove attraction-level accuracy.
3. Do not fill missing preference/visited labels with synthetic values and do
   not claim supervised personalization. The existing content-based hybrid
   recommender remains the appropriate description for this dataset.
4. Prioritize source-backed descriptions for a small, presentation-critical
   set of real destinations before attempting broad automated enrichment.
   Preserve source URL, evidence date, and explicit limitations. Keep live
   fees, opening hours, safety, and access separate unless independently
   checked.
5. The database's illustrative cost coverage must continue to be described as
   demo estimates, not researched market prices.

### Audit execution

The latest successful CI run is
[`App stack CI`](https://github.com/deathnotelol/SmartDestinationApp/actions/runs/49222374840).
It ran the current catalogue-quality, geographic-mapping, source-backed
enrichment, recommendation, itinerary, and embedding checks against the
committed source tree. This is a repository/CI audit; it does not inspect or
modify the live Railway volume.

**Dataset phase decision:** structural quality checks pass. Broad factual
enrichment is not safe to automate from templates. The next AI-focused phase
should evaluate the autoencoder against a held-out baseline and distinguish
reconstruction integrity from recommendation relevance.
