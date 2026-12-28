"""Measure the drivers against each other on the same warehouses.

    python scripts/evaluate.py          # everything, over an hour on 4 cores
    python scripts/evaluate.py --new    # only runs missing from drivers.json

Every set-up is run with each driver on the same seeds, for 30 warehouse minutes,
with more orders than the robots can serve, so deliveries show how fast the fleet
works. The orders, their order and where people start are the same for every
driver; people then react to the robots, so their walks differ.

Seeds 9100 and up are only for this script. Training and tuning never use them.
Writes data/results/drivers.json and drivers.md.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

os.environ.setdefault("NUMBA_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from drivers import DRIVERS, LearnedDriver  # noqa: E402
from simulation.core import HIT_PERSON, HIT_RACK, HIT_ROBOT  # noqa: E402
from simulation.robot import MAX_SPEED  # noqa: E402
from simulation.warehouse import Setup, Warehouse  # noqa: E402

FIRST_SEED = 9100
MINUTES = 30
#: floor, robots, people. Quiet and busy versions of each floor. The learned drivers
#: were trained, and the classical ones tuned, on the first two floors only.
KNOWN_FLOORS = (("small", 4, 2), ("small", 8, 4), ("large", 10, 4), ("large", 20, 12))
UNSEEN_FLOORS = (("fort_pierce", 9, 6), ("fort_pierce", 18, 12))
FLOORS = KNOWN_FLOORS + UNSEEN_FLOORS
VISIONS = (360, 180)
MODELS = ("driver_seed0", "driver_seed1", "driver_seed2")
NAMES = {"astar": "A*", "classical": "dynamic window",
         **{model: f"learned, training seed {model[-1]}" for model in MODELS}}


def run(job: tuple, speed_limit: float = MAX_SPEED, minutes: int = MINUTES) -> dict:
    driver, (floor, robots, people), vision, seed = job
    setup = Setup(floor=floor, robots=robots, people=people, vision=vision, speed_limit=speed_limit,
                  order_every=5, urgent_share=0.0, seed=seed)
    warehouse = Warehouse(setup, DRIVERS[driver]() if driver in DRIVERS else LearnedDriver(driver))
    bumps = {HIT_RACK: 0, HIT_ROBOT: 0, HIT_PERSON: 0}
    for _ in range(minutes * 60 * 5):
        before = warehouse.touching.copy()
        warehouse.tick()
        for kind in warehouse.contacts[warehouse.touching & ~before]:
            bumps[int(kind)] += 1
    return {
        "driver": driver, "floor": floor, "robots": robots, "people": people, "vision": vision,
        "seed": seed, "delivered": len(warehouse.done), "km": round(float(warehouse.driven.sum()) / 1000, 3),
        "bumps_rack": bumps[HIT_RACK], "bumps_robot": bumps[HIT_ROBOT],
        "bumps_person": bumps[HIT_PERSON], "stuck": warehouse.stuck_count,
        "mean_battery": round(float(np.mean(warehouse.battery)), 3),
    }


def interval(values: list[float]) -> tuple[float, float]:
    """Mean and the half-width of its 95% interval (Student's t)."""
    t = {2: 12.71, 3: 4.30, 4: 3.18, 5: 2.78, 6: 2.57, 7: 2.45, 8: 2.36, 9: 2.31, 10: 2.26}
    n = len(values)
    spread = statistics.stdev(values) / n**0.5 if n > 1 else 0.0
    return statistics.mean(values), t.get(n, 1.96) * spread


def summarise(rows: list[dict]) -> list[dict]:
    out = []
    groups = sorted({(r["floor"], r["robots"], r["people"], r["vision"]) for r in rows},
                    key=lambda g: ([f[:3] for f in FLOORS].index(g[:3]), -g[3]))
    for group in groups:
        for driver in NAMES:
            mine = [r for r in rows
                    if (r["floor"], r["robots"], r["people"], r["vision"]) == group and r["driver"] == driver]
            if not mine:
                continue
            km = sum(r["km"] for r in mine)
            mean, half = interval([r["delivered"] * 60 / MINUTES / r["robots"] for r in mine])
            bumps = {k: sum(r[f"bumps_{k}"] for r in mine) for k in ("rack", "robot", "person")}
            out.append({
                "floor": group[0], "robots": group[1], "people": group[2], "vision": group[3],
                "driver": driver, "runs": len(mine),
                "deliveries_per_robot_hour": round(mean, 2), "interval": round(half, 2),
                "bumps_per_km": round(sum(bumps.values()) / km, 2),
                **{f"{k}_bumps_per_km": round(v / km, 2) for k, v in bumps.items()},
                "stuck_per_robot_hour": round(
                    sum(r["stuck"] for r in mine) / (len(mine) * group[1] * MINUTES / 60), 2),
            })
    return out


def table(summary: list[dict], seeds: int) -> str:
    lines = [
        f"Written by scripts/evaluate.py: {MINUTES} warehouse minutes per run, seeds "
        f"{FIRST_SEED} to {FIRST_SEED + seeds - 1}, the same for every driver.",
        "",
        "Deliveries are per robot per hour, mean and 95% interval over the seeds. A bump is one",
        "contact with a rack, a robot or a person. Stuck counts minutes-long stops on the way.",
        "",
        "| Floor | Robots | People | Vision | Driver | Deliveries | Bumps per km | of these, people | Stuck per robot hour |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in summary:
        lines.append(
            f"| {r['floor']} | {r['robots']} | {r['people']} | {r['vision']}° | {NAMES[r['driver']]} "
            f"| {r['deliveries_per_robot_hour']} ± {r['interval']} | {r['bumps_per_km']} "
            f"| {r['person_bumps_per_km']} | {r['stuck_per_robot_hour']} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--new", action="store_true", help="keep the runs already in drivers.json")
    args = parser.parse_args()
    out = ROOT / "data" / "results"
    out.mkdir(parents=True, exist_ok=True)
    rows = json.loads((out / "drivers.json").read_text())["runs"] if args.new else []
    seeds = range(FIRST_SEED, FIRST_SEED + args.seeds)
    have = {(r["driver"], (r["floor"], r["robots"], r["people"]), r["vision"], r["seed"]) for r in rows}
    jobs = [job for job in product(NAMES, FLOORS, VISIONS, seeds) if job not in have]
    with ProcessPoolExecutor() as pool:
        for done, row in enumerate(pool.map(run, jobs), 1):
            rows.append(row)
            if done % 20 == 0:
                print(f"{done} of {len(jobs)} runs", file=sys.stderr, flush=True)
    order = list(product(NAMES, FLOORS, VISIONS, seeds))
    rows.sort(key=lambda r: order.index((r["driver"], (r["floor"], r["robots"], r["people"]), r["vision"], r["seed"])))
    summary = summarise(rows)
    (out / "drivers.json").write_text(json.dumps({"minutes": MINUTES, "summary": summary, "runs": rows}, indent=1) + "\n")
    (out / "drivers.md").write_text(table(summary, args.seeds))
    print(table(summary, args.seeds))


if __name__ == "__main__":
    main()
