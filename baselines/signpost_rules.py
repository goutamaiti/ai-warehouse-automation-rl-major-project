"""Two fleets with no learning, reading exactly the view the trained policy gets.

The route arrows come from the map, so a good result from a trained policy proves
nothing until these are beaten. Each is compared with it on the same floors, seeds
and orders:

* ``follower``: go where the arrow points, with 10% random legal moves, because a
  pure follower jams at once.
* ``local_rule``: a short hand-written traffic rule. The higher-numbered robot gives
  way head-on, and a parked robot steps aside when someone needs its cell.

The only difference from the trained policy is written against learned. Both were
frozen before any training, and the rule was tuned on seeds 0-4 only.
"""

from __future__ import annotations

import numpy as np

from rl_agent.marl.observation import (
    ARROWS,
    FACING,
    LEGAL,
    ON_GOAL,
    PEERS,
    STATIC,
    STREAK,
    FloorMap,
    FleetObserver,
    enforce_lanes,
)
from simulation.engine import Action
from simulation.fleet import FleetSimulation

from .fleet_controller import FleetPlannerController

#: Where each adjacent cell sits in the 5x5 views: up, down, left, right.
ADJACENT = (7, 17, 11, 13)
WAIT = int(Action.WAIT)
#: Refused this many times in a row, a robot tries going round.
PATIENCE = 4 / 8


class SignpostController:
    def __init__(
        self,
        local_rule: bool = False,
        epsilon: float = 0.1,
        seed: int = 0,
        directions=None,
    ) -> None:
        self.name = "local_rule" if local_rule else "follower"
        self.local_rule = local_rule
        self.epsilon = epsilon
        self.seed = int(seed)
        self.directions = directions
        self.goals = FleetPlannerController(directions=directions)
        self._rng = np.random.default_rng(self.seed)
        self.map: FloorMap | None = None
        self.observer: FleetObserver | None = None

    def reset(self, sim: FleetSimulation) -> None:
        self.goals.reset(sim)
        self._rng = np.random.default_rng(self.seed)
        self.map = FloorMap(sim.walkable, self.directions)
        self.observer = FleetObserver(sim, self.map)

    def act(self, sim: FleetSimulation) -> dict[int, int]:
        goals = {
            robot_id: self.goals._goal_for(sim, robot_id)
            for robot_id, member in sim.members.items()
            if member.alive
        }
        views = self.observer.local(goals)
        choose = self._by_rule if self.local_rule else self._follow
        wanted = {robot_id: choose(views[robot_id]) for robot_id in goals}
        actions, _ = enforce_lanes(self.map, sim, wanted)
        self.observer.note_actions(actions)
        return actions

    @staticmethod
    def _legal(view: np.ndarray) -> list[int]:
        return [a for a in range(4) if view[LEGAL + a] > 0]

    @staticmethod
    def _best(view: np.ndarray, legal: list[int]) -> int:
        return min(legal, key=lambda a: view[ARROWS + a])

    def _follow(self, view: np.ndarray) -> int:
        legal = self._legal(view)
        if not legal:
            return WAIT
        if self._rng.random() < self.epsilon:
            return int(self._rng.choice(legal))
        return WAIT if view[ON_GOAL] > 0 else self._best(view, legal)

    def _by_rule(self, view: np.ndarray) -> int:
        legal = self._legal(view)
        if not legal:
            return WAIT
        free = [
            a
            for a in legal
            if view[PEERS + ADJACENT[a]] == 0 and view[STATIC + ADJACENT[a]] == 0
        ]
        if view[ON_GOAL] > 0:
            pressed = any(view[FACING + a] > 0 for a in range(4))
            return int(self._rng.choice(free)) if pressed and free else WAIT

        best = self._best(view, legal)
        peer = view[PEERS + ADJACENT[best]]
        if peer == 0:
            return best
        sides = [a for a in free if a != best]
        head_on = view[FACING + best] > 0
        if (head_on and peer > 0) or view[STREAK] >= PATIENCE:
            return int(self._rng.choice(sides)) if sides else WAIT
        return best
