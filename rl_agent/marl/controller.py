"""The trained team on a live floor. Same interface as the classical controller.

Every living robot is asked every tick, including one parked on its goal: a robot
forced to wait there is a wall, and learning to step aside is the whole point. The
classical rule still chooses each robot's goal. Its traffic rules are never used.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch

from baselines.fleet_controller import FleetPlannerController
from simulation.fleet import FleetSimulation
from simulation.navigation import Position

from .observation import FloorMap, FleetObserver, enforce_lanes


class FleetMARLController:
    name = "marl"

    def __init__(
        self,
        model,
        seed: int = 0,
        deterministic: bool = False,
        directions=None,
        masked: tuple[str, ...] = (),
    ) -> None:
        self.model = model
        self.seed = int(seed)
        self.deterministic = deterministic
        self.directions = directions
        self.masked = tuple(masked)
        self.goals = FleetPlannerController(directions=directions)
        self.full_size = int(model.observation_space.shape[0])
        self._rng = np.random.default_rng(self.seed)
        self.map: FloorMap | None = None
        self.observer: FleetObserver | None = None
        self.wrong_way_attempts = 0

    @classmethod
    def load(cls, path: str | Path, **options) -> FleetMARLController:
        from stable_baselines3 import PPO

        return cls(PPO.load(path, device="cpu"), **options)

    def reset(self, sim: FleetSimulation) -> None:
        self.goals.reset(sim)
        self._rng = np.random.default_rng(self.seed)
        self.map = FloorMap(sim.walkable, self.directions)
        self.observer = FleetObserver(sim, self.map, masked=self.masked)
        self.wrong_way_attempts = 0

    def goals_now(self, sim: FleetSimulation) -> dict[int, Position]:
        return {
            robot_id: self.goals._goal_for(sim, robot_id)
            for robot_id, member in sim.members.items()
            if member.alive
        }

    def act(self, sim: FleetSimulation) -> dict[int, int]:
        goals = self.goals_now(sim)
        if not goals:
            return {}
        views = self.observer.local(goals)
        living = sorted(goals)
        # The global part of the input is zeros: the actor never reads it.
        rows = np.zeros((len(living), self.full_size), dtype=np.float32)
        rows[:, : views.shape[1]] = views[living]
        wanted = dict(zip(living, self._choose(rows)))
        actions, wrong_way = enforce_lanes(self.map, sim, wanted)
        self.wrong_way_attempts += len(wrong_way)
        self.observer.note_actions(actions)
        return actions

    def _choose(self, rows: np.ndarray) -> list[int]:
        tensor, _ = self.model.policy.obs_to_tensor(rows)
        with torch.no_grad():
            probabilities = self.model.policy.get_distribution(tensor).distribution.probs
        if self.deterministic:
            return [int(action) for action in probabilities.argmax(dim=1).numpy()]
        # Drawn from this run's own generator, so a run repeats from its seed.
        cumulative = probabilities.numpy().cumsum(axis=1)
        cumulative[:, -1] = 1.0
        draws = self._rng.random((len(rows), 1))
        return [int(action) for action in (cumulative > draws).argmax(axis=1)]
