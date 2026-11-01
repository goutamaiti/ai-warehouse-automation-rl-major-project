"""Measure the trained fleet against every comparison, on the same seeds and orders.

    python scripts/run_marl_study.py gate --model PATH        # tuning seeds 0-4
    python scripts/run_marl_study.py baselines                # tuning seeds 1000-1009
    python scripts/run_marl_study.py select --arm mappo       # pick checkpoints, no test seeds
    python scripts/run_marl_study.py test --seeds first       # one shot: seeds 2000-2009
    python scripts/run_marl_study.py test --seeds second      # one shot: seeds 3000-3029
    python scripts/run_marl_study.py head-on                  # the two-robot jam test

Every run gets the same floor, starts and orders as A*. A run that does not deliver
everything counts as MAX_TICKS, so a crash can never look fast. Writes only new
files under data/marl/, and refuses to overwrite one. See
docs/marl-preregistration.md for what these numbers are allowed to claim.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.services.simulation_service import load_scenario_config  # noqa: E402
from baselines.fleet_controller import FleetPlannerController  # noqa: E402
from baselines.signpost_rules import SignpostController  # noqa: E402
from simulation.dispatch import TaskQueue  # noqa: E402
from simulation.fleet import FleetSimulation  # noqa: E402
from simulation.rmfs import RmfsConfig, build_rmfs_layout  # noqa: E402

OUT = ROOT / "data" / "marl"
RUNS = ROOT / "rl_agent" / "models" / "marl_runs"
MAX_TICKS = 6000
ORDERS = 40
WORKERS = 5

TUNING_SEEDS = tuple(range(1000, 1010))
TEST_SEEDS = {"first": tuple(range(2000, 2010)), "second": tuple(range(3000, 3030))}

#: Scored when choosing a checkpoint. Small floor first: that is the real test.
SELECTION = (
    ("small", "default", 5),
    ("small", "default", 8),
    ("small", "dynamic_obstacles", 5),
    ("large", "battery_large_floor", 10),
    ("large", "battery_large_floor", 20),
)
#: Every condition reported. Floors named "unseen" were never trained on.
CONDITIONS = (
    *[("small", "default", n) for n in (1, 3, 5, 8)],
    *[("small", "dynamic_obstacles", n) for n in (3, 5, 8)],
    *[("small", "battery_tuned", n) for n in (3, 5, 8)],
    *[("large", "battery_large_floor", n) for n in (5, 10, 20)],
    ("large", "default", 5),
    ("unseen_two_way", "default", 5),
    ("unseen_one_way", "default", 10),
)


def build_floor(size: str, rules: str, n_robots: int) -> tuple:
    if size == "small":
        return None, None
    if size == "large":
        return build_rmfs_layout()
    if size == "unseen_one_way":
        return build_rmfs_layout(RmfsConfig(width=34, height=22))
    if size == "unseen_two_way":
        wide = FleetSimulation(load_scenario_config("complex_static"), n_robots=1)
        return wide.layout, None
    raise ValueError(size)


def make_controller(driver: str, seed: int, directions):
    if driver == "astar":
        return FleetPlannerController(directions=directions)
    if driver == "follower":
        return SignpostController(seed=seed, directions=directions)
    if driver == "local_rule":
        return SignpostController(local_rule=True, seed=seed, directions=directions)
    if driver == "hybrid":
        from rl_agent.fleet_policy import FLEET_POLICY, FleetPPOController

        return FleetPPOController.load(
            ROOT / "rl_agent" / "models" / f"{FLEET_POLICY}.zip",
            seed=seed,
            directions=directions,
        )
    from rl_agent.marl.controller import FleetMARLController

    masked = ()
    run = Path(driver).parent / "run.json"
    if not run.exists():
        run = Path(driver).parent.parent / "run.json"
    if run.exists():
        masked = tuple(json.loads(run.read_text(encoding="utf-8")).get("masked", ()))
    return FleetMARLController.load(driver, seed=seed, directions=directions, masked=masked)


def run_one(job: tuple) -> dict:
    import torch

    torch.set_num_threads(1)
    driver, size, rules, n_robots, seed, cap = job
    layout, directions = build_floor(size, rules, n_robots)
    queue = TaskQueue()
    sim = FleetSimulation(
        load_scenario_config(rules),
        n_robots=n_robots,
        layout=layout,
        task_queue=queue,
        directions=directions,
    )
    sim.reset(seed=seed)
    controller = make_controller(driver, seed, directions)
    controller.reset(sim)
    rng = np.random.default_rng(seed)
    points, stations = sim.layout.storage_points, sim.layout.packing_stations
    orders = []
    for _ in range(ORDERS):
        pickup = points[int(rng.integers(len(points)))]
        dropoff = stations[int(rng.integers(len(stations)))]
        queue.add(pickup, dropoff, step=0)
        orders.append((pickup, dropoff))

    tick = 0
    while tick < cap and not sim.done:
        sim.step(controller.act(sim))
        tick += 1
        if sim.fleet_counters()["tasks_delivered"] >= ORDERS:
            break

    counters = sim.fleet_counters()
    delivered = counters["tasks_delivered"]
    alive = counters["robots_alive"]
    ending = (
        "finished" if delivered >= ORDERS
        else "all_flat" if alive == 0
        else "deadlock" if sim.done
        else "timeout"
    )
    return {
        "driver": driver,
        "floor": size,
        "rules": rules,
        "robots": n_robots,
        "seed": seed,
        "delivered": delivered,
        "ending": ending,
        "robots_flat": n_robots - alive,
        "ticks": tick,
        "censored_ticks": tick if ending == "finished" else MAX_TICKS,
        "refused": counters["blocked_by_robot"],
        "moves": counters["moves"],
        "wrong_way": getattr(controller, "wrong_way_attempts", 0),
        "orders": hashlib.sha256(repr(orders).encode()).hexdigest()[:12],
    }


def summarise(runs: list[dict]) -> dict:
    finished = [r for r in runs if r["ending"] == "finished"]
    endings: dict[str, int] = {}
    for run in runs:
        endings[run["ending"]] = endings.get(run["ending"], 0) + 1
    return {
        "runs": len(runs),
        "finished": len(finished),
        "censored_median": statistics.median(r["censored_ticks"] for r in runs),
        "mean_delivered": round(statistics.mean(r["delivered"] for r in runs), 2),
        "robots_flat": sum(r["robots_flat"] for r in runs),
        "mean_refused": round(statistics.mean(r["refused"] for r in runs), 1),
        "wrong_way": sum(r["wrong_way"] for r in runs),
        "endings": endings,
    }


def run_all(drivers, conditions, seeds, cap: int = MAX_TICKS) -> list[dict]:
    jobs = [
        (driver, size, rules, n, seed, cap)
        for driver in drivers
        for size, rules, n in conditions
        for seed in seeds
    ]
    with ProcessPoolExecutor(max_workers=WORKERS) as pool:
        return list(pool.map(run_one, jobs, chunksize=4))


def table(runs: list[dict], names: dict[str, str] | None = None) -> list[dict]:
    names = names or {}
    groups: dict[tuple, list[dict]] = {}
    for run in runs:
        key = (names.get(run["driver"], run["driver"]), run["floor"], run["rules"], run["robots"])
        groups.setdefault(key, []).append(run)
    rows = []
    for (driver, size, rules, n), group in groups.items():
        rows.append({"driver": driver, "floor": size, "rules": rules, "robots": n, **summarise(group)})
    print(f"{'driver':14s}{'floor':16s}{'rules':20s}{'n':>3s} {'done':>7s} {'median*':>8s} {'delivered':>9s} {'flat':>5s} {'refused':>8s}  endings")
    for r in rows:
        print(f"{r['driver'][:13]:14s}{r['floor']:16s}{r['rules']:20s}{r['robots']:3d} "
              f"{r['finished']:3d}/{r['runs']:<3d} {r['censored_median']:8.1f} {r['mean_delivered']:9.1f} "
              f"{r['robots_flat']:5d} {r['mean_refused']:8.1f}  {r['endings']}")
    return rows


def write_new(name: str, payload: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    if path.exists():
        raise SystemExit(f"{path} already exists; these files are never overwritten")
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print("wrote", path.relative_to(ROOT))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def gate(model: str) -> None:
    """A quick look on tuning seeds. Nothing here is a reported result."""
    conditions = [("small", "default", n) for n in (3, 5, 8)] + [
        ("small", "battery_tuned", 5), ("large", "battery_large_floor", 10)
    ]
    table(run_all([model], conditions, range(5), cap=2000), {model: "policy"})


def baselines() -> None:
    drivers = ("astar", "follower", "local_rule", "hybrid")
    conditions = [c for c in SELECTION if c[0] == "small" or c[0] == "large"]
    small = [c for c in conditions if c[0] == "small"]
    runs = run_all(drivers[:3], conditions, TUNING_SEEDS, cap=2000)
    runs += run_all(drivers[3:], small, TUNING_SEEDS, cap=2000)
    write_new("tuning_baselines.json", {"seeds": list(TUNING_SEEDS), "summary": table(runs), "runs": runs})


def score(runs: list[dict], reference: dict) -> tuple[int, float]:
    """Most finished runs, then lowest censored ticks relative to A*."""
    finished = sum(r["ending"] == "finished" for r in runs)
    ratios = [
        r["censored_ticks"] / reference[(r["floor"], r["rules"], r["robots"], r["seed"])]
        for r in runs
    ]
    return finished, round(float(np.mean(ratios)), 4)


def select(arm: str) -> None:
    """Choose each run's best checkpoint, without touching a test seed."""
    reference = {
        (r["floor"], r["rules"], r["robots"], r["seed"]): r["ticks"]
        for r in run_all(["astar"], SELECTION, TUNING_SEEDS, cap=2000)
    }
    chosen = []
    for folder in sorted(RUNS.glob(f"{arm}_s*")):
        files = sorted((folder / "checkpoints").glob("step_*.zip"), key=lambda p: p.stat().st_mtime)
        files.append(folder / "final.zip")
        rows = []
        for path in files:
            runs = run_all([str(path)], SELECTION, TUNING_SEEDS, cap=2000)
            finished, ratio = score(runs, reference)
            rows.append({"file": path.name, "finished": finished, "ratio": ratio})
            print(folder.name, path.name, finished, ratio, flush=True)
        best = max(rows, key=lambda r: (r["finished"], -r["ratio"]))
        path = next(p for p in files if p.name == best["file"])
        chosen.append({
            "run": folder.name,
            "file": str(path.relative_to(ROOT)).replace("\\", "/"),
            "sha256": sha256(path),
            "finished": best["finished"],
            "ratio": best["ratio"],
            "all_checkpoints": rows,
        })
    write_new(f"selection_{arm}.json", {"arm": arm, "seeds": list(TUNING_SEEDS), "chosen": chosen})


def frozen_models(arm: str) -> list[dict]:
    path = OUT / f"selection_{arm}.json"
    if not path.exists():
        raise SystemExit(f"{path.name} is missing: choose checkpoints before testing")
    chosen = json.loads(path.read_text(encoding="utf-8"))["chosen"]
    for entry in chosen:
        if sha256(ROOT / entry["file"]) != entry["sha256"]:
            raise SystemExit(f"{entry['file']} changed after it was chosen")
    return chosen


def test(which: str) -> None:
    seeds = TEST_SEEDS[which]
    name = f"test_{which}.json"
    if (OUT / name).exists():
        raise SystemExit(f"{name} already exists: a test seed set is used once")
    names = {}
    drivers = ["astar", "follower", "local_rule"]
    for arm in ("ippo", "mappo"):
        for entry in frozen_models(arm):
            drivers.append(entry["file"])
            names[entry["file"]] = entry["run"]
    runs = run_all(drivers, CONDITIONS, seeds)
    small = [c for c in CONDITIONS if c[0] == "small"]
    runs += run_all(["hybrid"], small, seeds)
    for run in runs:
        run["driver"] = names.get(run["driver"], run["driver"])
    write_new(name, {"seeds": list(seeds), "max_ticks": MAX_TICKS, "summary": table(runs), "runs": runs})


def head_on_case(job: tuple) -> dict:
    """Two robots face to face in a corridor, each needing the other's side."""
    import torch

    torch.set_num_threads(1)
    driver, cell, repeat = job
    queue = TaskQueue()
    sim = FleetSimulation(load_scenario_config("default"), n_robots=2, task_queue=queue)
    sim.reset(seed=repeat)
    (row, col), (row2, col2) = cell
    sim.members[0].robot.position = (row, col)
    sim.members[1].robot.position = (row2, col2)
    far = {0: (row2 + 3 * (row2 - row), col2 + 3 * (col2 - col)),
           1: (row + 3 * (row - row2), col + 3 * (col - col2))}
    controller = make_controller(driver, repeat, None)
    if driver == "hybrid":
        controller.planner_off_task = False  # this trip is a task leg, so PPO drives it
    controller.reset(sim)
    (getattr(controller, "goals", controller))._goal_for = lambda s, rid: far[rid]
    start = {0: sim.members[0].position, 1: sim.members[1].position}
    for tick in range(40):
        if sim.done:
            break
        sim.step(controller.act(sim))
        if all(
            sim.path_distance(sim.members[rid].position, far[rid])
            < sim.path_distance(start[rid], far[rid]) - 1
            for rid in (0, 1)
        ):
            return {"driver": driver, "resolved": True, "ticks": tick + 1}
    return {"driver": driver, "resolved": False, "ticks": 40}


def corridor_pairs(sim: FleetSimulation) -> list[tuple]:
    """Neighbouring cells in a one-wide aisle, with room three cells beyond each."""
    walkable = sim.walkable
    height, width = walkable.shape

    def open_cell(row: int, col: int) -> bool:
        return 0 <= row < height and 0 <= col < width and bool(walkable[row, col])

    pairs = []
    for row, col in zip(*np.nonzero(walkable)):
        row, col = int(row), int(col)
        if open_cell(row, col - 1) or open_cell(row, col + 1):
            continue
        if open_cell(row + 1, col) and not (open_cell(row + 1, col - 1) or open_cell(row + 1, col + 1)):
            if open_cell(row - 3, col) and open_cell(row + 4, col):
                pairs.append(((row, col), (row + 1, col)))
    return pairs


def head_on(models: list[str]) -> None:
    probe = FleetSimulation(load_scenario_config("default"), n_robots=2)
    pairs = corridor_pairs(probe)
    drivers = ["astar", "follower", "local_rule", "hybrid", *models]
    jobs = [(d, pair, r) for d in drivers for pair in pairs for r in range(10)]
    with ProcessPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(head_on_case, jobs, chunksize=8))
    rows = {}
    for driver in drivers:
        group = [r for r in results if r["driver"] == driver]
        done = [r for r in group if r["resolved"]]
        rows[driver] = {
            "cases": len(group),
            "resolved": len(done),
            "median_ticks": statistics.median(r["ticks"] for r in done) if done else None,
        }
        print(driver[-40:], rows[driver])
    write_new("head_on.json", {"pairs": len(pairs), "repeats": 10, "summary": rows})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("gate", "baselines", "select", "test", "head-on"))
    parser.add_argument("--model", action="append", default=[])
    parser.add_argument("--arm", choices=("ippo", "mappo"))
    parser.add_argument("--seeds", choices=tuple(TEST_SEEDS))
    args = parser.parse_args()
    if args.command == "gate":
        gate(args.model[0])
    elif args.command == "baselines":
        baselines()
    elif args.command == "select":
        select(args.arm)
    elif args.command == "test":
        test(args.seeds)
    else:
        head_on(args.model)


if __name__ == "__main__":
    main()
