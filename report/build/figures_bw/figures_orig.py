"""Every figure in the report, drawn from the committed data in the repository."""
import json
import sys
from pathlib import Path

# (pylib path from the original scratchpad not needed)
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

REPO = Path(r"L:\Major_Project\ai-warehouse-automation-rl-major-project")
sys.path.insert(0, str(REPO))
HERE = Path(__file__).parent
OUT = HERE / "fig"
OUT.mkdir(exist_ok=True)

plt.rcParams.update({
    "font.family": "Times New Roman", "font.size": 11, "axes.titlesize": 12,
    "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 220,
    "axes.grid": True, "grid.alpha": 0.25, "legend.frameon": False,
})
INK = "#1f2937"
C = {"ppo": "#2563eb", "astar": "#16a34a", "bfs": "#a3a3a3", "dijkstra": "#7c3aed", "dqn": "#ea580c",
     "rule": "#ca8a04", "hybrid": "#db2777", "follower": "#9ca3af", "ippo": "#0891b2", "mappo": "#1d4ed8"}


def save(fig, name):
    fig.savefig(OUT / name, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("wrote", name)


# ---------------------------------------------------------------- diagrams
def box(ax, x, y, w, h, text, fc="#eef2ff", ec="#4338ca", size=10, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=fc, ec=ec, lw=1.2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size,
            fontweight="bold" if bold else "normal", color=INK, wrap=True)


def arrow(ax, a, b, text=None, both=False, off=(0, 0), style="-|>", color="#374151"):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="<|-|>" if both else style, mutation_scale=12,
                                 lw=1.2, color=color, shrinkA=2, shrinkB=2))
    if text:
        ax.text((a[0] + b[0]) / 2 + off[0], (a[1] + b[1]) / 2 + off[1], text, fontsize=8.5,
                ha="center", va="center", color="#374151", style="italic")


def canvas(w, h, size):
    fig, ax = plt.subplots(figsize=size)
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


def fig_architecture():
    fig, ax = canvas(10, 8.4, (8, 6.7))
    box(ax, 2.5, 7.3, 5, 0.8, "Website (React 18 + Vite)\nHome · Test a plan · Watch it run · Live floor · Research", fc="#ecfeff", ec="#0891b2", size=9.5)
    box(ax, 2.5, 5.9, 5, 0.8, "FastAPI backend\nscenarios · replays · live runs · fleet session", fc="#f0fdf4", ec="#16a34a", size=9.5)
    box(ax, 0.2, 4.1, 3.0, 1.1, "Controllers\nPPO · DQN · MARL team\nA* · BFS · Dijkstra", fc="#fef3c7", ec="#ca8a04", size=9.5)
    box(ax, 3.5, 4.1, 3.0, 1.1, "Analytics\nshared episode runner\nmetrics · 95% CI", fc="#fef3c7", ec="#ca8a04", size=9.5)
    box(ax, 6.8, 4.1, 3.0, 1.1, "Recorder\nreplays as JSON\nfor the website", fc="#fef3c7", ec="#ca8a04", size=9.5)
    box(ax, 2.5, 2.6, 5, 0.9, "Gymnasium environment\n37-number observation · 5 actions · shaped reward", size=9.5)
    box(ax, 2.5, 1.2, 5, 0.9, "Warehouse simulation engine\nall movement, pickup, delivery, charging, collisions", fc="#fee2e2", ec="#dc2626", size=9.5)
    for i, t in enumerate(("layout", "robot", "tasks", "obstacles", "fleet")):
        box(ax, 0.6 + i * 1.8, 0.05, 1.5, 0.6, t, fc="#f3f4f6", ec="#6b7280", size=9)
    arrow(ax, (5, 7.3), (5, 6.7), "HTTP / JSON", both=True, off=(0.9, 0))
    arrow(ax, (4.2, 5.9), (1.7, 5.2))
    arrow(ax, (5, 5.9), (5, 5.2))
    arrow(ax, (5.8, 5.9), (8.3, 5.2))
    arrow(ax, (1.7, 4.1), (3.6, 3.5), "action", off=(-0.4, 0.1))
    arrow(ax, (5, 4.1), (5, 3.5))
    arrow(ax, (8.3, 4.1), (6.4, 3.5))
    arrow(ax, (5, 2.6), (5, 2.1), "step()", off=(0.55, 0))
    for i in range(5):
        arrow(ax, (5, 1.2), (1.35 + i * 1.8, 0.65), color="#9ca3af")
    save(fig, "fig_architecture.png")


def fig_dataflow():
    fig, ax = canvas(12, 3.4, (9, 2.6))
    items = [("configs/\n<scenario>.yaml", "#f3f4f6", "#6b7280"), ("Scenario\nconfig", "#eef2ff", "#4338ca"),
             ("Simulation +\nenvironment", "#fee2e2", "#dc2626"), ("Training\nPPO / DQN", "#fef3c7", "#ca8a04"),
             ("Saved model\n(.zip)", "#f3f4f6", "#6b7280"), ("Episode runner\n30 paired seeds", "#fef3c7", "#ca8a04"),
             ("data/results\nJSON + tables", "#f0fdf4", "#16a34a"), ("Website\ncharts, replays", "#ecfeff", "#0891b2")]
    pos = [(0.1, 2.0), (1.6, 2.0), (3.1, 2.0), (4.6, 2.6), (6.1, 2.6), (4.6, 0.6), (7.6, 1.2), (9.6, 1.2)]
    w, h = 1.3, 0.85
    for (t, fc, ec), (x, y) in zip(items, pos):
        box(ax, x, y, w if t[0] != "W" else 1.6, h, t, fc=fc, ec=ec, size=9)
    arrow(ax, (1.4, 2.42), (1.6, 2.42))
    arrow(ax, (2.9, 2.42), (3.1, 2.42))
    arrow(ax, (4.4, 2.6), (4.6, 3.0))
    arrow(ax, (5.9, 3.02), (6.1, 3.02))
    arrow(ax, (4.4, 2.2), (4.6, 1.2))
    arrow(ax, (6.75, 2.6), (5.6, 1.45))
    arrow(ax, (5.9, 1.0), (7.6, 1.55))
    arrow(ax, (8.9, 1.62), (9.6, 1.62))
    save(fig, "fig_dataflow.png")


def fig_mdp():
    fig, ax = canvas(10, 4.6, (8, 3.7))
    box(ax, 0.4, 1.6, 3.0, 1.5, "Agent\nPPO / DQN policy\nMLP 128 × 128", fc="#eef2ff", ec="#4338ca", size=11, bold=False)
    box(ax, 6.6, 1.6, 3.0, 1.5, "Environment\nwarehouse grid,\nrobot, tasks, traffic", fc="#fee2e2", ec="#dc2626", size=11)
    ax.add_patch(FancyArrowPatch((3.4, 2.85), (6.6, 2.85), arrowstyle="-|>", mutation_scale=14, lw=1.4, color=INK))
    ax.text(5, 3.1, "action  aₜ ∈ {up, down, left, right, wait}", ha="center", fontsize=10)
    ax.add_patch(FancyArrowPatch((6.6, 1.9), (3.4, 1.9), arrowstyle="-|>", mutation_scale=14, lw=1.4, color=INK))
    ax.text(5, 1.45, "observation sₜ₊₁ (37 numbers)", ha="center", fontsize=10)
    ax.add_patch(FancyArrowPatch((8.1, 1.6), (1.9, 1.6), connectionstyle="arc3,rad=-0.45",
                                 arrowstyle="-|>", mutation_scale=14, lw=1.4, color="#16a34a"))
    ax.text(5, 0.25, "reward rₜ₊₁ = −step + progress shaping + pickup + delivery − collision − energy − …",
            ha="center", fontsize=9.5, color="#166534")
    ax.text(5, 4.25, "Robot position, target, shortest-path distance, battery, payload, nearest charger, 5×5 local patch",
            ha="center", fontsize=9, style="italic", color="#374151")
    save(fig, "fig_mdp.png")


def fig_marl():
    fig, ax = canvas(10, 5.2, (8, 4.2))
    for i in range(4):
        box(ax, 0.2, 4.2 - i * 1.15, 1.9, 0.8, f"Robot {i + 1}" if i < 3 else "Robot N", fc="#f3f4f6", ec="#6b7280", size=9.5)
        arrow(ax, (2.1, 4.6 - i * 1.15), (3.5, 2.6), color="#9ca3af")
    ax.text(2.75, 4.95, "local view, 76 numbers:\nroute arrows, 5×5 map patch,\nsigned patch of nearby robots", fontsize=8.5, ha="center", style="italic")
    box(ax, 3.5, 1.9, 2.6, 1.4, "One shared actor\n(same weights for\nevery robot)", fc="#eef2ff", ec="#4338ca", size=10)
    box(ax, 7.0, 3.5, 2.8, 1.3, "Critic\nIPPO: local view only\nMAPPO: + 38-number\nfloor summary", fc="#fef3c7", ec="#ca8a04", size=9)
    box(ax, 7.0, 0.5, 2.8, 1.3, "Classical rules\nassign orders, pick goals,\nenforce one-way lanes", fc="#f0fdf4", ec="#16a34a", size=9)
    arrow(ax, (6.1, 2.9), (7.0, 3.9), "value (training only)", off=(-0.1, 0.35))
    arrow(ax, (7.0, 1.2), (6.1, 2.2), "goal of each robot", off=(-0.15, -0.35))
    arrow(ax, (4.8, 1.9), (4.8, 0.7))
    ax.text(4.8, 0.4, "one move per robot per tick", ha="center", fontsize=9)
    save(fig, "fig_marl.png")


def fig_usecase():
    fig, ax = canvas(10, 6.6, (8, 5.3))
    ax.add_patch(FancyBboxPatch((2.6, 0.2), 4.8, 6.2, boxstyle="round,pad=0.02,rounding_size=0.2", fc="white", ec="#6b7280", lw=1.2))
    ax.text(5, 6.15, "FloorCheck system", ha="center", fontsize=11, fontweight="bold")

    def actor(x, y, name):
        ax.add_patch(plt.Circle((x, y + 0.75), 0.17, fill=False, lw=1.3))
        ax.plot([x, x], [y + 0.58, y + 0.15], color=INK, lw=1.3)
        ax.plot([x - 0.3, x + 0.3], [y + 0.45, y + 0.45], color=INK, lw=1.3)
        ax.plot([x, x - 0.22], [y + 0.15, y - 0.2], color=INK, lw=1.3)
        ax.plot([x, x + 0.22], [y + 0.15, y - 0.2], color=INK, lw=1.3)
        ax.text(x, y - 0.45, name, ha="center", fontsize=9.5)

    cases = ["Draw a floor and test a plan", "Watch a recorded run", "Run the Live floor",
             "Add normal / urgent orders", "Compare PPO, A*, BFS", "Read the research results", "Train and evaluate models"]
    ys = [5.5, 4.75, 4.0, 3.25, 2.5, 1.75, 0.9]
    for t, y in zip(cases, ys):
        ax.add_patch(matplotlib.patches.Ellipse((5, y), 4.2, 0.6, fc="#eef2ff", ec="#4338ca", lw=1.1))
        ax.text(5, y, t, ha="center", va="center", fontsize=9.5)
    actor(0.9, 4.0, "Warehouse planner")
    actor(9.1, 3.6, "Researcher /\nstudent")
    actor(0.9, 1.2, "Examiner")
    for y in ys[:6]:
        ax.plot([1.25, 2.9], [4.4, y], color="#9ca3af", lw=0.9)
    for y in (ys[1], ys[4], ys[5]):
        ax.plot([0.75 + 0.5, 2.9], [1.6, y], color="#9ca3af", lw=0.9)
    for y in (ys[4], ys[5], ys[6], ys[2]):
        ax.plot([8.75, 7.1], [4.0, y], color="#9ca3af", lw=0.9)
    save(fig, "fig_usecase.png")


def fig_sequence():
    fig, ax = canvas(10, 6.4, (8, 5.1))
    names = ["User", "Website", "FastAPI", "Fleet session", "Controller", "Engine"]
    xs = np.linspace(0.8, 9.2, len(names))
    for x, n in zip(xs, names):
        box(ax, x - 0.7, 5.7, 1.4, 0.55, n, fc="#eef2ff", ec="#4338ca", size=9.5)
        ax.plot([x, x], [0.2, 5.7], color="#9ca3af", lw=0.9, ls="--")
    msgs = [(0, 1, "press Play / add order"), (1, 2, "POST /api/fleet/task"), (2, 3, "add_request()"),
            (3, 4, "assign nearest idle robot"), (4, 5, "move for each robot"), (5, 4, "step facts"),
            (3, 2, "state: robots, queue, timer"), (2, 1, "stream / poll JSON"), (1, 0, "redraw floor, tick queue")]
    y = 5.3
    for a, b, t in msgs:
        ax.add_patch(FancyArrowPatch((xs[a], y), (xs[b], y), arrowstyle="-|>", mutation_scale=11, lw=1.1,
                                     color=INK if b > a else "#16a34a", ls="-" if b > a else "--"))
        ax.text((xs[a] + xs[b]) / 2, y + 0.1, t, ha="center", fontsize=8.5)
        y -= 0.56
    save(fig, "fig_sequence.png")


# ---------------------------------------------------------------- floors
FLOOR_CMAP = ListedColormap(["#ffffff", "#374151", "#a16207", "#fde68a", "#3b82f6", "#22c55e"])


def draw_floor(ax, grid, title, directions=None):
    ax.imshow(grid, cmap=FLOOR_CMAP, vmin=-0.5, vmax=5.5, interpolation="nearest")
    h, w = grid.shape
    ax.set_xticks(np.arange(-0.5, w, 1), minor=True)
    ax.set_yticks(np.arange(-0.5, h, 1), minor=True)
    ax.grid(which="minor", color="#e5e7eb", lw=0.3)
    ax.grid(which="major", visible=False)
    ax.tick_params(which="both", length=0, labelbottom=False, labelleft=False)
    ax.set_title(title, fontsize=11)
    if directions is not None:
        d = {1: (0.35, 0), 2: (-0.35, 0), 3: (0, 0.35), 4: (0, -0.35)}
        for r in range(h):
            for c in range(w):
                if directions[r, c] in d and grid[r, c] in (0, 3):
                    dx, dy = d[directions[r, c]]
                    ax.annotate("", (c + dx, r + dy), (c - dx, r - dy),
                                arrowprops=dict(arrowstyle="-|>", lw=0.5, color="#6b7280", mutation_scale=4))


def legend_floor(fig):
    from matplotlib.patches import Patch
    names = ["aisle", "wall", "shelf", "pickup point", "packing station", "charger"]
    fig.legend([Patch(fc=FLOOR_CMAP(i), ec="#9ca3af") for i in range(6)], names, loc="lower center",
               ncol=6, fontsize=9.5, bbox_to_anchor=(0.5, -0.04))


def fig_floors():
    from simulation.config import find_scenario, load_scenario
    from simulation.warehouse import build_layout
    fig, axes = plt.subplots(1, 3, figsize=(10, 3.4), gridspec_kw={"width_ratios": [15, 21, 31]})
    for ax, (name, label) in zip(axes, (("simple_static", "simple_static (15 × 11)"),
                                        ("default", "default (21 × 15)"), ("complex_static", "complex_static (31 × 21)"))):
        layout = build_layout(load_scenario(find_scenario(name, str(REPO / "configs"))).layout)
        draw_floor(ax, np.asarray(layout.grid), label)
    legend_floor(fig)
    save(fig, "fig_floors.png")


def fig_fleet_floors():
    from simulation.config import find_scenario, load_scenario
    from simulation.rmfs import RmfsConfig, build_rmfs_layout
    from simulation.warehouse import build_layout
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.9), gridspec_kw={"width_ratios": [21, 46 * 15 / 30 * 1.0 + 2]})
    small = build_layout(load_scenario(find_scenario("default", str(REPO / "configs"))).layout)
    draw_floor(axes[0], np.asarray(small.grid), "Small floor, 21 × 15 (up to 8 robots)")
    big, dirs = build_rmfs_layout(RmfsConfig())
    draw_floor(axes[1], np.asarray(big.grid), "Fulfilment floor, 46 × 30, one-way lanes (up to 20)", directions=np.asarray(dirs))
    legend_floor(fig)
    save(fig, "fig_fleet_floors.png")


# ---------------------------------------------------------------- results
FACTS = json.loads((HERE / "facts_results.json").read_text())


def bars(ax, groups, series, values, errs=None, colors=None, fmt="{:.1f}", label_on=True, width=None):
    n = len(series)
    width = width or 0.8 / n
    x = np.arange(len(groups))
    for i, s in enumerate(series):
        v = [values[g][i] for g in range(len(groups))]
        e = None if errs is None else [errs[g][i] for g in range(len(groups))]
        b = ax.bar(x + (i - (n - 1) / 2) * width, v, width, yerr=e, capsize=3, color=colors[i], label=s,
                   error_kw={"lw": 0.9})
        if label_on:
            for rect, val in zip(b, v):
                ax.text(rect.get_x() + rect.get_width() / 2, rect.get_height(), fmt.format(val), ha="center",
                        va="bottom", fontsize=7.8)
    ax.set_xticks(x, groups)
    ax.grid(axis="x", visible=False)


def fig_training_ppo():
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4))
    for name, label, col in (("ppo_simple", "simple_static", "#93c5fd"), ("ppo_complex", "complex_static", "#2563eb"),
                             ("ppo_battery_long_s0", "battery_tuned", "#ea580c")):
        d = json.loads((REPO / "data/training" / f"{name}.json").read_text())
        t = [p["timesteps"] / 1e6 for p in d["points"]]
        axes[0].plot(t, [p["success_rate"] * 100 for p in d["points"]], marker="o", ms=3, color=col, label=label)
        axes[1].plot(t, [p["reward_mean"] for p in d["points"]], marker="o", ms=3, color=col, label=label)
    axes[0].set(xlabel="training steps (millions)", ylabel="evaluation success (%)", title="Success during training")
    axes[1].set(xlabel="training steps (millions)", ylabel="mean episode reward", title="Reward during training")
    axes[0].legend(fontsize=9)
    save(fig, "fig_training_ppo.png")


def fig_dqn():
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4))
    for tag, label, col, ls in (("ppo_default_seed1", "PPO seed 1", C["ppo"], "-"), ("ppo_default_seed2", "PPO seed 2", "#60a5fa", "-"),
                                ("dqn_default_s0", "DQN seed 0", C["dqn"], "--"), ("dqn_default_s1", "DQN seed 1", "#f59e0b", "--"),
                                ("dqn_default_s2", "DQN seed 2", "#b45309", "--")):
        d = np.load(REPO / "data/logs" / tag / "eval/evaluations.npz")
        t = d["timesteps"] / 1000
        axes[0].plot(t, d["results"].mean(1), ls=ls, color=col, label=label, marker="o", ms=2.5)
        axes[1].plot(t, d["ep_lengths"].mean(1), ls=ls, color=col, label=label, marker="o", ms=2.5)
    axes[0].set(xlabel="training steps (thousands)", ylabel="mean evaluation reward", title="Reward, default floor")
    axes[1].set(xlabel="training steps (thousands)", ylabel="mean episode length (steps)", title="Episode length, default floor")
    axes[1].axhline(27.87, color=C["astar"], lw=1, ls=":")
    axes[1].text(300, 31, "A* on the test episodes: 27.87", ha="right", fontsize=8.5, color=C["astar"])
    axes[0].legend(fontsize=8.5, ncol=2)
    save(fig, "fig_dqn_ppo.png")


def fig_static():
    fig, ax = plt.subplots(figsize=(8, 3.2))
    groups = ["simple_static", "default", "complex_static"]
    vals = [[FACTS[g][c]["steps"][0] for c in ("ppo", "astar", "bfs")] for g in groups]
    errs = [[FACTS[g][c]["steps"][1] for c in ("ppo", "astar", "bfs")] for g in groups]
    bars(ax, groups, ["PPO", "A*", "BFS"], vals, errs, [C["ppo"], C["astar"], C["bfs"]], fmt="{:.2f}")
    ax.set(ylabel="mean steps per episode (30 episodes)")
    ax.legend(ncol=3, fontsize=9)
    save(fig, "fig_static.png")


def fig_dynamic():
    fig, axes = plt.subplots(1, 3, figsize=(10, 3.1))
    g = FACTS["dynamic_obstacles"]
    names, cols = ("ppo", "astar", "bfs"), [C["ppo"], C["astar"], C["bfs"]]
    for ax, key, lab in zip(axes, ("steps", "path_efficiency", "collisions"), ("steps per episode", "path efficiency", "collisions per episode")):
        v = [g[n][key][0] for n in names]
        e = [g[n][key][1] or 0 for n in names]
        b = ax.bar(["PPO", "A*", "BFS"], v, yerr=e, capsize=3, color=cols)
        for r, val in zip(b, v):
            ax.text(r.get_x() + r.get_width() / 2, r.get_height(), f"{val:.2f}", ha="center", va="bottom", fontsize=8.5)
        ax.set_title(lab)
        ax.grid(axis="x", visible=False)
    axes[1].set_ylim(0.8, 1.02)
    save(fig, "fig_dynamic.png")


def fig_battery():
    fig, ax = plt.subplots(figsize=(8.5, 3.3))
    labels = ["Original reward\n(600k steps)", "Corrected reward\n(2M, final)", "Corrected reward\n(2M, best checkpoint)", "A* / BFS"]
    seeds = [[0, 0, 6], [27, 26, 19], [30, 27, 25], [30, 30, 30]]
    bars(ax, labels, ["seed 0", "seed 1", "seed 2"], seeds, None, ["#1d4ed8", "#60a5fa", "#bfdbfe"], fmt="{:.0f}")
    ax.set(ylabel="episodes delivered (of 30)", ylim=(0, 34))
    ax.legend(ncol=3, fontsize=9, loc="upper left")
    save(fig, "fig_battery.png")


def fig_nodes():
    d = json.loads((REPO / "data/dijkstra/summary.json").read_text())
    groups = ["simple_static", "default", "complex_static", "dynamic_obstacles", "battery_tuned"]
    look = {(r["scenario"], r["controller"]): r for r in d["summaries"]}
    vals = [[look[(g, c)]["nodes_expanded_per_episode"] for c in ("astar", "bfs", "dijkstra")] for g in groups]
    fig, ax = plt.subplots(figsize=(9, 3.3))
    bars(ax, [g.replace("_", "_\n", 1) if len(g) > 14 else g for g in groups], ["A*", "BFS", "Dijkstra"], vals, None,
         [C["astar"], C["bfs"], C["dijkstra"]], fmt="{:.0f}")
    ax.set(ylabel="cells searched per episode")
    ax.legend(ncol=3, fontsize=9)
    save(fig, "fig_nodes.png")


def fig_ablation():
    arms = ["full reward", "no progress\nshaping", "no collision\npenalty", "no energy\ncost", "no step\ncost", "no waiting\npenalty"]
    succ = [90, 45, 90, 90, 90, 90]
    coll = [np.mean(x) for x in ([0.47, 0.77, 0.53], [0.33, 0, 0.67], [1.93, 1.10, 0.97], [0.5, 0.63, 0.43], [0.53, 0.6, 0.47], [0.8, 0.47, 0.6])]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.3))
    cols = [C["ppo"]] + ["#94a3b8"] * 5
    cols[1] = "#dc2626"
    b = axes[0].bar(arms, succ, color=cols)
    for r, v in zip(b, succ):
        axes[0].text(r.get_x() + r.get_width() / 2, v, f"{v}", ha="center", va="bottom", fontsize=9)
    axes[0].set(ylabel="episodes delivered (of 90)", title="Success, three seeds")
    cols2 = [C["ppo"]] + ["#94a3b8"] * 5
    cols2[2] = "#dc2626"
    b = axes[1].bar(arms, coll, color=cols2)
    for r, v in zip(b, coll):
        axes[1].text(r.get_x() + r.get_width() / 2, v, f"{v:.2f}", ha="center", va="bottom", fontsize=9)
    axes[1].set(ylabel="collisions per episode", title="Collisions, mean of three seeds")
    for ax in axes:
        ax.tick_params(axis="x", labelsize=8.5)
        ax.grid(axis="x", visible=False)
    save(fig, "fig_ablation.png")


MARL = json.loads((REPO / "data/marl/summary.json").read_text())["conditions"]


def cond(floor, rules, robots):
    return next(c for c in MARL if c["floor"] == floor and c["rules"] == rules and c["robots"] == robots)


def fig_marl_finished():
    picks = [("small", "default", 5, "5 robots"), ("small", "default", 8, "8 robots"),
             ("small", "dynamic_obstacles", 5, "5 robots,\nmoving traffic"), ("small", "dynamic_obstacles", 8, "8 robots,\nmoving traffic"),
             ("small", "battery_tuned", 8, "8 robots,\ntight battery")]
    series = ["A*", "Written rule", "Hybrid (single-robot PPO)", "Follower", "IPPO (median seed)", "MAPPO (median seed)"]
    vals = []
    for f, r, n, _ in picks:
        c = cond(f, r, n)
        vals.append([c["astar"]["finished"], c["local_rule"]["finished"], c["hybrid"]["finished"] if c["hybrid"] else 0,
                     c["follower"]["finished"], c["ippo"]["finished_median_seed"], c["mappo"]["finished_median_seed"]])
    fig, ax = plt.subplots(figsize=(10, 3.6))
    bars(ax, [p[3] for p in picks], series, vals, None,
         [C["astar"], C["rule"], C["hybrid"], C["follower"], C["ippo"], C["mappo"]], fmt="{:.0f}", width=0.13)
    ax.set(ylabel="runs finished (of 40)", ylim=(0, 46))
    ax.legend(ncol=6, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, 1.12))
    save(fig, "fig_marl_finished.png")


def fig_marl_steps():
    fig, ax = plt.subplots(figsize=(7.5, 3.3))
    ns = [3, 5, 8]
    for key, lab, col, mk in (("astar", "A*", C["astar"], "o"), ("local_rule", "Written rule", C["rule"], "s"),
                              ("ippo", "IPPO", C["ippo"], "^"), ("mappo", "MAPPO", C["mappo"], "v")):
        ys = []
        for n in ns:
            c = cond("small", "default", n)[key]
            ys.append(c.get("steps", c.get("steps_median_seed")))
        ax.plot(ns, ys, marker=mk, color=col, label=lab)
        for x, y in zip(ns, ys):
            if key in ("astar", "mappo", "local_rule"):
                ax.text(x + 0.12, y, f"{y:.0f}", fontsize=8.5, color=col, va="center")
    ax.set(xlabel="robots on the 21 × 15 floor", ylabel="median steps to deliver 40 orders", xticks=ns)
    ax.legend(fontsize=9)
    save(fig, "fig_marl_steps.png")


def fig_marl_training():
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.3))
    import csv
    for arm, col in (("ippo", C["ippo"]), ("mappo", C["mappo"])):
        for s in range(100, 105):
            rows = list(csv.DictReader(open(REPO / "data/logs" / f"marl_{arm}_s{s}.csv")))
            t = [int(r["robot_steps"]) / 1e6 for r in rows]
            d = [float(r["small_deliveries_per_1k"] or "nan") for r in rows]
            ev = [float(r["explained_variance"] or "nan") for r in rows]
            k = 9
            sm = np.convolve(np.nan_to_num(d), np.ones(k) / k, mode="same")
            axes[0].plot(t, sm, color=col, lw=0.9, alpha=0.8, label=arm.upper() if s == 100 else None)
            sme = np.convolve(np.nan_to_num(ev), np.ones(k) / k, mode="same")
            axes[1].plot(t, sme, color=col, lw=0.9, alpha=0.8, label=arm.upper() if s == 100 else None)
    axes[0].set(xlabel="robot-steps (millions)", ylabel="deliveries per 1,000 robot-steps", title="Deliveries during training, 5 seeds each")
    axes[1].set(xlabel="robot-steps (millions)", ylabel="critic explained variance", title="How well the critic predicts", ylim=(0, 1.02))
    axes[0].legend(fontsize=9)
    save(fig, "fig_marl_training.png")


def fig_headon():
    s = json.loads((REPO / "data/marl/head_on.json").read_text())["summary"]
    names, vals, cols = [], [], []
    for k, v in s.items():
        if k == "astar":
            continue
        if "marl_runs" in k:
            arm = k.split("/")[3]
            names.append(arm.replace("_s", " ").upper().replace("PPO", "PPO s"))
            cols.append(C["ippo"] if arm.startswith("ippo") else C["mappo"])
        else:
            names.append({"follower": "Follower", "local_rule": "Written rule", "hybrid": "Hybrid"}.get(k, k))
            cols.append({"follower": C["follower"], "local_rule": C["rule"], "hybrid": C["hybrid"]}.get(k, "#999"))
        vals.append(v["resolved"])
    fig, ax = plt.subplots(figsize=(10, 3.2))
    b = ax.bar(names, vals, color=cols)
    for r, v in zip(b, vals):
        ax.text(r.get_x() + r.get_width() / 2, v, str(v), ha="center", va="bottom", fontsize=8.5)
    ax.set(ylabel="head-on cases resolved (of 60)", ylim=(0, 68))
    ax.tick_params(axis="x", labelsize=8.5, rotation=30)
    ax.grid(axis="x", visible=False)
    save(fig, "fig_headon.png")
    return names, vals


def fig_priority():
    fig, ax = plt.subplots(figsize=(7, 3.0))
    groups = ["5 late orders", "20-order backlog"]
    bars(ax, groups, ["late orders marked urgent", "late orders marked normal"], [[57.7, 194.0], [116.6, 90.6]], None,
         ["#dc2626", "#94a3b8"], fmt="{:.1f}")
    ax.set(ylabel="mean turnaround (ticks)")
    ax.legend(fontsize=9)
    save(fig, "fig_priority.png")


if __name__ == "__main__":
    for f in (fig_architecture, fig_dataflow, fig_mdp, fig_marl, fig_usecase, fig_sequence, fig_floors, fig_fleet_floors,
              fig_training_ppo, fig_dqn, fig_static, fig_dynamic, fig_battery, fig_nodes, fig_ablation,
              fig_marl_finished, fig_marl_steps, fig_marl_training, fig_headon, fig_priority):
        r = f()
        if r:
            print(r)
