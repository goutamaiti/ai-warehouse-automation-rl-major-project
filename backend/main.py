"""The live warehouse over HTTP.

    uvicorn backend.main:app

One warehouse runs at a time and everyone who opens the site sees it. It is for
watching and trying things out: measured results come from ``scripts/evaluate.py``.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from drivers import DRIVERS
from drivers.insight import Watcher
from simulation import designs, picture
from simulation.floors import get_floor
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
    floor: str = Field(default="large", max_length=40)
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


class GenerateRequest(BaseModel):
    style: str
    size: Literal["small", "medium", "large"] = "medium"
    seed: int = Field(default=0, ge=0, le=2**31 - 1)


class DesignRequest(BaseModel):
    drawing: str = Field(max_length=20_000)
    name: str = Field(default="floor", max_length=60)


class TestRequest(BaseModel):
    floor: str = Field(max_length=40)
    seeds: int = Field(default=10, ge=2, le=10)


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


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "data" / "results" / "floors"
#: Largest picture or drawing that can be sent, in bytes.
MAX_UPLOAD = 15_000_000


class FloorTest:
    """The measured test of one floor, run by scripts/floors.py in its own process
    so that the live warehouse keeps running."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.process: subprocess.Popen | None = None
        self.state = {"floor": None, "running": False, "done": 0, "total": 0, "error": None}

    def start(self, floor: str, seeds: int) -> None:
        with self.lock:
            if self.state["running"]:
                raise HTTPException(409, "A test is already running. Wait for it, or stop it.")
            # One core is left for the live warehouse and the browser.
            workers = max(1, (os.cpu_count() or 2) - 1)
            self.process = subprocess.Popen(
                [sys.executable, "-m", "scripts.floors", "test", floor, "--json",
                 "--seeds", str(seeds), "--workers", str(workers)],
                cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                env={**os.environ, "NUMBA_NUM_THREADS": "1"},
            )
            self.state = {"floor": floor, "running": True, "done": 0, "total": 0, "error": None}
            threading.Thread(target=self._follow, args=(self.process, self.state), daemon=True).start()

    @staticmethod
    def _follow(process: subprocess.Popen, state: dict) -> None:
        last = ""
        for line in process.stdout:
            if line.startswith("{"):
                state.update(json.loads(line))
            elif line.strip():
                last = line.strip()
        if process.wait() != 0 and state["error"] is None:
            state["error"] = f"The test did not finish. {last}"
        state["running"] = False

    def stop(self) -> None:
        with self.lock:
            if self.state["running"]:
                self.state["error"] = "The test was stopped."
                # It stops, with its own workers, when its input closes. It also does if
                # the server goes away.
                self.process.stdin.close()


live = Live()
floor_test = FloorTest()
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


@app.exception_handler(designs.DesignError)
async def refuse_design(_, problem: designs.DesignError) -> JSONResponse:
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


# ---------------------------------------------------------------------- new floors
@app.get("/api/floors")
def floors() -> dict:
    """The saved designs with their test results, and what new ones can be made of."""
    out = []
    for name in designs.saved():
        if (drawing := designs.load(name)) is None:
            continue
        rows = drawing.split()
        result = RESULTS / f"{name}.json"
        out.append({
            "id": name, "width": len(rows[0]), "height": len(rows), "robots": min(20, drawing.count("D")),
            "drawing": drawing,
            "result": {k: v for k, v in json.loads(result.read_text()).items() if k != "runs"}
            if result.is_file() else None,
        })
    return {"floors": out, "styles": [{"id": k, "label": v[0]} for k, v in designs.STYLES.items()]}


@app.post("/api/floors/generate")
def generate(request: GenerateRequest) -> dict:
    return {"drawing": designs.generate(request.style, request.size, request.seed), "notes": []}


@app.post("/api/floors/read")
async def read_design(request: Request, width: int = 40) -> dict:
    """A design from the body: a text drawing, or a picture ``width`` metres across."""
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "The file is larger than 15 MB.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = await asyncio.to_thread(picture.read, bytes(data), width)
    drawing, notes = await asyncio.to_thread(designs.tidy, text)
    return {"drawing": drawing, "notes": notes}


@app.post("/api/floors")
def save_design(request: DesignRequest) -> dict:
    """Tidy and keep a design. It gets a new name if that one is taken."""
    name, notes = designs.save(request.name, request.drawing)
    get_floor(name)
    return {"id": name, "notes": notes}


@app.get("/api/floors/test")
def test_state() -> dict:
    return floor_test.state


@app.post("/api/floors/test")
def test_floor(request: TestRequest) -> dict:
    """Measure the trained driver on a saved floor, against the others."""
    if designs.load(request.floor) is None:
        raise HTTPException(404, "There is no saved floor of that name.")
    floor_test.start(request.floor, request.seeds)
    return floor_test.state


@app.post("/api/floors/test/stop")
def stop_test() -> dict:
    floor_test.stop()
    return floor_test.state
