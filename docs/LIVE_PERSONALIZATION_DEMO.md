# Live Personalization Demo

## What is included

- `data/demo/synthetic_user_destination_events.csv` contains seeded **synthetic** click, save, visited, rating, itinerary-add and dismiss events for 80 demo users.
- `backend/personalization.py` combines those demo histories with separately stored live actions.
- Live actions are written to `live_user_events` in the project SQLite database with `is_synthetic=0`.
- Synthetic rows carry `is_synthetic=true` and `source=synthetic_seeded_demo`.

These are presentation fixtures, not real visitors, and must not be reported as real product usage or as evidence of real-world recommendation accuracy.

## API

Start the backend, then use the demo account `demo_user_001`.

### View a profile

```bash
curl http://localhost:8000/api/personalization/profile/demo_user_001
```

### Record a live action

```bash
curl -X POST http://localhost:8000/api/personalization/event \
  -H "Content-Type: application/json" \
  -d '{"user_id":"presentation_user","destination_id":"MM001","event_type":"save"}'
```

Supported event types: `click`, `save`, `visited`, `rating`, `itinerary_add`, `dismiss`. Rating events require a numeric `rating` from 1 to 5.

### Get personalized recommendations

```bash
curl -X POST http://localhost:8000/api/personalization/recommendations \
  -H "Content-Type: application/json" \
  -d '{"user_id":"demo_user_001","limit":10}'
```

To show the live effect during a presentation, record a few different actions for the same user and request recommendations again.

## Model honesty and next ML step

The current implementation is a transparent interaction-weighted content reranker. It demonstrates that live user actions change the user's profile and ranked results. It is **not yet a trained Neural Collaborative Filtering (NCF), BPR, or ALS model**. The synthetic event table is a foundation for a later offline BPR/ALS benchmark and a PyTorch NCF model. Keep synthetic users separated from any future real user feedback and evaluate with held-out users/interactions.

## Image matching workflow

Search each destination using its exact name plus township/region and Myanmar, e.g. `Soon U Ponya Shin Pagoda, Sagaing, Myanmar`. Select one visually confirmed image for one destination ID, save it under `data/images/<destination_id>/`, and record its original page, author, and usage permission in the image manifest. Do not bulk-download Google Images thumbnails or assume that search-result placement grants reuse rights. This also avoids accidentally using a neighbouring pagoda or a similarly named destination.
