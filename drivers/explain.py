"""How the planning drivers' commands depend on the scan. See drivers/insight.py."""

from __future__ import annotations

import numpy as np

from simulation.robot import LIDAR_RANGE, RAYS

from .view import BESIDE, SECTORS


def explain_scan(ask, ranges: np.ndarray, reach: float, recovering: np.ndarray | None) -> dict:
    """The command ``ask(ranges)`` gives, and what it gives with parts of the scan
    emptied. Nothing farther than ``reach`` can matter to it. While a robot follows its
    fixed ``recovering`` command the scan hardly counts, so nothing is tried."""
    command = np.array(ask(ranges) if recovering is None else recovering)
    sectors = np.repeat(command[None], SECTORS, axis=0)
    if recovering is not None:
        return {"command": command, "without": {}, "sectors": sectors, "mode": "recovering"}
    for s in range(SECTORS):
        rays = np.arange(4 * (s - BESIDE) - 2, 4 * (s + BESIDE) + 2) % RAYS
        if ranges[rays].min() < reach:
            cleared = ranges.copy()
            cleared[rays] = LIDAR_RANGE
            sectors[s] = ask(cleared)
    nothing = np.array(ask(np.full(RAYS, LIDAR_RANGE)))
    return {"command": command, "without": {"lidar": nothing}, "sectors": sectors, "mode": None}
