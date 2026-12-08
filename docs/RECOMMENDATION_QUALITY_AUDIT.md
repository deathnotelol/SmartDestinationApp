# Recommendation Quality Audit

This audit is a repeatable smoke test for the destination recommendation engine.
It checks that explicit filters remain hard constraints and that short result
lists avoid repeated attractions and excessive category concentration.

## Run

From the repository root, with the project virtual environment active:

```bash
python -m py_compile scripts/audit_recommendation_quality.py src/recommender.py
python scripts/audit_recommendation_quality.py --k 5
```

The script reads the SQLite destination catalogue through the same
`get_all_destinations()` function used by the Streamlit app. This keeps the
semantic corpus fingerprint aligned with the app and the semantic-cache
builder; do not switch this audit to a direct CSV read unless the cache is
isolated from the app's cache file. If the optional multilingual Sentence Transformer is
installed and enabled, free-form cases use Semantic + TF-IDF; otherwise they
fall back to TF-IDF.

## Checks

- English and Burmese family-friendly queries: every returned destination must
  pass the dataset's family-suitability flag.
- Budget, region, and category: every returned row must match the requested
  value exactly.
- Burmese lowest-cost + winter request: every returned row must satisfy both
  the Low budget and winter suitability constraints.
- Similar destinations to Inle Lake: the source must be excluded, results
  must be non-empty and unique, and the returned destinations must remain in
  the Nature category.
- Winter: every returned row must pass the season/month suitability check.
- Open-ended result diversity: no more than two results from one category and
  no repeated attraction-name family.
- Similar-destination search: the source destination is excluded and repeated
  attraction-name families are suppressed. Category diversity is intentionally
  not forced in this mode because category consistency is part of similarity.

## Reports

The command writes:

- `reports/recommendation_quality_audit.csv` — ranked destinations for each
  test case, including IDs, categories, regions, scores, and recommendation
  method.
- `reports/recommendation_quality_audit.json` — pass/fail summary and
  limitations.

A non-zero exit code means one or more structural checks failed. Review the
specific case and its returned rows before changing ranking weights.

## Important limitation

This is a structural and filter-correctness audit, not a human relevance
benchmark. The dataset has no observed user clicks or travel-preference labels.
Burmese and English result lists, semantic relevance, and destination
suitability should still be reviewed by a person. Use the explicit relevance
judgment workflow in `ai_model/evaluate_recommendation_quality.py` for
precision@K, recall@K, and nDCG@K after judgments have been reviewed.
