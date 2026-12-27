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
from simulation.robot import LIDAR_RANGE, MAX_ACCEL, MAX_REVERSE, MAX_TURN, RADIUS, RAYS, SCAN_PERIOD
from simulation.routes import FINE, aim, distance

from .view import BESIDE, SECTORS

ARC_POINTS = 6
SPEEDS = 6
TURNS = 15

#: The settings below were chosen by a random search on the evaluation's floors
#: with other seeds (scripts/tune_classical.py), so the comparison is with a
#: classical driver at its best and not one left on its first guesses.
SETTINGS = {
    "look_ahead": 1.745,     # s each arc is followed for
    "margin": 0.014,        # m, closest an arc may pass
    "comfort": 0.176,       # m, passing closer than this costs something
    "comfort_cost": 0.389,
    "heading_cost": 0.032,  # per radian away from the route at the end of the arc
    # Per metre left of straight ahead while something is close in front, so two
    # robots that meet both move to their right.
    "side_cost": 0.646,
    # Recovery: after this long without getting closer, back up for this long.
    "give_up_s": 10.081,
    "recover_s": 4.661,
}


@njit(cache=True)
def _best_arc(ranges, field, goal, pose, vel, limit, settings):
    look_ahead, margin, comfort, comfort_cost, heading_cost, side_cost = settings[:6]
    x, y, heading = pose
    # Obstacle points near enough to matter, in the robot's own frame.
    px, py = np.empty(RAYS), np.empty(RAYS)
    n = 0
    for k in range(RAYS):
        if ranges[k] < limit * look_ahead + RADIUS + comfort:
            angle = 2 * math.pi * k / RAYS
            px[n], py[n] = ranges[k] * math.cos(angle), ranges[k] * math.sin(angle)
            n += 1
    meeting = False
    for k in range(-15, 16):
        meeting |= ranges[k % RAYS] < 1.2
    low = max(0.0, vel[0] - MAX_ACCEL * SCAN_PERIOD)
    high = min(limit, vel[0] + MAX_ACCEL * SCAN_PERIOD)
    best, best_v, best_w = 1e9, 0.0, 0.0
    cos, sin = math.cos(heading), math.sin(heading)
    dt = look_ahead / ARC_POINTS
    arc_x, arc_y = np.empty(ARC_POINTS), np.empty(ARC_POINTS)
    for a in range(SPEEDS):
        # Fastest first: a good arc found early rules out most of the others.
        v = high - (high - low) * a / (SPEEDS - 1)
        for b in range(TURNS):
            w = MAX_TURN * (2 * b / (TURNS - 1) - 1)
            # Turn at the chosen rate for half the time, then straighten out.
            ax, ay, turn = 0.0, 0.0, 0.0
            for s in range(ARC_POINTS):
                if s < ARC_POINTS / 2:
                    turn += w * dt
                ax += v * math.cos(turn) * dt
                ay += v * math.sin(turn) * dt
                arc_x[s], arc_y[s] = ax, ay
            ex, ey = x + cos * ax - sin * ay, y + sin * ax + cos * ay
            if ex < 0 or ey < 0 or ex >= field.shape[1] / FINE or ey >= field.shape[0] / FINE:
                continue
            left = distance(field, ex, ey)
            # Nothing below makes an arc cheaper by more than its sideways reward.
            if left - side_cost * abs(ay) >= best:
                continue
            gap = 1e9
            for s in range(ARC_POINTS):
                for k in range(n):
                    gap = min(gap, (px[k] - arc_x[s]) ** 2 + (py[k] - arc_y[s]) ** 2)
            gap = math.sqrt(gap) - RADIUS
            if gap < margin and v > 0.0:
                continue
            nx, ny, _, _ = aim(field, goal[0], goal[1], ex, ey, 0.6, 1.0)
            off = 0.0
            if (nx - ex) ** 2 + (ny - ey) ** 2 > 0.01:
                off = math.atan2(ny - ey, nx - ex) - heading - turn
                off = abs(math.atan2(math.sin(off), math.cos(off)))
            cost = left + heading_cost * off
            if gap < comfort:
                cost += comfort_cost * (1 - max(gap, 0.0) / comfort)
            if meeting:
                # Headings grow to the right on the floor plan, so left is -y.
                cost -= side_cost * ay
            if cost < best:
                best, best_v, best_w = cost, v, w
    return best_v, best_w


@njit(cache=True)
def _command(ranges, field, goal, pose, vel, limit, settings, memory, rng):
    """``memory`` is [closest so far, seconds since then, recovery left, side]."""
    left = distance(field, pose[0], pose[1])
    if left < memory[0] - 0.2 or left > memory[0] + 3.0:
        memory[0], memory[1] = left, 0.0
    else:
        memory[1] += SCAN_PERIOD
    if memory[2] <= 0.0 and memory[1] > settings[6]:
        memory[0], memory[1] = left, 0.0
        memory[2] = settings[7] * (0.5 + random(rng))
        memory[3] = 1.0 if random(rng) < 0.5 else -1.0
    if memory[2] > 0.0:
        memory[2] -= SCAN_PERIOD
        behind = 1e9
        for k in range(RAYS // 2 - 20, RAYS // 2 + 21):
            behind = min(behind, ranges[k])
        return (-MAX_REVERSE if behind > RADIUS + 0.05 else 0.0), memory[3] * 0.8
    return _best_arc(ranges, field, goal, pose, vel, limit, settings)


@njit(cache=True, parallel=True)
def _all(scans, fields, goals, goal, pose, vel, limit, held, settings, memory, rng, out):
    for i in prange(goal.shape[0]):
        if held[i]:
            memory[i, 0], memory[i, 1] = 1e9, 0.0
            out[i] = 0.0
        else:
            out[i, 0], out[i, 1] = _command(
                scans[i], fields[goal[i]], goals[goal[i]], pose[i], vel[i], limit, settings, memory[i], rng[i]
            )


class ClassicalDriver:
    name = "classical"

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
        _all(floor.scan_now, floor.fields, floor.goals, floor.goal, floor.pose, floor.vel,
             floor.speed_limit, floor.held, self.settings, self.memory, self.rng, self.out)
        return self.out

    def explain(self, floor, i: int) -> dict:
        """The command for the present scan, and what it would be if some of the scan
        were empty. Changes nothing about the driving."""
        ranges = floor.scan_now[i]

        def arc(scan):
            return _best_arc(scan, floor.fields[floor.goal[i]], floor.goals[floor.goal[i]],
                             floor.pose[i], floor.vel[i], floor.speed_limit, self.settings)

        recovering = self.memory[i, 2] > 0
        command = np.array(self.out[i] if recovering else arc(ranges))
        sectors = np.repeat(command[None], SECTORS, axis=0)
        if not recovering:
            # Farther than an arc reaches, a sector cannot matter.
            near = ranges < floor.speed_limit * self.settings[0] + RADIUS + self.settings[2]
            near |= ranges < 1.2
            for s in range(SECTORS):
                rays = np.arange(4 * (s - BESIDE) - 2, 4 * (s + BESIDE) + 2) % RAYS
                if near[rays].any():
                    cleared = ranges.copy()
                    cleared[rays] = LIDAR_RANGE
                    sectors[s] = arc(cleared)
        without = {} if recovering else {"lidar": np.array(arc(np.full(RAYS, LIDAR_RANGE)))}
        return {
            "command": command, "without": without, "sectors": sectors,
            "mode": "recovering" if recovering else None,
        }
