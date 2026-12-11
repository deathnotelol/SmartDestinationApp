# Local Run & Fix — Phase Report

**Project:** SmartDestinationApp (Myanmar tourist destination recommender)
**Date:** 2026-12-10
**Phase:** Local run & fix (run the stack locally, run relevant tests, fix only what the current state broke)
**Scope:** Verify the backend, React frontend and Streamlit app run locally; run the existing tests/audits; resolve the two "incomplete/broken" items identified in the inspection (stale image-coverage report; unverified admin path). No application feature was added, removed or redesigned.

---

## 1. What was inspected

- Run path: [backend/main.py](file:///c:/Users/sawna/OneDrive/Desktop/SmartDestinationApp/backend/main.py), [backend/requirements.txt](file:///c:/Users/sawna/OneDrive/Desktop/SmartDestinationApp/backend/requirements.txt), [requirements.txt](file:///c:/Users/sawna/OneDrive/Desktop/SmartDestinationApp/requirements.txt), [frontend/package.json](file:///c:/Users/sawna/OneDrive/Desktop/SmartDestinationApp/frontend/package.json), [frontend/vite.config.js](file:///c:/Users/sawna/OneDrive/Desktop/SmartDestinationApp/frontend/vite.config.js).
- Tests/audits: [scripts/smoke_test_api.py](file:///c:/Users/sawna/OneDrive/Desktop/SmartDestinationApp/scripts/smoke_test_api.py), [scripts/audit_city_search.py](file:///c:/Users/sawna/OneDrive/Desktop/SmartDestinationApp/scripts/audit_city_search.py), [scripts/audit_database.py](file:///c:/Users/sawna/OneDrive/Desktop/SmartDestinationApp/scripts/audit_database.py), [scripts/audit_destination_image_coverage.py](file:///c:/Users/sawna/OneDrive/Desktop/SmartDestinationApp/scripts/audit_destination_image_coverage.py).
- Data/DB: `database/travel_project.db` (`destinations` = 1,007 rows, internal `id` range 3–12009, `source_destination_id` = `MMxxx`).
- Read path overlay: [src/database.py](file:///c:/Users/sawna/OneDrive/Desktop/SmartDestinationApp/src/database.py#L445-L513) (image manifest overlaid at read time — no DB re-import needed).

**Completed / already working:** catalogue + DB import, TF-IDF + autoencoder-embedding hybrid recommender, strict city scope, FastAPI backend, React (Vite) frontend, Streamlit app, admin user management, personalization events.

**Incomplete / stale / unverified at inspection:**
1. `reports/destination_image_coverage.json` was **stale** (said 241 with image / 23.93%; reality is 264 / 26.22%).
2. `admin_users` table was absent from the DB — needed to confirm the admin path actually works locally.

---

## 2. Changes made

| File | Change |
|---|---|
| [reports/destination_image_coverage.json](file:///c:/Users/sawna/OneDrive/Desktop/SmartDestinationApp/reports/destination_image_coverage.json) | **Regenerated** from current data — now reports `264` with image / `743` missing / `26.22%` (was `241` / `766` / `23.93%`). |
| [reports/destination_image_missing.csv](file:///c:/Users/sawna/OneDrive/Desktop/SmartDestinationApp/reports/destination_image_missing.csv) | **Regenerated** by the same audit script. |
| `.venv/` (repo root) | **Created** — local virtualenv (gitignored) to install/run the stack. |
| `frontend/node_modules/`, `frontend/dist/` | **Created** by `npm install` / `npm run build` (gitignored). |
| `database/travel_project.db` | The smoke test created the runtime tables `admin_users` and `live_user_events` and one throwaway `ci_user_*` account; that test account and its event rows were then removed. The seeded `admin` account was kept. |

**No application source code was changed.** No feature was added or removed.

**Note on the environment:** global `pip install` is blocked by the local sandbox (`C:\Users\...\AppData\Roaming\Python` is restricted), so a repo-local `.venv` was created instead — consistent with the "keep development local" rule. Packages installed into it: `backend/requirements.txt` + `httpx` (for `TestClient`) + `streamlit` + `folium` + `streamlit-folium` + `requests`.

---

## 3. Test results (all run locally)

| Check | Command | Result |
|---|---|---|
| API integration smoke test | `.\.venv\Scripts\python.exe scripts\smoke_test_api.py` | **PASS** — health, EN + Myanmar recommendations, chat, itinerary, guest 401, registration, personalization events, role-protected admin access |
| City-scope audit | `scripts\audit_city_search.py` | **PASS 10/10** |
| Database schema audit | `scripts\audit_database.py` | **PASS** (exit 0, read-only report) |
| Image coverage audit | `scripts\audit_destination_image_coverage.py` | **PASS** — 264 with image / 743 missing / 26.22% |
| Backend live server | `uvicorn backend.main:app` on :8000 | `/api/health` → `ok`, `destination_count=1007`; `/api/recommendations` ("Bagan famous temples") → `scope_policy=strict_city_match`, `TF-IDF + Pilot Landmark Prior`; `/api/destinations/3` → Shwedagon Pagoda |
| Frontend build | `npm run build` (in `frontend/`) | **PASS** — `✓ built in 18.43s` (dist generated) |
| Frontend dev server | `npm run dev` on :5173 | index → 200; `/api/health` proxied to backend → `ok`, `1007` |
| Streamlit app | `streamlit run app.py` on :8501 | `/_stcore/health` → `ok`; `/` → 200 |

Only non-fatal output observed: a `StarletteDeprecationWarning` from FastAPI's `TestClient` about `httpx` (upstream notice; does not affect results).

---

## 4. Fixes

- **Stale coverage report** → regenerated (item 1 above). This was a reporting artifact only; no data was altered.
- **Admin path** → confirmed working, not a bug. `admin_users` (and `live_user_events`) are created lazily at runtime by the backend; the smoke test logged in as the seeded `admin` account and passed `/api/admin/verify` and `/api/admin/login`. The transient test account created by the test run was removed afterwards.

No other defects were caused by the current state; the stack runs end-to-end without code changes.

---

## 5. Remaining limitations

1. **`torch` and `sentence-transformers` are not installed locally.** The PyTorch autoencoder *training* path and the optional multilingual SentenceTransformer search therefore were **not exercised** here. The committed artifacts (`models/destination_autoencoder.pth`, `data/processed/destination_embeddings.npy`, `semantic_destination_embeddings.npz`) exist, and `/api/model-info` reports `autoencoder_artifacts_available=True` / `destination_embeddings_available=True`; the TF-IDF + embedding path used at runtime works. This is an environment gap, not a code failure.
2. **The local DB is gitignored** (`*.db`). `admin_users` / `live_user_events` only exist in the local DB; a fresh clone creates the default `admin` account on first admin/auth call.
3. **Pre-existing data issues remain open** (reported in prior phases, deliberately not touched): wrong images for `MM057` (Syracuse, Italy) and `MM103` (New Delhi Secretariat); `22` image rows without attribution (coverage audit: 264 with image but only 242 with complete attribution); `MM379` is an accurate but ~1880s Public-Domain photograph.
4. **The folder is not a git repository** — it cannot be pushed to GitHub yet.
5. Running the smoke test against the shared local DB creates a throwaway account; it was cleaned up here, but the test is written for a fresh CI database.

---

## 6. How to run locally

```powershell
# Backend
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000

# Frontend (second terminal)
cd frontend; npm run dev      # http://localhost:5173

# Streamlit (third terminal)
.\.venv\Scripts\python.exe -m streamlit run app.py   # http://localhost:8501
```

The React dev server proxies `/api` and `/media` to the backend on `127.0.0.1:8000` (see `frontend/vite.config.js`).

---

## 7. Next steps (await approval — not started)

1. **Safe-to-push repo prep** — `git init`, review `.gitignore`, scan for secrets/large binaries/DB files, verify README accuracy (item 4).
2. **Image data cleanup** — fix `MM057` / `MM103`, add attribution for the 22 unattributed rows (item 3).
3. Optional: install `torch` + `sentence-transformers` into the local venv to exercise the model-rebuild and semantic-search paths (item 1).
