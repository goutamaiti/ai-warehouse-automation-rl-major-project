"""The classical driver: a planned route and the dynamic window approach.

This is the standard way to drive a robot like this one (Fox, Burgard and Thrun,
1997; the default local planner of the ROS navigation stack). Five times a second
it tries out a fan of arcs the wheels could follow, drops those that would hit
something the lidar sees, and takes the one that ends nearest the goal along the
route. It sees exactly what the learned driver sees.

Like the ROS stack, it has a recovery step: a robot that has got nowhere for a
while backs up and turns before trying again.
"""

from __future__ import annotations

import math

import numpy as np
from numba import njit, prange

from simulation.core import random
from simulation.robot import MAX_ACCEL, MAX_REVERSE, MAX_TURN, RADIUS, RAYS, SCAN_PERIOD
from simulation.routes import FAR, aim, distance

LOOK_AHEAD = 1.6          # s each arc is followed for
ARC_POINTS = 6
SPEEDS = 6
TURNS = 15
MARGIN = 0.03             # m, closest an arc may pass
COMFORT = 0.15            # m, passing closer than this costs something
COMFORT_COST = 0.35
HEADING_COST = 0.12       # per radian away from the route at the end of the arc

#: Recovery: after this long without getting closer, back up for this long.
GIVE_UP_S = 8.0
RECOVER_S = 2.4


@njit(cache=True)
def _best_arc(ranges, field, goal, pose, vel, limit):
    x, y, heading = pose
    # Obstacle points near enough to matter, in the robot's own frame.
    px, py = np.empty(RAYS), np.empty(RAYS)
    n = 0
    for k in range(RAYS):
        if ranges[k] < limit * LOOK_AHEAD + RADIUS + COMFORT:
            angle = 2 * math.pi * k / RAYS
            px[n], py[n] = ranges[k] * math.cos(angle), ranges[k] * math.sin(angle)
            n += 1
    low = max(0.0, vel[0] - MAX_ACCEL * SCAN_PERIOD)
    high = min(limit, vel[0] + MAX_ACCEL * SCAN_PERIOD)
    best, best_v, best_w = 1e9, 0.0, 0.0
    cos, sin = math.cos(heading), math.sin(heading)
    for a in range(SPEEDS):
        v = low + (high - low) * a / (SPEEDS - 1)
        for b in range(TURNS):
            w = MAX_TURN * (2 * b / (TURNS - 1) - 1)
            # Fewer hard turns at speed would only waste arcs on the spot.
            dt = LOOK_AHEAD / ARC_POINTS
            ax, ay, turn, gap = 0.0, 0.0, 0.0, 1e9
            # Turn at the chosen rate for half the time, then straighten out.
            for s in range(ARC_POINTS):
                if s < ARC_POINTS / 2:
                    turn += w * dt
                ax += v * math.cos(turn) * dt
                ay += v * math.sin(turn) * dt
                for k in range(n):
                    gap = min(gap, (px[k] - ax) ** 2 + (py[k] - ay) ** 2)
            gap = math.sqrt(gap) - RADIUS
            if gap < MARGIN and v > 0.0:
                continue
            ex, ey = x + cos * ax - sin * ay, y + sin * ax + cos * ay
            if ex < 0 or ey < 0 or ex >= field.shape[1] / 5 or ey >= field.shape[0] / 5:
                continue
            left = distance(field, ex, ey)
            if left >= FAR:
                continue
            nx, ny, _, _ = aim(field, goal[0], goal[1], ex, ey, 0.6, 1.0)
            off = 0.0
            if (nx - ex) ** 2 + (ny - ey) ** 2 > 0.01:
                off = math.atan2(ny - ey, nx - ex) - heading - turn
                off = abs(math.atan2(math.sin(off), math.cos(off)))
            cost = left + HEADING_COST * off
            if gap < COMFORT:
                cost += COMFORT_COST * (1 - max(gap, 0.0) / COMFORT)
            if cost < best:
                best, best_v, best_w = cost, v, w
    return best_v, best_w


@njit(cache=True)
def _command(ranges, field, goal, pose, vel, limit, memory, rng):
    """``memory`` is [closest so far, seconds since then, recovery left, side]."""
    left = distance(field, pose[0], pose[1])
    if left < memory[0] - 0.2 or left > memory[0] + 3.0:
        memory[0], memory[1] = left, 0.0
    else:
        memory[1] += SCAN_PERIOD
    if memory[2] <= 0.0 and memory[1] > GIVE_UP_S:
        memory[0], memory[1] = left, 0.0
        memory[2] = RECOVER_S * (0.5 + random(rng))
        memory[3] = 1.0 if random(rng) < 0.5 else -1.0
    if memory[2] > 0.0:
        memory[2] -= SCAN_PERIOD
        behind = 1e9
        for k in range(RAYS // 2 - 20, RAYS // 2 + 21):
            behind = min(behind, ranges[k])
        return (-MAX_REVERSE if behind > RADIUS + 0.05 else 0.0), memory[3] * 0.8
    return _best_arc(ranges, field, goal, pose, vel, limit)


@njit(cache=True, parallel=True)
def _all(scans, fields, goals, goal, pose, vel, limit, held, memory, rng, out):
    for i in prange(goal.shape[0]):
        if held[i]:
            memory[i, 0], memory[i, 1] = 1e9, 0.0
            out[i] = 0.0
        else:
            out[i, 0], out[i, 1] = _command(
                scans[i], fields[goal[i]], goals[goal[i]], pose[i], vel[i], limit, memory[i], rng[i]
            )


class ClassicalDriver:
    name = "classical"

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
        _all(floor.scan_now, floor.fields, floor.goals, floor.goal, floor.pose, floor.vel,
             floor.speed_limit, floor.held, self.memory, self.rng, self.out)
        return self.out
