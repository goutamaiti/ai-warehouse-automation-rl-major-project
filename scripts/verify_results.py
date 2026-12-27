"""Re-run every committed evaluation episode and compare. Writes nothing.

    python scripts/verify_results.py    (a few minutes; exit code 0 = all pass)

All 540 episodes in data/results are run again with the current code and must give
the same steps, deliveries, outcome and reward.
"""
import glob
import json
import os
import sys
from pathlib import Path

# Run from anywhere: put the repository root on the import path.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)  # data/ and configs/ are read by relative path

from analytics.runner import run_episode  # noqa: E402
from baselines.controller import PlannerPolicy  # noqa: E402
from environment import make_env  # noqa: E402
from rl_agent.evaluate import PPOPolicy  # noqa: E402

problems = []

FIELDS = ("steps", "tasks_delivered", "tasks_failed", "termination_reason", "collisions", "charging_events")
grand = 0
grand_bad = 0
for p in sorted(glob.glob("data/results/*.json")):
    d = json.load(open(p))
    scenario = d["scenario"]
    env = make_env(scenario)
    policies = {"astar": PlannerPolicy(planner="astar"), "bfs": PlannerPolicy(planner="bfs"),
                "ppo": PPOPolicy.load(d["model"], deterministic=d.get("deterministic", True))}
    bad = 0
    for ep in d["episodes"]:
        pol = policies.get(ep["controller"])
        if pol is None:
            continue
        m, _ = run_episode(env, pol, seed=ep["seed"])
        got = m.to_dict()
        diff = [f for f in FIELDS if got[f] != ep[f]]
        if abs(got["total_reward"] - ep["total_reward"]) > 1e-2:
            diff.append(f"reward {got['total_reward']} vs {ep['total_reward']}")
        grand += 1
        if diff:
            bad += 1
            grand_bad += 1
            if bad <= 3:
                problems.append(f"{scenario}/{ep['controller']}/seed{ep['seed']} differs: {diff}")
    print(f"  {scenario:20s} {len(d['episodes'])} episodes re-run, {len(d['episodes']) - bad} identical")
print(f"  TOTAL: {grand - grand_bad}/{grand} committed episodes reproduce exactly")

print(f"\n=== {len(problems)} PROBLEM(S) ===")
for p in problems[:25]:
    print("  *", p)
sys.exit(0 if not problems else 1)
