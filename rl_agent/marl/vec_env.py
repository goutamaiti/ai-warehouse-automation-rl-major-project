"""Stable-Baselines3's view of a warehouse: every robot on every floor is one slot.

PPO already trains on many parallel environments with one set of weights, so giving
each robot a slot makes that one policy shared by the whole fleet, with no new
algorithm code. Fleet sizes can differ between floors, so one run sees 1 to 20
robots and needs no staged curriculum.
"""

from __future__ import annotations

from collections import Counter

import numpy as np
from gymnasium import spaces
from stable_baselines3.common.vec_env import VecEnv

from backend.services.simulation_service import load_scenario_config
from simulation.fleet import FleetSimulation
from simulation.rmfs import build_rmfs_layout

from .floor import RewardWeights, TrainingFloor
from .observation import FULL_SIZE, LOCAL_SIZE, FloorMap

#: (floor, rules, robots, copies). The two-way 21x15 floor gets most of the slots
#: because that is where jams happen; the one-way floor nearly runs itself.
FLOOR_MIX = (
    ("small", "default", 1, 1),
    ("small", "default", 3, 2),
    ("small", "default", 5, 4),
    ("small", "default", 8, 3),
    ("small", "dynamic_obstacles", 5, 1),
    ("small", "battery_tuned", 5, 1),
    ("large", "battery_large_floor", 5, 1),
    ("large", "battery_large_floor", 10, 1),
    ("large", "battery_large_floor", 20, 1),
)

#: Trained on the small floor only, to test whether the policy generalises.
SMALL_ONLY = tuple(row for row in FLOOR_MIX if row[0] == "small")


class FleetVecEnv(VecEnv):
    """One observation row per robot. ``blank_global`` turns MAPPO into IPPO."""

    def __init__(
        self,
        mix=FLOOR_MIX,
        seed: int = 0,
        blank_global: bool = False,
        weights: RewardWeights = RewardWeights(),
        masked: tuple[str, ...] = (),
    ) -> None:
        self.blank_global = blank_global
        self.floors: list[TrainingFloor] = []
        self.slots: list[slice] = []
        tables: dict[str, tuple] = {}
        first = 0
        index = 0
        for size, rules, robots, copies in mix:
            if size not in tables:
                if size == "large":
                    layout, directions = build_rmfs_layout()
                else:
                    layout, directions = (
                        FleetSimulation(load_scenario_config("default"), n_robots=1).layout,
                        None,
                    )
                tables[size] = (
                    layout,
                    directions,
                    FloorMap(layout.walkable_mask(), directions),
                    {},
                )
            layout, directions, floor_map, fields = tables[size]
            for _ in range(copies):
                self.floors.append(
                    TrainingFloor(
                        load_scenario_config(rules),
                        robots,
                        floor_map,
                        layout,
                        directions,
                        size,
                        seed=int(np.random.SeedSequence([seed, index]).generate_state(1)[0]),
                        shared_fields=fields,
                        weights=weights,
                        masked=masked,
                    )
                )
                self.slots.append(slice(first, first + robots))
                first += robots
                index += 1
        self._rows = np.zeros((first, FULL_SIZE), dtype=np.float32)
        self._actions = None
        super().__init__(
            first,
            spaces.Box(-1.0, 1.0, (FULL_SIZE,), dtype=np.float32),
            spaces.Discrete(5),
        )

    # What SB3 requires of a VecEnv and never uses here.
    def get_attr(self, name, indices=None):
        if name == "render_mode":
            return [None] * self.num_envs
        raise AttributeError(name)

    def set_attr(self, name, value, indices=None):
        raise NotImplementedError

    def env_method(self, name, *args, indices=None, **kwargs):
        raise NotImplementedError

    def env_is_wrapped(self, wrapper_class, indices=None):
        return [False] * self.num_envs

    def close(self):
        pass

    def _read(self, floor: TrainingFloor, slots: slice) -> np.ndarray:
        rows = self._rows[slots]
        rows[:, :LOCAL_SIZE] = floor.observe()
        rows[:, LOCAL_SIZE:] = 0.0 if self.blank_global else floor.global_state()
        return rows

    def reset(self):
        for floor, slots in zip(self.floors, self.slots):
            floor.reset()
            self._read(floor, slots)
        return self._rows.copy()

    def step_async(self, actions):
        self._actions = actions

    def step_wait(self):
        rewards = np.zeros(self.num_envs, dtype=np.float64)
        dones = np.zeros(self.num_envs, dtype=bool)
        infos: list[dict] = [{} for _ in range(self.num_envs)]
        for floor, slots in zip(self.floors, self.slots):
            rewards[slots], terminated, truncated = floor.step(self._actions[slots])
            if terminated or truncated:
                if terminated:
                    floor.prepare()
                final = self._read(floor, slots).copy()
                for offset, slot in enumerate(range(slots.start, slots.stop)):
                    infos[slot]["terminal_observation"] = final[offset]
                    infos[slot]["TimeLimit.truncated"] = bool(truncated)
                dones[slots] = True
                floor.reset()
            self._read(floor, slots)
        return self._rows.copy(), rewards, dones, infos

    def collect_stats(self) -> dict[str, Counter]:
        """Counters since the last call, split by floor size."""
        totals: dict[str, Counter] = {"small": Counter(), "large": Counter()}
        for floor in self.floors:
            totals[floor.size].update(floor.stats)
            floor.stats.clear()
        return totals
