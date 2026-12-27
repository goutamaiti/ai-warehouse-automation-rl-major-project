"""Reads a floor plan from a picture.

Works on plain plans seen from above: light floor, with racking and walls darker or
coloured. A photo, a 3D view or a plan full of text will not read well; the site
shows the result as squares that can be painted over before it is saved.

Exact colours are understood too, so a plan drawn with them comes out as drawn:
black wall, blue racking, green pick point, red packing station, purple dock.
"""

from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from .designs import (
    DOCK, FLOOR, MAX_HEIGHT, MAX_WIDTH, MIN_SIDE, PICK, RACK, STATION, WALL, DesignError, largest_region,
)

#: The same colours as the site's design page.
COLOURS = {
    WALL: (30, 36, 44), RACK: (47, 102, 178), PICK: (47, 158, 85), STATION: (220, 38, 38), DOCK: (124, 58, 237),
}
#: Share of a square metre that has to be dark or coloured to count as filled.
FILLED = 0.45
MAX_PIXELS = 40_000_000
#: Squares to a metre when looking for shapes drawn as outlines.
DETAIL = 6


def _marked(rgb: np.ndarray) -> np.ndarray:
    """True for ink: clearly darker than the paper, or clearly coloured."""
    light = rgb.sum(axis=2)
    paper = np.median(rgb[light >= np.percentile(light, 80)], axis=0)
    return np.abs(rgb - paper).max(axis=2) > 60


def _named_colour(rgb: np.ndarray) -> np.ndarray:
    """The symbol of the key colour each pixel matches, or a blank."""
    out = np.full(rgb.shape[:2], " ")
    for symbol, colour in COLOURS.items():
        out[np.abs(rgb - np.array(colour)).max(axis=2) < 40] = symbol
    return out


def _edges(length: int, parts: int) -> np.ndarray:
    return np.linspace(0, length, parts + 1).round().astype(int)


def _share(marks: np.ndarray, rows: np.ndarray, cols: np.ndarray) -> np.ndarray:
    """How much of each square of a mesh is marked."""
    total = np.pad(marks.astype(float).cumsum(axis=0).cumsum(axis=1), ((1, 0), (1, 0)))
    inside = np.diff(np.diff(total[np.ix_(rows, cols)], axis=0), axis=1)
    return inside / np.maximum(1, np.outer(np.diff(rows), np.diff(cols)))


def _outlined(ink: np.ndarray, height: int, width: int) -> tuple[np.ndarray, np.ndarray]:
    """What each square metre holds of blank space that is not floor: inside a shape
    drawn as an outline (racking), and outside the building (wall)."""
    fine = min(DETAIL, ink.shape[0] // height, ink.shape[1] // width)
    lines = _share(ink, _edges(ink.shape[0], height * fine), _edges(ink.shape[1], width * fine)) > 0.15
    floor = largest_region(np.pad(lines, 1, constant_values=True))[1:-1, 1:-1]
    left = ~lines & ~floor
    # Walk in from the rim: what can be reached is outside the building.
    outside = np.zeros_like(left)
    outside[[0, -1]], outside[:, [0, -1]] = left[[0, -1]], left[:, [0, -1]]
    while True:
        grown = outside.copy()
        grown[1:] |= outside[:-1]
        grown[:-1] |= outside[1:]
        grown[:, 1:] |= outside[:, :-1]
        grown[:, :-1] |= outside[:, 1:]
        grown &= left
        if (grown == outside).all():
            break
        outside = grown
    rows, cols = _edges(lines.shape[0], height), _edges(lines.shape[1], width)
    return _share(left & ~outside, rows, cols), _share(outside, rows, cols)


def read(data: bytes, width: int) -> str:
    """The drawing in a picture that is ``width`` metres from left to right."""
    if not MIN_SIDE <= width <= MAX_WIDTH:
        raise DesignError(f"The width has to be {MIN_SIDE} to {MAX_WIDTH} metres.")
    try:
        picture = Image.open(io.BytesIO(data))
        if picture.width * picture.height > MAX_PIXELS:
            raise DesignError("The picture is too large. Save it at a lower resolution.")
        picture = ImageOps.exif_transpose(picture).convert("RGBA")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise DesignError("That file could not be read as a picture. Use PNG or JPG.") from None
    paper = Image.new("RGBA", picture.size, "white")
    rgb = np.asarray(Image.alpha_composite(paper, picture).convert("RGB")).astype(int)

    # Leave out the empty margin around the plan.
    ink = _marked(rgb)
    if not ink.any():
        raise DesignError("The picture looks blank: nothing in it stands out from the background.")
    down, across = np.flatnonzero(ink.any(axis=1)), np.flatnonzero(ink.any(axis=0))
    box = slice(down[0], down[-1] + 1), slice(across[0], across[-1] + 1)
    rgb, ink = rgb[box], ink[box]

    height = max(1, round(width * ink.shape[0] / ink.shape[1]))
    if height > MAX_HEIGHT:
        raise DesignError(
            f"At {width} m wide this plan is {height} m deep, and {MAX_HEIGHT} m is the most. Give a smaller width."
        )
    if min(ink.shape) < 2 * min(width, height):
        raise DesignError("The picture has too few pixels for that width. Use a larger picture.")
    named = _named_colour(rgb)
    rows, cols = _edges(ink.shape[0], height), _edges(ink.shape[1], width)
    marked = _share(ink, rows, cols)
    hollow, outside = _outlined(ink & ~np.isin(named, (PICK, STATION, DOCK)), height, width)
    grid = np.full((height, width), FLOOR)
    for r, c in np.argwhere(marked + hollow + outside >= FILLED):
        if outside[r, c] >= max(marked[r, c], hollow[r, c]):
            grid[r, c] = WALL
            continue
        symbols, counts = np.unique(named[rows[r]:rows[r + 1], cols[c]:cols[c + 1]], return_counts=True)
        most = symbols[counts.argmax()]
        grid[r, c] = most if most != " " and marked[r, c] >= FILLED else RACK

    # Walls are often thin lines, and in most colours they look like racking. A
    # line along the whole edge of the plan is the outer wall.
    deep, wide = max(1, rows[1] // 4), max(1, cols[1] // 4)
    for line, strip, edges in (
        (grid[0], ink[:deep].any(axis=0), cols), (grid[-1], ink[-deep:].any(axis=0), cols),
        (grid[:, 0], ink[:, :wide].any(axis=1), rows), (grid[:, -1], ink[:, -wide:].any(axis=1), rows),
    ):
        drawn = np.logical_or.reduceat(strip, edges[:-1])
        if (drawn | (line == WALL)).mean() > 0.6:
            line[np.isin(line, (RACK, FLOOR))] = WALL
    return "\n".join("".join(row) for row in grid)
