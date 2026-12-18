"""Reads the committed results in the repository (read-only) into facts_results.json for figures_bw.py."""
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).parent

REPO = Path(r"L:\Major_Project\ai-warehouse-automation-rl-major-project")

facts = {}
for scenario in ("simple_static", "default", "complex_static", "dynamic_obstacles", "battery_constrained", "battery_tuned"):
    data = json.loads((REPO / "data/results" / f"{scenario}_ppo_vs_baselines.json").read_text(encoding="utf-8"))
    rows = {}
    for s in data["summaries"]:
        get = lambda k: (s[k]["mean"], s[k].get("ci95")) if isinstance(s.get(k), dict) and s[k].get("n") else (None, None)
        rows[s["controller"]] = {
            "success": f"{s['n_successful']}/{s['n_episodes']}",
            "steps": get("steps"), "path_efficiency": get("path_efficiency"),
            "collisions": get("collisions"), "energy": get("energy_consumed"),
            "charging": get("charging_events"), "reward": get("total_reward"),
        }
    facts[scenario] = rows
(HERE / "facts_results.json").write_text(json.dumps(facts, indent=1), encoding="utf-8")
for scenario, rows in facts.items():
    print(scenario, {k: (v["success"], round(v["steps"][0], 2) if v["steps"][0] else None, round(v["collisions"][0], 2)) for k, v in rows.items()})
for folder in ("seeds", "ablation", "stability"):
    p = REPO / "data" / folder / "summary.md"
    print("=====", folder)
    print(p.read_text(encoding="utf-8")[:2600])
print("training curves:", [p.name for p in (REPO / "data/training").glob("*.json")])
print(json.loads((REPO / "data/dijkstra/summary.json").read_text())["identical_to_bfs_every_episode"])
