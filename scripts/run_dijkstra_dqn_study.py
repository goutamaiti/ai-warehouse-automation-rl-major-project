"""Dijkstra and DQN against the existing controllers, on the published episodes.

    python scripts/run_dijkstra_dqn_study.py dijkstra   # A*, BFS, Dijkstra, 6 scenarios
    python scripts/run_dijkstra_dqn_study.py dqn        # DQN, PPO, A* on default

Every controller runs the same 30 seeds as the published tables (1000-1029). A*
and PPO must reproduce the committed figures exactly before anything else is
read. Writes only data/dijkstra/ and data/dqn/, and refuses to overwrite either,
so the committed results in data/results/ cannot be touched.
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SEEDS = list(range(1000, 1030))
SCENARIOS = (
    "simple_static", "default", "complex_static",
    "dynamic_obstacles", "battery_constrained", "battery_tuned",
)
PPO_DEFAULT = {0: "ppo_default", 1: "ppo_default_seed1", 2: "ppo_default_seed2"}
DQN_SEEDS = (0, 1, 2)


class DQNPolicy:
    """Lets a Stable-Baselines3 DQN drive the simulation, greedily."""

    name = "dqn"

    def __init__(self, path: Path) -> None:
        from stable_baselines3 import DQN

        self.model = DQN.load(path, device="cpu")

    def reset(self, env, seed: int) -> None:
        """A feed-forward network has nothing to reset."""

    def act(self, observation, env) -> int:
        action, _ = self.model.predict(observation, deterministic=True)
        return int(action)


def make_policy(name: str):
    from baselines.controller import PlannerPolicy

    if name in ("astar", "bfs", "dijkstra"):
        return PlannerPolicy(planner=name)
    if name.startswith("ppo"):
        from rl_agent.evaluate import PPOPolicy

        return PPOPolicy.load(ROOT / "rl_agent" / "models" / f"{name}.zip")
    return DQNPolicy(ROOT / "rl_agent" / "models" / f"{name}.zip")


def run(job: tuple[str, str]) -> dict:
    import torch

    from analytics.metrics import summarise
    from analytics.runner import run_episode
    from environment import make_env

    torch.set_num_threads(1)
    controller, scenario = job
    env = make_env(scenario, configs_dir=str(ROOT / "configs"))
    policy = make_policy(controller)
    episodes, expanded, seconds = [], [], []
    for seed in SEEDS:
        began = time.perf_counter()
        metrics, _ = run_episode(env, policy, seed)
        seconds.append(time.perf_counter() - began)
        episodes.append(metrics)
        expanded.append(getattr(policy, "nodes_expanded", None))
    summary = summarise(episodes)
    summary["controller"] = controller
    if expanded[0] is not None:
        summary["nodes_expanded_per_episode"] = round(statistics.mean(expanded), 1)
    summary["seconds_per_episode"] = round(statistics.mean(seconds), 4)
    summary["per_episode_steps"] = [e.steps for e in episodes]
    summary["per_episode_success"] = [e.success for e in episodes]
    return {"scenario": scenario, **summary}


def mean(entry) -> float | None:
    return entry["mean"] if isinstance(entry, dict) and entry.get("n") else None


def committed(scenario: str) -> dict:
    payload = json.loads(
        (ROOT / "data" / "results" / f"{scenario}_ppo_vs_baselines.json").read_text(encoding="utf-8")
    )
    return {s["controller"]: s for s in payload["summaries"]}


def check_against_committed(rows: list[dict], names: tuple[str, ...]) -> None:
    """The reproduction gate: nothing is read until these match exactly."""
    for row in rows:
        published = committed(row["scenario"])
        name = row["controller"]
        if name not in names or name not in published:
            continue
        mine, theirs = mean(row["steps"]), mean(published[name]["steps"])
        if row["n_successful"] != published[name]["n_successful"] or mine != theirs:
            raise SystemExit(
                f"{row['scenario']}/{name} does not reproduce the committed result: "
                f"{row['n_successful']} and {mine} against {published[name]['n_successful']} and {theirs}"
            )
    print("reproduction gate passed:", ", ".join(names))


def write(folder: str, payload: dict) -> None:
    out = ROOT / "data" / folder / "summary.json"
    if out.exists():
        raise SystemExit(f"{out} already exists; results are never overwritten")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print("wrote", out.relative_to(ROOT))


def table(rows: list[dict]) -> None:
    print(f"{'scenario':20s}{'controller':22s}{'success':>9s}{'steps':>9s}{'path eff':>10s}"
          f"{'collisions':>11s}{'expanded':>10s}{'s/episode':>11s}")
    for r in rows:
        steps, eff = mean(r.get("steps")), mean(r.get("path_efficiency"))
        print(f"{r['scenario']:20s}{r['controller']:22s}{r['n_successful']:>4d}/{r['n_episodes']:<4d}"
              f"{'-' if steps is None else f'{steps:.2f}':>9s}{'-' if eff is None else f'{eff:.3f}':>10s}"
              f"{mean(r['collisions']):>11.2f}{str(r.get('nodes_expanded_per_episode', '-')):>10s}"
              f"{r['seconds_per_episode']:>11.4f}")


def dijkstra() -> None:
    jobs = [(c, s) for s in SCENARIOS for c in ("astar", "bfs", "dijkstra")]
    with ProcessPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(run, jobs))
    check_against_committed(rows, ("astar", "bfs"))
    table(rows)
    same = all(
        r["per_episode_steps"] == next(
            x for x in rows if x["scenario"] == r["scenario"] and x["controller"] == "bfs"
        )["per_episode_steps"]
        for r in rows if r["controller"] == "dijkstra"
    )
    print("Dijkstra matches BFS step for step on every episode:", same)
    write("dijkstra", {"seeds": SEEDS, "identical_to_bfs_every_episode": same, "summaries": rows})


def dqn() -> None:
    names = ["astar", *PPO_DEFAULT.values()]
    for seed in DQN_SEEDS:
        names += [f"dqn_default_s{seed}", f"dqn_default_s{seed}_best/best_model"]
    with ProcessPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(run, [(n, "default") for n in names]))
    for row in rows:
        if row["controller"] in PPO_DEFAULT.values():
            row["controller_label"] = row["controller"]
    published = committed("default")
    ppo = next(r for r in rows if r["controller"] == "ppo_default")
    if ppo["n_successful"] != published["ppo"]["n_successful"] or mean(ppo["steps"]) != mean(published["ppo"]["steps"]):
        raise SystemExit("ppo_default does not reproduce the committed default result")
    check_against_committed(rows, ("astar",))
    print("reproduction gate passed: ppo_default")
    table(rows)
    write("dqn", {"seeds": SEEDS, "scenario": "default", "summaries": rows})


if __name__ == "__main__":
    {"dijkstra": dijkstra, "dqn": dqn}[sys.argv[1]]()
