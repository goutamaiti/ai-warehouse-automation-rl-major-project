"""Record one run for the site to play when no simulator is running.

    python scripts/record_run.py

Ten robots with the learned driver on the large floor, for ten minutes. Writes
data/recorded_run.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from drivers import DRIVERS  # noqa: E402
from simulation.robot import SCAN_PERIOD  # noqa: E402
from simulation.warehouse import Setup, Warehouse  # noqa: E402

DRIVER = "learned"
SETUP = Setup(robots=10, people=6, start_battery=70, order_every=20, urgent_share=0.2, seed=2026)
FIRST_ORDERS = 10
MINUTES = 10
TICKS_PER_FRAME = 4


def main() -> None:
    warehouse = Warehouse(SETUP, DRIVERS[DRIVER]())
    for _ in range(FIRST_ORDERS):
        warehouse.add_random_order()
    keys = list(warehouse.robot(0))
    seen: dict[int, dict] = {}
    frames = []
    for _ in range(round(MINUTES * 60 / SCAN_PERIOD / TICKS_PER_FRAME)):
        frame = warehouse.frame()
        frame["robots"] = [list(robot.values()) for robot in frame["robots"]]
        # Orders only when they change, which keeps the file small.
        changed = [order for order in frame["orders"] if seen.get(order["id"]) != order]
        seen.update((order["id"], order) for order in changed)
        frames.append({**frame, "orders": changed})
        for _ in range(TICKS_PER_FRAME):
            warehouse.tick()
    out = ROOT / "data" / "recorded_run.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({
        "setup": {"driver": DRIVER, "robots": SETUP.robots, "seed": SETUP.seed},
        "layout": warehouse.layout(),
        "robot_keys": keys,
        "seconds_per_frame": TICKS_PER_FRAME * SCAN_PERIOD,
        "frames": frames,
    }, separators=(",", ":")) + "\n")
    print(f"{len(warehouse.done)} delivered; {out.stat().st_size / 1e6:.1f} MB in {out}")


if __name__ == "__main__":
    main()
