"""Random search for a planning driver's settings, on seeds nothing else uses.

    python scripts/tune_classical.py classical --tries 60
    python scripts/tune_classical.py astar --tries 60

Scores each try by deliveries, less a tenth of a delivery per bump, over the known
floors of scripts/evaluate.py with 360 degree vision. Prints the best tries.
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

from drivers import DRIVERS, astar, classical  # noqa: E402
from scripts.evaluate import KNOWN_FLOORS  # noqa: E402
from simulation.warehouse import Setup, Warehouse  # noqa: E402

SEEDS = (5000, 5001)
MINUTES = 15
COMMITTED = {"classical": classical.SETTINGS, "astar": astar.SETTINGS}
RANGES = {
    "classical": {
        "look_ahead": (1.0, 2.6), "margin": (0.01, 0.05), "comfort": (0.05, 0.25),
        "comfort_cost": (0.05, 0.6), "heading_cost": (0.02, 0.4), "side_cost": (0.0, 0.8),
        "give_up_s": (3.0, 12.0), "recover_s": (1.0, 5.0),
    },
    "astar": {
        "margin": (0.01, 0.08), "comfort": (0.05, 0.4), "comfort_cost": (0.2, 4.0),
        "side_cost": (0.0, 1.5), "look_ahead": (0.3, 0.8), "turn_gain": (1.5, 4.0),
        "brake": (0.1, 0.8), "give_up_s": (3.0, 12.0), "recover_s": (1.0, 5.0),
    },
}


def score(job: tuple[str, dict]) -> tuple[float, int, int, int]:
    driver, settings = job
    delivered = bumps = stuck = 0
    total = 0.0
    for floor, robots, people in KNOWN_FLOORS:
        for seed in SEEDS:
            setup = Setup(floor=floor, robots=robots, people=people, order_every=5, seed=seed)
            warehouse = Warehouse(setup, DRIVERS[driver](**settings))
            for _ in range(MINUTES * 300):
                warehouse.tick()
            done, hit = len(warehouse.done), int(warehouse.touch_count.sum())
            total += (done - 0.1 * hit) / robots
            delivered, bumps, stuck = delivered + done, bumps + hit, stuck + warehouse.stuck_count
    return round(total / len(KNOWN_FLOORS) / len(SEEDS), 3), delivered, bumps, stuck


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("driver", choices=RANGES)
    parser.add_argument("--tries", type=int, default=60)
    args = parser.parse_args()
    rng = np.random.default_rng(1)
    tries = [dict(COMMITTED[args.driver])] + [
        {name: round(float(rng.uniform(*limits)), 3) for name, limits in RANGES[args.driver].items()}
        for _ in range(args.tries)
    ]
    with ProcessPoolExecutor() as pool:
        results = sorted(zip(pool.map(score, [(args.driver, settings) for settings in tries]), range(len(tries))), reverse=True)
    print("score, delivered, bumps, stuck | settings (try 0 is the committed one)")
    for found, i in results[:6]:
        print(found, "| try", i, tries[i])
    print("committed:", next(found for found, i in results if i == 0))


if __name__ == "__main__":
    main()
