# Supporting Recommendation Models

## Purpose
This phase adds two independent supporting recommenders:
- Hotel recommender
- Restaurant recommender

They complement the existing destination Autoencoder recommender. They do not replace it and are not connected to the itinerary planner in this phase.

## Method
1. Read the supporting CSV catalogue.
2. Combine name, destination, town/area, region, price band and descriptive attributes into text features.
3. Fit a scikit-learn TF-IDF vectorizer (unigrams and bigrams).
4. Transform a user's preference query into the same feature space.
5. Calculate cosine similarity between the query and catalogue records.
6. If the query contains an explicit budget phrase, apply a transparent price-tier reranking adjustment.

The text model is an unsupervised/content-based similarity workflow. The budget adjustment is a deterministic rule, not a learned price prediction or supervised classifier.

## Budget-aware reranking
Budget intent is detected from explicit phrases:
- Budget: budget, cheap, affordable, low cost, inexpensive, economical.
- Mid-range: mid-range, mid range, moderate, medium price.
- Luxury: luxury, high-end, upscale, premium, expensive.

The supplied price range is converted to a broad tier using its midpoint:
- Hotels: below MMK 70,000 = budget; MMK 70,000 to below 140,000 = mid-range; MMK 140,000 or more = luxury.
- Restaurants: below MMK 6,500 = budget; MMK 6,500 to below 15,000 = mid-range; MMK 15,000 or more = luxury.

When a budget phrase is detected, the final ranking score is:

`ranking_score = 0.80 × cosine_similarity + 0.20 × budget_fit_score`

A matching tier receives 1.0; an adjacent tier receives 0.5; a non-adjacent tier receives 0.0. Records without a supplied price receive a neutral budget-fit score of 0.5, so unknown prices are not automatically treated as cheap or expensive. If no explicit budget phrase is detected, ranking remains based on cosine similarity only.

These tier boundaries are project-demo heuristics aligned to the current illustrative price bands. They are not market-price standards, and they do not verify actual prices. The output keeps cosine similarity, budget fit, and final ranking score separate for transparency.

## Data transparency
- Synthetic hotel and restaurant profiles are fictional training/demo records. They must be displayed as synthetic and must not be presented as real businesses.
- Directory-listed entries are leads from the cited directory/source field. Their current operation, exact branch, availability, prices and opening hours have not been live-verified.
- Synthetic ratings and price bands are illustrative only.
- Similarity scores indicate text-feature similarity, not quality, factual accuracy, or user satisfaction.
- The recommender is a course-project demonstration, not a live booking or business verification service.

## Train
From the repository root:

```bash
python ai_model/train_supporting_models.py
```

Train one model only:

```bash
python ai_model/train_supporting_models.py --type hotel
python ai_model/train_supporting_models.py --type restaurant
```

Artifacts are saved under `models/`:
- `supporting_hotel_recommender.joblib`
- `supporting_restaurant_recommender.joblib`
- `supporting_models_metadata.json`

## Try recommendations

```bash
python ai_model/recommend_supporting.py --type hotel --area Bagan --query "affordable garden view breakfast" --top-k 5
python ai_model/recommend_supporting.py --type hotel --area Bagan --query "mid-range garden view breakfast" --top-k 5
python ai_model/recommend_supporting.py --type hotel --area Bagan --query "luxury garden view breakfast" --top-k 5
python ai_model/recommend_supporting.py --type restaurant --area Yangon --query "Myanmar cuisine tea house affordable" --top-k 5
```

If no records match the requested area, the script relaxes to the requested region (when supplied) or the full catalogue. The printed scope identifies the search scope used.

## Limitations / next phase
- Area association is town/area-level, not verified distance or proximity to a specific attraction.
- No live availability, booking, opening hours, exact business coordinates, or verified prices are provided.
- Budget tiering is a simple rule based on the current dataset's price bands; it is not learned from user feedback.
- The image manifest is separate; image acquisition/licensing and app integration remain later tasks.
- Hotel/restaurant recommendation relevance has not yet been human-judged. Do not report synthetic catalogue smoke tests as recommendation accuracy.
