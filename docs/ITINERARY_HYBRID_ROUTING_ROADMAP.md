# SmartDestinationApp — Itinerary routing implementation plan

## Deployment constraints

- Production frontend remains on Vercel and the FastAPI backend remains on Railway Free.
- No Google Maps API key, paid routing API, or paid LLM API is required for this work.
- Do not add a separate always-on OSRM/Valhalla container to Railway Free as part of the first phase. Full-country routing graphs and routing engines can exceed a small service's RAM, disk, and CPU budget.
- GitHub `main` remains the production source. All work in this plan is isolated on `feature/global-itinerary-hybrid-routing` until reviewed and merged.

## Phase 1 — Dataset-wide origins (implemented on this branch)

- Build the origin selector from all unique `town_or_area + state_region` pairs with valid Myanmar coordinates.
- Derive a locality proxy from the median latitude/longitude of destination records in that locality.
- Expose the list through `GET /api/itinerary/origins`.
- Pass the selected origin's actual dataset-derived coordinates into the itinerary engine; retain the six legacy city hubs only as compatibility fallbacks.
- Increase candidate coverage so the route planner can consider up to 200 AI-ranked candidates plus 150 origin-nearest candidates (deduplicated), rather than truncating the merged list to 250.
- Add unit tests for origin catalogue construction and coordinate resolution.

### Coordinate limitations

The median of attraction coordinates is only a locality proxy. It is not a surveyed township-centre coordinate and it is not the entrance coordinate for any attraction. Duplicate attraction coordinates may be expected when multiple records use the same township reference. The UI/API must describe these as approximate.

## Phase 2 — Hybrid road-distance provider (next)

Use a provider interface with two clearly labelled sources:

1. **Road-network route**: use OpenStreetMap-derived road distances/times only when a Myanmar road graph or compatible OSRM/Valhalla endpoint is available and the requested route is covered.
2. **Coordinate fallback**: when road routing is unavailable, use the existing Haversine-based estimate and explicitly label it as an illustrative estimate.

Do not silently treat straight-line distance multiplied by a factor as a real road route. Do not invent ferry, train, bus, flight, traffic, access, or timetable information.

Before enabling road routing by default, audit coverage across all 15 regions and representative cross-region pairs, compare route distances with known corridors, set request timeouts, cache results, and test the provider's memory/CPU impact. A public demo routing endpoint should not be treated as a production SLA.

## Phase 3 — Route optimization

- Optimize the visit order across the selected destinations using distance/time matrices and daily visit constraints.
- Keep intercity transfers separate from local sightseeing time.
- Make budget, trip length, visit duration, and overnight stops explicit constraints.
- If no feasible plan exists, return a reason and a useful adjustment rather than fabricate a route.

## Phase 4 — AI extensions without paid LLM APIs

- Continue using the existing PyTorch autoencoder embeddings for unsupervised representation learning.
- Add K-Means clustering and report silhouette score, cluster sizes, and human-readable cluster profiles.
- Build a lightweight location graph from destination similarity, locality, and verified proximity; start with graph algorithms before considering a graph neural network.
- Add a local/pretrained language model only if it fits the Railway Free memory/CPU limits. Otherwise keep natural-language query normalization and retrieval grounded in the database; do not train a base LLM from scratch on the destination catalogue.
- Any generated explanation must be grounded in backend-returned itinerary JSON and catalogue records. Do not let a model invent businesses, prices, opening hours, or travel schedules.

## Validation checklist

- Every selectable origin is derived from a valid dataset locality or explicitly marked legacy fallback.
- Unknown origins are rejected rather than silently changed to Yangon.
- Test short-distance, long-distance, same-township, cross-region, and no-coordinate cases.
- Verify that the selected origin changes the actual first-leg distance and itinerary order.
- Record the route source on every result (road network vs coordinate estimate).
- Confirm the backend remains within Railway Free resource limits before adding any resident routing graph or local LLM.
