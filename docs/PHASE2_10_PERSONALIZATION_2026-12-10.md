# Phase 2.10 — User Personalization & Interaction (2026-12-10)

Local-only development. No deployment, no GitHub push. All results below were produced by running the
scripts in this repository against the real catalogue and the real SQLite event store — nothing is
fabricated or simulated unless explicitly labelled.

---

## 1. Feature report — what was inspected and what changed

### 1.1 Existing functionality found (and reused, not rebuilt)

| Area | Where | Reused? |
| --- | --- | --- |
| User authentication | `backend/main.py` (`admin_users` table, `_require_session`, `_require_user`, register/login) | Yes |
| User DB tables | `admin_users` (accounts), `live_user_events` (interactions) | Yes |
| Like / favourite | `DestinationCard.jsx` buttons + `/api/personalization/event` | Extended (toggle) |
| Saved destinations | Was write-only; **new** read endpoint + Saved page | Added |
| Destination detail pages | `DetailModal.jsx`, `openPlace()` | Yes (records `click` view signal) |
| Search history | `search()` records `search` events for signed-in users | Yes |
| Recommendation APIs | `backend/personalization.py` `personalize_catalogue()` | Extended |
| Frontend interaction components | `DestinationCard.jsx`, `App.jsx` | Extended |

Everything is an **extension** of the existing personalization stack — no parallel/duplicate system was created.

### 1.2 New / improved behaviour

- **Like / Unlike** and **Save / Unsave** are now real toggles (a second click removes the previous state instead of stacking duplicate rows).
- **Not Interested** button added to every card (a `dismiss` negative signal).
- **Saved Destinations page** (`/saved`) lists only the signed-in account's own saved places and lets the user revisit them.
- **Reset personalization** control clears the account's interaction history and returns recommendations to the baseline.
- Liked/saved destinations are **excluded from fresh discovery suggestions** but remain available to revisit on the Saved page.

---

## 2. Database / API changes

### 2.1 Database

No new table was required. The existing `live_user_events` table is reused:

```
live_user_events(event_id PK, user_id TEXT, destination_id TEXT, event_type TEXT,
                 rating REAL, created_at TEXT, is_synthetic INTEGER DEFAULT 0)
```

Behaviour change only: for `like`, `save`, `visited`, `dismiss` the write path now deletes an existing
`(user_id, destination_id, event_type)` row instead of inserting a duplicate. The synthetic demo fixture
(`data/demo/synthetic_user_destination_events.csv`, `is_synthetic=true`) is untouched and still never mixed
into live user leaderboards.

### 2.2 API endpoints

| Method | Endpoint | Status | Notes |
| --- | --- | --- | --- |
| POST | `/api/personalization/event` | Changed | `like`/`save`/`visited`/`dismiss` now toggle; returns `active` flag. Other types unchanged. |
| GET | `/api/personalization/saved` | **New** | Returns only the caller's saved catalogue rows. |
| POST | `/api/personalization/reset` | **New** | Deletes the caller's own interaction history. |
| GET | `/api/personalization/summary` | Unchanged | Per-destination counts for the caller. |
| GET | `/api/personalization/profile` | Unchanged | Raw event-type counts. |
| POST | `/api/personalization/recommendations` | Changed | Now passes `exclude_ids` = the caller's liked/saved ids. |

**Authorization:** every `/api/personalization/*` endpoint depends on `_require_user` (role must be `user`).
The account id is always derived server-side as `"account_" + str(user["id"])` from the validated session
token. The optional `user_id` field in the request body is **ignored** — a client cannot act as another user.
Guests receive `401`; standard users hitting admin endpoints receive `403`.

---

## 3. Recommendation ranking explanation

`personalize_catalogue()` performs **transparent content-profile reranking** (not collaborative filtering / NCF).
Signals and weights:

**Event weights** (`backend/personalization.py`):

| Signal | Weight | Note |
| --- | --- | --- |
| save | 4.0 | strongest explicit preference |
| like | 3.5 | strong explicit preference |
| itinerary_add | 3.0 | strong intent |
| visited | 1.25 | moderate |
| click (view) | 0.35 | weak |
| search | 0.15 | weakest positive |
| rating | (rating−3)×1.5 | signed |
| dismiss | −3.5 | negative |

Likes and saves are therefore stronger preference signals than a simple view (spec §3).

**Final ranking blend** (only applied when the user has history):

```
personal_score = 0.34 · content_similarity      (TF-IDF centroid of the user's positive history)
               + 0.32 · category_region_and_style (township/category/region/style/activity field preferences)
               + 0.16 · location_tier            (§4 priority, see below)
               + 0.10 · direct_interaction
               + 0.08 · baseline_ai              (existing hybrid rank kept as a small stabiliser)
               − 0.18 · negative_content_similarity
               − 0.16 · negative_direct_interaction
```

**Location tiers (spec §4)** — a soft signal, never a permanent restriction:

| Tier | Condition | Boost |
| --- | --- | --- |
| 1 | same township (`town_or_area`) | 1.0 |
| 2 | same state/region | 0.6 |
| 3 | same category in another region | 0.3 |
| 4 | everything else | 0.0 |

Because tiers only add to the score, a highly relevant destination in another region can still outrank a weak
same-township one — users are not locked into one location.

**Interest inference (spec §5):** category, travel-style tags, activity tags, landscape type and attraction
type are learned from liked/saved/visited/rated seeds and blended with the location tiers.

**Behaviour (spec §6):** liked/saved ids are removed from fresh recommendations (`exclude_ids`) but stay on the
Saved page; new users get the unchanged baseline ranking; reset clears the profile.

---

## 4. Test results — multiple accounts

Test assets added/used:

- `scripts/phase2_10_personalization_audit.py` — multi-account audit (primary Phase 2.10 evidence).
- `scripts/smoke_test_api.py` — existing API smoke test (still passes).
- `scripts/audit_personalization_ranking.py` — existing distinct-profile regression (still passes).

Raw result file: `reports/phase2_10_personalization_audit.json`.

### 4.1 Multi-account audit — 38/38 checks passed

Three independent accounts were registered. Account A (known seed: *Yangon Riverside Promenade*,
Yangon / Yangon Region / Nature), Account B (*Soon U Ponya Shin Pagoda*, Sagaing / Sagaing Region /
Religious), Account C (brand-new, no interactions).

| Requirement (§8) | Check | Result |
| --- | --- | --- |
| Unauthorized access | guest like / saved / summary / recommendations → 401; bad token → 401 | PASS |
| Unauthorized access | user token on admin endpoint → 403 | PASS |
| New-user recommendations | seed_count=0, non-empty results, no township prefs | PASS |
| Like / Unlike | first like activates, second deactivates, third reactivates | PASS |
| Like counts | persists as 1, no duplicate rows | PASS |
| Exclusions | liked seed absent from fresh recommendations | PASS |
| Same-township recs | profile learns `yangon`; "same township" reason surfaced | PASS |
| Same-region recs | profile learns `yangon region`; "same region" reason surfaced | PASS |
| Same-town/region share | top-20 local share **0.90** vs catalogue baseline **0.08** | PASS |
| Similar-category fallback (other region) | "similar category in another region" reason surfaced | PASS |
| Interest (account B) | learns `religious`; 80% of top-20 are Religious | PASS |
| Save / Unsave | save activates + appears in Saved list; unsave removes it | PASS |
| Not Interested | dismiss toggles on then off | PASS |
| Cross-account isolation | A and B see only their own data; no leak via headers | PASS |
| Login persistence | interactions survive re-login (`1` destination after re-login) | PASS |
| Preference reset | reset deletes interactions; summary empty; profile seed_count=0 | PASS |

### 4.2 Regression tests (unchanged behaviour)

```
smoke_test_api.py                       -> PASS
audit_personalization_ranking.py        -> PASS (distinct users -> distinct rankings: True)
frontend build (vite build)             -> PASS (1630 modules transformed, 0 errors)
backend py_compile (main, personalization) -> COMPILE_OK
```

---

## 5. Remaining limitations

1. **Not a trained recommender.** Personalization is transparent content-profile reranking (TF-IDF + field
   preferences + location tiers). There is still no trained collaborative-filtering / NCF / BPR model, because
   there is no real interaction dataset and the demo fixture is synthetic.
2. **No offline accuracy metrics for personalization.** Phase 2.9 evaluates query relevance; user-level precision/
   recall would require genuine logged interactions, which do not exist yet.
3. **`dismiss` state is session-visual only.** It is stored and down-weights ranking, but the `summary` endpoint
   does not return it, so the "Hidden" button state resets on page reload.
4. **Location tiers use literal town/region string matches.** Nearby-but-differently-named localities (e.g.
   "Mawlamyine" vs "Mawlamyine area") are not geo-fuzzy-matched; coordinates exist in the catalogue and could be
   used for true proximity in a later phase.
5. **Search signal is coarse.** Only the top results of a signed-in user's search are recorded, weighted weakly; it
   is not a full query-log model.
6. **Session secret is per-process** unless `SMARTDESTINATION_SESSION_SECRET` is set (pre-existing behaviour).

---

## 6. Changed files

- `backend/personalization.py` — toggles, reset, seen/saved helpers, location tiers, `exclude_ids`, profile fields.
- `backend/main.py` — event toggle routing; new `/saved` and `/reset` endpoints; `exclude_ids` wiring.
- `frontend/src/components/DestinationCard.jsx` — "Not Interested" button.
- `frontend/src/App.jsx` — toggle handling, `/saved` route, Saved nav link.
- `frontend/src/pages/SavedPage.jsx` — **new** Saved Destinations page with reset control.
- `frontend/src/styles.css` — styles for the new UI.
- `scripts/phase2_10_personalization_audit.py` — **new** multi-account audit.
- `reports/phase2_10_personalization_audit.json` — audit output.
- `docs/PHASE2_10_PERSONALIZATION_2026-12-10.md` — this report.

---

*Phase 2.11 has not been started. All changes remain local.*
