"""The warehouse floors.

``small`` and ``large`` are invented and drawn as text below. ``fort_pierce`` is a
true-size slice of a real building, built in :mod:`simulation.fort_pierce`. Any
other name is a design saved in ``data/floors`` (see :mod:`simulation.designs`).

In the drawn floors one character is one square metre.

``#`` wall, ``R`` racking, ``s`` pick point in front of racking, ``P`` packing
station, ``D`` charging dock, ``.`` open floor. Every robot has its own dock, so
a floor holds as many robots as it has docks.

The characters only place things. Robots do not move on this grid: they have a
position in metres and any heading (see :mod:`simulation.core`). A point (x, y)
is x metres from the left edge and y metres from the top one.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from functools import cached_property, lru_cache

import numpy as np

from . import designs, fort_pierce

SMALL = """
#####################
#...................#
#..s...s...s...s....#
#..RRR.RRR.RRR.RRR..#
#..RRR.RRR.RRR.RRR..#
#..s.s.s.s.s.s.s.s..#
#..RRR.RRR.RRR.RRR..#
#..RRR.RRR.RRR.RRR..#
#..s.s.s.s.s.s.s.s..#
#..RRR.RRR.RRR.RRR..#
#..RRR.RRR.RRR.RRR..#
#....s...s...s...s..#
#...................#
#D..P.DD.D.D.DD.P..D#
#####################
"""
LARGE = """
##############################################
#.....ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.s..#
#.....RRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRs.#
#.....RRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRs.#
#.P...RRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRs.#
#.....ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.s..#
#.....RRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRs.#
#.P...RRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRs.#
#.....RRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRs.#
#.....ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.s..#
#.P..........................................#
#............................................#
#............................................#
#.P...ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.s..#
#.....RRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRs.#
#.....RRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRs.#
#.P...RRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRs.#
#.....ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.s..#
#.....RRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRs.#
#.P...RRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRs.#
#.....RRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRRsRs.#
#.....ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.ss.s..#
#.P..........................................#
#............................................#
#............................................#
#.P..........................................#
#............................................#
#............................................#
#....D.D.D.D.D.D.D.D.D.D.D.D.D.D.D.D.D.D.D.D.#
##############################################
"""


class CellType(IntEnum):
    EMPTY = 0
    WALL = 1
    RACK = 2
    PICK = 3
    PACKING = 4
    DOCK = 5


_SYMBOLS = {".": 0, "#": 1, "R": 2, "s": 3, "P": 4, "D": 5}

#: Metres between the centre of a pick cell and where the robot stops in it. It
#: stops close to the racking, which leaves room for another robot to pass.
PICK_OFFSET = 0.2


@dataclass(frozen=True)
class Floor:
    """One floor, and the points on it that robots are sent to."""

    name: str
    #: Metres from left to right and from top to bottom.
    width: float
    height: float
    #: 1 where nothing can drive, in squares of ``cell`` metres.
    solid: np.ndarray
    cell: float
    #: True where people do not walk, on their own mesh of ``walk`` metres
    #: (down, across).
    no_go: np.ndarray
    walk: tuple[float, float]
    #: Positions in metres.
    picks: np.ndarray
    stations: np.ndarray
    docks: np.ndarray
    #: The way a docked robot faces.
    dock_heading: float
    #: What the site needs to draw this floor, beyond the points above.
    drawing: dict

    @cached_property
    def goals(self) -> np.ndarray:
        """Every pick, then every station, then every dock."""
        return np.concatenate([self.picks, self.stations, self.docks])

    def pick_goal(self, index: int) -> int:
        return index

    def station_goal(self, index: int) -> int:
        return len(self.picks) + index

    def dock_goal(self, index: int) -> int:
        return len(self.picks) + len(self.stations) + index


def _pick_position(grid: np.ndarray, row: int, col: int) -> tuple[float, float]:
    x, y = col + 0.5, row + 0.5
    for d_row, d_col in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        if grid[row + d_row, col + d_col] == CellType.RACK:
            return x + d_col * PICK_OFFSET, y + d_row * PICK_OFFSET
    raise ValueError(f"pick point ({row}, {col}) does not touch any racking")


def _drawn(name: str, text: str) -> Floor:
    grid = np.array([[_SYMBOLS[c] for c in line] for line in text.split()], dtype=np.int8)

    def cells(kind: CellType) -> list[tuple[int, int]]:
        return [(int(r), int(c)) for r, c in np.argwhere(grid == kind)]

    def centres(kind: CellType) -> np.ndarray:
        return np.array([(c + 0.5, r + 0.5) for r, c in cells(kind)])

    return Floor(
        name=name, width=grid.shape[1], height=grid.shape[0],
        solid=np.isin(grid, (CellType.WALL, CellType.RACK)).astype(np.uint8), cell=1.0,
        no_go=~np.isin(grid, (CellType.EMPTY, CellType.PICK)), walk=(1.0, 1.0),
        picks=np.array([_pick_position(grid, r, c) for r, c in cells(CellType.PICK)]),
        stations=centres(CellType.PACKING), docks=centres(CellType.DOCK),
        dock_heading=-np.pi / 2,
        drawing={
            "grid": grid.tolist(),
            "pick_cells": cells(CellType.PICK),
            "station_cells": cells(CellType.PACKING),
            "dock_cells": cells(CellType.DOCK),
        },
    )


def _fort_pierce() -> Floor:
    parts = fort_pierce.build()
    width, height = parts["size"]
    return Floor(
        name="fort_pierce", width=width, height=height,
        solid=parts["solid"], cell=parts["cell"], no_go=parts["no_go"], walk=parts["walk"],
        picks=parts["picks"], stations=parts["stations"], docks=parts["docks"], dock_heading=0.0,
        drawing={
            **{k: np.round(parts[k], 3).tolist() for k in ("racks", "columns", "north_doors", "south_doors")},
            "column_size": fort_pierce.COLUMN * fort_pierce.INCH,
            "door_width": fort_pierce.DOOR_WIDTH * fort_pierce.INCH,
        },
    )


@lru_cache(maxsize=16)
def get_floor(name: str) -> Floor:
    if name in ("small", "large"):
        return _drawn(name, {"small": SMALL, "large": LARGE}[name])
    if name == "fort_pierce":
        return _fort_pierce()
    if (text := designs.load(name)) is not None:
        return _drawn(name, text)
    raise ValueError(f"unknown floor {name!r}; expected 'small', 'large', 'fort_pierce' or a saved design")
