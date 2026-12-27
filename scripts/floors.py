"""New floors, and how the trained driver does on them without any retraining.

    python -m scripts.floors generate --style fishbone --size medium --seed 3
    python -m scripts.floors add my_plan.png --width 40
    python -m scripts.floors add my_plan.txt
    python -m scripts.floors test fishbone_medium_3 [more names, or --all]

``test`` measures exactly as scripts/evaluate.py does: 30 warehouse minutes a run,
an order every 5 seconds, and the same seeds for every driver. Each floor is run
quiet (half of its robots) and busy (all of them). The learned driver is training
seed 0, the one the site uses, which was trained only on the floors ``small`` and
``large``.

Results go to data/results/floors, and unseen_floors.md there puts them side by side.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import sys
import threading
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import product
from pathlib import Path

from scripts.evaluate import MINUTES, interval, run  # sets one thread per process, so it comes first

from drivers import DRIVERS
from simulation import designs, picture
from simulation.floors import get_floor
from simulation.routes import distance_maps
from simulation.warehouse import SetupError

#: Kept apart from the seeds of training, tuning and scripts/evaluate.py.
FIRST_SEED = 9400
SEEDS = 10
LEARNED = "driver_seed0"
OTHERS = tuple(name for name in DRIVERS if name != "learned")
OUT = Path(__file__).resolve().parents[1] / "data" / "results" / "floors"
LABELS = {LEARNED: "PPO", "classical": "DWA", "astar": "A*"}


def set_ups(name: str) -> list[tuple[str, int, int]]:
    """Quiet and busy: floor, robots, people."""
    most = min(20, len(get_floor(name).docks))
    return [(name, robots, round(robots * 0.6)) for robots in sorted({max(1, most // 2), most})]


def summarise(rows: list[dict]) -> list[dict]:
    out = []
    for robots in sorted({row["robots"] for row in rows}):
        mine = {driver: sorted((r for r in rows if r["robots"] == robots and r["driver"] == driver),
                               key=lambda r: r["seed"]) for driver in (LEARNED, *OTHERS)}
        hours = robots * MINUTES / 60
        entry = {"robots": robots, "people": mine[LEARNED][0]["people"], "drivers": {}, "ppo_gain": {}}
        for driver, runs in mine.items():
            mean, half = interval([r["delivered"] / hours for r in runs])
            bumps = sum(r[f"bumps_{kind}"] for r in runs for kind in ("rack", "robot", "person"))
            entry["drivers"][driver] = {
                "deliveries_per_robot_hour": round(mean, 2), "interval": round(half, 2),
                "bumps_per_km": round(bumps / max(1e-9, sum(r["km"] for r in runs)), 2),
                "stuck_per_robot_hour": round(sum(r["stuck"] for r in runs) / (hours * len(runs)), 2),
            }
        for driver in OTHERS:
            # Both drove the same seeds, so the gain is taken seed by seed.
            base = sum(r["delivered"] for r in mine[driver]) / len(mine[driver])
            gaps = [a["delivered"] - b["delivered"] for a, b in zip(mine[LEARNED], mine[driver])]
            mean, half = interval(gaps)
            entry["ppo_gain"][driver] = (
                {"percent": round(100 * mean / base, 1), "interval": round(100 * half / base, 1)} if base else None
            )
        out.append(entry)
    return out


def measure(name: str, seeds: int, vision: int, workers: int, progress=lambda done, total: None) -> dict:
    distance_maps(name)  # fails here, once, if the floor cannot be run
    drivers = (LEARNED, *OTHERS)
    jobs = list(product(drivers, set_ups(name), (vision,), range(FIRST_SEED, FIRST_SEED + seeds)))
    rows = []
    progress(0, len(jobs))
    with ProcessPoolExecutor(workers) as pool:
        for finished in as_completed([pool.submit(run, job) for job in jobs]):
            rows.append(finished.result())
            progress(len(rows), len(jobs))
    rows.sort(key=lambda r: (r["robots"], r["driver"], r["seed"]))
    floor = get_floor(name)
    return {
        "floor": name, "width": floor.width, "height": floor.height, "minutes": MINUTES, "vision": vision,
        "first_seed": FIRST_SEED, "seeds": seeds, "summary": summarise(rows), "runs": rows,
    }


def results() -> dict[str, dict]:
    return {path.stem: json.loads(path.read_text()) for path in sorted(OUT.glob("*.json"))}


def table() -> str:
    lines = [
        "Written by scripts/floors.py. PPO was trained only on the floors `small` and `large`; none of",
        f"these floors was used for training or tuning. {MINUTES} warehouse minutes per run, the same seeds for",
        "every driver. Deliveries are per robot per hour, mean and 95% interval over the seeds. The gain",
        "is PPO against that driver, seed by seed, with its 95% interval.",
        "",
        "| Floor | Size | Robots | People | Vision | Seeds | Driver | Deliveries | PPO gain | Bumps per km | Stuck per robot hour |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, result in results().items():
        for group in result["summary"]:
            for driver, r in group["drivers"].items():
                gain = group["ppo_gain"].get(driver)
                lines.append(
                    f"| {name} | {result['width']:g} × {result['height']:g} m | {group['robots']} | {group['people']} "
                    f"| {result['vision']}° | {result['seeds']} | {LABELS.get(driver, driver)} "
                    f"| {r['deliveries_per_robot_hour']} ± {r['interval']} "
                    f"| {'' if gain is None else '{percent:+g}% ± {interval:g}'.format(**gain)} "
                    f"| {r['bumps_per_km']} | {r['stuck_per_robot_hour']} |"
                )
    return "\n".join(lines) + "\n"


def keep(result: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{result['floor']}.json").write_text(json.dumps(result, indent=1) + "\n")
    (OUT / "unseen_floors.md").write_text(table(), encoding="utf-8")


def _stop_with_the_site() -> None:
    """End this process and its workers once the site closes our input."""
    def wait() -> None:
        sys.stdin.read()
        for worker in multiprocessing.active_children():
            worker.terminate()
        os._exit(1)

    threading.Thread(target=wait, daemon=True).start()


def _saved(name: str, text: str) -> None:
    final, notes = designs.save(name, text)
    print("\n".join(notes))
    print((designs.FOLDER / f"{final}.txt").read_text())
    print(f"Saved as {final}. Test it with: python -m scripts.floors test {final}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("generate", help="make a new floor")
    make.add_argument("--style", choices=designs.STYLES, default="rows")
    make.add_argument("--size", choices=designs.SIZES, default="medium")
    make.add_argument("--seed", type=int, default=0)
    add = commands.add_parser("add", help="add a floor from a picture or a text drawing")
    add.add_argument("file", type=Path)
    add.add_argument("--width", type=int, default=40, help="metres from left to right, for a picture")
    add.add_argument("--name")
    test = commands.add_parser("test", help="run the trained driver and the others on saved floors")
    test.add_argument("floors", nargs="*")
    test.add_argument("--all", action="store_true", help="every saved floor that has no result yet")
    test.add_argument("--seeds", type=int, default=SEEDS)
    test.add_argument("--vision", type=int, choices=(180, 360), default=360)
    test.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    test.add_argument("--json", action="store_true", help="progress as JSON lines, for the site")
    args = parser.parse_args()

    try:
        if args.command == "generate":
            _saved(f"{args.style}_{args.size}_{args.seed}", designs.generate(args.style, args.size, args.seed))
        elif args.command == "add":
            text = (
                args.file.read_text() if args.file.suffix.lower() == ".txt"
                else picture.read(args.file.read_bytes(), args.width)
            )
            _saved(args.name or args.file.stem, text)
        else:
            if args.json:
                _stop_with_the_site()
            if args.seeds < 2:
                raise designs.DesignError("A test needs at least 2 seeds.")
            names = args.floors or ([n for n in designs.saved() if n not in results()] if args.all else [])
            if not names:
                raise designs.DesignError("There is no floor to test. Name one, or use --all.")
            for name in names:
                if designs.load(name) is None:
                    raise designs.DesignError(f"There is no saved floor called {name}.")
                def progress(done, total, name=name):
                    line = json.dumps({"done": done, "total": total}) if args.json else f"\r{name}: {done} of {total} runs"
                    print(line, end="\n" if args.json or done == total else "", flush=True)

                keep(measure(name, args.seeds, args.vision, args.workers, progress))
            if not args.json:
                print(table())
    except (designs.DesignError, SetupError, OSError) as problem:
        sys.exit(str(problem))


if __name__ == "__main__":
    main()
