"""Measure the drivers at every speed limit, on the same warehouses.

    python -m scripts.evaluate_speeds                       # the reported result
    python -m scripts.evaluate_speeds --first-seed 7100 --seeds 2 --out /tmp/try

Compares the learned driver as first trained, at limits of 0.306 and 0.46 m/s only,
with the one trained at slow limits too (``training.train --slow-share 0.5``), the
dynamic window and A*. Each learned driver is three training runs, averaged. Runs are
as in scripts/evaluate.py, but an hour on Fort Pierce, where a slow trip takes long.

Seeds 9500 and up are only for this script. Training and tuning never use them.
Writes data/results/speeds.json and speeds.md.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import product
from pathlib import Path

from scripts.evaluate import interval, run  # sets one thread per process, so it comes first

from simulation.routes import distance_maps

FIRST_SEED = 9500
SEEDS = 6
SPEEDS = (0.46, 0.306, 0.2, 0.15, 0.1)
#: floor, robots, people, vision, minutes. No driver was trained or tuned on the last two.
SET_UPS = (
    ("small", 8, 4, 360, 30), ("small", 8, 4, 180, 30), ("large", 10, 4, 360, 30),
    ("rows_medium_10", 12, 7, 360, 30), ("fort_pierce", 18, 12, 360, 60),
)
DRIVERS = {
    "PPO, first version": ("driver_seed0", "driver_seed1", "driver_seed2"),
    "PPO, slow speeds too": ("driver_slow_seed0", "driver_slow_seed1", "driver_slow_seed2"),
    "DWA": ("classical",),
    "A*": ("astar",),
}
OUT = Path(__file__).resolve().parents[1] / "data" / "results"


def measure(job: tuple) -> dict:
    driver, (floor, robots, people, vision, minutes), speed, seed = job
    row = run((driver, (floor, robots, people), vision, seed), speed, minutes)
    return {**row, "speed_limit": speed, "minutes": minutes}


def summarise(rows: list[dict]) -> list[dict]:
    out = []
    for (floor, robots, people, vision, minutes), speed in product(SET_UPS, SPEEDS):
        group = [r for r in rows if (r["floor"], r["robots"], r["people"], r["vision"], r["speed_limit"])
                 == (floor, robots, people, vision, speed)]
        hours = robots * minutes / 60
        seeds = sorted({r["seed"] for r in group})
        # Per seed, so that the interval is over seeds and not over training runs.
        rate = {
            name: [sum(r["delivered"] for r in group if r["seed"] == s and r["driver"] in models)
                   / (len(models) * hours) for s in seeds]
            for name, models in DRIVERS.items()
        }
        new = rate["PPO, slow speeds too"]
        for name, models in DRIVERS.items():
            mine = [r for r in group if r["driver"] in models]
            mean, half = interval(rate[name])
            gap, gap_half = interval([a - b for a, b in zip(new, rate[name])])
            km = max(1e-9, sum(r["km"] for r in mine))
            out.append({
                "floor": floor, "robots": robots, "people": people, "vision": vision, "speed_limit": speed,
                "driver": name, "runs": len(mine),
                "deliveries_per_robot_hour": round(mean, 2), "interval": round(half, 2),
                "by_model": {m: round(sum(r["delivered"] for r in mine if r["driver"] == m) / (len(seeds) * hours), 2)
                             for m in models},
                "new_ppo_gain_percent": round(100 * gap / mean, 1) if mean else None,
                "gain_interval": round(100 * gap_half / mean, 1) if mean else None,
                "bumps_per_km": round(sum(r[f"bumps_{k}"] for r in mine for k in ("rack", "robot", "person")) / km, 2),
                "person_bumps_per_km": round(sum(r["bumps_person"] for r in mine) / km, 2),
                "stuck_per_robot_hour": round(sum(r["stuck"] for r in mine) / (len(mine) * hours), 2),
            })
    return out


def table(summary: list[dict], first: int, seeds: int) -> str:
    lines = [
        f"Written by scripts/evaluate_speeds.py: seeds {first} to {first + seeds - 1}, the same for every driver.",
        "30 warehouse minutes per run, 60 on Fort Pierce. Each PPO row is the average of three training runs.",
        "",
        "Deliveries are per robot per hour, mean and 95% interval over the seeds. The gain is the PPO",
        "trained at slow speeds too against the driver in that row, seed by seed, with its 95% interval.",
        "No driver was trained or tuned on `rows_medium_10` or `fort_pierce`.",
        "",
        "| Floor | Robots | People | Vision | Speed limit | Driver | Deliveries | New PPO against it | Bumps per km | of these, people | Stuck per robot hour |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in summary:
        gain = "" if r["driver"] == "PPO, slow speeds too" or r["new_ppo_gain_percent"] is None else (
            f"{r['new_ppo_gain_percent']:+g}% ± {r['gain_interval']:g}")
        lines.append(
            f"| {r['floor']} | {r['robots']} | {r['people']} | {r['vision']}° | {r['speed_limit']} m/s | {r['driver']} "
            f"| {r['deliveries_per_robot_hour']} ± {r['interval']} | {gain} | {r['bumps_per_km']} "
            f"| {r['person_bumps_per_km']} | {r['stuck_per_robot_hour']} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--first-seed", type=int, default=FIRST_SEED)
    parser.add_argument("--seeds", type=int, default=SEEDS)
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    if args.seeds < 2:
        parser.error("at least 2 seeds are needed for an interval")
    for floor in {s[0] for s in SET_UPS}:
        distance_maps(floor)
    models = [m for group in DRIVERS.values() for m in group]
    jobs = list(product(models, SET_UPS, SPEEDS, range(args.first_seed, args.first_seed + args.seeds)))
    # Longest first, so that the last worker is not left alone with a long run.
    jobs.sort(key=lambda job: -job[1][1] * job[1][4])
    rows = []
    with ProcessPoolExecutor(args.workers) as pool:
        for finished in as_completed([pool.submit(measure, job) for job in jobs]):
            rows.append(finished.result())
            if len(rows) % 40 == 0:
                print(f"{len(rows)} of {len(jobs)} runs", file=sys.stderr, flush=True)
    rows.sort(key=lambda r: (r["floor"], r["vision"], -r["speed_limit"], models.index(r["driver"]), r["seed"]))
    summary = summarise(rows)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "speeds.json").write_text(json.dumps({"summary": summary, "runs": rows}, indent=1) + "\n")
    (args.out / "speeds.md").write_text(table(summary, args.first_seed, args.seeds), encoding="utf-8")
    print(table(summary, args.first_seed, args.seeds))


if __name__ == "__main__":
    main()
