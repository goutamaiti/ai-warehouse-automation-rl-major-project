"""What a driver sees: its own lidar, its own wheels, and the way to its goal.

Nothing else reaches a driver. It is never told where the other robots or the
people are; it has to see them.
"""

from __future__ import annotations

import math

import numpy as np
from numba import njit

from simulation.robot import MAX_PAYLOAD, MAX_SPEED, MAX_TURN, RADIUS, RAYS
from simulation.routes import aim, distance

#: Rays are grouped by fours, keeping the nearest, so one sector is 8 degrees.
SECTORS = RAYS // 4
#: Farther than this makes no difference to the next few seconds.
SEE = 6.0
#: The older scan a driver compares with is this many scans back (0.4 s), which
#: is how it can tell that something is moving.
LOOK_BACK = 2

#: To test how much a direction matters, a sector is emptied together with this many
#: on each side (40 degrees in all), or one sector of a person would hide the rest.
BESIDE = 2

NEAR_AIM, FAR_AIM = 0.7, 2.0
SIZE = 2 * SECTORS + 13


@njit(cache=True)
def hide_rear(ranges, limit):
    """Leave only the front half of a scan. What is behind reads as clear."""
    for k in range(RAYS // 4 + 1, RAYS - RAYS // 4):
        ranges[k] = limit


@njit(cache=True)
def _sectors(ranges, out):
    for s in range(SECTORS):
        nearest = SEE
        for k in range(4 * s - 2, 4 * s + 2):
            nearest = min(nearest, ranges[k % RAYS])
        # 1 when touching, 0.5 at 30 cm, near 0 far away.
        out[s] = 0.3 / (0.3 + max(0.0, nearest - RADIUS))


@njit(cache=True)
def view(out, ranges, older, field, goal, pose, vel, limit, front_only, load, held):
    """Fill ``out`` with the numbers a trained policy reads (length SIZE)."""
    _sectors(ranges, out[:SECTORS])
    _sectors(older, out[SECTORS : 2 * SECTORS])
    x, y, heading = pose
    cos, sin = math.cos(heading), math.sin(heading)
    ax, ay, bx, by = aim(field, goal[0], goal[1], x, y, NEAR_AIM, FAR_AIM)
    rest = out[2 * SECTORS :]

    def ahead(px, py):
        return cos * (px - x) + sin * (py - y)

    def aside(px, py):
        return -sin * (px - x) + cos * (py - y)

    rest[0], rest[1] = ahead(ax, ay), aside(ax, ay)
    rest[2], rest[3] = ahead(bx, by) / 2, aside(bx, by) / 2
    left = distance(field, x, y)
    rest[4] = min(left, 10.0) / 10
    # The goal itself matters only for the last two metres.
    close = left < 2.0
    rest[5] = ahead(goal[0], goal[1]) if close else 0.0
    rest[6] = aside(goal[0], goal[1]) if close else 0.0
    rest[7] = vel[0] / MAX_SPEED
    rest[8] = vel[1] / MAX_TURN
    rest[9] = limit / MAX_SPEED
    rest[10] = 1.0 if front_only else 0.0
    rest[11] = load / MAX_PAYLOAD
    rest[12] = 1.0 if held else 0.0
