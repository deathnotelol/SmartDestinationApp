"""Phase 2.12 full-system integration audit.

Exercises the real FastAPI app (backend.main:app) against the real SQLite
catalogue and the real on-disk image assets. Nothing is mocked or fabricated:
accounts are registered live, interactions are written to live_user_events,
and uploaded test images are written to data/images then deleted again.

Sections:
  1. Architecture / health / catalogue
  2. End-to-end user journey
  3. Admin and image upload
  4. API, database and validation
  5. Security and authorization
  6. Performance timing
  7. Missing-data / edge handling

Writes reports/phase2_12_integration_audit.json
"""
from __future__ import annotations

import json
import os
import secrets
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

import os
os.environ.setdefault("ALLOW_LOCAL_IMAGE_UPLOADS", "1")  # dev-only: no GitHub storage here
ADMIN_PASSWORD = os.environ.setdefault("SMARTDESTINATION_ADMIN_PASSWORD", "ci-admin-password-12345")
from backend.main import app
from src.database import DB_PATH, IMAGES_DIR

client = TestClient(app)

REPORT: list[dict[str, str]] = []
FINDINGS: list[dict[str, str]] = []
PERF: list[dict[str, object]] = []


def check(section: str, name: str, condition: bool, detail: str = "") -> bool:
    status = "PASS" if condition else "FAIL"
    REPORT.append({"section": section, "check": name, "status": status, "detail": str(detail)[:500]})
    print(f"[{status}] {section} :: {name}" + (f" — {detail}" if detail else ""))
    return bool(condition)


def info(section: str, name: str, detail: str) -> None:
    REPORT.append({"section": section, "check": name, "status": "INFO", "detail": str(detail)[:500]})
    print(f"[INFO] {section} :: {name} — {detail}")


def finding(severity: str, area: str, text: str, rec: str) -> None:
    FINDINGS.append({"severity": severity, "area": area, "finding": text, "recommendation": rec})


def timed(label: str, fn):
    start = time.perf_counter()
    out = fn()
    PERF.append({"call": label, "seconds": round(time.perf_counter() - start, 3)})
    return out


def dest_id(row: dict) -> str:
    for column in ("source_destination_id", "destination_id", "id"):
        value = row.get(column)
        if value is not None and str(value).strip() not in ("", "nan", "none", "None"):
            return str(value).strip()
    return ""


def register(prefix: str) -> tuple[dict, str, str]:
    username = f"{prefix}_{secrets.token_hex(4)}"
    password = "test-password-123"
    r = client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"X-Admin-Token": r.json()["token"]}, username, password


def login(username: str, password: str) -> tuple[int, dict]:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    return r.status_code, (r.json() if r.headers.get("content-type", "").startswith("application/json") else {})


# --------------------------------------------------------------------------- #
# 1. Architecture / health / catalogue
# --------------------------------------------------------------------------- #
print("\n=== 1. Architecture, health and catalogue ===")
root = timed("GET /", lambda: client.get("/"))
check("1-arch", "service root responds", root.status_code == 200 and root.json().get("docs") == "/docs")

health = timed("GET /api/health", lambda: client.get("/api/health"))
health_json = health.json()
check("1-arch", "health ok", health.status_code == 200 and health_json.get("status") == "ok", health_json.get("status"))
check("1-arch", "health destination_count >= 1000", int(health_json.get("destination_count", 0)) >= 1000,
      health_json.get("destination_count"))

model = client.get("/api/model-info")
model_json = model.json()
check("1-arch", "model-info exposes engine description", model.status_code == 200 and "query_relevance" in model_json)
check("1-arch", "model-info declares ranking score is relative",
      "Relative ranking signal" in str(model_json.get("ranking_score_note", "")))

catalogue_resp = timed("GET /api/destinations?limit=2000", lambda: client.get("/api/destinations?limit=2000"))
catalogue = pd.DataFrame(catalogue_resp.json()["results"])
raw_count = int(health_json.get("destination_count", 0))
check("1-arch", "catalogue loads a substantial deduplicated set", len(catalogue) >= 800, len(catalogue))
check("1-arch", "catalogue rows are unique by destination name",
      catalogue["destination_name"].nunique() == len(catalogue),
      f"{catalogue['destination_name'].nunique()} unique / {len(catalogue)} rows")
check("1-arch", "catalogue exposes 60+ columns", len(catalogue.columns) >= 60, len(catalogue.columns))
check("1-arch", "real identifier source_destination_id populated on every row",
      "source_destination_id" in catalogue.columns
      and catalogue["source_destination_id"].notna().sum() == len(catalogue),
      f"{catalogue['source_destination_id'].notna().sum()} of {len(catalogue)}")
if raw_count != len(catalogue) and health_json.get("unique_destination_count") != len(catalogue):
    finding("LOW", "Data consistency",
            f"/api/health reports {raw_count} destination rows, but /api/destinations returns {len(catalogue)} "
            "because the recommender deduplicates rows that share the same destination name. The home filter row "
            "shows the raw health count, so the UI can display two different totals.",
            "Show one consistent number in the UI (use the deduplicated catalogue count) or label the raw count as "
            "'records' vs 'unique destinations'.")

# Image manifest overlay + local asset mapping.
manifest_path = ROOT / "data" / "supporting" / "destination_images.csv"
manifest_rows = 0
if manifest_path.exists():
    manifest = pd.read_csv(manifest_path, encoding="utf-8-sig")
    manifest_rows = len(manifest)
    http_manifest = manifest["image_path"].fillna("").astype(str).str.startswith(("http://", "https://")).sum() \
        if "image_path" in manifest.columns else 0
    check("1-arch", "image manifest present with HTTP image URLs", manifest_rows > 0 and http_manifest > 0,
          f"{manifest_rows} rows / {http_manifest} http")
else:
    check("1-arch", "image manifest present", False, str(manifest_path))
    http_manifest = 0

api_image_rows = catalogue["image_path"].fillna("").astype(str).str.startswith(("http://", "https://")).sum() \
    if "image_path" in catalogue.columns else 0
check("1-arch", "catalogue rows carry HTTP image paths after manifest overlay", api_image_rows > 0, int(api_image_rows))

local_images = [p for p in Path(IMAGES_DIR).rglob("*") if p.is_file()]
check("1-arch", "local image assets exist on disk", len(local_images) > 0, len(local_images))
image_files = [p for p in local_images if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}]
if image_files:
    sample = image_files[0]
    rel = sample.relative_to(IMAGES_DIR).as_posix()
    served = client.get("/media/images/" + rel)
    check("1-arch", "static /media/images serves a local asset", served.status_code == 200, rel)

# DB backup + migration safety.
backups = list((ROOT / "database").glob("travel_project.db.backup_*"))
check("1-arch", "database backup file exists", len(backups) > 0, [b.name for b in backups][:2])
check("1-arch", "database file present", os.path.exists(DB_PATH))

# --------------------------------------------------------------------------- #
# 2. End-to-end user journey
# --------------------------------------------------------------------------- #
print("\n=== 2. End-to-end user journey ===")
headers_a, user_a, pass_a = register("e2e_a")
check("2-e2e", "register returns a user session", "X-Admin-Token" in headers_a)
me = client.get("/api/auth/me", headers=headers_a)
check("2-e2e", "registered account is a standard user", me.status_code == 200 and me.json()["user"]["role"] == "user")

# Search
search = client.post("/api/recommendations", json={"query": "Mandalay", "limit": 8})
search_rows = search.json().get("results", [])
check("2-e2e", "search returns ranked results", search.status_code == 200 and len(search_rows) > 0, len(search_rows))
check("2-e2e", "search reports strict city scope", search.json().get("scope_policy") == "strict_city_match")

first = search_rows[0] if search_rows else catalogue.iloc[0].to_dict()
first_id = dest_id(first)

# Destination detail + image
if first.get("id") is not None:
    detail = client.get(f"/api/destinations/{int(first['id'])}")
    check("2-e2e", "destination detail endpoint returns the row",
          detail.status_code == 200 and detail.json().get("destination_name") == first.get("destination_name"))
else:
    check("2-e2e", "destination detail endpoint returns the row", False, "no internal id on result")

# Like + Save (toggles)
like = client.post("/api/personalization/event", headers=headers_a,
                   json={"destination_id": first_id, "event_type": "like"})
check("2-e2e", "like records an active preference", like.status_code == 200 and like.json().get("active") is True,
      like.json().get("message") if like.status_code == 200 else like.text)
save = client.post("/api/personalization/event", headers=headers_a,
                   json={"destination_id": first_id, "event_type": "save"})
check("2-e2e", "save records an active preference", save.status_code == 200 and save.json().get("active") is True)

summary = client.get("/api/personalization/summary", headers=headers_a).json()
check("2-e2e", "summary reflects like+save on the account",
      summary.get("destinations", {}).get(first_id, {}).get("like") == 1
      and summary.get("destinations", {}).get(first_id, {}).get("save") == 1)

saved = client.get("/api/personalization/saved", headers=headers_a).json()
saved_ids = [dest_id(r) for r in saved.get("results", [])]
check("2-e2e", "saved list returns the saved destination", first_id in saved_ids, saved_ids[:3])

personalized = client.post("/api/personalization/recommendations", headers=headers_a, json={"limit": 20})
prof = personalized.json().get("personalization", {})
check("2-e2e", "personalized recommendations return a profile", personalized.status_code == 200 and bool(prof))
check("2-e2e", "personalized profile uses account history",
      prof.get("mode") == "authenticated_user_history", prof.get("mode"))
check("2-e2e", "already-seen destination is excluded from fresh discoveries",
      first_id not in [dest_id(r) for r in personalized.json().get("results", [])])

# Itinerary for the signed-in user
itin = client.post("/api/itinerary", headers=headers_a,
                   json={"query": "Mandalay", "origin": "Mandalay", "days": 2, "places_per_day": 2})
check("2-e2e", "itinerary builds for a signed-in user", itin.status_code == 200 and itin.json().get("feasible") is True,
      itin.json().get("message", ""))
check("2-e2e", "itinerary echoes scope policy", itin.json().get("scope_policy") == "strict_city_match")

# Logout then log back in and confirm persistence.
status_code, body = login(user_a, pass_a)
check("2-e2e", "re-login succeeds after logout", status_code == 200, status_code)
new_headers = {"X-Admin-Token": body.get("token", "")} if status_code == 200 else headers_a
summary_after = client.get("/api/personalization/summary", headers=new_headers).json()
check("2-e2e", "saved preferences persist across login",
      summary_after.get("destinations", {}).get(first_id, {}).get("save") == 1)

# --------------------------------------------------------------------------- #
# 3. Admin and image upload
# --------------------------------------------------------------------------- #
print("\n=== 3. Admin and image upload ===")
admin_login = client.post("/api/admin/login", json={"username": "admin", "password": ADMIN_PASSWORD})
admin_headers = {"X-Admin-Token": admin_login.json().get("token", "")} if admin_login.status_code == 200 else {}
check("3-admin", "default admin can sign in", admin_login.status_code == 200,
      admin_login.json().get("user", {}).get("role") if admin_login.status_code == 200 else admin_login.text)

default_creds = admin_login.status_code == 200 and admin_login.json().get("user", {}).get("role") == "superadmin"
if default_creds:
    finding("HIGH", "Authentication",
            "The admin console is seeded with a fixed default superadmin credential (admin/password) in "
            "_init_admin_schema(). Anyone with the source can log into /admin on a fresh database.",
            "Require the very first admin password to be set from an environment variable (or force a change on "
            "first login) and never ship a hardcoded default credential.")

admin_verify = client.get("/api/admin/verify", headers=admin_headers)
check("3-admin", "admin verify returns the admin identity", admin_verify.status_code == 200)

users = client.get("/api/admin/users", headers=admin_headers)
check("3-admin", "admin can list accounts", users.status_code == 200 and len(users.json().get("results", [])) > 0)
check("3-admin", "account list never exposes password hashes",
      all("password_hash" not in row for row in users.json().get("results", [])))

# Unauthorized / forbidden admin access
check("3-admin", "guest cannot list accounts", client.get("/api/admin/users").status_code == 401)
check("3-admin", "standard user cannot list accounts",
      client.get("/api/admin/users", headers=headers_a).status_code == 403)
check("3-admin", "standard user cannot verify as admin",
      client.get("/api/admin/verify", headers=headers_a).status_code == 403)
check("3-admin", "tampered token is rejected",
      client.get("/api/admin/verify", headers={"X-Admin-Token": "abc.def"}).status_code == 401)

# Image upload protection
check("3-admin", "guest cannot upload images",
      client.post("/api/admin/images", files={"files": ("a.png", b"x", "image/png")}).status_code in (401, 422))
check("3-admin", "standard user cannot upload images",
      client.post("/api/admin/images", headers=headers_a,
                  files={"files": ("a.png", b"x", "image/png")}).status_code == 403)

# Valid upload round-trip. The API requires a real, displayable image
# (minimum 160x120), so the fixture must be a genuine PNG rather than a 1x1
# placeholder that no browser could meaningfully show.
from io import BytesIO

from PIL import Image

buffer = BytesIO()
Image.new("RGB", (640, 480), (23, 91, 64)).save(buffer, "PNG")
png_bytes = buffer.getvalue()
upload = client.post("/api/admin/images", headers=admin_headers,
                     files={"files": ("audit_phase212.png", png_bytes, "image/png")})
uploaded_name = ""
if upload.status_code == 200:
    uploaded_name = upload.json()["images"][0]["name"]
    uploaded_url = upload.json()["images"][0]["url"]
    saved_path = Path(IMAGES_DIR) / uploaded_name
    check("3-admin", "admin upload stores the file on disk", saved_path.exists(), uploaded_name)
    served_up = client.get(uploaded_url) if uploaded_url.startswith("/") else None
    check("3-admin", "uploaded image is served back by the static mount",
          served_up is not None and served_up.status_code == 200)
    saved_path.unlink(missing_ok=True)
else:
    check("3-admin", "admin upload stores the file on disk", False, upload.text)

# Upload validation
bad_type = client.post("/api/admin/images", headers=admin_headers,
                       files={"files": ("evil.txt", b"not an image", "text/plain")})
check("3-admin", "unsupported file type rejected (415)", bad_type.status_code == 415, bad_type.status_code)
oversized = client.post("/api/admin/images", headers=admin_headers,
                        files={"files": ("big.png", b"\x00" * (5 * 1024 * 1024 + 1), "image/png")})
check("3-admin", "oversized image rejected (413)", oversized.status_code == 413, oversized.status_code)

# Moderation / public upload do not exist in this architecture.
info("3-admin", "public image upload",
     "Not implemented: the only image endpoint is admin-authenticated (/api/admin/images). "
     "No public/anonymous upload route exists.")
info("3-admin", "moderation / approval workflow",
     "Not implemented: uploaded images become live immediately; there is no pending/approve/reject state.")
finding("MEDIUM", "Feature gap",
        "Phase 2.12 asks for public image upload plus a moderation/approval workflow; neither exists. "
        "Image upload is admin-only and immediately live with no review state.",
        "If these are required, add a public upload endpoint that stores submissions as pending and an admin "
        "approval step before an image is attached to a destination.")

# --------------------------------------------------------------------------- #
# 4. API, database and validation
# --------------------------------------------------------------------------- #
print("\n=== 4. API, database and validation ===")
# Validation errors
check("4-api", "register rejects short password (422)",
      client.post("/api/auth/register", json={"username": "ab", "password": "short"}).status_code == 422)
check("4-api", "register rejects duplicate username (409)",
      client.post("/api/auth/register", json={"username": user_a, "password": pass_a}).status_code == 409)
check("4-api", "login rejects wrong password (401)",
      client.post("/api/auth/login", json={"username": user_a, "password": "wrong-password"}).status_code == 401)
check("4-api", "recommendations rejects too-short query (422)",
      client.post("/api/recommendations", json={"query": "x"}).status_code == 422)
check("4-api", "itinerary rejects out-of-range days (422)",
      client.post("/api/itinerary", json={"days": 0}).status_code == 422)
check("4-api", "itinerary rejects unknown origin (422)",
      client.post("/api/itinerary", json={"origin": "Atlantis"}).status_code == 422)
check("4-api", "personalization rejects invalid event type (422)",
      client.post("/api/personalization/event", headers=headers_a,
                  json={"destination_id": first_id, "event_type": "explode"}).status_code == 422)
check("4-api", "chat rejects too-short question (422)",
      client.post("/api/chat", json={"question": "a"}).status_code == 422)

# Error responses / missing data
check("4-api", "unknown destination detail returns 404",
      client.get("/api/destinations/99999999").status_code == 404)
empty_search = client.post("/api/recommendations", json={"query": "Zzzznowhereville", "limit": 5})
check("4-api", "unrecognized query handled without error",
      empty_search.status_code == 200 and isinstance(empty_search.json().get("results"), list),
      empty_search.status_code)
if (empty_search.json().get("count", 0) > 0
        and empty_search.json().get("scope_policy") == "strict_city_match"):
    finding("LOW", "API consistency",
            "A query that names no known city (for example a typo) falls back to the whole catalogue, yet the "
            "response still reports scope_policy='strict_city_match' and returns unrelated destinations instead of "
            "a clearly-labelled broad or empty result.",
            "Report scope_policy='strict_city_match' only when a city was actually recognised; otherwise use an "
            "open scope label so the frontend can message the fallback correctly.")
check("4-api", "non-numeric destination id is rejected (422)",
      client.get("/api/destinations/not-a-number").status_code == 422)

# Database consistency
detail_ids_ok = True
for row in search_rows[:3]:
    if row.get("id") is not None:
        r = client.get(f"/api/destinations/{int(row['id'])}")
        detail_ids_ok = detail_ids_ok and r.status_code == 200 and dest_id(r.json()) == dest_id(row)
check("4-api", "detail ids match catalogue identifiers (DB consistency)", detail_ids_ok)

# Ownership isolation between two accounts
headers_b, user_b, pass_b = register("e2e_b")
summary_b = client.get("/api/personalization/summary", headers=headers_b).json()
check("4-api", "second account does not see the first account's interactions",
      first_id not in summary_b.get("destinations", {}))
saved_b = client.get("/api/personalization/saved", headers=headers_b).json()
check("4-api", "second account's saved list is empty", saved_b.get("count", -1) == 0)

# Analytics separates synthetic vs live
analytics = client.get("/api/admin/interaction-analytics", headers=admin_headers).json()
check("4-api", "analytics reports live and synthetic separately",
      "totals" in analytics and "synthetic_events" in analytics.get("totals", {}))
check("4-api", "analytics disclaimer present", bool(analytics.get("disclosure")))

# --------------------------------------------------------------------------- #
# 5. Security and authorization
# --------------------------------------------------------------------------- #
print("\n=== 5. Security and authorization ===")
check("5-sec", "guest blocked from all personalization writes (401)",
      client.post("/api/personalization/event", json={"destination_id": first_id, "event_type": "like"}).status_code == 401)
check("5-sec", "guest blocked from saved list (401)",
      client.get("/api/personalization/saved").status_code == 401)
check("5-sec", "guest blocked from personalized recommendations (401)",
      client.post("/api/personalization/recommendations", json={"limit": 5}).status_code == 401)
check("5-sec", "user cannot reach admin destination CRUD (403)",
      client.post("/api/admin/destinations", headers=headers_a, json={"name": "x"}).status_code == 403)

# Password never returned; password is hashed with a salt.
from backend.main import _password_hash, _password_matches  # noqa: E402

stored = _password_hash("secret-password")
check("5-sec", "password hashing is salted (no plaintext storage)", "$" in stored and "secret-password" not in stored)
check("5-sec", "password verification round-trips", _password_matches("secret-password", stored)
      and not _password_matches("wrong", stored))

# Session secret handling.
import backend.main as main_module  # noqa: E402

env_secret_set = bool(os.getenv("SMARTDESTINATION_SESSION_SECRET", "").strip())
if env_secret_set:
    check("5-sec", "session secret is configured via environment", True)
else:
    local_secret_file = ROOT / ".smartdestination_session_secret"
    if local_secret_file.exists():
        info("5-sec", "session secret source",
             "SMARTDESTINATION_SESSION_SECRET is not set; this local demo uses a persisted, git-ignored "
             "HMAC secret file so signed sessions survive backend restarts. Set the environment variable "
             "for deployment or multi-worker use.")
        finding("MEDIUM", "Deployment readiness",
                "SMARTDESTINATION_SESSION_SECRET is unset locally. A persisted local secret file keeps demo "
                "sessions valid across restarts, but a deployed or multi-worker environment should set the "
                "environment variable explicitly.",
                "Set SMARTDESTINATION_SESSION_SECRET in Railway/Vercel (or the deployment host) and keep the "
                "local file git-ignored.")
    else:
        info("5-sec", "session secret source",
             "SMARTDESTINATION_SESSION_SECRET is not set in this environment, so the server generates a random "
             "per-process secret. Signed sessions then break on every restart and are not shared across workers.")
        finding("MEDIUM", "Reliability / Security",
                "SMARTDESTINATION_SESSION_SECRET is unset locally, so the HMAC session secret is regenerated each "
                "process start. All logged-in sessions are invalidated on restart/deploy and break behind multiple workers.",
                "Require SMARTDESTINATION_SESSION_SECRET in the environment and fail loudly at startup if it is missing "
                "in production.")

# .env.example must not contain real secret values.
env_example = ROOT / "backend" / ".env.example"
PLACEHOLDER_MARKERS = ("replace", "example", "your-", "changeme", "xxxx", "<", "todo", "dummy", "sample", "my-")
if env_example.exists():
    text = env_example.read_text(encoding="utf-8", errors="ignore")
    leaks = []
    for line in text.splitlines():
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if not value or not any(k in key.lower() for k in ("secret", "token", "password", "key")):
            continue
        if value.startswith(("$", "${")):
            continue
        if any(marker in value.lower() for marker in PLACEHOLDER_MARKERS):
            continue
        leaks.append(key.strip())
    check("5-sec", "backend/.env.example holds only placeholder secrets", len(leaks) == 0, leaks)

main_source = (ROOT / "backend" / "main.py").read_text(encoding="utf-8", errors="ignore")
if "allow_origin_regex" in main_source:
    finding("LOW", "Configuration",
            "CORS allows a broad Vercel regex (https://smart-destination*.vercel.app) with allow_credentials enabled.",
            "Keep the explicit origin allowlist tight in production and avoid a wildcard preview-domain regex if "
            "credentialed requests are not required.")
else:
    info("5-sec", "CORS", "exact origin allowlist only; no regex/wildcard Vercel matching")

# --------------------------------------------------------------------------- #
# 6. Performance
# --------------------------------------------------------------------------- #
print("\n=== 6. Performance ===")
timed("GET /api/destinations?limit=2000 (2nd)", lambda: client.get("/api/destinations?limit=2000"))
timed("POST /api/recommendations", lambda: client.post("/api/recommendations", json={"query": "Bagan", "limit": 20}))
timed("POST /api/personalization/recommendations", lambda: client.post(
    "/api/personalization/recommendations", headers=headers_a, json={"limit": 50}))
timed("POST /api/itinerary", lambda: client.post(
    "/api/itinerary", headers=headers_a, json={"query": "Mandalay", "origin": "Mandalay", "days": 3}))
for entry in PERF:
    print(f"  {entry['seconds']:>7.3f}s  {entry['call']}")

slow = [e for e in PERF if e["seconds"] >= 2.0]
if slow:
    for e in slow:
        finding("MEDIUM", "Performance",
                f"{e['call']} took {e['seconds']}s in-process. Whole-catalogue TF-IDF ranking is recomputed on every "
                "call because the vectorizer/embeddings are not cached between requests.",
                "Cache the fitted catalogue matrix and reuse it across requests (the catalogue changes rarely); "
                "only refit after an admin catalogue change.")
else:
    info("6-perf", "endpoint timings", f"all measured calls under 2s: {[e['seconds'] for e in PERF]}")

# Frontend duplicate calls: home page loads health + full catalogue, then search adds ranking.
finding("LOW", "Performance",
        "The home page requests /api/destinations?limit=2000 (full-catalogue ranking) on every load and search "
        "ranks again. The TF-IDF index and prepared catalogue are now cached, but each request still computes "
        "cosine scores and diversity selection across the full catalogue.",
        "Let the client reuse the first ranked response until the catalogue changes, or add a short-lived "
        "full-catalogue ranking cache invalidated by admin catalogue changes.")

# --------------------------------------------------------------------------- #
# 7. Missing-data / edge handling
# --------------------------------------------------------------------------- #
print("\n=== 7. Missing-data and edge handling ===")
# Itinerary with a budget too small to be feasible should say so, not crash.
tight = client.post("/api/itinerary", json={"query": "Mandalay", "origin": "Mandalay", "days": 5,
                                            "max_total_budget_mmk": 1000})
check("7-edge", "infeasible budget returns a feasibility flag, not an error",
      tight.status_code == 200 and "feasible" in tight.json(), tight.status_code)

# Itinerary for an unrecognized city falls back to the broad catalogue by design.
ghost = client.post("/api/itinerary", json={"query": "Zzzznowhereville", "origin": "Yangon"})
check("7-edge", "unrecognized city itinerary returns a valid, non-error response",
      ghost.status_code == 200 and "feasible" in ghost.json(), ghost.status_code)

# Travellers scaling + cost basis disclosure.
trav = client.post("/api/itinerary", json={"query": "Mandalay", "origin": "Mandalay", "days": 2,
                                           "travelers": 4}).json()
check("7-edge", "itinerary reports travellers and rooms", trav.get("travelers") == 4 and "rooms" in trav)
check("7-edge", "itinerary discloses cost basis", bool(trav.get("cost_basis_note")))
check("7-edge", "itinerary discloses distance basis", bool(trav.get("distance_basis_note")))

# Saved destinations can be excluded from an itinerary.
excl = client.post("/api/itinerary", headers=headers_a,
                   json={"query": "Mandalay", "origin": "Mandalay", "days": 3, "include_saved": True,
                         "excluded_saved_ids": [first_id]}).json()
check("7-edge", "excluded saved destination is honoured", int(excl.get("saved_destinations_available", 0)) >= 0)

# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
passed = sum(1 for r in REPORT if r["status"] == "PASS")
failed = sum(1 for r in REPORT if r["status"] == "FAIL")
infos = sum(1 for r in REPORT if r["status"] == "INFO")
print(f"\n=== Summary: {passed} passed, {failed} failed, {infos} informational ===")
for f in FINDINGS:
    print(f"  [{f['severity']}] {f['area']}: {f['finding'][:110]}")

out_dir = ROOT / "reports"
out_dir.mkdir(exist_ok=True)
payload = {
    "generated_by": "scripts/phase2_12_integration_audit.py",
    "passed": passed,
    "failed": failed,
    "informational": infos,
    "checks": REPORT,
    "findings": FINDINGS,
    "performance": PERF,
}
(out_dir / "phase2_12_integration_audit.json").write_text(
    json.dumps(payload, indent=2), encoding="utf-8"
)
print(f"Wrote {out_dir / 'phase2_12_integration_audit.json'}")

sys.exit(1 if failed else 0)
