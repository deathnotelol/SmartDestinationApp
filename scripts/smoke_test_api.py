"""API integration smoke test using the real destination CSV and SQLite import."""
import sys
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
import os
ADMIN_PASSWORD = os.environ.setdefault("SMARTDESTINATION_ADMIN_PASSWORD", "ci-admin-password-12345")
from backend.main import app

client = TestClient(app)
root = client.get("/")
assert root.status_code == 200, root.text
assert root.json().get("docs") == "/docs"

health = client.get("/api/health")
assert health.status_code == 200, health.text
assert health.json().get("destination_count", 0) >= 1000, health.json()

model = client.get("/api/model-info")
assert model.status_code == 200, model.text
assert "query_relevance" in model.json()

recommendations = client.post(
    "/api/recommendations",
    json={"query": "Mandalay", "limit": 5},
)
assert recommendations.status_code == 200, recommendations.text
assert recommendations.json().get("scope_policy") == "strict_city_match"
assert isinstance(recommendations.json().get("results"), list)

famous = client.post(
    "/api/recommendations",
    json={"query": "မန္တလေးက နာမည်ကြီးတဲ့နေရာတွေ", "limit": 5},
)
assert famous.status_code == 200, famous.text
famous_rows = famous.json().get("results", [])
assert famous.json().get("scope_policy") == "strict_city_match"
assert any(float(row.get("landmark_priority_bonus") or 0) > 0 for row in famous_rows), famous_rows

chat = client.post("/api/chat", json={"question": "Tell me about Mandalay Hill"})
assert chat.status_code == 200, chat.text
assert chat.json().get("answer")

famous_chat = client.post(
    "/api/chat", json={"question": "မန္တလေးက နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ"}
)
assert famous_chat.status_code == 200, famous_chat.text
assert any(
    name in famous_chat.json().get("answer", "")
    for name in ("Mandalay Hill", "Mahamuni Buddha Temple", "Kuthodaw Pagoda")
), famous_chat.json()

itinerary = client.post(
    "/api/itinerary",
    json={"query": "Mandalay", "origin": "Mandalay", "days": 2},
)
assert itinerary.status_code == 200, itinerary.text
assert "days" in itinerary.json()

# Account roles: guests can browse, but interaction endpoints require a user session.
guest_event = client.post(
    "/api/personalization/event",
    json={"destination_id": "MM001", "event_type": "like"},
)
assert guest_event.status_code == 401, guest_event.text

test_username = "ci_user_" + secrets.token_hex(4)
registered = client.post(
    "/api/auth/register",
    json={"username": test_username, "password": "test-password-123"},
)
assert registered.status_code == 200, registered.text
user_token = registered.json()["token"]
user_headers = {"X-Admin-Token": user_token}

me = client.get("/api/auth/me", headers=user_headers)
assert me.status_code == 200 and me.json()["user"]["role"] == "user", me.text

saved_event = client.post(
    "/api/personalization/event",
    headers=user_headers,
    json={"destination_id": "MM001", "event_type": "like"},
)
assert saved_event.status_code == 200, saved_event.text

summary = client.get("/api/personalization/summary", headers=user_headers)
assert summary.status_code == 200 and summary.json()["destinations"]["MM001"]["like"] == 1, summary.text

personalized = client.post(
    "/api/personalization/recommendations",
    headers=user_headers,
    json={"limit": 5},
)
assert personalized.status_code == 200, personalized.text

forbidden = client.get("/api/admin/verify", headers=user_headers)
assert forbidden.status_code == 403, forbidden.text

admin_login = client.post(
    "/api/admin/login",
    json={"username": "admin", "password": ADMIN_PASSWORD},
)
assert admin_login.status_code == 200, admin_login.text
admin_headers = {"X-Admin-Token": admin_login.json()["token"]}
admin_verify = client.get("/api/admin/verify", headers=admin_headers)
assert admin_verify.status_code == 200, admin_verify.text

print("API integration smoke test passed: health, recommendations, itinerary, guest access, registration, user interactions and role-protected admin access.")
