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

## Phase 2 — Hybrid road-distance provider (implemented behind an optional key)

- Add the official lightweight `justrouting` Python SDK. It has no third-party runtime dependencies beyond the standard library and supports Python 3.10+.
- Use JustRouting's OSM-backed Myanmar coverage through its matrix endpoint when `JUSTROUTING_API_KEY` is configured.
- The free plan currently advertises 100 requests/day, up to 5 requests/second, and up to 100 matrix coordinates; the listed coverage includes Myanmar. No credit card is advertised as required. Verify the provider's current terms and quota before relying on it.
- One matrix request is made per distinct itinerary candidate set (origin plus at most 99 candidates), rather than making a request for each leg. Successful matrices are cached in-process for one hour; failed requests are briefly cached to avoid repeated retries.
- If the key is missing, a route is unavailable, the provider is over quota, or the upstream times out, the itinerary falls back to the existing coordinate estimate. Every selected leg records whether it used the OSM road network or the coordinate fallback.
- Intercity transfer time is now reported separately from local sightseeing travel time, but both count toward the daily total-time limit. The local 6-hour / 250-km cap applies only to local travel legs.
- Create a project-owned free key from [JustRouting](https://justrouting.tech/) (the provider advertises no credit card requirement), then add it in Railway → backend service → Variables as `JUSTROUTING_API_KEY`. Never commit the key to GitHub or paste it into source files.
- Optional quota setting: `JUSTROUTING_DAILY_REQUEST_LIMIT=80` (the app clamps this to at most 95 to leave a margin under the advertised 100-request free quota).
- The API key is never stored in GitHub. It must be added as a Railway secret by the project owner before live OSM routing can be activated. Until then, production behavior remains on the coordinate fallback.
- Region-comparison helper itineraries deliberately do not call the external matrix API, preserving the free request quota.

### Provider limitations and safeguards

- JustRouting is a third-party hosted API, not an OpenStreetMap Foundation service. It requires a free API key and can change its limits or availability.
- OSM-based routing is not live traffic. It does not confirm bus, train, ferry, flight, road closure, safety, or actual travel schedules.
- A null/unreachable matrix pair is not treated as a real zero-distance route; the planner marks that leg as a coordinate-estimate fallback.
- Coordinates remain approximate locality/attraction proxies, so the route may snap to a nearby mapped road rather than the exact entrance.
- Do not use the OSRM public demo server as the application's production dependency: its policy limits use to reasonable, non-commercial traffic at no more than one request per second and provides no uptime guarantee.

## Phase 3 — Route optimization (first bounded optimizer implemented)

- After the AI recommender selects up to five suitable destinations, evaluate all possible visit orders (at most 5! = 120) using the same feasibility and budget checks.
- Choose the feasible order with the lowest total estimated daily time, then the lowest total route distance. Use OSM matrix metrics when configured; otherwise optimize against clearly labelled coordinate estimates.
- Keep intercity transfer hours/distance separate from local sightseeing travel, while counting both toward the 10-hour daily total-time limit.
- Preserve the local 6-hour / 250-km cap for local travel legs, and include return-to-origin travel in the final day.
- Show the optimizer method and number of visit orders evaluated in the itinerary result.
- This is a bounded combinatorial route-order optimizer, not a neural network or a claim of globally optimal nationwide trip planning. A future larger-scale solver can be evaluated if the project needs more stops or complex time windows.
- If no feasible plan exists, return the existing feasibility/budget status rather than inventing a route.

## Phase 4 — AI extensions without paid LLM APIs

### Implemented
- Continue using the existing PyTorch autoencoder embeddings for unsupervised representation learning.
- Add K-Means clustering over normalized embeddings; choose K by cosine silhouette score and save cluster assignments plus region/category profiles under `data/processed/clusters/`.
- Run clustering and its regression tests in GitHub Actions; publish the cluster CSV and JSON report as CI artifacts.
- Treat clusters as exploratory structure only. Cluster IDs are arbitrary and do not represent verified traveller segments.
- Initial CI evaluation of the current embeddings produced a maximum cosine silhouette of about 0.231 (K=9); K=7 scored about 0.229, within the 0.005 tie tolerance. The simpler-K rule therefore selects K=7 for the same embedding snapshot; the latest CI run reported cluster sizes from 119 to 185. This is weak separation, not evidence of strong semantic clusters.

### Next
- Build a lightweight location graph from destination similarity, locality, and verified proximity; start with graph algorithms before considering a graph neural network.
- Keep Burmese/English query normalization and retrieval grounded in the database. A local LLM is not included in the Railway Free runtime because model memory/CPU requirements and reliability have not been established; do not train a base LLM from scratch on the destination catalogue.
- A future optional LLM must use retrieved catalogue facts and backend-returned itinerary JSON. It must not invent businesses, prices, opening hours, safety status, or travel schedules.

## Phase 5 — Exploratory destination graph foundation (implemented on this branch)

- Build a symmetric top-k graph over the destination catalogue using the existing autoencoder embeddings, approximate straight-line geographic proximity, shared locality and shared category.
- Keep the graph offline and reproducible: `ai_model/build_destination_graph.py` writes edge CSV and a JSON coverage report under `data/processed/destination_graph/`.
- Validate destination ID / embedding row alignment and Myanmar coordinate bounds before creating any edges.
- Run deterministic graph regression tests in the app-stack CI and publish graph outputs as CI artifacts.
- Edge weights are heuristic discovery scores, not probabilities, road-network connections, or verified traveller-preference relationships. The graph is not yet wired into public recommendations.

### Phase 5 evaluation — offline comparison added

- CI now runs `scripts/audit_destination_graph_quality.py` after generating the graph and baseline embedding recommendations. It reports graph degree/edge composition, overlap with baseline top-k recommendations, and catalogue provenance context.
- First artifact review: 1,007 destinations, 3,134 undirected edges, mean degree 6.224, and no isolated nodes in the graph-builder report.
- Across all 1,007 shared sources, mean overlap with the baseline top five was 0.3563; baseline top-1 was present among graph neighbors for 0.5988 of sources, and 87.88% of sources had at least one overlap. Graph edges were same-category 0.4783, compared with 0.9033 same-category baseline recommendations. This is a diagnostic comparison, not a relevance benchmark: the graph deliberately includes locality and proximity, while the baseline is embedding similarity.
- The graph therefore remains offline. The CI audit explicitly records `DO_NOT_ENABLE` for online reranking until representative examples and real preference evidence support a safe experiment.
- Catalogue quality context from the same artifact: 962/1,007 records had rule-based/generated enrichment, and 937 records shared repeated activity-detail templates. These limitations must be addressed or clearly disclosed before treating recommendations as fact-rich or user-personalized.

### Next phase

- Review the new `destination_graph_quality_audit.json` artifact and sample both high- and low-overlap cases.
- Keep the existing hybrid recommender as the only live ranking path for now. A read-only graph exploration endpoint may be considered separately, but must not change default ranking or itinerary selection.
- Only propose a feature-flagged reranker after a judged evaluation set or consented real-user feedback demonstrates an improvement over the baseline.

## Validation checklist

- Every selectable origin is derived from a valid dataset locality or explicitly marked legacy fallback.
- Unknown origins are rejected rather than silently changed to Yangon.
- Test short-distance, long-distance, same-township, cross-region, and no-coordinate cases.
- Verify that the selected origin changes the actual first-leg distance and itinerary order.
- Record the route source on every leg and expose provider status/attribution in the itinerary response.
- Verify representative Myanmar origin/destination pairs in each region using a project-owned free API key before enabling it in production.
- Monitor the 100-request/day provider quota and the app's cache behavior.
- Confirm the backend remains within Railway Free resource limits before adding any resident routing graph or local LLM.
