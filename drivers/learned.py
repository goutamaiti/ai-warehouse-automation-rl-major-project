"""The driver trained with reinforcement learning.

One small network, shared by every robot, turns what a robot sees into a wheel
command five times a second. It runs on NumPy, so the live floor needs no PyTorch.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from simulation.robot import MAX_REVERSE, MAX_TURN, RADIUS, SCAN_PERIOD
from simulation.routes import distance

from .view import BESIDE, FAR_AIM, NEAR_AIM, SEE, SECTORS, SIZE, view

#: A network gives the same answer to the same view, so a robot could stay wedged
#: against a corner for ever. After this long without getting closer to its goal it
#: draws its commands at random around the network's answer, as it did in training.
HESITATE_S = 8.0

#: What a sector of the scan reads when there is nothing in it.
CLEAR_SECTOR = 0.3 / (0.3 + SEE - RADIUS)

MODELS = Path(__file__).with_name("models")


class LearnedDriver:
    name = "learned"

    def __init__(self, model: str = "driver_seed0") -> None:
        with np.load(MODELS / f"{model}.npz") as saved:
            count = (len(saved.files) - 1) // 2
            #: How far training let each command stray from the network's answer.
            self.spread = saved["spread"]
            self.layers = [(saved[f"w{i}"].T, saved[f"b{i}"]) for i in range(count)]

    def reset(self, floor) -> None:
        self.seen = np.zeros((floor.n, SIZE), dtype=np.float32)
        self.closest = np.full(floor.n, np.inf)
        self.since = np.zeros(floor.n)
        self.goal = floor.goal.copy()
        self.rng = np.random.default_rng(floor.seed)

    def _view(self, floor, i: int, out: np.ndarray) -> None:
        view(
            out, floor.scan_now[i], floor.scan_before[i], floor.fields[floor.goal[i]],
            floor.goals[floor.goal[i]], floor.pose[i], floor.vel[i], floor.speed_limit,
            floor.front_only, floor.load[i], floor.held[i],
        )

    def _answer(self, x: np.ndarray) -> np.ndarray:
        """The network's output, one row for each view."""
        for weight, bias in self.layers[:-1]:
            x = np.maximum(x @ weight + bias, 0.0)
        weight, bias = self.layers[-1]
        return x @ weight + bias

    def commands(self, floor) -> np.ndarray:
        for i in range(floor.n):
            self._view(floor, i, self.seen[i])
            left = distance(floor.fields[floor.goal[i]], floor.pose[i, 0], floor.pose[i, 1])
            if floor.held[i] or floor.goal[i] != self.goal[i] or left < self.closest[i] - 0.2:
                self.closest[i], self.since[i] = left, 0.0
            else:
                self.since[i] += SCAN_PERIOD
        self.goal = floor.goal.copy()
        x = self._answer(self.seen)
        x += (self.since > HESITATE_S)[:, None] * self.spread * self.rng.standard_normal(x.shape)
        return _to_wheels(x, floor.speed_limit)

    def explain(self, floor, i: int) -> dict:
        """The command for the present scan, and what it would be if one thing the
        robot sees were taken away. Changes nothing about the driving."""
        seen = np.zeros(SIZE, dtype=np.float32)
        self._view(floor, i, seen)
        views = np.repeat(seen[None], 4 + SECTORS, axis=0)
        views[1, : 2 * SECTORS] = CLEAR_SECTOR
        # The older scan the same as this one: everything around it stands still.
        views[2, SECTORS : 2 * SECTORS] = seen[:SECTORS]
        # The two points on its way, moved to straight ahead at the usual distance.
        way = 2 * SECTORS
        views[3, way : way + 4] = NEAR_AIM, 0.0, FAR_AIM / 2, 0.0
        for s in range(SECTORS):
            around = np.arange(s - BESIDE, s + BESIDE + 1) % SECTORS
            views[4 + s, around] = views[4 + s, SECTORS + around] = CLEAR_SECTOR
        wheels = _to_wheels(self._answer(views), floor.speed_limit)
        return {
            "command": wheels[0],
            "without": {"lidar": wheels[1], "motion": wheels[2], "bends": wheels[3]},
            "sectors": wheels[4:],
            "mode": "hesitating" if self.since[i] > HESITATE_S else None,
        }


def _to_wheels(x: np.ndarray, limit: float) -> np.ndarray:
    """Network outputs as forward speed (m/s) and turn (rad/s)."""
    x = np.clip(x, -1.0, 1.0)
    forward = -MAX_REVERSE + (x[:, 0] + 1) / 2 * (limit + MAX_REVERSE)
    return np.stack([forward, x[:, 1] * MAX_TURN], axis=1).astype(np.float64)
