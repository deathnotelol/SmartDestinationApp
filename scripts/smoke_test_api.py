"""Minimal API smoke test for CI; does not require trained model artifacts."""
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
assert "destination_count" in health.json()
model = client.get("/api/model-info")
assert model.status_code == 200, model.text
assert "query_relevance" in model.json()
print("API smoke test passed: root, health and model-info endpoints respond.")
