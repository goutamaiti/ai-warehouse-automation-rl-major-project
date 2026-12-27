"""Tests for the application shell; the floor itself is in test_fleet_api.py."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import create_app

client = TestClient(create_app())


def test_health_answers_without_a_running_floor():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_only_the_site_may_call_the_api_from_a_browser():
    allowed = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    refused = client.get("/api/health", headers={"Origin": "https://example.com"})
    assert "access-control-allow-origin" not in refused.headers
