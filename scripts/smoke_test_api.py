"""Minimal API smoke test for CI; does not require trained model artifacts."""
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)

root = client.get("/")
assert root.status_code == 200, root.text
assert root.json().get("docs") == "/docs"

health = client.get("/api/health")
assert health.status_code == 200, health.text
assert "destination_count" in health.json()
print("API smoke test passed: root and health endpoints respond.")
