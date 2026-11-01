"""One training floor: a real fleet, its orders, and what each robot is paid.

The reward weights are reasoned starting values, not searched ones. They sit at a
tenth of the single-robot scale because PPO clips the actor's and critic's gradient
together, and a robot running for hundreds of ticks would otherwise build value
targets so large that they starve the actor.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass

import numpy as np

from baselines.fleet_controller import FleetPlannerController
from simulation.config import ScenarioConfig
from simulation.dispatch import TaskQueue
from simulation.fleet import FleetSimulation
from simulation.navigation import DIRECTIONS, Position, bfs_distance_field

from .observation import FloorMap, FleetObserver, enforce_lanes

#: No robot moved, picked up or delivered for this many ticks with work waiting.
#: Training only. The engine's own deadlock flag counts charging as progress, so a
#: robot sitting on a charger hides a jam from it.
TRAINING_STALL_TICKS = 8

#: One robot's round trip in ticks, used to pace orders at about 80% of capacity.
ROUND_TRIP = {"small": 31, "large": 90}
HORIZON = {"small": 400, "large": 600}
#: Episode seeds start here, far above every seed reserved for tuning or testing.
FIRST_EPISODE_SEED = 10_000_000


@dataclass(frozen=True)
class RewardWeights:
    #: Per cell closer to the goal. Never clipped: clipped, a robot could profit
    #: from entering a long lane the wrong way and being paid per cell coming back.
    progress: float = 0.1
    #: Per tick away from the goal. A parked robot pays nothing.
    step: float = 0.01
    pickup: float = 0.5
    delivery: float = 2.0
    #: Split between the other robots on each delivery, so giving way can pay.
    team_share: float = 0.5
    #: A wall, shelf, moving obstacle or wrong-way move.
    collision: float = 0.1
    #: Pushing into a robot, so that waiting beats useless pushing.
    refused: float = 0.02
    #: Standing still on a cell another robot was just refused. This is the signal
    #: that teaches a parked robot to step aside.
    blocking: float = 0.03
    depleted: float = 6.0
    #: Paid by every living robot when a jam ends the episode. A backstop only: a
    #: jam starts long before it can be detected, so local costs do the teaching.
    jam: float = 1.0

    def to_dict(self) -> dict:
        return asdict(self)


class CachedFleet(FleetSimulation):
    """A fleet whose distance tables survive ``reset``, for fast repeated episodes."""

    def __init__(self, *args, shared_fields: dict | None = None, **kwargs) -> None:
        self._shared_fields = {} if shared_fields is None else shared_fields
        self._start_cells = None
        super().__init__(*args, **kwargs)

    def _field(self, target: Position) -> np.ndarray:
        field = self._shared_fields.get(target)
        if field is None:
            field = bfs_distance_field(self._walkable, target)
            self._shared_fields[target] = field
        return field

    def _candidate_start_cells(self):
        if self._start_cells is None:
            self._start_cells = super()._candidate_start_cells()
        return self._start_cells


class TrainingFloor:
    """One episode at a time of one fleet. Slots of a floor end together."""

    def __init__(
        self,
        config: ScenarioConfig,
        n_robots: int,
        floor_map: FloorMap,
        layout,
        directions,
        size: str,
        seed: int,
        shared_fields: dict,
        weights: RewardWeights = RewardWeights(),
        masked: tuple[str, ...] = (),
    ) -> None:
        self.n = n_robots
        self.size = size
        self.weights = weights
        self.map = floor_map
        self.horizon = HORIZON[size]
        self.round_trip = ROUND_TRIP[size]
        self._episode_seeds = np.random.default_rng(seed)
        self.queue = TaskQueue()
        self.sim = CachedFleet(
            config,
            n_robots=n_robots,
            layout=layout,
            task_queue=self.queue,
            directions=directions,
            shared_fields=shared_fields,
        )
        self.goals = FleetPlannerController(directions=directions)
        self.sim.reset(seed=FIRST_EPISODE_SEED)
        self.observer = FleetObserver(self.sim, floor_map, masked=masked)
        self.stats: Counter = Counter()
        self.goal_of: dict[int, Position] = {}
        self.view = np.zeros((n_robots, self.observer.view.shape[1]), dtype=np.float32)
        self.last_seed = -1
        self.reset()

    def next_seed(self) -> int:
        return int(self._episode_seeds.integers(FIRST_EPISODE_SEED, 2**31 - 1))

    def reset(self) -> None:
        self.last_seed = self.next_seed()
        self.queue = TaskQueue()
        self.sim.queue = self.queue
        self.sim.reset(seed=self.last_seed)
        self.goals.reset(self.sim)
        self.observer.reset()
        self.orders = np.random.default_rng(self.last_seed + 1)
        #: Half the episodes keep every robot busy. The rest leave robots idle,
        #: which is where a parked robot learns to make way.
        self.saturated = bool(self.orders.random() < 0.5)
        self.gap = max(1, round(1.25 * self.round_trip / self.n))
        self.tick = 0
        self.stall = 0
        self._feed_orders()
        self.prepare()

    def _feed_orders(self) -> None:
        layout = self.sim.layout
        points, stations = layout.storage_points, layout.packing_stations

        def add() -> None:
            self.queue.add(
                points[int(self.orders.integers(len(points)))],
                stations[int(self.orders.integers(len(stations)))],
                step=self.tick,
            )

        if self.saturated:
            for _ in range(self.n - len(self.queue.waiting())):
                add()
        elif self.tick % self.gap == 0:
            add()

    def prepare(self) -> None:
        """Ask the classical goal rule where each robot heads, once per tick."""
        self.goal_of = {
            robot_id: self.goals._goal_for(self.sim, robot_id)
            for robot_id, member in self.sim.members.items()
            if member.alive
        }

    def observe(self) -> np.ndarray:
        return self.observer.local(self.goal_of)

    def global_state(self) -> np.ndarray:
        return self.observer.global_state(self.goal_of)

    def step(self, chosen: np.ndarray) -> tuple[np.ndarray, bool, bool]:
        sim = self.sim
        wanted = {
            robot_id: int(chosen[robot_id])
            for robot_id, member in sim.members.items()
            if member.alive
        }
        actions, wrong_way = enforce_lanes(self.map, sim, wanted)
        before = {robot_id: sim.members[robot_id].position for robot_id in actions}
        self.observer.note_actions(actions)
        outcome = sim.step(actions)
        self.tick += 1

        rewards = self._rewards(outcome, actions, before, wrong_way)
        working = any(o.moved or o.picked_up or o.delivered for o in outcome.robots.values())
        self.stall = 0 if working or not sim.has_outstanding_work() else self.stall + 1

        stalled = self.stall >= TRAINING_STALL_TICKS
        terminated = sim.done or stalled
        truncated = not terminated and self.tick >= self.horizon
        if terminated:
            self.stats["jam_ends"] += 1
            for robot_id, member in sim.members.items():
                if member.alive:
                    rewards[robot_id] -= self.weights.jam
        if not terminated:
            self._feed_orders()
            self.prepare()
        return rewards, terminated, truncated

    def _rewards(self, outcome, actions, before, wrong_way) -> np.ndarray:
        weights, sim = self.weights, self.sim
        rewards = np.zeros(self.n, dtype=np.float64)
        standing = {member.position: i for i, member in sim.members.items() if member.alive}
        delivered = 0
        for robot_id, action in actions.items():
            result = outcome.robots[robot_id]
            member = sim.members[robot_id]
            goal = self.goal_of[robot_id]
            distance, _ = self.map.field(goal)
            start, now = before[robot_id], member.position
            pay = weights.progress * (int(distance[start]) - int(distance[now]))
            if start != goal:
                pay -= weights.step
            else:
                self.stats["on_goal"] += 1
            if result.picked_up:
                pay += weights.pickup
            if result.delivered:
                pay += weights.delivery
                delivered += 1
            if result.blocked_by_static or result.blocked_by_obstacle or robot_id in wrong_way:
                pay -= weights.collision
                self.stats["wrong_way"] += robot_id in wrong_way
                self.stats["collisions"] += 1
            if result.blocked_by_robot:
                pay -= weights.refused
                self.stats["refused"] += 1
                d_row, d_col = DIRECTIONS[action]
                holder = standing.get((start[0] + d_row, start[1] + d_col))
                if holder is not None:
                    held = outcome.robots[holder]
                    if not held.moved and held.charged == 0:
                        rewards[holder] -= weights.blocking
            if result.battery_depleted:
                pay -= weights.depleted
                self.stats["deaths"] += 1
            rewards[robot_id] += pay
        if delivered and self.n > 1:
            self.stats["deliveries"] += delivered
            share = weights.team_share * delivered / (self.n - 1)
            for robot_id, member in sim.members.items():
                if member.alive:
                    rewards[robot_id] += share
            # A delivering robot gets its own delivery, not a share of it too.
            for robot_id in actions:
                if outcome.robots[robot_id].delivered:
                    rewards[robot_id] -= share
        elif delivered:
            self.stats["deliveries"] += delivered
        self.stats["robot_ticks"] += len(actions)
        return rewards
