# Phase 2.11 — AI Itinerary Planner Improvement

Date: 2026-12-10
Scope: improve the existing itinerary planner and integrate it with the destination
recommendation and user-personalization systems. All changes are local; nothing was
pushed or deployed. Phase 2.12 was not started.

---

## 1. Existing itinerary system (inspection summary)

| Area | Where | Behaviour before Phase 2.11 |
| --- | --- | --- |
| Itinerary generation logic | `src/itinerary.py` `generate_itinerary`, `_build_costed_plan` | Greedy: build the day-by-day plan incrementally, keep a candidate only if the whole plan stays feasible |
| Destination selection | `generate_itinerary` (top‑150 AI ranked + top‑150 nearest, merged) | AI `match_score` (0.55) blended with origin proximity (0.45) |
| Geographic coordinates | `ORIGIN_HUBS` + catalogue `latitude`/`longitude` | 6 origin hubs; rows without coordinates dropped |
| Travel distance | `_haversine_km`, `ROAD_DISTANCE_FACTOR = 1.35` | Straight-line haversine × 1.35 as an illustrative road proxy |
| Estimated travel time | `_leg_metrics` | ≤35 km → 22 km/h, else 55 km/h, +0.5 h transfer buffer |
| Daily limits | constants | 10 h total (travel+visit), 6 h travel, 250 km route |
| Accommodation / food | DB cost fields seeded by `src/database.py` | Accommodation per night; food/local/other as per-day averages |
| Transport / entrance | `_transport_cost`, entrance sum | Intercity ≥100 km: `max(50,000, km×170)` ceil to 5,000; local: `max(5,000, km×1200)`; entrance from DB |
| Budget | `max_total_budget_mmk` | Plan rejected when the running total exceeds the cap |
| Frontend | `frontend/src/pages/ItineraryPage.jsx` | Form (query, origin, days, places/day, category, budget, cap) → `/api/itinerary` |
| Backend API | `POST /api/itinerary` | Single plan; `generate_itinerary_options` existed but was Streamlit-only |

Working functionality was preserved; the changes below extend it.

---

## 2. What changed in Phase 2.11

### 2.1 Trip preferences (`ItineraryRequest`, `ItineraryPage`)
New/expanded inputs, all optional and backward compatible:
starting city, destination **region**, days, places/day, category, budget level,
**season**, **travellers**, **travel interests**, maximum total budget, and
**prefer my saved destinations** (with per-id exclude support).

### 2.2 Destination selection
- Travel **interests** are merged into the AI ranking keyword *and* applied as a
  tag-based boost capped at +15% of the best `match_score` (`_interest_boost`).
- **Saved destinations** apply a soft selection nudge only (+0.10 candidate
  ordering, +0.12 in-day utility). They never bypass time, distance, or budget
  checks — unsuitable saved destinations are reported as omitted, not forced.
- Region / category / season filters reuse the existing `rank_destinations`
  filters, so no unrealistic cross-feature combinations are produced.

### 2.3 Route and time planning (`src/itinerary.py`)
- `_leg_metrics_full` now returns **(straight_line_km, road_distance_km, hours)**
  so outputs distinguish raw haversine distance from the 1.35× road proxy.
- Every planned place carries `estimated_leg_straight_line_km`,
  `estimated_leg_road_distance_km`, `estimated_leg_travel_hours`.
- Each `daily_breakdown` carries `straight_line_distance_km` **and**
  `route_distance_km`, plus an explicit `overnight_stop` / `overnight_place_id`
  for every day except the last.
- Daily caps unchanged (10 h total / 6 h travel / 250 km).
- No traffic, ferry, train, flight, or road schedule is invented; the response
  states distance and time are illustrative estimates.

### 2.4 Budget planning (`_build_costed_plan`)
- **Travellers scaling**: per-person fields (food, entrance fees, local
  transport, other) scale by travellers; accommodation is charged per night for
  one twin room per two travellers; the intercity **vehicle** transport estimate
  is not multiplied by travellers.
- Cost breakdown keeps all six categories (transport, accommodation, food,
  entrance, local transport, other) with a clear per-day and grand total.
- `cost_basis_note` and `distance_basis_note` explain exactly which fields are
  per-person vs per-vehicle and that all values are illustrative, not verified
  market prices.

### 2.5 Personalization integration (`POST /api/itinerary`)
- New optional-session dependency `_optional_session` (guests still work).
- `include_saved: true` + a valid user token loads the account's saved
  destinations (via `saved_destinations`) as soft `preferred_ids`;
  `excluded_saved_ids` lets the user opt specific ones out.
- IDs are resolved with the app-wide precedence
  (`source_destination_id` → `destination_id` → `id`), matching
  `backend/personalization.py` and the React client.
- Response reports `saved_destinations_available`, `preferred_ids_requested`,
  `preferred_ids_included`, and `preferred_ids_omitted`.

### 2.6 Frontend (`ItineraryPage.jsx`)
- New controls: destination region, travel season, travellers, travel interests,
  "Prefer my saved destinations" (shown only to signed-in users).
- Real category labels from the catalogue (Nature, Religious, Culture, Shopping,
  History, Beach, Food and drink, Adventure, Entertainment, Education).
- Per-day meta line shows straight-line vs estimated road distance and the
  overnight stop; each stop shows its distance from the previous place.
- Summary shows traveller count and a saved-destination inclusion note; the
  distance-basis and cost-basis notes are displayed.

### 2.7 Bug fixed
- The successful `generate_itinerary` payload did not include a `feasible` flag,
  so the frontend (`if(!result.feasible)…`) always showed the "cannot build"
  notice even on success. A `"feasible": True` key is now returned (and
  `"feasible": False` for empty results).

---

## 3. Route and cost calculation explanation

- **Straight-line distance** = haversine between two coordinates (real geometry).
- **Road distance** = straight-line × 1.35 (illustrative proxy, not a surveyed route).
- **Travel time** = road distance ÷ speed (22 km/h ≤35 km, else 55 km/h) + 0.5 h
  transfer buffer per leg. Long intercity legs (road > 250 km) are costed as
  transfers but excluded from the local sightseeing-day time budget.
- **Transport cost**: intercity (≥100 km) `max(50,000, km×170)` rounded up to
  5,000; local `max(5,000, km×1200)` rounded up to 1,000. Not scaled by travellers.
- **Accommodation**: `estimated_accommodation_per_night_mmk` × rooms
  (rooms = ⌈travellers ÷ 2⌉), charged once per night for every day except the last.
- **Food / local transport / other**: per-day averages from the DB estimates × travellers.
- **Entrance fees**: sum of the day's `estimated_entrance_fee_mmk` × travellers.
- Costs come from `src/database.py` seed values whose `cost_estimate_basis` is
  `"Illustrative demo estimate with 50,000 MMK lodging floor; not a verified market price"`.

---

## 4. Sample itinerary test cases (real API output)

| Case | Total (MMK) | Places | Day detail |
| --- | --- | --- | --- |
| Yangon, 3 days × 2/day | 951,000 | 5 | Day1 12 km road / 9 km straight, 5.0 h, 260,500, overnight Mingun Pahtodawgyi · Day2 144 km / 107 km, 7.1 h, 197,500, overnight Pho Win Taung Caves · Day3 return leg (long, costed as transfer), 10.0 h cap, 493,000 |
| Bagan, 2 days × 3/day | 748,500 | 3 | Day1 209 km / 155 km, 8.3 h, 280,500, overnight Shwedagon Pagoda · Day2 return leg, 10.0 h cap, 468,000 |

Travellers scaling (same route, Yangon 3 days): food 56,000 → 112,000 for
2 travellers; transport unchanged; rooms stays 1 (twin-shared); total increases.

---

## 5. Test results

`scripts/phase2_11_itinerary_audit.py` — **67/67 passed** (exit 0).
Covers: 6 starting cities; durations 1/2/3/5/7; generous + tight budgets and
remaining-budget reporting; 3 regions (only in-region destinations); category
filter; interests (echo + boost unit checks); traveller scaling; straight-line
vs road distance and overnight stops; saved-destination include / exclude and
guest behaviour; missing-coordinate and missing-cost scenarios; legacy payloads;
invalid origin → 422.

Regression suites (unchanged behaviour):
- `scripts/audit_itinerary_logic.py` — 9/9 passed
- `scripts/phase2_10_personalization_audit.py` — 38/38 passed
- `scripts/smoke_test_api.py` — passed
- `frontend` `npm run build` — 1630 modules, 0 errors

Report artifacts: `reports/phase2_11_itinerary_audit.json` (checks + samples).

---

## 6. Budget validation results

- **Generous budget** (1.5× baseline): total ≤ cap; `remaining_budget_mmk` equals
  cap − total exactly.
- **Tight budget** (0.4× baseline): the planner reduced the plan to fit
  (total = 369,000 under a 380,400 cap) instead of exceeding it; when no smaller
  plan fits, `budget_unavailable` is set.
- **Daily cost consistency**: for every day, the sum of the six cost components
  equals the day total, and the day totals sum to `estimated_total_mmk`.
- **Missing costs**: when the cost columns are absent, food/accommodation/
  entrance/local/other default to 0 and only the distance-based transport cost
  remains (46,000 MMK in the test), so no invented price is presented.

---

## 7. Known limitations

1. Distances and times are straight-line/road-proxy estimates, not live routes,
   traffic, ferry, flight, or timetable data; seasonal info depends on the
   illustrative `best_season`/`ideal_months` fields.
2. Costs are illustrative DB estimates (50,000 MMK lodging floor), not verified
   market prices; real booking prices are not available in the dataset.
3. Only single-plan `/api/itinerary` is exposed to the web client;
   `generate_itinerary_options` (regional alternatives) remains Streamlit-only.
4. Number of travellers is a Phase 2.11 addition (guests default to 1);
   the older Streamlit UI does not yet expose it.
5. Saved destinations are a soft preference: with a tight budget or an
   unsuitable route they may be omitted (by design) and are reported as omitted.
6. Season filtering reuses `rank_destinations` and can yield an infeasible plan
   when few destinations carry the requested season label.

---

## 8. Changed / added files

- `src/itinerary.py` — travellers scaling, straight-line vs road distance,
  overnight stops, interests + saved-destination soft boost, `feasible` flag.
- `backend/main.py` — `ItineraryRequest` fields, `_optional_session`,
  `/api/itinerary` interests/season/travellers/include_saved/excluded_saved_ids.
- `frontend/src/pages/ItineraryPage.jsx` — new controls and per-day distance /
  overnight / cost-basis display.
- `frontend/src/App.jsx` — pass `token` and `canUseSaved` to `ItineraryPage`.
- `frontend/src/styles.css` — `.itinerary-check`, `.itinerary-day-meta`.
- `scripts/phase2_11_itinerary_audit.py` — new Phase 2.11 audit (67 checks).
- `reports/phase2_11_itinerary_audit.json` — generated audit output.
