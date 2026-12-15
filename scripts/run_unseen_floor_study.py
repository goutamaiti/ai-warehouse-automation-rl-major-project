"""Does a PPO policy work on a floor it was never trained on?

    python scripts/run_unseen_floor_study.py

Each static-floor policy (trained on simple_static, default or complex_static,
three training seeds each) drives every static floor on the same 30 seeds as the
published tables (1000-1029), with A* on each floor for reference. Answers the
question "did the robot just memorise its training map?".

On its own training floor, seed 0 of every policy, and A*, must reproduce the
committed figures in data/results/ exactly before anything else is read. Writes
only data/unseen_floor/summary.json and refuses to overwrite it, so committed
results cannot be touched.
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.run_dijkstra_dqn_study import SEEDS, committed, mean, run  # noqa: E402

#: floor -> (size, policy trained on it, its three training seeds)
FLOORS = {
    "simple_static": ("15x11", "ppo_simple"),
    "default": ("21x15", "ppo_default"),
    "complex_static": ("31x21", "ppo_complex"),
}
SEED_SUFFIX = {0: "", 1: "_seed1", 2: "_seed2"}


def jobs() -> list[tuple[str, str]]:
    out = [("astar", floor) for floor in FLOORS]
    for _size, tag in FLOORS.values():
        for suffix in SEED_SUFFIX.values():
            out += [(tag + suffix, floor) for floor in FLOORS]
    return out


def reproduction_gate(rows: list[dict]) -> None:
    """Seed-0 policies on their own floor, and A*, must match data/results/ exactly."""
    for floor, (_size, tag) in FLOORS.items():
        published = committed(floor)
        for name, key in ((tag, "ppo"), ("astar", "astar")):
            row = next(r for r in rows if r["controller"] == name and r["scenario"] == floor)
            if (row["n_successful"], mean(row["steps"])) != (
                published[key]["n_successful"], mean(published[key]["steps"])
            ):
                raise SystemExit(f"{floor}/{name} does not reproduce the committed result")
    print("reproduction gate passed: every seed-0 policy on its own floor, and A*")


def main() -> None:
    out = ROOT / "data" / "unseen_floor" / "summary.json"
    if out.exists():
        raise SystemExit(f"{out} already exists; results are never overwritten")
    with ProcessPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(run, jobs()))
    reproduction_gate(rows)

    trained_on = {tag + sfx: floor for floor, (_s, tag) in FLOORS.items() for sfx in SEED_SUFFIX.values()}
    for r in rows:
        r["trained_on"] = trained_on.get(r["controller"])
        r["unseen_floor"] = r["trained_on"] is not None and r["trained_on"] != r["scenario"]

    print(f"\n{'policy':22s}{'trained on':16s}{'tested on':16s}{'success':>9s}{'steps':>9s}{'A* steps':>10s}")
    astar = {r["scenario"]: mean(r["steps"]) for r in rows if r["controller"] == "astar"}
    for r in rows:
        if r["controller"] == "astar":
            continue
        steps = mean(r["steps"])
        print(f"{r['controller']:22s}{r['trained_on']:16s}{r['scenario']:16s}"
              f"{r['n_successful']:>4d}/{r['n_episodes']:<4d}{'-' if steps is None else f'{steps:.2f}':>9s}"
              f"{astar[r['scenario']]:>10.2f}")

    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "question": "Does a PPO policy trained on one static floor work on static floors it never saw?",
        "seeds": SEEDS,
        "floors": {floor: size for floor, (size, _tag) in FLOORS.items()},
        "summaries": rows,
    }
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print("\nwrote", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
