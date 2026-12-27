"""The A* driver: plans a path round what it sees and follows it.

Five times a second it marks what its lidar sees on a 10 cm grid around the robot,
runs A* (Hart, Nilsson and Raphael, 1968) to the goal through what is left, and
steers along the path that comes out. The distance to the goal on the building's map
is the search's estimate, so away from anything unexpected the path is the shortest
one. It sees exactly what the learned driver sees, and like the dynamic window driver
it backs up and turns after getting nowhere for a while.
"""

from __future__ import annotations

import heapq
import math

import numpy as np
from numba import njit, prange

from simulation.core import rack_gap
from simulation.robot import MAX_ACCEL, MAX_TURN, RADIUS, RAYS
from simulation.routes import FAR, distance

from .explain import explain_scan
from .recovery import recover

#: The search covers this many metres each way from the robot. Farther out it goes
#: by the map alone, which is exact there: nothing seen is taken into account.
REACH = 3.0
CELL = 0.1
HALF = round(REACH / CELL)
SIDE = 2 * HALF + 1
#: An echo this close to a wall or rack on the map is that wall or rack.
IS_RACK = 0.12

#: Chosen like the dynamic window driver's, by scripts/tune_classical.py on the same
#: floors, seeds and number of tries.
SETTINGS = {
    "margin": 0.076,         # m, closest the path may pass to a robot or a person
    "comfort": 0.277,         # m, passing closer than this costs something
    "comfort_cost": 2.423,    # extra cost of a metre right at the margin
    "side_cost": 0.098,       # extra cost of a metre to the left of someone ahead
    "look_ahead": 0.326,      # m along the path to steer for
    "turn_gain": 2.028,       # turn rate per radian off the path
    "brake": 0.196,           # s of clear space kept in front beyond the braking distance
    "give_up_s": 11.854,
    "recover_s": 1.011,
}


@njit(cache=True)
def _seen(ranges, solid, cell, pose, px, py):
    """The echoes that are not on the map: robots and people. Returns how many."""
    n = 0
    for k in range(RAYS):
        if ranges[k] < REACH + 0.5:
            angle = pose[2] + 2 * math.pi * k / RAYS
            ex, ey = pose[0] + ranges[k] * math.cos(angle), pose[1] + ranges[k] * math.sin(angle)
            if rack_gap(solid, ex, ey, cell) > IS_RACK:
                px[n], py[n] = ex, ey
                n += 1
    return n


@njit(cache=True)
def _mark(px, py, n, pose, settings, extra):
    """What a metre costs on top of the map around everything seen; -1 is blocked."""
    margin, comfort, comfort_cost, side_cost = settings[:4]
    cos, sin = math.cos(pose[2]), math.sin(pose[2])
    reach = RADIUS + margin + comfort
    cells = int(reach / CELL) + 1
    for k in range(n):
        dx, dy = px[k] - pose[0], py[k] - pose[1]
        row, col = round(dy / CELL) + HALF, round(dx / CELL) + HALF
        for r in range(max(0, row - cells), min(SIDE, row + cells + 1)):
            for c in range(max(0, col - cells), min(SIDE, col + cells + 1)):
                gap = math.sqrt(((c - HALF) * CELL - dx) ** 2 + ((r - HALF) * CELL - dy) ** 2)
                if gap < RADIUS + margin:
                    extra[r, c] = -1.0
                elif gap < reach and extra[r, c] >= 0.0:
                    near = 1 - (gap - RADIUS - margin) / comfort
                    extra[r, c] = max(extra[r, c], comfort_cost * near)
    if side_cost > 0.0:
        ahead = False
        for k in range(n):
            dx, dy = px[k] - pose[0], py[k] - pose[1]
            fx, fy = cos * dx + sin * dy, -sin * dx + cos * dy
            ahead |= 0.0 < fx < 2.0 and abs(fy) < 0.5
        if ahead:
            # Two robots that meet both move to their right. Left is -y.
            for r in range(SIDE):
                for c in range(SIDE):
                    if extra[r, c] >= 0.0:
                        aside = -sin * (c - HALF) * CELL + cos * (r - HALF) * CELL
                        extra[r, c] += side_cost * min(1.0, max(0.0, -aside + 0.1))


@njit(cache=True)
def _plan(field, goal, solid, cell, pose, extra, path):
    """A* from the robot. Fills ``path`` from the far end back to the robot and
    returns its length, or 0 if there is no way through."""
    cost = np.full((SIDE, SIDE), 1e9)
    came = np.full((SIDE, SIDE), -1, dtype=np.int64)
    closed = np.zeros((SIDE, SIDE), dtype=np.bool_)
    ground = np.full((SIDE, SIDE), -1.0)   # -1 until looked at, 0 where it cannot go
    cost[HALF, HALF], ground[HALF, HALF] = 0.0, 1.0
    heap = [(distance(field, pose[0], pose[1]), HALF, HALF)]
    while heap:
        _, r, c = heapq.heappop(heap)
        if closed[r, c]:
            continue
        closed[r, c] = True
        x, y = pose[0] + (c - HALF) * CELL, pose[1] + (r - HALF) * CELL
        if (r in (0, SIDE - 1) or c in (0, SIDE - 1)
                or (x - goal[0]) ** 2 + (y - goal[1]) ** 2 < CELL**2):
            n = 0
            at = r * SIDE + c
            while at >= 0:
                path[n, 0], path[n, 1] = pose[0] + (at % SIDE - HALF) * CELL, pose[1] + (at // SIDE - HALF) * CELL
                n += 1
                at = came[at // SIDE, at % SIDE]
            return n
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                a, b = r + dr, c + dc
                if a < 0 or b < 0 or a >= SIDE or b >= SIDE or closed[a, b]:
                    continue
                nx, ny = pose[0] + (b - HALF) * CELL, pose[1] + (a - HALF) * CELL
                if ground[a, b] < 0.0:
                    gap = rack_gap(solid, nx, ny, cell)
                    # Much like the prices of the map in simulation/routes.py.
                    ground[a, b] = (0.0 if gap < RADIUS else 6.0 if gap < RADIUS + 0.06
                                    else 1.3 if gap < 0.4 else 1.0)
                # A robot that is already too close may drive out, so only cells
                # nearer than its own to what it sees are closed to it.
                if ground[a, b] == 0.0 or (extra[a, b] < 0.0 and extra[r, c] >= 0.0):
                    continue
                price = 6.0 if extra[a, b] < 0.0 else ground[a, b] + extra[a, b]
                new = cost[r, c] + CELL * (1.41421356 if dr and dc else 1.0) * price
                if new < cost[a, b] - 1e-9:
                    left = distance(field, nx, ny)
                    if left >= FAR:
                        continue
                    cost[a, b], came[a, b] = new, r * SIDE + c
                    heapq.heappush(heap, (new + left, a, b))
    return 0


@njit(cache=True)
def _clear_ahead(px, py, n, solid, cell, pose, turn):
    """Metres the robot can drive along its arc before touching anything."""
    cos, sin = math.cos(pose[2]), math.sin(pose[2])
    x, y, heading, gone = 0.0, 0.0, 0.0, 0.0
    while gone < 1.2:
        for k in range(n):
            dx, dy = px[k] - pose[0], py[k] - pose[1]
            fx, fy = cos * dx + sin * dy, -sin * dx + cos * dy
            # Only what the robot is getting closer to can stop it.
            if ((fx - x) ** 2 + (fy - y) ** 2 < (RADIUS + 0.02) ** 2
                    and (fx - x) * math.cos(heading) + (fy - y) * math.sin(heading) > 0):
                return gone
        nx, ny = x + 0.05 * math.cos(heading), y + 0.05 * math.sin(heading)
        gap = rack_gap(solid, pose[0] + cos * nx - sin * ny, pose[1] + sin * nx + cos * ny, cell)
        if gap < RADIUS + 0.01 and gap < rack_gap(solid, pose[0] + cos * x - sin * y, pose[1] + sin * x + cos * y, cell):
            return gone
        x, y = nx, ny
        heading += 0.05 * turn
        gone += 0.05
    return gone


@njit(cache=True)
def _command(ranges, field, goal, solid, cell, pose, limit, settings, memory, rng):
    back, v, w = recover(ranges, distance(field, pose[0], pose[1]), settings[7], settings[8], memory, rng)
    if back:
        return v, w
    look_ahead, gain, brake = settings[4:7]
    px, py = np.empty(RAYS), np.empty(RAYS)
    n = _seen(ranges, solid, cell, pose, px, py)
    extra = np.zeros((SIDE, SIDE))
    _mark(px, py, n, pose, settings, extra)
    path = np.empty((SIDE * SIDE, 2))
    length = _plan(field, goal, solid, cell, pose, extra, path)
    if length == 0:
        return 0.0, 0.0    # No way through: wait for one.
    # Steer for the point on the path a little way ahead, or for the goal itself.
    ax, ay = path[max(0, length - 1 - round(look_ahead / CELL))]
    left = math.sqrt((goal[0] - pose[0]) ** 2 + (goal[1] - pose[1]) ** 2)
    if left < look_ahead:
        ax, ay = goal
    off = math.atan2(ay - pose[1], ax - pose[0]) - pose[2]
    off = math.atan2(math.sin(off), math.cos(off))
    w = max(-MAX_TURN, min(MAX_TURN, gain * off))
    v = limit * max(0.0, math.cos(off)) ** 2 if abs(off) < 1.2 else 0.0
    clear = _clear_ahead(px, py, n, solid, cell, pose, w / max(v, 0.1))
    # Fast enough to stop in the clear space, after ``brake`` seconds.
    v = min(v, max(0.0, MAX_ACCEL * (math.sqrt(brake**2 + 2 * clear / MAX_ACCEL) - brake)))
    return min(v, left / 0.4), w


@njit(cache=True, parallel=True)
def _all(scans, fields, goals, goal, solid, cell, pose, limit, held, settings, memory, rng, out):
    for i in prange(goal.shape[0]):
        if held[i]:
            memory[i, 0], memory[i, 1] = 1e9, 0.0
            out[i] = 0.0
        else:
            out[i, 0], out[i, 1] = _command(
                scans[i], fields[goal[i]], goals[goal[i]], solid, cell, pose[i], limit, settings, memory[i], rng[i]
            )


class AStarDriver:
    name = "astar"

    def __init__(self, **changes: float) -> None:
        self.settings = np.array(list({**SETTINGS, **changes}.values()))

    def reset(self, floor) -> None:
        self.memory = np.zeros((floor.n, 4))
        self.memory[:, 0] = 1e9
        self.goal = floor.goal.copy()
        self.rng = (np.arange(1, floor.n + 1, dtype=np.uint64) * np.uint64(7919)
                    + np.uint64(floor.seed)).reshape(-1, 1)
        self.out = np.zeros((floor.n, 2))

    def commands(self, floor) -> np.ndarray:
        changed = floor.goal != self.goal
        self.memory[changed] = (1e9, 0.0, 0.0, 0.0)
        self.goal = floor.goal.copy()
        _all(floor.scan_now, floor.fields, floor.goals, floor.goal, floor.solid, floor.floor.cell, floor.pose,
             floor.speed_limit, floor.held, self.settings, self.memory, self.rng, self.out)
        return self.out

    def explain(self, floor, i: int) -> dict:
        """The command for the present scan, and what it would be if some of the scan
        were empty. Changes nothing about the driving."""
        def ask(ranges):
            # A memory of its own, so that asking is not counted as time without progress.
            memory = np.array([1e9, 0.0, 0.0, 0.0])
            return _command(ranges, floor.fields[floor.goal[i]], floor.goals[floor.goal[i]], floor.solid,
                            floor.floor.cell, floor.pose[i], floor.speed_limit, self.settings, memory,
                            self.rng[i].copy())

        recovering = self.out[i] if self.memory[i, 2] > 0 else None
        return explain_scan(ask, floor.scan_now[i], REACH + 0.5, recovering)
