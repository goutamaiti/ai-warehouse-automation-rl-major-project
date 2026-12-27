"""The HTTP interface the site uses."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app, live


@pytest.fixture
def client():
    live.warehouse = None
    return TestClient(app)


def start(client, **changes):
    body = {"floor": "small", "robots": 3, "people": 1, "first_orders": 4, **changes}
    response = client.post("/api/start", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_start_order_skip_and_stop(client):
    started = start(client)
    assert len(started["frame"]["robots"]) == 3 and started["frame"]["placed"] == 4
    frame = client.post("/api/order", json={"pickup": 2, "station": 1, "product": "tools", "urgent": True}).json()
    assert frame["orders"][-1]["urgent"]
    frame = client.post("/api/skip", json={"minutes": 10}).json()
    assert frame["time"] == 600 and frame["delivered"] > 0
    client.post("/api/stop")
    assert client.get("/api/state").status_code == 409


def test_a_watched_robot_sends_its_scan(client):
    start(client, vision=180)
    look = client.post("/api/watch", json={"robot": 1}).json()["look"]
    assert look["robot"] == 1 and look["vision"] == 180 and len(look["ranges"]) == 180
    assert look["mind"]["doing"] and look["reward"]["trip_total"] == 0
    assert "look" not in client.post("/api/watch", json={"robot": None}).json()


def test_the_simulators_refusals_reach_the_person(client):
    response = client.post("/api/start", json={"floor": "small", "robots": 12})
    assert response.status_code == 400 and "8 charging docks" in response.json()["detail"]
    start(client)
    response = client.post("/api/order", json={"pickup": 999, "station": 0, "product": "books"})
    assert response.status_code == 400


def test_the_recorded_run_matches_what_the_site_reads(client):
    path = Path(__file__).resolve().parents[1] / "data" / "recorded_run.json"
    recorded = json.loads(path.read_text())
    frame = start(client)["frame"]
    assert recorded["robot_keys"] == list(frame["robots"][0])
    assert set(recorded["frames"][0]) == set(frame)
    assert set(recorded["layout"]) == set(client.post("/api/start", json={}).json()["layout"])
