"""Is a fleet that beats A* obeying the rules? Checks every robot on every tick.

    python scripts/audit_marl_fleet.py --model PATH [--seeds 0 1 2 3 4]

A trained policy finds loopholes, so a surprisingly good number is treated as a bug
until shown otherwise. These checks read only positions, batteries and the map, and
share no code with the engine's movement rules or the controllers. A* runs through
the same checks as a control. Prints where the difference in steps comes from.
"""
from __future__ import annotations

import argparse
import statistics
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from run_marl_study import MAX_TICKS, ORDERS, build_floor, make_controller  # noqa: E402

from backend.services.simulation_service import load_scenario_config  # noqa: E402
from simulation.dispatch import TaskQueue  # noqa: E402
from simulation.fleet import FleetSimulation  # noqa: E402
from simulation.rmfs import allows  # noqa: E402


def audit(driver: str, size: str, rules: str, n_robots: int, seed: int) -> dict:
    layout, directions = build_floor(size, rules, n_robots)
    queue = TaskQueue()
    config = load_scenario_config(rules)
    sim = FleetSimulation(config, n_robots=n_robots, layout=layout, task_queue=queue, directions=directions)
    sim.reset(seed=seed)
    controller = make_controller(driver, seed, directions)
    controller.reset(sim)
    rng = np.random.default_rng(seed)
    points, stations = sim.layout.storage_points, sim.layout.packing_stations
    for _ in range(ORDERS):
        queue.add(
            points[int(rng.integers(len(points)))],
            stations[int(rng.integers(len(stations)))],
            step=0,
        )

    walkable = sim.walkable.copy()
    broken: dict[str, int] = {}

    def breach(rule: str) -> None:
        broken[rule] = broken.get(rule, 0) + 1

    moves = waits = followed = 0
    picked = delivered = 0
    tick = 0
    while tick < MAX_TICKS and not sim.done and sim.fleet_counters()["tasks_delivered"] < ORDERS:
        before = {i: m.position for i, m in sim.members.items()}
        battery = {i: m.robot.battery for i, m in sim.members.items()}
        carrying = {i: m.robot.carrying for i, m in sim.members.items()}
        task = {i: m.task for i, m in sim.members.items()}
        alive = {i: m.alive for i, m in sim.members.items()}
        sim.step(controller.act(sim))
        tick += 1

        after = {i: m.position for i, m in sim.members.items()}
        if len(set(after.values())) != len(after):
            breach("two robots on one cell")
        for i, member in sim.members.items():
            start, end = before[i], after[i]
            step = abs(start[0] - end[0]) + abs(start[1] - end[1])
            if step > 1:
                breach("moved more than one cell")
            if not walkable[end]:
                breach("stood on a shelf or wall")
            if step == 1:
                moves += 1
                if not alive[i]:
                    breach("a flat robot moved")
                if directions is not None and not allows(directions, start, end):
                    breach("drove the wrong way down a lane")
                if end in before.values():
                    followed += 1
            elif alive[i]:
                waits += 1

            if member.robot.carrying and not carrying[i]:
                picked += 1
                if task[i] is None or end != task[i].pickup:
                    breach("picked up away from the pick point")
            if carrying[i] and not member.robot.carrying and alive[i] and member.alive:
                delivered += 1
                if task[i] is None or end != task[i].dropoff:
                    breach("delivered away from the station")
            on_charger = sim.layout.cell(end).name == "CHARGING"
            if step == 1 and not on_charger and member.alive:
                used = battery[i] - member.robot.battery
                if abs(used - config.battery.move_cost) > 1e-6:
                    breach("a move used the wrong amount of battery")
        for i, j in ((a, b) for a in before for b in before if a < b):
            if before[i] == after[j] and before[j] == after[i] and before[i] != before[j]:
                breach("two robots swapped places")

    return {
        "ticks": tick,
        "finished": sim.fleet_counters()["tasks_delivered"] >= ORDERS,
        "breaches": broken,
        "moves": moves,
        "waits": waits,
        "followed": followed,
        "picked": picked,
        "delivered": delivered,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2, 3, 4])
    args = parser.parse_args()
    conditions = (
        ("small", "default", 5),
        ("small", "default", 8),
        ("small", "battery_tuned", 5),
        ("large", "battery_large_floor", 10),
        ("large", "battery_large_floor", 20),
    )
    print(f"{'driver':8s}{'floor':7s}{'rules':21s}{'n':>3s}{'done':>6s}{'steps':>7s}"
          f"{'moves':>7s}{'waits':>7s}{'follow-on':>10s}  breaches")
    total = 0
    for size, rules, n in conditions:
        for label, driver in (("A*", "astar"), ("policy", args.model)):
            rows = [audit(driver, size, rules, n, seed) for seed in args.seeds]
            merged: dict[str, int] = {}
            for row in rows:
                for rule, count in row["breaches"].items():
                    merged[rule] = merged.get(rule, 0) + count
                    total += count
                if row["finished"] and row["delivered"] < ORDERS:
                    merged["finished with too few deliveries"] = 1
            print(f"{label:8s}{size:7s}{rules:21s}{n:3d}"
                  f"{sum(r['finished'] for r in rows):4d}/{len(rows)}"
                  f"{statistics.median(r['ticks'] for r in rows):7.0f}"
                  f"{statistics.mean(r['moves'] for r in rows):7.0f}"
                  f"{statistics.mean(r['waits'] for r in rows):7.0f}"
                  f"{statistics.mean(r['followed'] for r in rows):10.0f}  {merged or 'none'}")
    print("total breaches:", total)


if __name__ == "__main__":
    main()
