"""Focused admin authentication regression audit.

Covers the demo admin login contract:

* correct credentials issue a token,
* wrong credentials are rejected,
* the token survives a simulated backend restart (separate interpreter),
* admin-only APIs stay protected for guests and standard users,
* a standard user cannot use the admin login endpoint,
* the admin token is accepted for a protected image upload,
* the frontend persists the token for refresh and clears it on sign-out.

The restart check runs two child Python processes. Both read the same
git-ignored local secret file, which is exactly what happens when uvicorn is
restarted between requests during a demo.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

import os
os.environ.setdefault("ALLOW_LOCAL_IMAGE_UPLOADS", "1")  # dev-only: no GitHub storage here
os.environ.setdefault("SMARTDESTINATION_SESSION_SECRET", "audit-session-secret-for-restart-check")
ADMIN_PASSWORD = os.environ.setdefault("SMARTDESTINATION_ADMIN_PASSWORD", "ci-admin-password-12345")
from backend.main import app
from src.database import IMAGES_DIR

client = TestClient(app)
failures: list[str] = []


def check(name: str, condition: bool, detail: object = "") -> None:
    status = "PASS" if condition else "FAIL"
    print(f"{status} | {name}" + (f" | {detail}" if detail != "" else ""))
    if not condition:
        failures.append(name)


def decode_payload(token: str) -> dict:
    payload = token.split(".", 1)[0]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))


# --------------------------------------------------------------------------- #
# 1. Login
# --------------------------------------------------------------------------- #
print("=== 1. Admin login ===")
wrong = client.post("/api/admin/login", json={"username": "admin", "password": "wrong-password"})
check("wrong password is rejected", wrong.status_code == 401, wrong.status_code)

missing = client.post("/api/admin/login", json={"username": "admin", "password": ""})
check("empty password is rejected", missing.status_code == 401, missing.status_code)

login = client.post("/api/admin/login", json={"username": "admin", "password": ADMIN_PASSWORD})
check("correct credentials log the admin in", login.status_code == 200, login.status_code)
body = login.json() if login.status_code == 200 else {}
token = body.get("token", "")
check("login returns an admin role", body.get("user", {}).get("role") in {"admin", "superadmin"},
      body.get("user", {}).get("role"))
check("login returns a signed token", bool(token) and "." in token, token[:12] + "…" if token else "")

if token:
    payload = decode_payload(token)
    remaining = int(payload.get("exp", 0)) - int(time.time())
    check("admin token lasts at least 6 days", remaining > 6 * 24 * 60 * 60, f"{remaining // 86400} days")

headers = {"X-Admin-Token": token}

# --------------------------------------------------------------------------- #
# 2. Session verification / protected APIs
# --------------------------------------------------------------------------- #
print("\n=== 2. Session verification and protected APIs ===")
verify = client.get("/api/admin/verify", headers=headers)
check("admin verify accepts the token", verify.status_code == 200, verify.status_code)
check("verify reports an admin account",
      verify.json().get("user", {}).get("role") in {"admin", "superadmin"},
      verify.json().get("user", {}).get("role"))

users = client.get("/api/admin/users", headers=headers)
check("protected admin users API works", users.status_code == 200, users.status_code)

analytics = client.get("/api/admin/interaction-analytics", headers=headers)
check("protected admin analytics API works", analytics.status_code == 200, analytics.status_code)

me = client.get("/api/auth/me", headers=headers)
check("admin token also resolves through /api/auth/me", me.status_code == 200, me.status_code)

# --------------------------------------------------------------------------- #
# 3. Guest / standard-user protection
# --------------------------------------------------------------------------- #
print("\n=== 3. Guest and standard-user protection ===")
check("guest cannot verify as admin",
      client.get("/api/admin/verify").status_code == 401)
check("guest cannot list admin users",
      client.get("/api/admin/users").status_code == 401)

suffix = str(int(time.time() * 1000))
username = f"audit_user_{suffix}"
password = "audit-password-123"
registered = client.post("/api/auth/register", json={"username": username, "password": password})
check("standard user registration still works", registered.status_code == 200, registered.status_code)
user_token = registered.json().get("token", "")
user_headers = {"X-Admin-Token": user_token}
check("standard user token works for its own account",
      client.get("/api/auth/me", headers=user_headers).status_code == 200)
user_remaining = int(decode_payload(user_token).get("exp", 0)) - int(time.time())
check("standard user token keeps the 8-hour lifetime",
      8 * 3600 - 120 < user_remaining <= 8 * 3600,
      f"{user_remaining // 60} minutes")
check("standard user cannot verify as admin",
      client.get("/api/admin/verify", headers=user_headers).status_code == 403)
check("standard user cannot list admin users",
      client.get("/api/admin/users", headers=user_headers).status_code == 403)
user_admin_login = client.post("/api/admin/login", json={"username": username, "password": password})
check("standard user is rejected at the admin login endpoint",
      user_admin_login.status_code == 403, user_admin_login.status_code)

# --------------------------------------------------------------------------- #
# 4. Restart persistence (separate interpreters)
# --------------------------------------------------------------------------- #
print("\n=== 4. Backend restart persistence ===")
login_code = """
import sys
sys.path.insert(0, r'{root}')
from fastapi.testclient import TestClient
from backend.main import app
response = TestClient(app).post('/api/admin/login', json={{'username': 'admin', 'password': '{ADMIN_PASSWORD}'}})
print(response.json().get('token', '') if response.status_code == 200 else '')
""".format(root=str(ROOT), ADMIN_PASSWORD=ADMIN_PASSWORD)
verify_code = """
import sys
sys.path.insert(0, r'{root}')
from fastapi.testclient import TestClient
from backend.main import app
token = sys.argv[1]
response = TestClient(app).get('/api/admin/verify', headers={{'X-Admin-Token': token}})
print(response.status_code)
print(response.json().get('user', {{}}).get('role', '') if response.status_code == 200 else '')
""".format(root=str(ROOT), ADMIN_PASSWORD=ADMIN_PASSWORD)
env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
first = subprocess.run([sys.executable, "-c", login_code], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=120)
restart_token = first.stdout.strip().splitlines()[-1] if first.stdout.strip() else ""
check("child process can log the admin in", bool(restart_token), first.stderr.strip()[-200:])
if restart_token:
    second = subprocess.run([sys.executable, "-c", verify_code, restart_token], cwd=ROOT, env=env,
                            capture_output=True, text=True, timeout=120)
    lines = [line.strip() for line in second.stdout.strip().splitlines() if line.strip()]
    status = lines[0] if lines else "0"
    role = lines[1] if len(lines) > 1 else ""
    check("token survives a fresh interpreter / backend restart", status == "200", status)
    check("restarted backend still sees the admin role", role in {"admin", "superadmin"}, role)

# --------------------------------------------------------------------------- #
# 5. Admin image upload still protected and functional
# --------------------------------------------------------------------------- #
print("\n=== 5. Admin image upload ===")
import io
from PIL import Image
_buf = io.BytesIO()
Image.new("RGB", (8, 8), (30, 120, 200)).save(_buf, "PNG")  # a valid PNG (corrupt files are rejected)
png_bytes = _buf.getvalue()
guest_upload = client.post("/api/admin/images", files={"files": ("guest.png", png_bytes, "image/png")})
check("guest cannot upload admin images", guest_upload.status_code in (401, 422), guest_upload.status_code)
user_upload = client.post("/api/admin/images", headers=user_headers,
                          files={"files": ("user.png", png_bytes, "image/png")})
check("standard user cannot upload admin images", user_upload.status_code == 403, user_upload.status_code)

upload = client.post("/api/admin/images", headers=headers,
                     files={"files": ("audit_admin_auth.png", png_bytes, "image/png")})
check("admin image upload works", upload.status_code == 200, upload.status_code)
if upload.status_code == 200:
    saved_name = upload.json()["images"][0]["name"]
    saved_path = Path(IMAGES_DIR) / saved_name
    check("uploaded image is stored on disk", saved_path.exists(), saved_name)
    saved_path.unlink(missing_ok=True)

# --------------------------------------------------------------------------- #
# 6. Frontend persistence / logout source checks
# --------------------------------------------------------------------------- #
print("\n=== 6. Frontend persistence checks ===")
admin_page = (ROOT / "frontend" / "src" / "pages" / "AdminPage.jsx").read_text(encoding="utf-8")
auth_page = (ROOT / "frontend" / "src" / "pages" / "AuthPage.jsx").read_text(encoding="utf-8")
check("admin page reads a persisted token on refresh",
      'localStorage.getItem("sd_auth_token")' in admin_page)
check("admin page persists the token after verify",
      'localStorage.setItem("sd_auth_token"' in admin_page)
check("login page persists the token after sign-in",
      'localStorage.setItem("sd_auth_token"' in auth_page)
check("sign-out clears localStorage auth token",
      'localStorage.removeItem("sd_auth_token")' in admin_page)
check("sign-out clears localStorage auth user",
      'localStorage.removeItem("sd_auth_user")' in admin_page)
check("sign-out clears sessionStorage admin token",
      'sessionStorage.removeItem("sd_admin_token")' in admin_page)
check("no password is written to browser storage",
      'localStorage.setItem("password"' not in admin_page
      and 'localStorage.setItem("sd_password"' not in admin_page)

# --------------------------------------------------------------------------- #
# Summary
# --------------------------------------------------------------------------- #
print("\n=== Summary ===")
if failures:
    print(f"FAILED checks: {len(failures)}")
    for failure in failures:
        print(f"  - {failure}")
    raise SystemExit(1)
print("All admin authentication checks passed.")
raise SystemExit(0)
