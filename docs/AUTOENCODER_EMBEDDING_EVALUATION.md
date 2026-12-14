# Autoencoder Embedding Evaluation

## Purpose

The destination autoencoder converts the preprocessed catalogue feature matrix
into 128-dimensional destination embeddings. A low reconstruction loss alone
does not prove that the latent space preserves useful destination relationships.
This evaluation therefore compares neighbourhood structure in the latent space
with the original preprocessed feature space.

## Run

From the repository root:

```bash
python ai_model/evaluate_embedding_quality.py
```

Inputs:
- `data/myanmar_1000_tourist_destinations_enriched.csv`
- `data/processed/destination_features.npz`
- `data/processed/destination_ids.csv`
- `data/processed/destination_embeddings.npy`
- `models/autoencoder_info.json` (optional metadata)

Output:
- `data/processed/evaluation/embedding_quality_report.json`

The evaluator is read-only with respect to the dataset and trained model
artifacts. It writes only its evaluation report.

## Metrics

| Metric | Meaning |
|---|---|
| Pairwise cosine similarity Pearson / Spearman | Whether pairs considered similar in the original feature space also tend to be similar in latent space |
| Top-K neighbour overlap | Fraction of each destination's original feature-space neighbours retained among latent-space neighbours |
| Active latent dimensions | Number of embedding dimensions with non-trivial variation across destinations |
| Effective latent rank | Entropy-based estimate of how many independent dimensions carry meaningful variance |
| Same-category / same-region rates | Descriptive profile of the top-five latent neighbours |

## Interpretation limits

These are representation diagnostics. The original feature matrix is not human
ground truth, and preserving its geometry does not prove that recommendations
are semantically relevant to a traveller. Category and region match rates are
also descriptive, not accuracy labels.

The catalogue contains no observed user-preference or visited labels. Do not
claim supervised personalization, click prediction, or travel-outcome accuracy.
A separate human-reviewed relevance-judgment dataset is required before
reporting Precision@K, Recall@K, or nDCG@K as human-grounded recommendation
quality metrics.

## Presentation explanation

1. The preprocessing pipeline converts numeric, categorical and text fields
   into a sparse feature matrix.
2. The autoencoder learns a compressed 128-dimensional representation.
3. The evaluation checks whether the compressed representation retains
   neighbourhood relationships from the original feature space.
4. Human relevance evaluation is a separate stage; unsupervised similarity
   preservation is not a substitute for traveller feedback.
