"""Getting unstuck: what a planning driver does after getting nowhere for a while."""

from __future__ import annotations

from numba import njit

from simulation.core import random
from simulation.robot import MAX_REVERSE, RADIUS, RAYS, SCAN_PERIOD


@njit(cache=True)
def recover(ranges, left, give_up, back_up, memory, rng):
    """Whether to back up now, and the speed and turn to do it with.

    ``left`` is the way to go to the goal; ``memory`` is [closest so far, seconds
    since then, recovery left, side to turn to]. After ``give_up`` seconds without
    getting closer, the robot backs up and turns for about ``back_up`` seconds."""
    if left < memory[0] - 0.2 or left > memory[0] + 3.0:
        memory[0], memory[1] = left, 0.0
    else:
        memory[1] += SCAN_PERIOD
    if memory[2] <= 0.0 and memory[1] > give_up:
        memory[0], memory[1] = left, 0.0
        memory[2] = back_up * (0.5 + random(rng))
        memory[3] = 1.0 if random(rng) < 0.5 else -1.0
    if memory[2] <= 0.0:
        return False, 0.0, 0.0
    memory[2] -= SCAN_PERIOD
    behind = 1e9
    for k in range(RAYS // 2 - 20, RAYS // 2 + 21):
        behind = min(behind, ranges[k])
    return True, (-MAX_REVERSE if behind > RADIUS + 0.05 else 0.0), memory[3] * 0.8
