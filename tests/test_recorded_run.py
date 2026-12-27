"""The recorded run the site plays when no simulator is running.

The site presents this file as a real simulated run, so these pin that it still is
one: a whole run, from an empty floor to the last delivery, that breaks no rule.
Regenerate it with ``python scripts/run_fleet_studies.py recorded_run``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from simulation.warehouse import CellType

RECORDING = Path(__file__).resolve().parents[1] / "data" / "fleet" / "recorded_run.json"


@pytest.fixture(scope="module")
def recording() -> dict:
    return json.loads(RECORDING.read_text(encoding="utf-8"))


def test_every_order_is_collected_then_delivered(recording):
    frames, orders = recording["frames"], recording["orders"]
    assert len(orders) == 40
    for order in orders:
        assert order["assigned"] <= order["picked"] < order["delivered"] < len(frames)
        robot = order["robot_id"]
        assert frames[order["picked"]][robot][:2] == order["pickup"]
        assert frames[order["delivered"]][robot][:2] == order["dropoff"]
    assert max(order["delivered"] for order in orders) == len(frames) - 1


def test_robots_move_one_open_cell_at_a_time_and_never_share_one(recording):
    grid = recording["layout"]["grid"]
    before = None
    for frame in recording["frames"]:
        cells = [tuple(robot[:2]) for robot in frame]
        assert len(set(cells)) == len(cells)
        assert all(grid[r][c] not in (CellType.WALL, CellType.SHELF) for r, c in cells)
        assert all(robot[3] == 1 for robot in frame), "no robot may run flat"
        for (r, c), (pr, pc) in zip(cells, before or cells):
            assert abs(r - pr) + abs(c - pc) <= 1
        before = cells
