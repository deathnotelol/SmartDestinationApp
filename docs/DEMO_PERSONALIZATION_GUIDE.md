# Demo User Personalization Guide

## What the presentation demo does

The frontend provides five selectable demo identities:

- Traveler A: `demo_user_001`
- Traveler B: `demo_user_002`
- Traveler C: `demo_user_003`
- Traveler D: `demo_user_004`
- Traveler E: `demo_user_005`

The selected identity is saved in the browser's local storage. Each interaction is written with that `user_id`, so one demo user's actions do not get added to another user's event history.

## Live destination actions

Each destination card provides:

- Like
- Save
- Visited
- Rating (1–5 stars)

Opening a destination card also records a click event. The backend stores live events in the `live_user_events` SQLite table with `is_synthetic=0`.

After Like, Save, Visited, or Rating, the frontend requests that selected user's personalized list again. The `For you` control can also reload the current user's personalized list at any time.

## Recommendation behaviour

There are two separate recommendation paths:

1. **Query-based discovery:** a current question such as “Show famous places in Bagan” is handled by the existing city-scoped content recommender. The current query controls the immediate result set.
2. **User-based personalization:** the personalized endpoint reads only the selected `user_id`'s seeded demo events and live events, then re-ranks destinations using event weights and matching destination metadata (category, region, tags, and landscape).

The demo event file is `data/demo/synthetic_user_destination_events.csv`. Its rows are explicitly marked `is_synthetic=true`; live actions are stored separately and marked false. These seeded records are illustrative presentation data, not real visitors or real usage analytics.

## API endpoints

- `GET /api/personalization/users` — available demo identities.
- `GET /api/personalization/profile/{user_id}` — counts and event-type summary.
- `POST /api/personalization/event` — record a click, like, save, visited, rating, itinerary-add, or dismiss event.
- `POST /api/personalization/recommendations` — return a personalized destination ranking for one user.

Example event request:

```json
{
  "user_id": "demo_user_001",
  "destination_id": "MM001",
  "event_type": "like"
}
```

## Important model disclosure

The current live demo uses transparent weighted event scoring plus content-feature preference matching. It is **not yet a trained Neural Collaborative Filtering (NCF), BPR, or ALS model**. The seeded events make it possible to demonstrate different user profiles before real visitors exist, but they must not be described as real interaction data.

The next ML step is to train and evaluate BPR/ALS and NCF separately using the synthetic event dataset, label the evaluation as synthetic-demo-only, and compare their rankings with the current weighted content-personalization baseline. A production system would need consent, authenticated accounts, privacy controls, and real interaction data.
