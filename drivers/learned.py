"""The driver trained with reinforcement learning.

One small network, shared by every robot, turns what a robot sees into a wheel
command five times a second. It runs on NumPy, so the live floor needs no PyTorch.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from simulation.robot import MAX_REVERSE, MAX_TURN

from .view import SIZE, view

MODELS = Path(__file__).with_name("models")


class LearnedDriver:
    name = "learned"

    def __init__(self, model: str = "driver") -> None:
        with np.load(MODELS / f"{model}.npz") as saved:
            count = len(saved.files) // 2
            self.layers = [(saved[f"w{i}"].T, saved[f"b{i}"]) for i in range(count)]

    def reset(self, floor) -> None:
        self.seen = np.zeros((floor.n, SIZE), dtype=np.float32)

    def commands(self, floor) -> np.ndarray:
        for i in range(floor.n):
            view(
                self.seen[i], floor.scan_now[i], floor.scan_before[i], floor.fields[floor.goal[i]],
                floor.goals[floor.goal[i]], floor.pose[i], floor.vel[i], floor.speed_limit,
                floor.front_only, floor.load[i], floor.held[i],
            )
        x = self.seen
        for weight, bias in self.layers[:-1]:
            x = np.maximum(x @ weight + bias, 0.0)
        weight, bias = self.layers[-1]
        x = np.clip(x @ weight + bias, -1.0, 1.0)
        forward = -MAX_REVERSE + (x[:, 0] + 1) / 2 * (floor.speed_limit + MAX_REVERSE)
        return np.stack([forward, x[:, 1] * MAX_TURN], axis=1).astype(np.float64)
