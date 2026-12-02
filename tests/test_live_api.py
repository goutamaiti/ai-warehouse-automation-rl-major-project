"""Tests for the flag-gated /api/live router."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from backend.api import live as live_api
from backend.main import create_app
from backend.services.live_training import LiveTrainingRun


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("WAREHOUSE_LIVE_TRAINING", "1")

    def tiny(scenario, timesteps):
        # Real training, just small: the API is tested on a genuine run.
        return LiveTrainingRun(scenario, 4_096 if timesteps is None else timesteps, snapshot_every=4_096, live_dir=tmp_path)

    monkeypatch.setattr(live_api, "RUN_FACTORY", tiny)
    monkeypatch.setattr(live_api, "_current", None)
    yield TestClient(create_app())
    if live_api._current is not None:
        live_api._current.stop()
        live_api._current.join(60)


def wait_state(client, states, timeout=300):
    end = time.time() + timeout
    while time.time() < end:
        st = client.get("/api/live/status").json()
        if st["state"] in states:
            return st
        time.sleep(0.3)
    raise AssertionError("run did not reach " + str(states))


def test_router_absent_without_flag(monkeypatch):
    monkeypatch.delenv("WAREHOUSE_LIVE_TRAINING", raising=False)
    assert TestClient(create_app()).get("/api/live/status").status_code == 404


def test_idle_before_any_run(client):
    assert client.get("/api/live/status").json() == {"state": "idle"}
    floors = client.get("/api/live/floors").json()
    assert floors[0]["scenario"] == "default"


def test_second_start_conflicts(client):
    assert client.post("/api/live/start", json={"scenario": "default", "timesteps": 300_000}).status_code == 200
    assert client.post("/api/live/start", json={"scenario": "default"}).status_code == 409


def test_bad_start_requests_rejected(client):
    assert client.post("/api/live/start", json={"scenario": "nope"}).status_code == 404
    assert client.post("/api/live/start", json={"scenario": "default", "timesteps": 0}).status_code == 422
    assert client.get("/api/live/status").json() == {"state": "idle"}


@pytest.mark.parametrize("header", ["cf-connecting-ip", "x-forwarded-for", "forwarded"])
def test_tunnel_requests_refused(client, header):
    h = {header: "1.2.3.4"}
    assert client.post("/api/live/start", json={"scenario": "default"}, headers=h).status_code == 403
    assert client.post("/api/live/stop", headers=h).status_code == 403
    assert client.get("/api/live/status").json() == {"state": "idle"}


def test_history_survives_finish(client):
    assert client.post("/api/live/start", json={"scenario": "default", "timesteps": 8_192}).status_code == 200
    st = wait_state(client, {"finished"})
    assert st["timesteps_done"] >= 8_192
    snaps = client.get("/api/live/snapshots").json()
    assert snaps and snaps[0]["timestep"] == 0
    assert client.get("/api/live/snapshots", params={"since": len(snaps)}).json() == []
    assert client.get("/api/live/curve").json()
    assert client.get("/api/live/exploration/latest").json()["replay"]["frames"]


def test_stop_via_api(client):
    client.post("/api/live/start", json={"scenario": "default", "timesteps": 300_000})
    assert client.post("/api/live/stop").status_code == 200
    assert wait_state(client, {"stopped"}, 120)["state"] == "stopped"


@pytest.mark.parametrize("path", ["/status", "/floors", "/snapshots", "/curve", "/exploration/latest"])
def test_reads_refused_through_tunnel(client, path):
    assert client.get("/api/live" + path, headers={"cf-connecting-ip": "1.2.3.4"}).status_code == 403
