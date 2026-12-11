# Phase 2.12 — Full System Integration & Testing

Date: 2026-12-10
Environment: local (Windows, PowerShell 5, repo `.venv`, Python 3.13.2)
Mode: read-only verification. **No application code was changed in this phase** — the only new/changed artifact is the audit script `scripts/phase2_12_integration_audit.py` (plus regenerated reports). All changes remain local.

---

## 1. System architecture audit

| Component | Implementation | Verified |
|---|---|---|
| React frontend | `frontend/` (Vite 6, React) — `App.jsx` routes by `window.location.pathname` to home / `/login` / `/register` / `/itinerary` / `/saved` / `/admin`; `AssistantPage` is a state toggle | yes |
| FastAPI backend | `backend/main.py`, `app = FastAPI(...)`, 27 routes | yes |
| Database | SQLite `database/travel_project.db`; `admin_users`, `live_user_events`, `destinations` tables | yes |
| Authentication | HMAC-signed session tokens (`_session_token`, `_require_session`); roles `user` / `admin` / `superadmin` | yes |
| Authorization | `_require_user` (403 unless `role=="user"`), `_require_admin` (403 unless admin/superadmin), `_optional_session` | yes |
| Destination dataset | `data/myanmar_1000_tourist_destinations_enriched.csv` → **1007** rows, 68 API columns | yes |
| Image assets + manifest | `data/supporting/destination_images.csv` (1007 rows, 264 HTTP URLs) overlaid onto `image_path` at read time; **119** local files under `data/images/`; `/media/images` static mount | yes |
| AI recommendation engine | `src/recommender.py` (TF-IDF + optional autoencoder/semantic) via `rank_destinations` | yes |
| Personalization | `backend/personalization.py` (live events in SQLite, synthetic fixtures kept separate) | yes |
| Itinerary planner | `src/itinerary.py` + `/api/itinerary` | yes |
| Admin features | `AdminPage.jsx` → `/api/admin/*` (destinations CRUD, users, analytics, image upload) | yes |
| Public image upload | **Not present** — upload is admin-only | see findings |

**Real identifier:** the catalogue row id used everywhere is `source_destination_id` (`MMxxx`). `destination_id` is `null` on every row and `id` is the SQLite row id. Confirmed: 872/872 returned rows carry a non-null `source_destination_id`.

---

## 2. End-to-end user journey

Automated in `scripts/phase2_12_integration_audit.py` §2 against the real app.

| Step | Result |
|---|---|
| Open application (`GET /`, `/api/health`) | PASS |
| Register a new account (role forced to `user`) | PASS |
| Log in | PASS |
| Search destinations (strict city scope) | PASS |
| View destination detail + image | PASS |
| Like and save a destination (toggle) | PASS |
| Receive personalized recommendations | PASS |
| Generate an itinerary | PASS |
| Revisit saved information | PASS |
| Log out and log in again (preferences persist) | PASS |

---

## 3. Admin and upload testing

| Check | Result |
|---|---|
| Default admin sign-in (`/api/admin/login`) | PASS (superadmin) |
| Admin verify + list accounts | PASS |
| Account list never returns `password_hash` | PASS |
| Guest blocked from admin endpoints (401) | PASS |
| Standard user blocked from admin endpoints (403) | PASS |
| Tampered token rejected (401) | PASS |
| Guest / standard user blocked from image upload | PASS |
| Admin upload writes file + is served by `/media/images` | PASS |
| Unsupported type rejected (415) | PASS |
| Oversized (>5 MB) image rejected (413) | PASS |
| Public image upload | **Not implemented** |
| Moderation / approval workflow | **Not implemented** |

---

## 4. API, database and validation

- Validation: short password → 422, duplicate username → 409, wrong password → 401, too-short query → 422, `days=0` → 422, unknown origin → 422, invalid event type → 422, too-short chat → 422 — all PASS.
- Errors/missing data: unknown destination id → 404, non-numeric id → 422, unrecognized query handled without error — PASS.
- DB consistency: detail rows match catalogue identifiers — PASS.
- Ownership: a second account cannot see the first account's interactions or saves — PASS.
- Image manifest: HTTP paths overlaid onto the catalogue (255 rows) — PASS.

---

## 5. Security findings

No secrets or real user data are reproduced here.

| # | Severity | Finding | Recommendation |
|---|---|---|---|
| S1 | **HIGH** | `_init_admin_schema()` seeds a fixed **default superadmin credential** (`admin` / `password`) on any fresh database. | Set the first admin password from an environment variable, or force a password change on first login. Never ship a default credential. |
| S2 | **MEDIUM** | `SMARTDESTINATION_SESSION_SECRET` is unset locally, so the HMAC signing secret is regenerated each process start. | Require the env var in production and fail fast if missing; otherwise all sessions break on restart/deploy and behind multiple workers. |
| S3 | LOW | CORS uses a broad Vercel regex (`https://smart-destination*.vercel.app`) with `allow_credentials=True`. | Keep the explicit origin allowlist tight; only allow the wildcard if credentialed requests truly need it. |

Positives verified: salted PBKDF2 password hashing (240k iterations, no plaintext); signed tokens with expiry; server-derived user ids (client-supplied `user_id` is ignored); `backend/.env.example` holds only placeholders; account/analytics endpoints never expose password hashes.

---

## 6. Performance findings

Measured in-process with `SMARTDESTINATION_PROFILE=1` and endpoint timing.

| Call | Time |
|---|---|
| `GET /api/destinations?limit=2000` | 2.8 – 6.4 s |
| `POST /api/recommendations` | 4.8 – 8.4 s |
| `POST /api/personalization/recommendations` | 4.8 – 6.6 s |
| `POST /api/itinerary` | 6.8 – 10.8 s |

Confirmed cause (stage timing):

```
catalogue normalization + text build : 1.7 – 2.1 s   (recomputed every call)
TF-IDF scoring                       : ~2.0 s (cold) / ~0.1 s (warm)
```

- **Confirmed bottleneck:** `build_combined_text` over all ~1007 rows runs on **every** request (twice per call: `catalogue` at `src/recommender.py:962` and `working` at `:1059`), and the TF-IDF vectorizer is re-fit each call. The corpus does not depend on user filters, so it can be cached and only rebuilt after an admin catalogue change.
- **Confirmed duplicate work (frontend):** the home page ranks the entire catalogue on load (`/api/destinations?limit=2000`), and search re-runs ranking again.
- No evidence of duplicate image downloads or expensive per-request model loading beyond the above.

**Not changed:** the shared AI scoring path (`src/recommender.py`) was left untouched on purpose. This is a verification phase and the recommender is used by search, home, personalization **and** itinerary; optimizing it without dedicated performance-benchmark coverage would risk regressions. It is listed as a pre-release item instead.

---

## 7. Frontend findings

- Responsive breakpoints exist at 1100 / 1050 / 900 / 700 / 600 / 520 px covering header, grids, itinerary, admin and analytics layouts — PASS.
- Loading states (`loading-state`), empty states (`empty-note`, `analytics-empty`, `assistant-empty`), and error notices (`notice`) are present on home, saved, assistant and admin pages — PASS.
- Image failure handling: `DestinationCard` advances to the next image and falls back to a placeholder on `onError` — PASS.
- Form validation: `AuthPage` uses `required` + `minLength`; `ItineraryPage` and admin forms bound numeric/select inputs; backend re-validates all of it — PASS.
- `npm run build`: **1630 modules transformed, 0 errors** (~32 s) — PASS.

---

## 8. Regression testing

| Suite | Result |
|---|---|
| `scripts/phase2_12_integration_audit.py` (new) | **74 / 74 passed** (3 informational) |
| `scripts/smoke_test_api.py` | passed |
| `scripts/audit_itinerary_logic.py` | 9 / 9 (totals 571,500 / 562,000 / 546,500 / 595,500 / 573,500 — unchanged) |
| `scripts/phase2_10_personalization_audit.py` | 38 / 38 |
| `scripts/phase2_11_itinerary_audit.py` | 67 / 67 |
| `npm run build` (frontend) | 0 errors |

No failures were hidden; two earlier audit FAILs were incorrect test assumptions in the new script (profile mode string and `.env.example` placeholder detection) and were corrected — not application defects.

Report artifacts: `reports/phase2_12_integration_audit.json`.

---

## 9. Known limitations

1. No public/anonymous image upload; no moderation or approval workflow (image upload is admin-only and immediately live).
2. `/api/health` reports 1007 raw rows while `/api/destinations` returns 872 rows (recommender deduplicates identical destination names), so the UI can show two different totals.
3. An unrecognized city query (e.g. a typo) falls back to the whole catalogue but still labels `scope_policy="strict_city_match"`.
4. Recommendation, personalization and itinerary all re-rank the full catalogue per request (see §6).
5. The `admin`/`password` default credential ships with the schema (§5 S1).
6. The session secret is per-process when the env var is unset (§5 S2).
7. Generated itineraries are not persisted — there is no save/revisit store for a produced itinerary (consistent with the Phase 2.11 note).
8. Verification is API/logic/static-CSS based; no live browser rendering was performed.

---

## 10. Final list — must fix before release

1. **Remove the default `admin`/`password` credential** and require a real initial admin secret (S1).
2. **Require `SMARTDESTINATION_SESSION_SECRET`** in production and fail fast when missing (S2).
3. **Fix the catalogue/health count mismatch** so the UI shows a single consistent total (§9.2).
4. Decide on the scope-label behaviour for unrecognized city queries (§9.3).
5. If public upload or moderation is in scope, implement it with a pending/approve state; otherwise confirm it is out of scope.
6. Cache the catalogue corpus / TF-IDF matrix to cut per-request recommendation latency (§6).

Nice-to-have (not blocking): tighten the CORS preview-domain regex (S3).

---

## Changed files this phase

- `scripts/phase2_12_integration_audit.py` (new)
- `reports/phase2_12_integration_audit.json` (new)
- `docs/PHASE2_12_INTEGRATION_2026-12-10.md` (this report)

No files under `src/`, `backend/` or `frontend/` were modified. No deploy, no push.
