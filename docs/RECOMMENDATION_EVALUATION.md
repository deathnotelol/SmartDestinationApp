# Recommendation Relevance Evaluation

This evaluation measures whether the recommender ranks destinations that are
actually relevant to a selected source destination. It is separate from the
Autoencoder reconstruction/embedding integrity checks in
`ai_model/evaluate.py`.

## Why a relevance-judgment file is required

The current destination CSV does not contain observed user-preference or
visited labels. Category and region matches are useful metadata diagnostics,
but they are not ground-truth relevance labels. Therefore this evaluation does
not generate labels automatically from category, region, or similarity scores.

A human reviewer must judge the relationship between each query destination
and candidate destinations before metrics are reported.

## Judgment file

Create:

`data/processed/evaluation/relevance_judgments.csv`

Use the header in `relevance_judgments_template.csv`:

| Column | Meaning |
|---|---|
| `query_destination_id` | ID of the destination used as the query |
| `relevant_destination_id` | ID of a candidate destination judged against that query |
| `relevance_grade` | Relevance label from 0 to 3 |

Relevance scale:

- **0** — Not relevant
- **1** — Partially relevant
- **2** — Relevant
- **3** — Highly relevant

Use one row per query/candidate pair. Include relevant candidates and reviewed
non-relevant candidates. The script checks that every destination returned in
the top K has a judgment row; if one is missing, it stops and lists the IDs
that need review. Recall is calculated against the relevant destinations in
the reviewed judgment pool, so the pool should include all plausible relevant
candidates you have reviewed for that query.

## Run

From the repository root:

```bash
python ai_model/evaluate_recommendation_quality.py --k 5
```

The script uses the existing hybrid recommender and writes:

- `data/processed/evaluation/recommendation_quality_by_query.csv`
- `data/processed/evaluation/recommendation_quality_summary.json`

Metrics are macro-averaged across query destinations:

- **Precision@K** — fraction of the top K returned destinations judged relevant.
- **Recall@K** — fraction of all judged relevant destinations retrieved in the top K.
- **NDCG@K** — ranking quality that rewards highly relevant destinations appearing earlier.

## Important interpretation

These results evaluate destination-to-destination content similarity against
the supplied human judgments. They do not establish personalized
recommendation accuracy because the project does not yet contain real user
preference or visit-history labels. Report the number of queries and the
judgment method alongside every metric result.


## Human review worksheet (December 2026)

The CI workflow now builds
`data/processed/evaluation/relevance_judgments_human_review_template.csv`
from the top-five baseline and generated-text-ablated candidates in the latest
feature-ablation run. It deduplicates query/candidate pairs and keeps the
AI-assisted `preliminary_relevance_grade` separate from the blank
`human_relevance_grade`.

Review process:
1. Download the worksheet from the latest successful GitHub Actions run's
   `pilot-ai-geographic-landmark-audits` artifact.
2. For each query/candidate pair, inspect both destination identities and the
   query context. Assign an independent grade: 0 not relevant, 1 partially
   relevant, 2 relevant, 3 highly relevant.
3. Fill `human_relevance_grade`, set `review_status` to `reviewed`, and
   optionally record a short reason in `reviewer_notes`.
4. Do not copy the preliminary AI-assisted grade as the human grade.
5. Save the completed worksheet at
   `data/processed/evaluation/relevance_judgments_human_review_template.csv`
   and run:

```bash
python scripts/import_human_relevance_judgments.py
python ai_model/evaluate_recommendation_quality.py --judgments data/processed/evaluation/relevance_judgments_human.csv --k 5
```

The import script writes a separate `relevance_judgments_human.csv` file and refuses to create evaluator labels while any row is pending,
blank, duplicated, self-referential, or outside the 0–3 scale. The original AI-assisted `relevance_judgments.csv` remains unchanged. The current
worksheet is a review task, not evidence that a human review has already
occurred. Until it is completed, do not describe the preliminary ablation
metrics as human-verified recommendation accuracy.
