"""API integration smoke test using the real destination CSV and SQLite import."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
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

print("API integration smoke test passed: health, model-info, recommendations, landmark reranking, Burmese famous-place chat and itinerary.")
