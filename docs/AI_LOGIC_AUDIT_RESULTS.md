# AI Logic and Recommendation Audit — 2026-12-09

## Execution

GitHub Actions workflow: App stack CI  
Run: [48333573967](https://github.com/deathnotelol/SmartDestinationApp/actions/runs/48333573967)  
Commit: `5cc14482038759b456663963b0f74837201eab5c`  
Result: **success** (backend and frontend jobs).

## Dataset and SQLite consistency

- CSV rows: 1,007
- Unique destination IDs: 1,007
- SQLite destination rows after import: 1,007
- SQLite rows with source IDs: 1,007
- CSV IDs missing from SQLite: 0
- SQLite-only / unmatched source records: 0
- Required catalogue fields blank: 0
- Invalid or out-of-Myanmar coordinates: 0

The checks establish structural completeness and CSV/SQLite consistency. They do not independently verify every destination or descriptive claim.

## Data provenance and quality flags

The full catalogue audit returned:

- Approximate township/locality-centre coordinate proxies: 165
- Records with approximate, proxy, baseline, or otherwise unverified confidence wording: 983
- Rule-based or generated enrichment records: 976
- Source-backed descriptive records: 24
- Repeated activity-template records: 951
- Generated-name-pattern review flags: 540
- Review rows emitted: 983

These are review flags, not proof that a destination is false. However, they show that the dataset is structurally complete but not yet sufficiently source-verified. The next data task should prioritize replacing generic/template enrichment with source-backed destination-specific descriptions, activity details, and attraction-level coordinates. Do not describe all 1,007 entries as independently verified.

## Myanmar query and city/category recommendation tests

- Strict city scope audit: **10/10 passed** for Yangon, Mandalay, Bagan, Naypyidaw, and Taunggyi wording in English and Burmese.
- Recommendation filter/ranking regression: **10/10 cases passed**.
- Destination response and Myanmar query checks: **23/23 passed**.
- Tests include family-friendly queries, Burmese low-budget intent, low-budget + winter filters, category/region filters, similar-destination exclusion, descending score order, duplicate attraction-family suppression, and display cleanup.

These tests establish that the expected filters and response formatting work for the tested cases. They are not human judgments of recommendation relevance.

## Autoencoder and embedding evaluation

- Destination rows: 1,007
- Embedding matrix: 1,007 × 128
- Data type: float32
- NaN values: 0
- Infinite values: 0
- Mean similarity in the embedding evaluation: 0.8385488856
- Category match rate among top-5 similar destinations: 92.23%
- Region match rate among top-5 similar destinations: 84.43%
- Recommendation comparisons: 5,035

These are embedding integrity and metadata-consistency indicators only. They do not measure user satisfaction, personalization accuracy, or factual correctness of the returned places.

The current destination-to-destination blend in `src/recommender.py` is Autoencoder 65% + TF-IDF 35% when a source destination embedding is available. Free-form query handling can use the optional multilingual SentenceTransformer; TF-IDF remains the fallback. The optional semantic model is not guaranteed to be enabled in every runtime.

## Itinerary logic audit

New regression script: `scripts/audit_itinerary_logic.py`

- Origins tested: Yangon, Mandalay, Bagan, Naypyidaw, Taunggyi
- Feasible plans: all five origins
- Planned places: 5 per origin
- Planned duration: 3 days per origin
- Invariant checks: **9/9 passed**

Illustrative totals from the current test run:

| Starting city | Places | Days | Estimated total |
|---|---:|---:|---:|
| Yangon | 5 | 3 | 571,500 MMK |
| Mandalay | 5 | 3 | 562,000 MMK |
| Bagan | 5 | 3 | 546,500 MMK |
| Naypyidaw | 5 | 3 | 595,500 MMK |
| Taunggyi | 5 | 3 | 573,500 MMK |

The audit checks destination uniqueness, day capacity, category constraints, arithmetic consistency between daily totals and overall totals, budget ceilings, daily travel-time limits, and estimated daily route-distance limits.

Important limitation: itinerary distance uses straight-line coordinates with an estimate multiplier. Time and MMK costs are illustrative estimates, not live road routing, traffic, ferry/flight schedules, or verified market prices. A passing logic audit validates internal constraints and arithmetic, not real-world route accuracy.

## Relevance metrics — current limitation

The existing `recommendation_quality_summary.json` is a historical preliminary result for 1,000 destinations and 9 query destinations. Its relevance labels were AI-assisted and not independently human-verified:

- Precision@5: 0.9111
- Recall@5: 0.5402
- nDCG@5: 0.7514

Do not present these as current 1,007-record human evaluation metrics. The current CI run did not regenerate a fresh human-judged Precision@5 / Recall@5 / nDCG@5 set. Before claiming recommendation quality, manually review the relevance judgments for the current top-5 results, add labels for every returned candidate, then rerun:

```bash
python ai_model/evaluate_recommendation_quality.py --k 5
```

Suggested grade scale: 0 = not relevant, 1 = partially relevant, 2 = relevant, 3 = highly relevant.

## Next priorities

1. Source-verify high-priority destinations first (the five pilot areas), including attraction-level coordinates.
2. Replace repeated activity templates and generated-name-pattern candidates with destination-specific, sourced content or clearly label/remove them from public recommendations.
3. Build a human-reviewed relevance set covering Burmese and English queries, multiple cities, categories, budgets, and travel styles.
4. Rerun Precision@5, Recall@5, and nDCG@5 only after all top-5 candidates for each judged query have explicit reviewed labels.
5. Keep itinerary estimates clearly labelled until connected to reliable routing and current price sources.
