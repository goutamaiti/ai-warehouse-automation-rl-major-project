"""Many warehouse floors at once, for training one policy shared by every robot.

Each floor has its own robots, people, speed limits and field of view, drawn at
random, so the policy cannot rely on any one set-up. The motion, the lidar and the
observation are the live floor's own functions (``simulation.core`` and
``drivers.view``).
"""

from __future__ import annotations

import math

import numpy as np
from numba import njit, prange
from stable_baselines3.common.vec_env import VecEnv
from gymnasium.spaces import Box

from drivers.view import LOOK_BACK, SEE, SIZE, hide_rear, view
from simulation.core import (
    CLEAR, HIT_PERSON, HIT_ROBOT, P_X, P_Y, PERSON_COLUMNS, move, place_people, rack_gap, random, scan,
)
from simulation.floors import get_floor
from simulation.robot import MAX_REVERSE, MAX_SPEED, MAX_TURN, RADIUS, RAYS, SAFE_SPEED
from simulation.routes import FAR, FINE, distance, distance_maps

ROBOTS = 12
PEOPLE = 8

#: A robot has arrived when it is this close to its goal and nearly standing.
ARRIVE_WITHIN = 0.15
ARRIVE_SPEED = 0.15

#: Scans a robot may go without getting closer to its goal before it is taken off
#: the floor and put somewhere else (45 s).
GIVE_UP = 225
GIVE_UP_GAIN = 0.3

# --- reward, per scan ---------------------------------------------------------
PROGRESS = 1.0        # per metre closer along the route
ARRIVAL = 2.0
TIME = 0.02
TOUCH_RACK = 0.4
TOUCH_ROBOT = 0.6
TOUCH_PERSON = 1.2
CLOSE = 0.12          # at contact, falling to 0 at CLOSE_GAP
CLOSE_GAP = 0.08
JERK = 0.01           # for swinging from one full turn to the other
STUCK = 3.0

DELIVERED, TOUCHES, STUCKS, DRIVEN = range(4)


def _pad(grid: np.ndarray, shape: tuple[int, int], fill) -> np.ndarray:
    out = np.full(shape, fill, dtype=grid.dtype)
    out[: grid.shape[0], : grid.shape[1]] = grid
    return out


@njit(cache=True)
def _pick_goal(kind, counts, first, own, rng):
    """A random goal of one kind: 0 pick point, 1 station, 2 this robot's dock."""
    if kind == 0:
        return first + int(random(rng) * counts[0])
    if kind == 1:
        return first + counts[0] + int(random(rng) * counts[1])
    return first + counts[0] + counts[1] + own % counts[2]


@njit(cache=True)
def _place(solid, pose, i, people, rng):
    h, w = solid.shape
    for _ in range(5000):
        x, y = random(rng) * w, random(rng) * h
        if solid[int(y), int(x)] or rack_gap(solid, x, y) < RADIUS + 0.02:
            continue
        clear = True
        for j in range(pose.shape[0]):
            if j != i and (pose[j, 0] - x) ** 2 + (pose[j, 1] - y) ** 2 < 0.16:
                clear = False
        for j in range(people.shape[0]):
            if (people[j, P_X] - x) ** 2 + (people[j, P_Y] - y) ** 2 < 0.36:
                clear = False
        if clear:
            break
    pose[i, 0], pose[i, 1] = x, y
    pose[i, 2] = (random(rng) * 2 - 1) * math.pi


@njit(cache=True, parallel=True)
def _step(
    action, solid, no_go, fields, goals, counts, first, pose, vel, people, n_people, limit,
    front, rng, stage, goal, held, load, best, since, last_turn, scans, clock,
    obs, reward, done, tally,
):
    envs, robots = goal.shape
    for e in prange(envs):
        state = rng[e]
        crowd = people[e, : n_people[e]]
        command = np.empty((robots, 2))
        limits = np.empty(robots)
        before = np.empty(robots)
        contacts = np.zeros(robots, dtype=np.int64)
        for i in range(robots):
            a = min(max(action[e, i, 0], -1.0), 1.0)
            b = min(max(action[e, i, 1], -1.0), 1.0)
            command[i, 0] = -MAX_REVERSE + (a + 1) / 2 * (limit[e] + MAX_REVERSE)
            command[i, 1] = b * MAX_TURN
            limits[i] = 0.0 if held[e, i] > 0 else limit[e]
            before[i] = distance(fields[goal[e, i]], pose[e, i, 0], pose[e, i, 1])
        move(solid[e], no_go[e], pose[e], vel[e], command, limits, crowd, state, contacts)
        clock[e] += 1
        for i in range(robots):
            done[e, i] = False
            reward[e, i] = 0.0
            if held[e, i] > 0:
                held[e, i] -= 1
                continue
            now = distance(fields[goal[e, i]], pose[e, i, 0], pose[e, i, 1])
            tally[e, DRIVEN] += abs(vel[e, i, 0]) * 0.2
            r = PROGRESS * (before[i] - now) - TIME
            turn = command[i, 1] / MAX_TURN
            r -= JERK * ((turn - last_turn[e, i]) / 2) ** 2
            last_turn[e, i] = turn
            if contacts[i] != CLEAR:
                tally[e, TOUCHES] += 1
                r -= (
                    TOUCH_PERSON if contacts[i] == HIT_PERSON
                    else TOUCH_ROBOT if contacts[i] == HIT_ROBOT else TOUCH_RACK
                )
            nearest = scans[e, i, clock[e] % (LOOK_BACK + 1)].min()
            r -= CLOSE * max(0.0, 1 - max(0.0, nearest - RADIUS) / CLOSE_GAP)
            if now < best[e, i] - GIVE_UP_GAIN:
                best[e, i] = now
                since[e, i] = 0
            else:
                since[e, i] += 1
            gx, gy = goals[goal[e, i]]
            off = math.sqrt((pose[e, i, 0] - gx) ** 2 + (pose[e, i, 1] - gy) ** 2)
            if off < ARRIVE_WITHIN and abs(vel[e, i, 0]) < ARRIVE_SPEED:
                r += ARRIVAL
                held[e, i] = 5 + int(random(state) * 20)
                if stage[e, i] == 0:
                    load[e, i] = random(state) * 9.0
                    stage[e, i] = 1
                else:
                    if stage[e, i] == 1:
                        tally[e, DELIVERED] += 1
                    load[e, i] = 0.0
                    stage[e, i] = 2 if stage[e, i] == 1 and random(state) < 0.15 else 0
                goal[e, i] = _pick_goal(stage[e, i], counts[e], first[e], i, state)
                best[e, i], since[e, i] = 1e9, 0
            elif since[e, i] > GIVE_UP:
                r -= STUCK
                tally[e, STUCKS] += 1
                done[e, i] = True
                _place(solid[e], pose[e], i, crowd, state)
                vel[e, i] = 0.0
                best[e, i], since[e, i] = 1e9, 0
            reward[e, i] = r
        _look(e, solid, fields, goals, pose, vel, crowd, limit, front, state, goal, held, load,
              scans, clock, done, obs)


@njit(cache=True)
def _look(e, solid, fields, goals, pose, vel, crowd, limit, front, state, goal, held, load,
          scans, clock, fresh, obs):
    slots = LOOK_BACK + 1
    for i in range(goal.shape[1]):
        ranges = scans[e, i, (clock[e] + 1) % slots]
        scan(solid[e], pose[e], i, crowd, SEE, state, ranges)
        if front[e]:
            hide_rear(ranges, SEE)
        if fresh[e, i]:
            for k in range(slots):
                scans[e, i, k] = ranges
        older = scans[e, i, (clock[e] + 2) % slots]
        view(obs[e, i], ranges, older, fields[goal[e, i]], goals[goal[e, i]], pose[e, i], vel[e, i],
             limit[e], front[e], load[e, i], held[e, i] > 0)


class TrainingWorld(VecEnv):
    """``floors`` warehouses of 12 robots each, as one Stable-Baselines3 VecEnv.

    Every robot is one entry of the batch. All of them are driven by the policy
    being trained, so each learns among others that behave as it does.
    """

    def __init__(self, floors: int = 48, seed: int = 0, small_share: float = 0.75) -> None:
        self.floors = floors
        rng = np.random.default_rng(seed)
        names = ["small", "large"]
        built = [get_floor(name) for name in names]
        shape = built[1].solid.shape
        kind = (np.arange(floors) >= round(floors * small_share)).astype(int)
        self.kind = kind
        maps = [distance_maps(name) for name in names]
        fine = (shape[0] * FINE, shape[1] * FINE)
        self.fields = np.concatenate(
            [np.stack([_pad(field, fine, np.float32(FAR)) for field in each]) for each in maps]
        )
        self.goals = np.concatenate([floor.goals for floor in built])
        firsts = [0, len(built[0].goals)]
        self.first = np.array([firsts[k] for k in kind])
        self.counts = np.array(
            [[len(built[k].picks), len(built[k].stations), len(built[k].docks)] for k in kind]
        )
        self.solid = np.stack([_pad(built[k].solid, shape, 1) for k in kind])
        self.no_go = np.stack([_pad(built[k].no_go, shape, True) for k in kind])
        n = (floors, ROBOTS)
        self.rng = rng.integers(1, 2**63, size=(floors, 1), dtype=np.uint64)
        self.pose = np.full((*n, 3), -9.0)
        self.vel = np.zeros((*n, 2))
        self.people = np.zeros((floors, PEOPLE, PERSON_COLUMNS))
        self.n_people = np.where(kind == 0, rng.integers(0, 5, floors), rng.integers(0, 9, floors))
        self.limit = rng.choice([MAX_SPEED, MAX_SPEED, SAFE_SPEED], floors)
        self.front = rng.random(floors) < 0.4
        self.stage = rng.integers(0, 2, n)
        self.goal = np.zeros(n, dtype=np.int64)
        self.held = np.zeros(n, dtype=np.int64)
        self.load = np.zeros(n)
        self.best = np.full(n, 1e9)
        self.since = np.zeros(n, dtype=np.int64)
        self.last_turn = np.zeros(n)
        self.scans = np.zeros((*n, LOOK_BACK + 1, RAYS))
        self.clock = np.zeros(floors, dtype=np.int64)
        self.obs = np.zeros((*n, SIZE), dtype=np.float32)
        self.reward = np.zeros(n, dtype=np.float32)
        self.done = np.ones(n, dtype=np.bool_)
        self.tally = np.zeros((floors, 4))
        super().__init__(
            floors * ROBOTS, Box(-np.inf, np.inf, (SIZE,), np.float32), Box(-1.0, 1.0, (2,), np.float32)
        )
        self._infos = [{} for _ in range(self.num_envs)]

    def reset(self) -> np.ndarray:
        for e in range(self.floors):
            crowd = self.people[e, : self.n_people[e]]
            place_people(self.no_go[e], self.pose[e], crowd, self.rng[e])
            for i in range(ROBOTS):
                _place(self.solid[e], self.pose[e], i, crowd, self.rng[e])
                self.goal[e, i] = _pick_goal(self.stage[e, i], self.counts[e], self.first[e], i, self.rng[e])
            _look(e, self.solid, self.fields, self.goals, self.pose, self.vel, crowd, self.limit,
                  self.front, self.rng[e], self.goal, self.held, self.load, self.scans, self.clock,
                  self.done, self.obs)
        return self.obs.reshape(-1, SIZE).copy()

    def step_async(self, actions: np.ndarray) -> None:
        self._actions = np.asarray(actions, dtype=np.float64).reshape(self.floors, ROBOTS, 2)

    def step_wait(self):
        _step(
            self._actions, self.solid, self.no_go, self.fields, self.goals, self.counts, self.first,
            self.pose, self.vel, self.people, self.n_people, self.limit, self.front, self.rng,
            self.stage, self.goal, self.held, self.load, self.best, self.since, self.last_turn,
            self.scans, self.clock, self.obs, self.reward, self.done, self.tally,
        )
        return (
            self.obs.reshape(-1, SIZE).copy(), self.reward.ravel().copy(),
            self.done.ravel().copy(), self._infos,
        )

    def take_tally(self) -> dict[str, float]:
        """Totals since the last call, over every floor."""
        delivered, touches, stuck, driven = self.tally.sum(axis=0)
        self.tally[:] = 0
        km = max(driven / 1000, 1e-9)
        return {
            "deliveries": delivered, "touches_per_km": touches / km, "stuck": stuck, "km": km,
        }

    # The rest of the VecEnv interface has nothing to do here.
    def close(self) -> None: ...
    def get_attr(self, attr_name, indices=None): return [getattr(self, attr_name, None)] * self.num_envs
    def set_attr(self, attr_name, value, indices=None): ...
    def env_method(self, method_name, *args, indices=None, **kwargs): return [None] * self.num_envs
    def env_is_wrapped(self, wrapper_class, indices=None): return [False] * self.num_envs
