"""The live warehouse over HTTP.

    uvicorn backend.main:app

One warehouse runs at a time and everyone who opens the site sees it. It is for
watching and trying things out: measured results come from ``scripts/evaluate.py``.
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from drivers import DRIVERS
from drivers.insight import Watcher
from simulation.robot import MAX_SPEED, SCAN_PERIOD
from simulation.warehouse import Setup, SetupError, Warehouse

#: Browser addresses allowed to call this one, separated by commas. The dev server
#: passes calls on, so this only matters for a published site.
DEFAULT_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"

#: Shortest time between two frames of the stream, in real seconds.
FRAME_S = 0.05
#: Scan periods run before letting another request in, while skipping ahead.
CHUNK = 50


class StartRequest(BaseModel):
    driver: Literal["learned", "classical", "astar"] = "learned"
    floor: Literal["small", "large", "fort_pierce"] = "large"
    robots: int = Field(default=10, ge=1, le=20)
    people: int = Field(default=6, ge=0, le=20)
    vision: Literal[180, 360] = 360
    speed_limit: float = Field(default=MAX_SPEED, ge=0.1, le=MAX_SPEED)
    start_battery: float = Field(default=100, ge=15, le=100)
    first_orders: int = Field(default=0, ge=0, le=100)
    order_every: float = Field(default=0, ge=0, le=3600, description="seconds; 0 for none")
    urgent_share: float = Field(default=0, ge=0, le=1)
    product_mix: Literal["mixed", "light", "heavy"] = "mixed"
    seed: int = Field(default=0, ge=0, le=2**31 - 1)


class OrderRequest(BaseModel):
    pickup: int = Field(ge=0, description="index of the pick point")
    station: int = Field(ge=0, description="index of the packing station")
    product: str
    urgent: bool = False


class RandomOrders(BaseModel):
    count: int = Field(default=1, ge=1, le=50)
    urgent: bool | None = None


class SkipRequest(BaseModel):
    minutes: float = Field(gt=0, le=60)


class WatchRequest(BaseModel):
    robot: int | None = None


class Live:
    """The running warehouse, if any, and which robot the site is looking through."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.warehouse: Warehouse | None = None
        self.watched: Watcher | None = None

    def get(self) -> Warehouse:
        if self.warehouse is None:
            raise HTTPException(409, "No warehouse is running. Start one first.")
        return self.warehouse

    def frame(self) -> dict:
        warehouse = self.get()
        frame = warehouse.frame()
        if self.watched is not None:
            robot = self.watched.robot
            frame["look"] = {**warehouse.look(robot), "mind": self.watched.look(warehouse)}
        return frame


live = Live()
app = FastAPI(title="Warehouse simulation", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("ALLOWED_ORIGINS", DEFAULT_ORIGINS).split(",") if o.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.exception_handler(SetupError)
async def refuse(_, problem: SetupError) -> JSONResponse:
    return JSONResponse({"detail": str(problem)}, status_code=400)


@app.get("/api/health")
def health() -> dict:
    """Also how the site finds a running simulator."""
    return {"status": "ok"}


@app.post("/api/start")
def start(request: StartRequest) -> dict:
    """Start a warehouse, replacing the one that is running."""
    values = request.model_dump()
    driver = DRIVERS[values.pop("driver")]()
    first = values.pop("first_orders")
    warehouse = Warehouse(Setup(**values), driver)
    for _ in range(first):
        warehouse.add_random_order()
    with live.lock:
        live.warehouse, live.watched = warehouse, None
        return {"layout": warehouse.layout(), "frame": live.frame()}


@app.post("/api/stop")
def stop() -> dict:
    with live.lock:
        live.warehouse = None
    return {"running": False}


@app.get("/api/state")
def state() -> dict:
    with live.lock:
        return live.frame()


@app.post("/api/watch")
def watch(request: WatchRequest) -> dict:
    """Send what this robot sees, what drives it and its reward with every frame
    from now on."""
    with live.lock:
        robot = request.robot
        if robot is None or not 0 <= robot < live.get().n:
            live.watched = None
        elif live.watched is None or live.watched.robot != robot:
            live.watched = Watcher(robot)
        return live.frame()


@app.post("/api/order")
def order(request: OrderRequest) -> dict:
    with live.lock:
        live.get().add_order(**request.model_dump())
        return live.frame()


@app.post("/api/orders")
def random_orders(request: RandomOrders) -> dict:
    with live.lock:
        warehouse = live.get()
        for _ in range(request.count):
            warehouse.add_random_order(request.urgent)
        return live.frame()


@app.post("/api/skip")
def skip(request: SkipRequest) -> dict:
    """Run ahead as fast as the computer can, then return the frame."""
    left = round(request.minutes * 60 / SCAN_PERIOD)
    warehouse = live.get()
    while left > 0 and not warehouse.finished:
        with live.lock:
            for _ in range(min(CHUNK, left)):
                warehouse.tick()
        left -= CHUNK
    with live.lock:
        # What happened on the way is history by now, so nothing is replayed.
        warehouse.events.clear()
        return live.frame()


@app.get("/api/stream")
async def stream(speed: float = 1.0) -> StreamingResponse:
    """Frames for as long as someone listens. ``speed`` is warehouse seconds per
    real second. The stream is the warehouse's clock, so closing it pauses it."""
    if not 1 <= speed <= 60:
        raise HTTPException(400, "speed must be between 1 and 60")
    warehouse = live.get()
    period = max(FRAME_S, SCAN_PERIOD / speed)
    ticks = max(1, round(speed * period / SCAN_PERIOD))

    async def frames():
        due = time.monotonic()
        while live.warehouse is warehouse:
            with live.lock:
                for _ in range(ticks):
                    warehouse.tick()
                frame = live.frame()
            yield f"data: {json.dumps(frame)}\n\n"
            if frame["finished"]:
                return
            # Keep to the clock, but never try to make up a long pause.
            due = max(due + ticks * SCAN_PERIOD / speed, time.monotonic() - 0.2)
            await asyncio.sleep(max(0.0, due - time.monotonic()))

    return StreamingResponse(
        frames(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
