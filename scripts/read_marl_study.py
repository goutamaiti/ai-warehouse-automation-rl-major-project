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


def verdict() -> None:
    """The preregistered tests, on 21x15 default rules at 5 and 8 robots."""
    first, both = load(["first"]), load(["first", "second"])

    def group(runs: list[dict], driver: str, n: int) -> list[dict]:
        return [
            r for r in runs
            if r["driver"] == driver and r["floor"] == "small"
            and r["rules"] == "default" and r["robots"] == n
        ]

    def censored(runs: list[dict]) -> float:
        return statistics.median(r["censored_ticks"] for r in runs)

    hybrid_median = {n: censored(group(first, "hybrid", n)) for n in (5, 8)}
    print("\npreregistered tests, 21x15 default rules")
    for n in (5, 8):
        print(f"  {n} robots, runs finished of 40: A* {finished(group(both, 'astar', n))}, "
              f"follower {finished(group(both, 'follower', n))}, "
              f"rule {finished(group(both, 'local_rule', n))}, "
              f"hybrid {finished(group(both, 'hybrid', n))}")
    for arm in ARMS:
        drivers = [f"{arm}_s{seed}" for seed in SEEDS]
        print(f"  {arm}")
        p1 = True
        for n, need in ((5, 9), (8, 8)):
            score = statistics.median(finished(group(first, d, n)) for d in drivers)
            steps = statistics.median(censored(group(first, d, n)) for d in drivers)
            good = score >= need and steps < hybrid_median[n]
            p1 = p1 and good
            print(f"    P1 {n} robots: median seed {score:.0f}/10 (need {need}), "
                  f"{steps:.0f} steps (hybrid {hybrid_median[n]:.0f}): {'pass' if good else 'FAIL'}")
        verdicts = {"P1": p1}
        for label, rival in (("P2 beat the hybrid", "hybrid"), ("P3 beat the rule", "local_rule")):
            passed = True
            for n in (5, 8):
                theirs = finished(group(both, rival, n))
                mine = [finished(group(both, d, n)) for d in drivers]
                wins = sum(m > theirs for m in mine)
                passed = passed and wins >= 4
                print(f"    {label}, {n} robots: {mine} against {theirs}: {wins} of 5 seeds more")
            print(f"    {label}: {'pass' if passed else 'FAIL'}")
            verdicts[label[:2]] = passed
        mine = sum(r["robots_flat"] for d in drivers for n in (5, 8) for r in group(both, d, n)) / len(drivers)
        theirs = sum(r["robots_flat"] for n in (5, 8) for r in group(both, "hybrid", n))
        verdicts["P4"] = mine <= theirs
        print(f"    P4 flat robots per training seed {mine:.1f}, hybrid {theirs}: "
              f"{'pass' if verdicts['P4'] else 'FAIL'} (a wrong-way move cannot execute)")
        print(f"    outcome: {verdicts}")
    print("  MAPPO against IPPO, median seed, runs finished of 40:")
    for n in (5, 8):
        scores = {
            arm: statistics.median(finished(group(both, f"{arm}_s{seed}", n)) for seed in SEEDS)
            for arm in ARMS
        }
        print(f"    {n} robots: {scores}")


if __name__ == "__main__":
    main()
    if len(sys.argv) > 2:
        verdict()
