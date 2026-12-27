"""Distances and directions through the floor, for any point and not just cells.

A robot has a map of the building, as real warehouse robots do. For each goal the
map gives the distance to it from everywhere, on a 20 cm mesh. A robot reads two
things off that: how far it has to go, and a point a little way ahead to aim for.
The mesh knows nothing about other robots or people. Getting past those is the
driver's job, from its lidar.
"""

from __future__ import annotations

import heapq
import math
from functools import lru_cache

import numpy as np
from numba import njit

from .core import rack_gap
from .floors import Floor, get_floor
from .robot import RADIUS

#: Mesh points per metre.
FINE = 5
STEP = 1.0 / FINE
FAR = 1e6

_NEIGHBOURS = [(dr, dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1) if dr or dc]


#: Routes keep this far, in metres across and down, from the middle of a dock or station.
KEEP_OUT = 0.5


@njit(cache=True)
def _mesh_cost(solid, cell, height, width, busy):
    rows, cols = math.ceil(height * FINE - 1e-9), math.ceil(width * FINE - 1e-9)
    cost = np.zeros((rows, cols))
    for r in range(rows):
        for c in range(cols):
            y, x = (r + 0.5) * STEP, (c + 0.5) * STEP
            row, col = int(y / cell), int(x / cell)
            if row >= solid.shape[0] or col >= solid.shape[1] or solid[row, col]:
                continue
            gap = rack_gap(solid, x, y, cell)
            cost[r, c] = 6.0 if gap < RADIUS + 0.03 else 1.3 if gap < 0.4 else 1.0
            for k in range(busy.shape[0]):
                if abs(busy[k, 0] - x) < KEEP_OUT and abs(busy[k, 1] - y) < KEEP_OUT:
                    cost[r, c] *= 3.0
                    break
    return cost


def mesh_cost(floor: Floor) -> np.ndarray:
    """What a metre costs at each mesh point: 0 inside racking, more where it is
    tight, and more through docks and stations so routes go round them."""
    busy = np.concatenate([floor.stations, floor.docks])
    return _mesh_cost(floor.solid, floor.cell, float(floor.height), float(floor.width), busy)


@njit(cache=True)
def _distances(cost, start_r, start_c):
    h, w = cost.shape
    out = np.full((h, w), FAR, dtype=np.float32)
    out[start_r, start_c] = 0.0
    heap = [(0.0, start_r, start_c)]
    while heap:
        d, r, c = heapq.heappop(heap)
        if d > out[r, c] + 1e-4:
            continue
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                nr, nc = r + dr, c + dc
                if (dr == 0 and dc == 0) or cost[nr, nc] == 0.0:
                    continue
                if dr and dc and (cost[r, nc] == 0.0 or cost[nr, c] == 0.0):
                    continue
                step = STEP * (1.41421356 if dr and dc else 1.0)
                nd = d + step * (cost[r, c] + cost[nr, nc]) / 2
                if nd < out[nr, nc] - 1e-5:
                    out[nr, nc] = nd
                    heapq.heappush(heap, (nd, nr, nc))
    return out


# The maps of a large floor take over 100 MB, so only the latest few are kept.
@lru_cache(maxsize=4)
def distance_maps(floor_name: str) -> np.ndarray:
    """(goals, height * 5, width * 5) distances in metres to every goal."""
    floor = get_floor(floor_name)
    cost = mesh_cost(floor)
    return np.stack([_distances(cost, int(y * FINE), int(x * FINE)) for x, y in floor.goals])


@njit(cache=True)
def distance(field, x, y):
    """Distance to the goal of ``field`` from any point, without steps between
    mesh points."""
    r, c = int(y * FINE), int(x * FINE)
    best = FAR
    for i in range(max(0, r - 1), min(field.shape[0], r + 2)):
        for j in range(max(0, c - 1), min(field.shape[1], c + 2)):
            if field[i, j] < FAR:
                off = math.sqrt(((i + 0.5) * STEP - y) ** 2 + ((j + 0.5) * STEP - x) ** 2)
                best = min(best, field[i, j] + off)
    return best


@njit(cache=True)
def aim(field, goal_x, goal_y, x, y, near, far):
    """Two points on the way to the goal, about ``near`` and ``far`` metres on."""
    r, c = int(y * FINE), int(x * FINE)
    if field[r, c] >= FAR:
        return goal_x, goal_y, goal_x, goal_y
    gone = 0.0
    nx, ny, found = goal_x, goal_y, False
    while gone < far:
        best, br, bc = field[r, c], r, c
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                a, b = r + dr, c + dc
                if a < 0 or b < 0 or a >= field.shape[0] or b >= field.shape[1]:
                    continue
                if dr and dc and (field[r, b] >= FAR or field[a, c] >= FAR):
                    continue
                if field[a, b] < best:
                    best, br, bc = field[a, b], a, b
        if br == r and bc == c:
            return nx, ny, goal_x, goal_y
        gone += STEP * math.sqrt((br - r) ** 2 + (bc - c) ** 2)
        r, c = br, bc
        if not found and gone >= near:
            nx, ny, found = (c + 0.5) * STEP, (r + 0.5) * STEP, True
    return nx, ny, (c + 0.5) * STEP, (r + 0.5) * STEP


def route(field: np.ndarray, goal: np.ndarray, x: float, y: float, limit: int = 2000) -> list[list[float]]:
    """The whole planned way to the goal, for drawing."""
    r, c = int(y * FINE), int(x * FINE)
    points = [[round(x, 2), round(y, 2)]]
    for _ in range(limit):
        options = [
            (field[r + dr, c + dc], r + dr, c + dc)
            for dr, dc in _NEIGHBOURS
            if field[r + dr, c + dc] < field[r, c]
            and not (dr and dc and (field[r, c + dc] >= FAR or field[r + dr, c] >= FAR))
        ]
        if not options:
            break
        _, r, c = min(options)
        points.append([round((c + 0.5) * STEP, 2), round((r + 0.5) * STEP, 2)])
    points.append([round(float(goal[0]), 2), round(float(goal[1]), 2)])
    # Keep only the bends.
    kept = points[:1]
    for before, here, after in zip(points, points[1:], points[2:]):
        a = (here[0] - before[0]) * (after[1] - here[1])
        b = (here[1] - before[1]) * (after[0] - here[0])
        if abs(a - b) > 1e-6:
            kept.append(here)
    return kept + points[-1:]
