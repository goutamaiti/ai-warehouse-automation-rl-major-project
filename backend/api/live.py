"""Live training routes, local only.

Registered by ``create_app`` only when ``WAREHOUSE_LIVE_TRAINING=1``. Start and
stop also refuse any request that arrived through a proxy or tunnel (it
carries a forwarding header), so training can never be started from the
public site even if the flag is on while the Cloudflare tunnel runs.
"""

from __future__ import annotations

import threading
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.services.live_training import LiveTrainingRun, live_floors
from backend.services.simulation_service import InvalidInputError, ServiceError


FORWARDING_HEADERS = ("cf-connecting-ip", "x-forwarded-for", "forwarded")

#: Builds a run; tests swap it for a tiny one.
RUN_FACTORY = LiveTrainingRun
_current: LiveTrainingRun | None = None
_start_lock = threading.Lock()


class StartRequest(BaseModel):
    scenario: str
    timesteps: int | None = Field(default=None)


def _local_only(request: Request) -> None:
    if any(h in request.headers for h in FORWARDING_HEADERS):
        raise HTTPException(status_code=403, detail="live training can only be controlled on this computer")


# Every route, reads included, is local only: through the tunnel the page
# should not even appear, let alone expose a run's data.
router = APIRouter(prefix="/api/live", tags=["live training"], dependencies=[Depends(_local_only)])


@router.get("/floors")
def floors() -> list[dict[str, Any]]:
    return live_floors()


@router.post("/start")
def start(body: StartRequest) -> dict[str, Any]:
    global _current
    with _start_lock:
        if _current is not None and _current.status()["state"] == "running":
            raise HTTPException(status_code=409, detail="a training run is already running")
        try:
            run = RUN_FACTORY(body.scenario, body.timesteps)
        except InvalidInputError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ServiceError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        run.start()
        _current = run
        return run.status()


@router.post("/stop")
def stop() -> dict[str, Any]:
    if _current is None:
        return {"state": "idle"}
    _current.stop()
    return _current.status()


@router.get("/status")
def status() -> dict[str, Any]:
    return {"state": "idle"} if _current is None else _current.status()


@router.get("/snapshots")
def snapshots(since: int = 0) -> list[dict[str, Any]]:
    return [] if _current is None else _current.snapshots(max(since, 0))


@router.get("/curve")
def curve(since: int = 0) -> list[dict[str, Any]]:
    return [] if _current is None else _current.curve(max(since, 0))


@router.get("/exploration/latest")
def exploration_latest() -> dict[str, Any] | None:
    return None if _current is None else _current.latest_clip()
