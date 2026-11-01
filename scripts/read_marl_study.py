"""Read a MARL test the way the preregistration says to.

    python scripts/read_marl_study.py first
    python scripts/read_marl_study.py first second

Every training seed counts. Each row shows the median seed and the range across
seeds, never the best one alone. With two sets, runs are pooled per training seed.
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARMS = ("ippo", "mappo")
SEEDS = (100, 101, 102, 103, 104)
FIXED = ("astar", "follower", "local_rule", "hybrid")


def load(names: list[str]) -> list[dict]:
    runs: list[dict] = []
    for name in names:
        runs += json.loads((ROOT / "data" / "marl" / f"test_{name}.json").read_text(encoding="utf-8"))["runs"]
    return runs


def finished(group: list[dict]) -> int:
    return sum(r["ending"] == "finished" for r in group)


def main() -> None:
    names = sys.argv[1:] or ["first"]
    runs = load(names)
    conditions = sorted({(r["floor"], r["rules"], r["robots"]) for r in runs}, key=str)

    # The same floor and orders for every driver, or the comparison means nothing.
    orders: dict[tuple, set] = {}
    for run in runs:
        orders.setdefault((run["floor"], run["rules"], run["robots"], run["seed"]), set()).add(run["orders"])
    print("conditions whose orders differ between drivers:", sum(len(v) > 1 for v in orders.values()))
    print("wrong-way moves executed: none possible (filtered); attempts by trained robots:",
          sum(r["wrong_way"] for r in runs))

    header = f"{'floor':15s}{'rules':20s}{'n':>3s} | {'A*':>10s} {'follower':>10s} {'rule':>10s} {'hybrid':>10s} | {'IPPO med (range)':>18s} {'steps':>7s} | {'MAPPO med (range)':>18s} {'steps':>7s}"
    print(header)
    for size, rules, n in conditions:
        here = [r for r in runs if (r["floor"], r["rules"], r["robots"]) == (size, rules, n)]
        total = len({r["seed"] for r in here})

        def fixed(driver: str) -> str:
            group = [r for r in here if r["driver"] == driver]
            if not group:
                return "-"
            median = statistics.median(r["censored_ticks"] for r in group)
            return f"{finished(group)}/{total} {median:.0f}"

        cells = []
        for arm in ARMS:
            scores, medians = [], []
            for seed in SEEDS:
                group = [r for r in here if r["driver"] == f"{arm}_s{seed}"]
                scores.append(finished(group))
                medians.append(statistics.median(r["censored_ticks"] for r in group))
            cells.append(
                f"{statistics.median(scores):4.0f}/{total} ({min(scores)}-{max(scores)})"
            )
            cells.append(f"{statistics.median(medians):7.0f}")
        print(f"{size:15s}{rules:20s}{n:3d} | {fixed('astar'):>10s} {fixed('follower'):>10s} "
              f"{fixed('local_rule'):>10s} {fixed('hybrid'):>10s} | {cells[0]:>18s} {cells[1]} | {cells[2]:>18s} {cells[3]}")

    print("\nflat robots per driver group, 21x15 default rules:")
    small = [r for r in runs if r["floor"] == "small" and r["rules"] == "default"]
    for driver in (*FIXED, *ARMS):
        group = [r for r in small if r["driver"].startswith(driver)]
        print(f"  {driver:11s} {sum(r['robots_flat'] for r in group):5d} flat in {len(group)} runs")

    print("\nendings, all trained runs:")
    endings: dict[str, int] = {}
    for run in runs:
        if run["driver"].startswith(ARMS):
            endings[run["ending"]] = endings.get(run["ending"], 0) + 1
    print(" ", endings)


if __name__ == "__main__":
    main()
