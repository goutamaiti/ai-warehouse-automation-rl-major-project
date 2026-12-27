"""The two warehouse floors, drawn as text. One character is one square metre.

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
from functools import lru_cache

import numpy as np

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
    grid: np.ndarray
    picks: tuple[tuple[int, int], ...]
    stations: tuple[tuple[int, int], ...]
    docks: tuple[tuple[int, int], ...]
    #: Goal positions in metres: every pick, then every station, then every dock.
    goals: np.ndarray

    @property
    def height(self) -> int:
        return self.grid.shape[0]

    @property
    def width(self) -> int:
        return self.grid.shape[1]

    @property
    def solid(self) -> np.ndarray:
        """1 where nothing can drive: walls and racking."""
        return np.isin(self.grid, (CellType.WALL, CellType.RACK)).astype(np.uint8)

    @property
    def no_go(self) -> np.ndarray:
        """True where people do not walk."""
        return ~np.isin(self.grid, (CellType.EMPTY, CellType.PICK))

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


@lru_cache(maxsize=None)
def get_floor(name: str) -> Floor:
    try:
        text = {"small": SMALL, "large": LARGE}[name]
    except KeyError:
        raise ValueError(f"unknown floor {name!r}; expected 'small' or 'large'") from None
    grid = np.array([[_SYMBOLS[c] for c in line] for line in text.split()], dtype=np.int8)

    def cells(kind: CellType) -> tuple[tuple[int, int], ...]:
        return tuple((int(r), int(c)) for r, c in np.argwhere(grid == kind))

    picks, stations, docks = (cells(k) for k in (CellType.PICK, CellType.PACKING, CellType.DOCK))
    goals = [_pick_position(grid, r, c) for r, c in picks]
    goals += [(c + 0.5, r + 0.5) for r, c in stations + docks]
    return Floor(name, grid, picks, stations, docks, np.array(goals))
