# Supporting Recommendation Models

## Purpose
This phase adds two independent content-based recommendation models:
- Hotel recommender
- Restaurant recommender

They complement the existing destination Autoencoder recommender. They do not replace it and are not connected to the itinerary planner in this phase.

## Method
1. Read the supporting CSV catalogue.
2. Combine name, destination, town/area, region, price band and descriptive attributes into text features.
3. Fit a scikit-learn TF-IDF vectorizer (unigrams and bigrams).
4. Transform a user's preference query into the same feature space.
5. Rank catalogue records using cosine similarity.

This is an unsupervised/content-based similarity workflow. It is not a supervised classifier, neural network, or proof that a business is currently operating.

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
python ai_model/recommend_supporting.py --type hotel --area Bagan --query "mid-range garden view breakfast" --top-k 5
python ai_model/recommend_supporting.py --type restaurant --area Yangon --query "Myanmar cuisine tea house affordable" --top-k 5
```

If no records match the requested area, the script relaxes to the requested region (when supplied) or the full catalogue. The printed scope identifies the search scope used.

## Limitations / next phase
- Area association is town/area-level, not verified distance or proximity to a specific attraction.
- No live availability, booking, opening hours, exact business coordinates, or verified prices are provided.
- The image manifest is separate; image acquisition/licensing and app integration remain later tasks.
- Hotel/restaurant recommendation relevance has not yet been human-judged. Do not report synthetic catalogue smoke tests as recommendation accuracy.
