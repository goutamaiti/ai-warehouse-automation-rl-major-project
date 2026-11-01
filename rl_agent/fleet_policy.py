"""A trained single-robot PPO policy driving every robot on the Live floor.

What this is, and what it is not
--------------------------------
This is **not** multi-agent RL. Every robot runs the same policy, trained alone,
and no robot learned to cooperate. It answers a narrower question: how well does
a policy that never met another robot do on a shared floor? That is the bar
multi-agent training then has to clear.

Three things let a lone policy run here without retraining:

* **Peers are shown as moving obstacles.** The observation has no channel for
  other robots, but its 5x5 patch marks moving obstacles with 0.5, and
  ``ppo_dynamic`` was trained to navigate around exactly that.
* **PPO chooses moves, not goals.** Which robot takes which order is the
  classical dispatcher, and whether a robot heads for its task, a charger or a
  waiting cell is :class:`FleetPlannerController`'s rule. PPO only drives task
  legs: it was never trained to reach a charger or a waiting cell, and left to
  try, every lone robot ran flat.
* **Moves are sampled, not taken greedily.** The greedy move is the same every
  time a robot sees the same thing, so a robot pushing into a shelf pushes for
  ever.

So this must always be reported as a hybrid, never as "RL runs the warehouse".
The classical traffic rules (stepping aside, holding reversals) are deliberately
left out: they are what is being compared against. Without them two robots can
meet head-on in a narrow aisle with neither giving way, and the floor stops. That
is the limit multi-agent training exists to remove, so it is reported, not
patched. All of this is measured in data/fleet/ppo_fleet.json.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch

from baselines.fleet_controller import FleetPlannerController
from simulation.engine import Action
from simulation.fleet import FleetSimulation
from simulation.navigation import UNREACHABLE, Position, bfs_distance_field

#: The policy for the Live floor: the one trained around moving obstacles.
FLEET_POLICY = "ppo_dynamic"

#: Patch values, the same three the single-robot environment uses.
FREE, MOVING, BLOCKED = 0.0, 0.5, 1.0


def distance_scale(sim: FleetSimulation) -> float:
    """The single-robot environment's constant for normalising path distances."""
    longest = 1
    for anchor in sim.layout.packing_stations + sim.layout.charging_stations:
        field = bfs_distance_field(sim.walkable, anchor)
        longest = max(longest, int(field[field != UNREACHABLE].max()))
    return float(longest)


def local_patch(sim: FleetSimulation, robot_id: int, window: int) -> np.ndarray:
    """The cells around a robot, with every other robot marked as moving."""
    radius = window // 2
    height, width = sim.layout.shape
    row, col = sim.members[robot_id].position

    grid = np.where(sim.walkable, FREE, BLOCKED).astype(np.float32)
    grid[sim.obstacles.occupancy(sim.layout.shape)] = MOVING
    for other_id, other in sim.members.items():
        if other_id != robot_id:
            # A flat robot never moves again, so it is as solid as a shelf.
            grid[other.position] = MOVING if other.alive else BLOCKED

    patch = np.full((window, window), BLOCKED, dtype=np.float32)
    for i, r in enumerate(range(row - radius, row + radius + 1)):
        for j, c in enumerate(range(col - radius, col + radius + 1)):
            if 0 <= r < height and 0 <= c < width:
                patch[i, j] = grid[r, c]
    return patch.reshape(-1)


def observation(
    sim: FleetSimulation, robot_id: int, goal: Position, scale: float, window: int
) -> np.ndarray:
    """One robot's view, in the layout the policy was trained on."""
    height, width = sim.layout.shape
    row_scale = max(height - 1, 1)
    col_scale = max(width - 1, 1)
    member = sim.members[robot_id]
    robot = member.position
    charger, to_charger = sim.nearest_charger(robot)

    def normalised(distance: int) -> float:
        return 1.0 if distance < 0 else float(min(distance / scale, 1.0))

    scalars = np.array(
        [
            robot[0] / row_scale,
            robot[1] / col_scale,
            goal[0] / row_scale,
            goal[1] / col_scale,
            (goal[0] - robot[0]) / row_scale,
            (goal[1] - robot[1]) / col_scale,
            normalised(sim.path_distance(robot, goal)),
            member.robot.battery_fraction(sim.config.battery),
            1.0 if member.robot.carrying else 0.0,
            (charger[0] - robot[0]) / row_scale,
            (charger[1] - robot[1]) / col_scale,
            normalised(to_charger),
        ],
        dtype=np.float32,
    )
    combined = np.concatenate([scalars, local_patch(sim, robot_id, window)])
    return np.clip(combined, -1.0, 1.0).astype(np.float32)


class FleetPPOController:
    """Same interface as :class:`FleetPlannerController`: ``reset`` and ``act``."""

    name = "ppo"

    def __init__(
        self,
        model,
        seed: int = 0,
        deterministic: bool = False,
        planner_off_task: bool = True,
        directions=None,
    ) -> None:
        self.model = model
        self.seed = int(seed)
        self.deterministic = deterministic
        #: Let the classical planner drive every trip that is not a task leg.
        self.planner_off_task = planner_off_task
        #: Decides where each robot heads, and drives it there when asked to.
        self.goals = FleetPlannerController(directions=directions)
        self._rng = np.random.default_rng(self.seed)
        self._scale = 1.0
        self._window = 5

    @classmethod
    def load(cls, path: str | Path, **options) -> FleetPPOController:
        from stable_baselines3 import PPO

        return cls(PPO.load(path, device="cpu"), **options)

    def reset(self, sim: FleetSimulation) -> None:
        self.goals.reset(sim)
        self._rng = np.random.default_rng(self.seed)
        self._scale = distance_scale(sim)
        self._window = sim.config.observation_window

    def act(self, sim: FleetSimulation) -> dict[int, int]:
        """One action per living robot. A robot on its goal waits there."""
        actions: dict[int, int] = {}
        asking: list[int] = []
        views: list[np.ndarray] = []
        for robot_id, member in sim.members.items():
            if not member.alive:
                continue
            goal = self.goals._goal_for(sim, robot_id)
            if member.position == goal:
                actions[robot_id] = int(Action.WAIT)
                continue
            on_task = member.task is not None and goal == member.task.target
            if self.planner_off_task and not on_task:
                actions[robot_id] = self.goals._act_one(sim, robot_id)
                continue
            asking.append(robot_id)
            views.append(observation(sim, robot_id, goal, self._scale, self._window))
        if asking:
            actions.update(zip(asking, self._choose(np.stack(views))))
        return actions

    def _choose(self, views: np.ndarray) -> list[int]:
        if self.deterministic:
            chosen, _ = self.model.predict(views, deterministic=True)
            return [int(action) for action in chosen]
        # Sampled here rather than through predict(), which draws from torch's
        # global generator: a run has to be repeatable from its own seed.
        tensor, _ = self.model.policy.obs_to_tensor(views)
        with torch.no_grad():
            probabilities = self.model.policy.get_distribution(tensor).distribution.probs
        cumulative = probabilities.numpy().cumsum(axis=1)
        cumulative[:, -1] = 1.0
        draws = self._rng.random((len(views), 1))
        return [int(action) for action in (cumulative > draws).argmax(axis=1)]
