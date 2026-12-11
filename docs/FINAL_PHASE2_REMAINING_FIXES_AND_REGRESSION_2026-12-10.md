# Final Phase 2 Remaining Fixes and Regression — 2026-12-10

Status: **complete for the requested scope; awaiting approval.**
No commits, pushes, Vercel deploys or Railway deploys were performed.
The working directory is not a Git repository, so no commit hashes or diffs are
available; changes are file-level only.

## 1. Scope completed

| Task | Result |
| --- | --- |
| 1. Tighten CORS | **DONE** — broad Vercel regex removed; exact allowlist kept |
| 2. Cache shared catalogue/TF-IDF data safely | **DONE** — content-addressed catalogue cache + alias/translation cache, invalidated on admin catalogue changes |
| 3A. Fix destination-count mismatch | **DONE** — health now separates raw records from unique public destinations; UI shows the public count |
| 3B. Fix unknown-city fallback labeling | **DONE** — `strict_city_match` only when a city/area is recognised; otherwise `open_catalogue` with a note |
| 3C. Document image-upload permissions/moderation | **DONE** — `docs/IMAGE_UPLOAD_STORAGE.md` rewritten for current admin-only, 5 MB behavior |
| 4. Full Phase 2.10–2.12 regression | **DONE** — all required suites pass |
| 5. Final report | **DONE** — this document |

## 2. Changes by task

### Task 1 — CORS

`backend/main.py`

- Removed `allow_origin_regex=r"https://smart-destination[a-z0-9-]*\.vercel\.app"`.
- Kept the exact production origin `https://smart-destination-app.vercel.app`,
  `http://localhost:5173`, `http://127.0.0.1:5173`, and optional
  `SMARTDESTINATION_CORS_ORIGINS` entries.
- Kept `allow_credentials=True`, `allow_methods=["*"]`, `allow_headers=["*"]`.

Verified preflight behavior:

| Origin | Expected | Observed |
| --- | --- | --- |
| `https://smart-destination-app.vercel.app` | allowed | `200`, ACAO echoed, credentials `true` |
| `http://localhost:5173` | allowed | `200`, ACAO echoed, credentials `true` |
| `http://127.0.0.1:5173` | allowed | `200`, ACAO echoed, credentials `true` |
| `https://smart-destination-preview-123.vercel.app` | rejected | `400`, no ACAO |
| `https://smart-destination-evil.vercel.app` | rejected | `400`, no ACAO |
| `https://evil-vercel-app.vercel.app` | rejected | `400`, no ACAO |
| `https://example.com` | rejected | `400`, no ACAO |

`/api/health` and recommendation behavior were not otherwise affected by CORS.

### Task 2 — Safe catalogue / TF-IDF caching

`src/recommender.py`

- Added `_combined_text_from_normalized()` so text is built from a frame that is
  already normalized.
- Added `prepare_catalogue()`: a content-addressed `OrderedDict` cache
  (max 8 entries) keyed by `_frame_fingerprint()` of the input frame. A changed
  destination, category, region or any other column produces a new key, so
  stale rows cannot be served.
- `rank_destinations()` now calls `prepare_catalogue()` once and no longer
  rebuilds the corpus a second time.
- Added `clear_recommendation_caches()` to drop the prepared catalogue,
  TF-IDF index and optional semantic corpus cache.
- Added `count_unique_public_destinations()` for the count work in Task 3A.

`src/language_mapping.py`

- Added `_query_replacements()` and `clear_language_mapping_caches()`. The
  previous `normalize_query_to_english()` resolved every alias with a separate
  database lookup on every call (about 1,000 lookups, 1.24–1.38 s). The
  replacement list is now built once per DB/language and reused.
- The replacement list and ordering are byte-for-byte identical to the previous
  algorithm (verified below).

`backend/main.py`

- Admin destination create/update/delete now call both
  `clear_recommendation_caches()` and `clear_language_mapping_caches()`.

Important boundary: **only shared catalogue/index data is cached.** User-specific
personalization, ranking, event history and recommendations are still computed
per request. No global recommendation cache was added.

### Task 3A — Destination-count consistency

Root cause confirmed: the database has **1,007 rows**, but
`_destination_diversity_key()` collapses **136** generated
`* Shwezigon Pagoda` township-template rows into one public destination family.
That removes **135** duplicates, leaving **872** unique public destinations.

Changes:

- `/api/health` keeps `destination_count = 1007` (raw database records) and adds
  `unique_destination_count = 872` plus an explanatory `destination_count_note`.
- `/api/destinations` returns `count`, `total_records = 1007` and
  `unique_destination_count = 872`.
- `frontend/src/App.jsx` now labels the catalogue with the unique public count
  (falling back to the loaded catalogue length) instead of the raw record count.

Observed:

| Endpoint | Value |
| --- | --- |
| `GET /api/health` → `destination_count` | `1007` |
| `GET /api/health` → `unique_destination_count` | `872` |
| `GET /api/destinations?limit=2000` → `count` / listed rows | `872` |
| `GET /api/destinations?limit=2000` → `total_records` | `1007` |
| `GET /api/destinations?limit=2000` → `unique_destination_count` | `872` |

The UI filter-row label and the grid total now agree at 872.

### Task 3B — Unknown-city fallback and scope labeling

`src/ai_assistant.py`

- Moved city/area aliases into shared `AREA_SCOPE_RULES` and region-scope
  phrases into `REGION_SCOPE_PHRASES`.
- `_filter_recommendation_candidates()` now uses those shared rules.
- Added `detect_city_scope()`: returns a city label only when a hard city scope
  applies; an explicit state/region request is not narrowed to its capital.

`backend/main.py`

- `/api/recommendations` now returns:
  - `strict_city_match` + `scope_area` when a known city/area was recognised;
  - `open_catalogue` + `scope_note` when no city/area was recognised;
  - the same rule for an empty scoped result.
- `/api/itinerary` now reports `strict_city_match` only for a recognised city,
  `open_catalogue` for an unrecognised query, and `all_catalogue` when no query
  is supplied.

Observed:

| Query | `scope_policy` | `scope_area` |
| --- | --- | --- |
| `Mandalay` | `strict_city_match` | `Mandalay` |
| `မန္တလေးက နာမည်ကြီးတဲ့နေရာတွေ` | `strict_city_match` | `Mandalay` |
| `Bagan` | `strict_city_match` | `Bagan` |
| `Zzzznowhereville` | `open_catalogue` | `null` |
| `Beautiful nature places` | `open_catalogue` | `null` |
| `Mandalay Region` | `open_catalogue` | `null` |

Free-form searches still return ranked results; they are no longer mislabeled as
a strict city match.

### Task 3C — Image upload documentation

`docs/IMAGE_UPLOAD_STORAGE.md` now documents the actual current behavior:

- Admin-only `POST /api/admin/images`; no public upload route.
- JPEG/PNG/WEBP only; each file under 5 MB (the old 8 MB note was removed).
- Local save under `data/images/`; optional GitHub commit when configured.
- No moderation/approval/quarantine state; uploaded images are live immediately.
- Public upload and new moderation workflows remain explicitly out of scope.

## 3. Files changed

| File | Change |
| --- | --- |
| `backend/main.py` | CORS allowlist, health/catalogue counts, scope labels, cache invalidation hooks |
| `src/recommender.py` | Prepared-catalogue cache, single corpus build, unique-count helper, cache clear hook |
| `src/ai_assistant.py` | Shared city/area rules and `detect_city_scope()` |
| `src/language_mapping.py` | Cached alias/translation replacement list |
| `frontend/src/App.jsx` | Catalogue label uses the unique public count |
| `docs/IMAGE_UPLOAD_STORAGE.md` | Current admin-only/5 MB/no-moderation documentation |
| `scripts/phase2_12_integration_audit.py` | Informational finding conditions updated (pass/fail checks unchanged; still 74) |

The audit-script edits only make four already-informational findings reflect the
new state:

- CORS finding fires only if `allow_origin_regex` is still present.
- Count-mismatch finding fires only if `unique_destination_count` still does not
  match the catalogue.
- Unknown-query finding fires only if the response is still
  `strict_city_match`.
- Performance finding text now states that the TF-IDF index and prepared
  catalogue are cached, while per-request full-catalogue scoring remains.

No PASS/FAIL assertion was removed or weakened.

## 4. Performance before/after

Measured in this session on the same machine. “Before” values were captured on
the pre-change code; “after” values are from a fresh process.

| Operation | Before | After |
| --- | --- | --- |
| `normalize_query_to_english()` | 1.24–1.38 s per call | 0.077 s warm; 1.76 s one-time cold build |
| `POST /api/recommendations` (`Mandalay`, `Bagan`, unknown) | 1.96–2.11 s | 0.32–0.44 s warm; 1.83 s first-ever cold call |
| `GET /api/destinations?limit=2000` | 0.98–1.52 s | 1.12 s first call; 0.44–0.52 s subsequent |
| `GET /api/health` | 0.09–0.15 s | 0.11–0.14 s |

The first recommendation after process start is still slower because the alias
replacement list is built once. Subsequent requests reuse it. This cold cost was
not moved into a startup hook because that would add work to deployments that
never receive a search request.

## 5. Regression results

Legend: **PASS** = suite completed with all assertions passing; **FAIL** = at
least one assertion failed; **SKIPPED** = intentionally not run; **NOT TESTED** =
not exercised in this phase.

| Check | Result | Evidence |
| --- | --- | --- |
| CORS preflight (7 origins) | **PASS** | allowed origins echo ACAO + credentials; all disallowed origins return `400` with no ACAO |
| Language-mapping differential | **PASS** | 1,090 replacement entries identical; 1,049 samples, 0 mismatches |
| Phase 2.10 personalization | **PASS** | 38/38 checks passed |
| Phase 2.11 itinerary | **PASS** | 67/67 checks passed |
| Phase 2.12 integration | **PASS** | 74 passed, 0 failed, 5 informational |
| Itinerary logic audit | **PASS** | 9/9 checks passed |
| Personalization ranking audit | **PASS** | distinct user rankings; audit PASS |
| City search audit | **PASS** | 10/10 checks passed |
| API smoke test | **PASS** | all smoke assertions passed |
| Cache invalidation on admin CRUD | **PASS** | 1007/872 → create 1008/873 → rename visible → delete back to 1007/872 |
| Frontend Vite build | **PASS** | 1,630 modules transformed; production bundle written to `frontend/dist` |
| Phase 2.9 query battery (extra, non-gating) | **PASS (exit 0)** | 37 queries, 7 `thin_result` flags; suite does not fail on thin results |
| Production Vercel/Railway deploy | **NOT TESTED** | out of scope; no deploy performed |
| Real Vercel preview-origin CORS | **NOT TESTED** | only local preflight tests were run |
| Multi-worker cache sharing / restart behavior | **NOT TESTED** | single-process TestClient runs only |
| Concurrent load / stress testing | **NOT TESTED** | not part of this phase |
| Browser interaction of the updated count label | **NOT TESTED** | only the production build and source review were performed |

Failures: **none.**

Phase 2.12 informational findings after the fixes:

1. **HIGH — Authentication:** the console is seeded with the fixed
   `admin/password` superadmin account. Pre-existing; changing credentials was
   explicitly out of scope.
2. **MEDIUM — Feature gap:** public image upload and moderation/approval do not
   exist. Intentionally out of scope; now documented as admin-only.
3. **MEDIUM — Reliability/Security:** `SMARTDESTINATION_SESSION_SECRET` is unset
   locally, so the HMAC secret is regenerated per process. Pre-existing and
   explicitly out of scope.
4. **LOW — Performance:** the home page still ranks the full catalogue on every
   load. The TF-IDF index and prepared catalogue are now cached, but per-request
   cosine scoring and diversity selection remain.

The Phase 2.12 `INFO` notes now include the exact CORS allowlist and the current
endpoint timings; all measured calls were under 2 s.

## 6. Known limitations remaining

- Fixed default admin credential (`admin/password`).
- Per-process session secret when `SMARTDESTINATION_SESSION_SECRET` is unset.
- No public image upload and no moderation/approval workflow (documented,
  intentionally out of scope).
- Full-catalogue ranking still runs on each home-page load (LOW performance
  finding); a short-lived ranking cache invalidated by admin changes would be the
  next optimization.
- The earlier bilingual home-page search overhaul request was **not** part of
  this remaining-fixes phase and was not started. It should be handled as a
  separate task.

## 7. Final status

All requested Phase 2 remaining fixes are implemented and the required
Phase 2.10–2.12 regression is green:

- Phase 2.10: **38/38 PASS**
- Phase 2.11: **67/67 PASS**
- Phase 2.12: **74/74 PASS, 0 FAIL**
- Itinerary logic: **9/9 PASS**
- Smoke test: **PASS**
- City search: **10/10 PASS**
- Frontend build: **PASS**

Stopping after this report for approval.
