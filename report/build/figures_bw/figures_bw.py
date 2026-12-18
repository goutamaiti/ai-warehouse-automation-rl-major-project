"""Black-and-white versions of the report figures, for printing.

The drawing code and every data value come unchanged from figures_orig.py (the script that drew the
colour figures). This file only restyles: it swaps colours for greys, hatches, line styles and markers
just before each figure is saved, and redraws the floor maps with symbols instead of colours.

Run:  python gather_facts.py   (reads data/results read-only -> facts_results.json)
      python figures_bw.py     (writes fig_bw/*.png)
"""
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import figures_orig as fo  # noqa: E402
import matplotlib  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import ListedColormap, to_hex, to_rgb  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Patch, Rectangle  # noqa: E402
import colorsys  # noqa: E402

OUT = HERE / "fig_bw"
OUT.mkdir(exist_ok=True)
fo.OUT = OUT

# colour of the original artist -> how it is drawn in print
BAR = {  # facecolour, hatch
    "#2563eb": ("#3a3a3a", ""),      # PPO / full reward
    "#16a34a": ("#ffffff", "////"),  # A*
    "#a3a3a3": ("#bdbdbd", ""),      # BFS
    "#7c3aed": ("#ffffff", "xxx"),   # Dijkstra
    "#ca8a04": ("#ffffff", "\\\\\\\\"),  # written rule
    "#db2777": ("#ffffff", "..."),   # hybrid
    "#9ca3af": ("#e0e0e0", ""),      # follower
    "#0891b2": ("#8c8c8c", ""),      # IPPO
    "#1d4ed8": ("#262626", ""),      # MAPPO / seed 0
    "#60a5fa": ("#8c8c8c", "////"),  # seed 1
    "#bfdbfe": ("#ffffff", ""),      # seed 2
    "#dc2626": ("#8c8c8c", "xxx"),   # highlighted bar / urgent
    "#94a3b8": ("#e0e0e0", ""),      # other bars / normal
}
LINE = {  # colour, marker, linestyle (None keeps the original)
    "#2563eb": ("#000000", "o", None),
    "#93c5fd": ("#7f7f7f", "s", "--"),
    "#ea580c": ("#000000", "^", None),
    "#60a5fa": ("#7f7f7f", "s", None),
    "#f59e0b": ("#7f7f7f", "v", None),
    "#b45309": ("#404040", "D", None),
    "#16a34a": ("#000000", "o", None),
    "#ca8a04": ("#7f7f7f", "s", "--"),
    "#0891b2": ("#9a9a9a", None, None),
    "#1d4ed8": ("#000000", None, None),
}
MARL_STEPS = {"#0891b2": ("#7f7f7f", "^", ":"), "#1d4ed8": ("#000000", "v", "-.")}
TEXT = {  # fig_mdp: the subscript characters did not render in Times; same wording as the report figure
    "action  aₜ ∈ {up, down, left, right, wait}": "action: up, down, left, right or wait",
    "observation sₜ₊₁ (37 numbers)": "next observation (37 numbers)",
    "reward rₜ₊₁ = −step + progress shaping + pickup + delivery − collision − energy − …":
        "reward = −step + progress shaping + pickup + delivery − collision − energy − …",
}


def coloured(c):
    if c is None:
        return False
    try:
        r, g, b = to_rgb(c)
    except ValueError:
        return False
    return colorsys.rgb_to_hsv(r, g, b)[1] > 0.12


def key(c):
    return to_hex(c).lower()


def restyle(fig, name):
    bars = set()
    for ax in fig.axes:
        for cont in ax.containers:
            for p in getattr(cont, "patches", []) or []:
                bars.add(id(p))
    # legend entries are copies of the bars: style them by their original colour, before the generic pass
    done = set()
    for leg in [ax.get_legend() for ax in fig.axes] + fig.legends:
        if leg is None:
            continue
        for h in leg.legend_handles:
            if isinstance(h, Rectangle):
                fc = key(h.get_facecolor())
                if fc in BAR:
                    f, hatch = BAR[fc]
                    h.set_facecolor(f)
                    h.set_hatch(hatch)
                    h.set_edgecolor("black")
                    h.set_linewidth(0.6)
                    done.add(id(h))
    for a in fig.findobj():
        if a is fig.patch or isinstance(a, matplotlib.axes.Axes) or id(a) in done:
            continue
        if isinstance(a, matplotlib.text.Text):
            if a.get_text() in TEXT:
                a.set_text(TEXT[a.get_text()])
            if a.get_color() not in ("white", "#ffffff"):
                a.set_color("black")
        elif isinstance(a, Line2D):
            c = a.get_color()
            if not coloured(c) and key(c) in ("#9ca3af", "#6b7280", "#374151", "#1f2937"):
                a.set_color("#555555" if key(c) == "#9ca3af" else "black")
            elif coloured(c):
                table = MARL_STEPS if name == "fig_marl_steps.png" and key(c) in MARL_STEPS else LINE
                col, mk, ls = table.get(key(c), ("#000000", None, None))
                a.set_color(col)
                if mk:
                    a.set_marker(mk)
                    a.set_markersize(max(a.get_markersize(), 4.5))
                    a.set_markerfacecolor("white" if col != "#000000" else col)
                    a.set_markeredgecolor(col)
                if ls:
                    a.set_linestyle(ls)
                elif name == "fig_training_ppo.png" and key(c) == "#ea580c":
                    a.set_linestyle(":")
        elif isinstance(a, FancyArrowPatch):
            c = a.get_edgecolor()
            grey = key(c) in ("#9ca3af",)
            a.set_color("#7f7f7f" if grey else "black")
        elif isinstance(a, matplotlib.patches.Patch):
            fc = a.get_facecolor()
            if id(a) in bars or (isinstance(a, Rectangle) and a.get_label() and key(fc) in BAR and a.figure is fig
                                 and a.axes is None):
                f, h = BAR.get(key(fc), ("#bdbdbd", ""))
                a.set_facecolor(f)
                a.set_hatch(h)
                a.set_edgecolor("black")
                a.set_linewidth(0.6)
            elif coloured(fc) or coloured(a.get_edgecolor()):
                if coloured(fc) or key(fc) != "#ffffff":
                    a.set_facecolor("white")
                a.set_edgecolor("black")
    if name == "fig_dataflow.png":
        for t in fig.axes[0].texts:
            t.set_fontsize(8)
        fig.axes[0].set_ylim(0, 3.6)  # the top boxes were cut off at 3.4
    if name == "fig_ablation.png":
        for ax in fig.axes:
            ax.tick_params(axis="x", labelsize=8.5, rotation=30)


_orig_save = fo.save


def save(fig, name):
    # legend handles are created from the original colours, so restyle after the figure is complete
    restyle(fig, name)
    plt.rcParams["hatch.linewidth"] = 0.6
    _orig_save(fig, name)


fo.save = save

# ------------------------------------------------------------------ floor maps
# 0 aisle, 1 wall, 2 shelf, 3 pickup point, 4 packing station, 5 charger
FLOOR_BW = ListedColormap(["#ffffff", "#000000", "#8c8c8c", "#d9d9d9", "#ffffff", "#ffffff"])
fo.FLOOR_CMAP = FLOOR_BW
MARK = {4: dict(marker="x", s=9, c="black", linewidths=0.7), 5: dict(marker="o", s=6, c="black", linewidths=0)}


def draw_floor(ax, grid, title, directions=None):
    ax.imshow(grid, cmap=FLOOR_BW, vmin=-0.5, vmax=5.5, interpolation="nearest")
    h, w = grid.shape
    ax.set_xticks(np.arange(-0.5, w, 1), minor=True)
    ax.set_yticks(np.arange(-0.5, h, 1), minor=True)
    ax.grid(which="minor", color="#c8c8c8", lw=0.3)
    ax.grid(which="major", visible=False)
    ax.tick_params(which="both", length=0, labelbottom=False, labelleft=False)
    ax.set_title(title, fontsize=11)
    for v, style in MARK.items():
        rr, cc = np.nonzero(grid == v)
        ax.scatter(cc, rr, **style, zorder=3)
    if directions is not None:
        d = {1: (0.35, 0), 2: (-0.35, 0), 3: (0, 0.35), 4: (0, -0.35)}
        for r in range(h):
            for c in range(w):
                if directions[r, c] in d and grid[r, c] in (0, 3):
                    dx, dy = d[directions[r, c]]
                    ax.annotate("", (c + dx, r + dy), (c - dx, r - dy),
                                arrowprops=dict(arrowstyle="-|>", lw=0.5, color="#6b6b6b", mutation_scale=4))


def legend_floor(fig):
    names = ["aisle", "wall", "shelf", "pickup point", "packing station", "charger"]
    handles = []
    for i in range(6):
        cell = Patch(fc=FLOOR_BW(i), ec="#7f7f7f")
        if i in MARK:
            m = MARK[i]
            dot = Line2D([], [], ls="", marker=m["marker"], color="black", markersize=5 if i == 4 else 3.5, mew=0.9)
            handles.append((cell, dot))
        else:
            handles.append(cell)
    from matplotlib.legend_handler import HandlerTuple
    fig.legend(handles, names, loc="lower center", ncol=6, fontsize=9.5, bbox_to_anchor=(0.5, -0.04),
               handler_map={tuple: HandlerTuple(ndivide=1)})


fo.draw_floor = draw_floor
fo.legend_floor = legend_floor

if __name__ == "__main__":
    for f in (fo.fig_architecture, fo.fig_dataflow, fo.fig_mdp, fo.fig_marl, fo.fig_usecase, fo.fig_sequence,
              fo.fig_floors, fo.fig_fleet_floors, fo.fig_training_ppo, fo.fig_dqn, fo.fig_static, fo.fig_dynamic,
              fo.fig_battery, fo.fig_nodes, fo.fig_ablation, fo.fig_marl_finished, fo.fig_marl_steps,
              fo.fig_marl_training, fo.fig_headon, fo.fig_priority):
        f()
