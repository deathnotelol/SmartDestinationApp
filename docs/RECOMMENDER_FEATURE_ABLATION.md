# Hybrid Recommender Feature Ablation

## Purpose

The catalogue audit found repeated/generated activity and planning text across
many rows. This experiment checks how sensitive destination-to-destination
recommendations are to those generated fields without changing the production
ranking algorithm.

## Run

```bash
python scripts/audit_recommender_feature_ablation.py
```

The script compares the current hybrid ranking with a diagnostic variant that
removes selected enrichment fields from rows without source-backed or
official-source-checked provenance. It preserves the existing Autoencoder
embeddings and scoring weights.

Outputs:
- `data/processed/evaluation/recommender_feature_ablation.json`
- `data/processed/evaluation/recommender_feature_ablation_review.csv`

## Review queue

The CSV includes the top-five candidates from both ranking variants for each
judged query. The existing AI-assisted label is kept in
`preliminary_relevance_grade`; `human_relevance_grade` is intentionally blank.
A reviewer should independently grade each candidate from 0 to 3 and set
`human_review_status` to reviewed only after checking the destination facts
and the query context.

Do not copy preliminary grades into the human-grade column without an
independent review.

## Interpretation

The current label file is AI-assisted and not independently human-verified.
A query contributes to the preliminary metric comparison only when every
returned top-K candidate has an explicit grade. Report the comparable query
count beside any metric; do not hide missing judgment coverage.

This experiment is a diagnostic, not a model-selection benchmark. Do not change
the production Autoencoder/TF-IDF weights from these preliminary labels alone.
After human review, rerun the same comparison and use the reviewed judgments
for Precision@K, Recall@K, and nDCG@K.
