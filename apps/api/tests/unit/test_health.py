"""Liveness is framework-only and must not depend on the database."""

from fastapi.testclient import TestClient

from ehospital.main import app

client = TestClient(app)


def test_live_endpoint_reports_ok() -> None:
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
