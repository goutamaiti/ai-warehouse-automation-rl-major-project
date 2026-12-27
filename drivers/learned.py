"""The driver trained with reinforcement learning.

One small network, shared by every robot, turns what a robot sees into a wheel
command five times a second. It runs on NumPy, so the live floor needs no PyTorch.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from simulation.robot import MAX_REVERSE, MAX_TURN, SCAN_PERIOD
from simulation.routes import distance

from .view import SIZE, view

#: A network gives the same answer to the same view, so a robot could stay wedged
#: against a corner for ever. After this long without getting closer to its goal it
#: draws its commands at random around the network's answer, as it did in training.
HESITATE_S = 8.0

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

    def commands(self, floor) -> np.ndarray:
        for i in range(floor.n):
            view(
                self.seen[i], floor.scan_now[i], floor.scan_before[i], floor.fields[floor.goal[i]],
                floor.goals[floor.goal[i]], floor.pose[i], floor.vel[i], floor.speed_limit,
                floor.front_only, floor.load[i], floor.held[i],
            )
            left = distance(floor.fields[floor.goal[i]], floor.pose[i, 0], floor.pose[i, 1])
            if floor.held[i] or floor.goal[i] != self.goal[i] or left < self.closest[i] - 0.2:
                self.closest[i], self.since[i] = left, 0.0
            else:
                self.since[i] += SCAN_PERIOD
        self.goal = floor.goal.copy()
        x = self.seen
        for weight, bias in self.layers[:-1]:
            x = np.maximum(x @ weight + bias, 0.0)
        weight, bias = self.layers[-1]
        x = x @ weight + bias
        x += (self.since > HESITATE_S)[:, None] * self.spread * self.rng.standard_normal(x.shape)
        x = np.clip(x, -1.0, 1.0)
        forward = -MAX_REVERSE + (x[:, 0] + 1) / 2 * (floor.speed_limit + MAX_REVERSE)
        return np.stack([forward, x[:, 1] * MAX_TURN], axis=1).astype(np.float64)
