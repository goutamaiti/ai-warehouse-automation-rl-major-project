"""New floors: designs drawn by hand, read from a picture, or generated.

A design is a drawing in the text format of :mod:`simulation.floors`, one character
to a square metre. :func:`tidy` turns whatever someone drew into a floor that can be
run, and says in words what it had to change. Saved designs are text files in
``data/floors``; ``get_floor`` finds them by name like the built-in floors.

No driver is ever trained on a saved design, and a saved design never changes, so a
result measured on one stays true.
"""

from __future__ import annotations

import re
from collections import deque
from pathlib import Path

import numpy as np

FOLDER = Path(__file__).resolve().parents[1] / "data" / "floors"
BUILT_IN = ("small", "large", "fort_pierce")
MAX_SAVED = 200

#: Metres, outer walls included. The upper limits keep the route maps in memory.
MIN_SIDE, MAX_WIDTH, MAX_HEIGHT = 8, 100, 60
MAX_PICKS, MAX_STATIONS, MAX_DOCKS = 200, 20, 20

FLOOR, WALL, RACK, PICK, STATION, DOCK = ".#RsPD"
_SIDES = {"top": (-1, 0), "bottom": (1, 0), "left": (0, -1), "right": (0, 1)}
_OPPOSITE = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}
_AROUND = tuple(_SIDES.values())


class DesignError(ValueError):
    """A design that cannot become a floor, worded for a person."""


# ------------------------------------------------------------------- tidying up
def _grid(text: str) -> np.ndarray:
    lines = [line.rstrip() for line in text.replace("\t", " ").splitlines()]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    if not lines:
        raise DesignError("The design is empty.")
    width = max(map(len, lines))
    grid = np.array([list(line.ljust(width).replace(" ", FLOOR)) for line in lines])
    odd = sorted(set(grid.ravel()) - set(".#RsPD"))
    if odd:
        raise DesignError(
            f"The design uses {' '.join(odd[:5])}, which means nothing here. Use # for wall, R for "
            "racking, s for a pick point, P for packing, D for a charging dock and . for floor."
        )
    return grid


def _solid(grid: np.ndarray) -> np.ndarray:
    return (grid == WALL) | (grid == RACK)


def _region(closed: np.ndarray, start: tuple[int, int]) -> np.ndarray:
    """Every open cell that can be reached from ``start``."""
    seen = np.zeros_like(closed)
    seen[start] = True
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for dr, dc in _AROUND:
            cell = r + dr, c + dc
            if not closed[cell] and not seen[cell]:
                seen[cell] = True
                queue.append(cell)
    return seen


def largest_region(closed: np.ndarray) -> np.ndarray:
    """The biggest connected piece of what is not closed."""
    left, best = ~closed, np.zeros_like(closed)
    while left.any():
        found = _region(closed, tuple(np.argwhere(left)[0]))
        left &= ~found
        if found.sum() > best.sum():
            best = found
    return best


def _touches_rack(grid: np.ndarray, r: int, c: int) -> bool:
    return any(grid[r + dr, c + dc] == RACK for dr, dc in _AROUND)


def _spread(items: list, count: int) -> list:
    """``count`` of the items, evenly spaced through the list."""
    if len(items) <= count:
        return items
    return [items[i] for i in np.linspace(0, len(items) - 1, count).round().astype(int)]


def _along(grid: np.ndarray, side: str) -> list[tuple[int, int]]:
    """Open cells against the walls of one side with open floor in front of them,
    where a parked robot is in nobody's way."""
    dr, dc = _SIDES[side]
    out = []
    for r, c in np.argwhere(grid == FLOOR):
        if grid[r + dr, c + dc] != WALL:
            continue
        ahead = [(r - dr + k * dc, c - dc + k * dr) for k in (-1, 0, 1)]
        if all(not _solid(grid)[cell] for cell in ahead):
            out.append((int(r), int(c)))
    return sorted(out, key=lambda cell: (cell[1], cell[0]) if dr else cell)


def _place(grid: np.ndarray, side: str, symbol: str, count: int, gap: int) -> int:
    """Put up to ``count`` of a symbol along one side, at least ``gap`` cells apart."""
    kept: list[tuple[int, int]] = []
    taken = [tuple(cell) for cell in np.argwhere((grid == STATION) | (grid == DOCK))]
    for r, c in _along(grid, side):
        if all(abs(r - a) + abs(c - b) >= gap for a, b in kept + taken):
            kept.append((r, c))
    kept = _spread(kept, count)
    for cell in kept:
        grid[cell] = symbol
    return len(kept)


def _place_somewhere(grid: np.ndarray, sides: list[str], symbol: str, count: int, gap: int) -> int:
    """Fill the first side given, and go on to the next only while too few fit."""
    placed = 0
    for side in sides:
        if placed < max(2, count // 2):
            placed += _place(grid, side, symbol, count - placed, gap)
    return placed


def tidy(text: str) -> tuple[str, list[str]]:
    """The design as a floor that can be run, and what had to be changed for it."""
    grid, notes = _grid(text), []
    rim = np.concatenate([grid[0], grid[-1], grid[:, 0], grid[:, -1]])
    if (rim != WALL).any():
        grid = np.pad(grid, 1, constant_values=WALL)
        notes.append("Added a wall around the outside.")
    rows, cols = grid.shape
    if min(rows, cols) < MIN_SIDE or cols > MAX_WIDTH or rows > MAX_HEIGHT:
        raise DesignError(
            f"The floor is {cols} × {rows} m with its walls. It has to be at least {MIN_SIDE} m each "
            f"way, and at most {MAX_WIDTH} m wide and {MAX_HEIGHT} m deep."
        )
    if not (grid == RACK).any():
        raise DesignError("There is no racking in the design, so there is nothing to collect.")

    inside = largest_region(_solid(grid))
    if inside.sum() < 20:
        raise DesignError("There is too little open floor for robots to drive on.")
    special = np.isin(grid, (PICK, STATION, DOCK))
    lost = special & ~inside
    if lost.any():
        grid[lost] = FLOOR
        notes.append(f"Removed {lost.sum()} pick points, stations or docks that no robot could reach.")
    shut = ~inside & ~_solid(grid)
    if shut.any():
        grid[shut] = WALL
        notes.append(f"Filled {shut.sum()} m² of floor that is closed off from the rest.")
    for r, c in np.argwhere(grid == PICK):
        if not _touches_rack(grid, r, c):
            grid[r, c] = FLOOR
            if not notes or not notes[-1].startswith("Removed pick points"):
                notes.append("Removed pick points that are not next to any racking.")

    area = int(inside.sum())
    longest = sorted(_SIDES, key=lambda side: -len(_along(grid, side)))
    if not (grid == DOCK).any():
        if (grid == STATION).any():
            # Keep the docks away from the side the stations are on.
            r, c = np.argwhere(grid == STATION).mean(axis=0)
            near = min({"top": r, "bottom": rows - r, "left": c, "right": cols - c}.items(), key=lambda s: s[1])[0]
            longest = [side for side in longest if side != near] + [near]
        count = _place_somewhere(grid, longest, DOCK, min(MAX_DOCKS, max(3, area // 28)), 2)
        notes.append(f"Added {count} charging docks along the walls.")
    if not (grid == STATION).any():
        r, c = np.argwhere(grid == DOCK).mean(axis=0) if (grid == DOCK).any() else (rows, cols / 2)
        docks = min({"top": r, "bottom": rows - r, "left": c, "right": cols - c}.items(), key=lambda s: s[1])[0]
        others = [s for s in longest if s not in (docks, _OPPOSITE[docks])]
        count = _place_somewhere(grid, [_OPPOSITE[docks], *others, docks], STATION, min(10, max(2, area // 90)), 3)
        notes.append(f"Added {count} packing stations along the walls.")
    if not (grid == PICK).any():
        spots = [tuple(cell) for cell in np.argwhere(grid == FLOOR) if _touches_rack(grid, *cell)]
        for cell in _spread(spots, MAX_PICKS):
            grid[cell] = PICK
        notes.append(f"Added {min(len(spots), MAX_PICKS)} pick points beside the racking.")
    for symbol, most, name in ((PICK, MAX_PICKS, "pick points"), (STATION, MAX_STATIONS, "packing stations"),
                               (DOCK, MAX_DOCKS, "charging docks")):
        cells = [tuple(cell) for cell in np.argwhere(grid == symbol)]
        if not cells:
            raise DesignError(f"There is no room for any {name}. Leave open floor along a wall.")
        if len(cells) > most:
            for cell in set(cells) - set(_spread(cells, most)):
                grid[cell] = FLOOR
            notes.append(f"Kept {most} of {len(cells)} {name}, evenly spread; more would not fit in memory.")

    # A parked robot leaves too little of a 1 m aisle for another one to pass.
    parked = _solid(grid) | (grid == DOCK)
    work = np.isin(grid, (PICK, STATION))
    if (work & ~_region(parked, tuple(np.argwhere(work)[0]))).any():
        notes.append("Careful: robots parked on their docks close off part of this floor.")
    return "\n".join("".join(row) for row in grid), notes


# ----------------------------------------------------------------------- saving
def saved() -> list[str]:
    return sorted(path.stem for path in FOLDER.glob("*.txt"))


def load(name: str) -> str | None:
    """The drawing of a saved design, or None if there is none of that name."""
    # The name reaches this from the web, so it must not be able to leave the folder.
    if not re.fullmatch(r"[a-z0-9][a-z0-9_]{0,39}", name):
        return None
    path = FOLDER / f"{name}.txt"
    return path.read_text() if path.is_file() else None


def save(name: str, text: str) -> tuple[str, list[str]]:
    """Tidy and keep a design. Returns the name it got and what was changed."""
    drawing, notes = tidy(text)
    stem = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:32].strip("_") or "floor"
    if len(saved()) >= MAX_SAVED:
        raise DesignError(f"There are already {MAX_SAVED} saved floors. Delete some from data/floors first.")
    # Nothing is ever overwritten: results belong to the floor they were measured on.
    final, number = stem, 2
    while final in BUILT_IN or (load(final) not in (None, drawing + "\n")):
        final, number = f"{stem}_{number}", number + 1
    FOLDER.mkdir(parents=True, exist_ok=True)
    (FOLDER / f"{final}.txt").write_text(drawing + "\n")
    return final, notes


# ------------------------------------------------------------------- generating
#: Width and depth in metres, before a little chance is added.
SIZES = {"small": (24, 18), "medium": (40, 28), "large": (64, 42)}
#: Open floor kept along the walls, for docks, stations and turning.
EDGE = 3


def _rows(rng, w, h):
    """Straight rows with cross aisles."""
    grid = np.full((h, w), FLOOR)
    deep, aisle = int(rng.integers(1, 4)), int(rng.integers(1, 3))
    block, cross = int(rng.integers(4, 10)), int(rng.integers(1, 4))
    for c in range(EDGE, w - EDGE - deep + 1, deep + aisle):
        for r in range(EDGE, h - EDGE):
            if (r - EDGE) % (block + cross) < block:
                grid[r, c:c + deep] = RACK
    return grid


def _fishbone(rng, w, h):
    """Two slanting main aisles from the bottom, with rows running into them."""
    grid = np.full((h, w), FLOOR)
    deep, aisle = int(rng.integers(1, 3)), int(rng.integers(1, 3))
    pitch = deep + aisle
    slope = (w / 2 - EDGE) / (h - 2 * EDGE) * rng.uniform(0.7, 1.0)
    for r in range(EDGE, h - EDGE):
        reach = slope * (h - EDGE - r)
        for c in range(EDGE, w - EDGE):
            off = abs(c - (w - 1) / 2) - reach
            if abs(off) < 1.5 + slope / 2:
                continue
            across = (r - EDGE) if off < 0 else (c - EDGE)
            if across % pitch < deep:
                grid[r, c] = RACK
    return grid


def _islands(rng, w, h):
    """Blocks of racking of any size, set down anywhere with room between them."""
    grid = np.full((h, w), FLOOR)
    for _ in range(w * h):
        a, b = int(rng.integers(1, 5)), int(rng.integers(2, 9))
        if rng.random() < 0.5:
            a, b = b, a
        if h - 2 * EDGE <= a or w - 2 * EDGE <= b:
            continue
        r, c = int(rng.integers(EDGE, h - EDGE - a + 1)), int(rng.integers(EDGE, w - EDGE - b + 1))
        gap = int(rng.integers(1, 3))
        if (grid[r - gap:r + a + gap, c - gap:c + b + gap] == FLOOR).all():
            grid[r:r + a, c:c + b] = RACK
    return grid


def _l_shape(rng, w, h):
    """An L-shaped building with rows that follow its two arms."""
    grid = _rows(rng, w, h)
    cut_r, cut_c = int(h * rng.uniform(0.35, 0.5)), int(w * rng.uniform(0.35, 0.5))
    grid[:cut_r + EDGE - 1, w - cut_c - EDGE + 1:] = FLOOR
    grid[:cut_r, w - cut_c:] = WALL
    return grid


def _zones(rng, w, h):
    """Four zones racked differently, around a square with packing in the middle."""
    grid = np.full((h, w), FLOOR)
    r0, c0 = h // 2, w // 2
    for rows in ((EDGE, r0 - 2), (r0 + 2, h - EDGE)):
        for cols in ((EDGE, c0 - 2), (c0 + 2, w - EDGE)):
            deep, aisle = int(rng.integers(1, 4)), int(rng.integers(1, 3))
            flat = rng.random() < 0.5
            for r in range(*rows):
                for c in range(*cols):
                    if ((r - rows[0]) if flat else (c - cols[0])) % (deep + aisle) < deep:
                        grid[r, c] = RACK
    half = 3
    grid[r0 - half:r0 + half + 1, c0 - half - 1:c0 + half + 2] = FLOOR
    for r, c in ((-1, -2), (-1, 2), (1, -2), (1, 2)):
        grid[r0 + r, c0 + c] = STATION
    return grid


def _dead_ends(rng, w, h):
    """Aisles closed at one end, in turn from above and below."""
    grid = np.full((h, w), FLOOR)
    pitch, spine = 1 + int(rng.integers(1, 3)), 2
    c0, k = EDGE, 0
    while (aisles := min(3, (w - EDGE - c0 - 1) // pitch)) > 0:
        end = c0 + aisles * pitch + 1
        grid[EDGE:h - EDGE, c0:end:pitch] = RACK
        grid[EDGE if k % 2 else h - EDGE - 1, c0:end] = RACK
        c0, k = end + spine, k + 1
    return grid


STYLES = {
    "rows": ("Straight rows", _rows),
    "fishbone": ("Fishbone", _fishbone),
    "islands": ("Scattered islands", _islands),
    "l_shape": ("L-shaped building", _l_shape),
    "zones": ("Four zones", _zones),
    "dead_ends": ("Dead-end aisles", _dead_ends),
}


def generate(style: str, size: str = "medium", seed: int = 0) -> str:
    """A new design. The same style, size and seed always give the same one."""
    if style not in STYLES:
        raise DesignError(f"unknown style {style!r}; choose from {', '.join(STYLES)}")
    if size not in SIZES:
        raise DesignError(f"unknown size {size!r}; choose from {', '.join(SIZES)}")
    rng = np.random.default_rng([seed, list(STYLES).index(style)])
    w, h = (round(side * rng.uniform(0.88, 1.12)) for side in SIZES[size])
    grid = STYLES[style][1](rng, w, h)
    if rng.random() < 0.5:
        grid = grid[::-1]
    if rng.random() < 0.5:
        grid = grid[:, ::-1]
    grid = np.array(grid)
    grid[[0, -1]] = WALL
    grid[:, [0, -1]] = WALL
    return tidy("\n".join("".join(row) for row in grid))[0]
