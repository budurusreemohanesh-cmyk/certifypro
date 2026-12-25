"""Integration tests for FastAPI health check endpoint."""

from fastapi.testclient import TestClient
from app.main import app


def test_health_endpoint() -> None:
    """Verify health check endpoint answers without giving away server details."""
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200

    data = response.json()
    assert data == {"status": "ok"}
