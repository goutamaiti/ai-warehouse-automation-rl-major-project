"""Random search for the classical driver's settings, on seeds nothing else uses.

    python scripts/tune_classical.py --tries 60

Scores each try by deliveries, less a tenth of a delivery per bump, over the floors
of scripts/evaluate.py with 360 degree vision. Prints the best tries.
"""

from __future__ import annotations

import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("NUMBA_NUM_THREADS", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402

from drivers.classical import SETTINGS, ClassicalDriver  # noqa: E402
from scripts.evaluate import FLOORS  # noqa: E402
from simulation.warehouse import Setup, Warehouse  # noqa: E402

SEEDS = (5000, 5001)
MINUTES = 15
RANGES = {
    "look_ahead": (1.0, 2.6), "margin": (0.01, 0.05), "comfort": (0.05, 0.25),
    "comfort_cost": (0.05, 0.6), "heading_cost": (0.02, 0.4), "side_cost": (0.0, 0.8),
    "give_up_s": (3.0, 12.0), "recover_s": (1.0, 5.0),
}


def score(settings: dict) -> tuple[float, int, int, int]:
    delivered = bumps = stuck = 0
    total = 0.0
    for floor, robots, people in FLOORS:
        for seed in SEEDS:
            setup = Setup(floor=floor, robots=robots, people=people, order_every=5, seed=seed)
            warehouse = Warehouse(setup, ClassicalDriver(**settings))
            for _ in range(MINUTES * 300):
                warehouse.tick()
            done, hit = len(warehouse.done), int(warehouse.touch_count.sum())
            total += (done - 0.1 * hit) / robots
            delivered, bumps, stuck = delivered + done, bumps + hit, stuck + warehouse.stuck_count
    return round(total / len(FLOORS) / len(SEEDS), 3), delivered, bumps, stuck


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tries", type=int, default=60)
    args = parser.parse_args()
    rng = np.random.default_rng(1)
    tries = [dict(SETTINGS)] + [
        {name: round(float(rng.uniform(*limits)), 3) for name, limits in RANGES.items()}
        for _ in range(args.tries)
    ]
    with ProcessPoolExecutor() as pool:
        results = sorted(zip(pool.map(score, tries), range(len(tries))), reverse=True)
    print("score, delivered, bumps, stuck | settings (try 0 is the committed one)")
    for found, i in results[:6]:
        print(found, "| try", i, tries[i])
    print("committed:", next(found for found, i in results if i == 0))


if __name__ == "__main__":
    main()
