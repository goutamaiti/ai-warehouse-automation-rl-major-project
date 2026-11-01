"""What one robot sees, built the same way in training and on the Live floor.

A robot's view has no absolute coordinates, floor size, fleet size or robot id, so
one policy works on any floor and with any number of robots. It holds:

* **Route arrows** from a shortest-path field over the static map. They obey
  one-way lanes and never change when other robots move, so the map supplies the
  route and only the traffic behaviour is left to learn.
* **Its own state**: what kind of goal it has, battery, whether it just got refused.
* **A 5x5 view** of walls and shelves, and a second 5x5 view of other robots. A
  neighbour reads +1 if its id is lower and -1 if higher. Moves resolve lowest id
  first, so that sign is real right of way, and it breaks the symmetry of two
  robots meeting head-on.
* **Who is facing me**: the last move an adjacent robot tried. A network with no
  memory cannot otherwise tell a robot queueing behind me from one trying to enter
  my cell.

The critic also gets a bird's-eye summary during training (``GLOBAL_LABELS``). The
actor never reads it, and it is zeros at execution.
"""

from __future__ import annotations

from collections import deque

import numpy as np

from simulation.engine import Action
from simulation.fleet import DEADLOCK_STREAK, FleetSimulation
from simulation.navigation import DIRECTIONS, Position
from simulation.rmfs import allows
from simulation.tasks import TaskStatus

#: Longest legal route on either floor, so a distance means the same everywhere.
MAX_DISTANCE = 70.0
#: Refusals in a row that count as fully blocked.
FULL_STREAK = 8.0
#: Orders that count as a full queue in the critic's summary.
FULL_QUEUE = 40.0
#: Largest fleet the critic's summary is scaled to.
FULL_FLEET = 20.0
#: Cell offsets that count as far away in the critic's neighbour list.
FAR = 32.0
NEIGHBOURS = 4
#: Each robot's own view reaches this many cells in every direction.
RADIUS = 2

ARROWS, GOAL_DISTANCE, GOAL_KIND, ON_GOAL, BATTERY, CARRYING = 0, 4, 5, 9, 10, 11
REFUSED, STREAK, LAST_MOVE, LEGAL, FACING, STATIC, PEERS = 12, 13, 14, 18, 22, 26, 51
LOCAL_SIZE = 76
GLOBAL_SIZE = 14 + 6 * NEIGHBOURS
FULL_SIZE = LOCAL_SIZE + GLOBAL_SIZE

PICKUP, DROPOFF, CHARGER, WAITING = 0, 1, 2, 3
#: Blocks of the view an ablation can blank, to measure what each is worth.
MASKS = {
    "arrows": (ARROWS, ARROWS + 4),
    "facing": (FACING, FACING + 4),
}


def local_labels() -> list[str]:
    """The name of every index of a robot's view."""
    moves = ("up", "down", "left", "right")
    labels = [f"arrow_{m}" for m in moves] + ["goal_distance"]
    labels += ["goal_is_pickup", "goal_is_dropoff", "goal_is_charger", "goal_is_waiting_cell"]
    labels += ["on_goal", "battery", "carrying", "refused_last_tick", "refused_streak"]
    labels += [f"last_move_{m}" for m in moves]
    labels += [f"legal_{m}" for m in moves]
    labels += [f"peer_facing_me_{m}" for m in moves]
    for layer in ("static", "peer"):
        labels += [
            f"{layer}[{row:+d},{col:+d}]"
            for row in range(-RADIUS, RADIUS + 1)
            for col in range(-RADIUS, RADIUS + 1)
        ]
    return labels


GLOBAL_LABELS = [
    "fleet_size", "share_alive", "share_with_task", "share_carrying", "share_on_goal",
    "share_heading_to_charger", "mean_battery", "lowest_battery", "orders_waiting",
    "orders_undelivered", "share_refused", "share_moved", "floor_stall", "one_way_floor",
] + [
    f"near{i}_{field}"
    for i in range(NEIGHBOURS)
    for field in ("present", "row", "col", "outranks_me", "carrying", "goal_distance")
]


class FloorMap:
    """Tables computed once from the static map, shared by every run on a floor."""

    def __init__(self, walkable: np.ndarray, directions: np.ndarray | None = None) -> None:
        self.walkable = walkable
        self.directions = directions
        self.shape = walkable.shape
        height, width = walkable.shape
        self.legal = np.zeros((height, width, 4), dtype=bool)
        self._before: dict[Position, list[Position]] = {}
        for row, col in zip(*np.nonzero(walkable)):
            cell = (int(row), int(col))
            for action, (d_row, d_col) in enumerate(DIRECTIONS):
                nearby = (cell[0] + d_row, cell[1] + d_col)
                if not (0 <= nearby[0] < height and 0 <= nearby[1] < width):
                    continue
                if not walkable[nearby]:
                    continue
                if directions is not None and not allows(directions, cell, nearby):
                    continue
                self.legal[cell[0], cell[1], action] = True
                self._before.setdefault(nearby, []).append(cell)

        padded = np.ones((height + 2 * RADIUS, width + 2 * RADIUS), dtype=np.float32)
        padded[RADIUS:-RADIUS, RADIUS:-RADIUS] = (~walkable).astype(np.float32)
        side = 2 * RADIUS + 1
        self.static = np.zeros((height, width, side * side), dtype=np.float32)
        for row in range(height):
            for col in range(width):
                self.static[row, col] = padded[row : row + side, col : col + side].ravel()
        self._fields: dict[Position, tuple[np.ndarray, np.ndarray]] = {}

    def field(self, goal: Position) -> tuple[np.ndarray, np.ndarray]:
        """Legal-move distance to ``goal`` from every cell, and the four arrows.

        An arrow is how much a move changes that distance, so -0.25 is one cell
        closer. A wall or wrong-way move reads +1.
        """
        cached = self._fields.get(goal)
        if cached is not None:
            return cached
        height, width = self.shape
        distance = np.full((height, width), -1, dtype=np.int32)
        distance[goal] = 0
        frontier = deque([goal])
        while frontier:
            cell = frontier.popleft()
            for earlier in self._before.get(cell, ()):
                if distance[earlier] < 0:
                    distance[earlier] = distance[cell] + 1
                    frontier.append(earlier)

        arrows = np.ones((height, width, 4), dtype=np.float32)
        for action, (d_row, d_col) in enumerate(DIRECTIONS):
            rows = np.clip(np.arange(height) + d_row, 0, height - 1)
            cols = np.clip(np.arange(width) + d_col, 0, width - 1)
            ahead = distance[np.ix_(rows, cols)]
            usable = self.legal[..., action] & (ahead >= 0) & (distance >= 0)
            arrows[..., action] = np.where(usable, np.clip((ahead - distance) / 4.0, -1, 1), 1.0)
        self._fields[goal] = (distance, arrows)
        return distance, arrows


def enforce_lanes(
    floor_map: FloorMap, sim: FleetSimulation, actions: dict[int, int]
) -> tuple[dict[int, int], set[int]]:
    """Turn a wrong-way move into a wait.

    The engine does not enforce one-way lanes. A* obeys them inside its search, so
    without this a policy could use moves A* never may. Training, the Live floor and
    every baseline that reads these arrows all pass through here.
    """
    if floor_map.directions is None:
        return actions, set()
    legal = dict(actions)
    wrong_way: set[int] = set()
    for robot_id, action in actions.items():
        if action == int(Action.WAIT):
            continue
        row, col = sim.members[robot_id].position
        d_row, d_col = DIRECTIONS[action]
        target = (row + d_row, col + d_col)
        height, width = floor_map.shape
        inside = 0 <= target[0] < height and 0 <= target[1] < width
        if inside and floor_map.walkable[target] and not floor_map.legal[row, col, action]:
            legal[robot_id] = int(Action.WAIT)
            wrong_way.add(robot_id)
    return legal, wrong_way


def goal_kind(member, goal: Position, chargers: frozenset[Position]) -> int:
    task = member.task
    if task is not None and goal == task.target:
        return PICKUP if task.status is TaskStatus.PENDING else DROPOFF
    return CHARGER if goal in chargers else WAITING


class FleetObserver:
    """Builds every robot's view, and remembers the little each view needs."""

    def __init__(
        self, sim: FleetSimulation, floor_map: FloorMap, masked: tuple[str, ...] = ()
    ) -> None:
        self.sim = sim
        self.map = floor_map
        self.n = sim.n_robots
        self.masked = tuple(masked)
        self.chargers = frozenset(sim.layout.charging_stations)
        self.rows = np.zeros(self.n, dtype=np.int64)
        self.cols = np.zeros(self.n, dtype=np.int64)
        self.alive = np.ones(self.n, dtype=bool)
        self.view = np.zeros((self.n, LOCAL_SIZE), dtype=np.float32)
        self.reset()

    def reset(self) -> None:
        self.refused = np.zeros(self.n, dtype=np.float32)
        self.streak = np.zeros(self.n, dtype=np.float32)
        self.last_move = np.full(self.n, -1, dtype=np.int64)
        self.heading = np.full(self.n, -1, dtype=np.int64)
        self.moved_share = 0.0
        self._was_at = {i: m.position for i, m in self.sim.members.items()}
        self._blocked = {i: m.counters.blocked_by_robot for i, m in self.sim.members.items()}
        self._acted = False

    def note_actions(self, actions: dict[int, int]) -> None:
        """Record what each robot tried, just before the tick runs."""
        self.heading[:] = -1
        self.last_move[:] = -1
        for robot_id, action in actions.items():
            if action != int(Action.WAIT):
                self.heading[robot_id] = action
        self._acted = True

    def _remember_last_tick(self) -> None:
        moved = 0
        for robot_id, member in self.sim.members.items():
            blocked = member.counters.blocked_by_robot
            refused = blocked > self._blocked[robot_id]
            changed = member.position != self._was_at[robot_id]
            self.refused[robot_id] = 1.0 if refused else 0.0
            if refused:
                self.streak[robot_id] += 1.0
            elif changed:
                self.streak[robot_id] = 0.0
            if changed:
                moved += 1
                self.last_move[robot_id] = self.heading[robot_id]
            self._blocked[robot_id] = blocked
            self._was_at[robot_id] = member.position
        self.moved_share = moved / self.n
        self._acted = False

    def local(self, goals: dict[int, Position]) -> np.ndarray:
        """One row per robot. A flat robot's row is all zeros."""
        if self._acted:
            self._remember_last_tick()
        view = self.view
        view[:] = 0.0
        floor_map = self.map
        capacity = self.sim.config.battery
        rows, cols, alive = self.rows, self.cols, self.alive
        for robot_id, member in self.sim.members.items():
            position = member.position
            rows[robot_id], cols[robot_id] = position
            alive[robot_id] = member.alive
            if not member.alive:
                continue
            goal = goals[robot_id]
            distance, arrows = floor_map.field(goal)
            row = view[robot_id]
            row[ARROWS:ARROWS + 4] = arrows[position]
            steps = distance[position]
            row[GOAL_DISTANCE] = 1.0 if steps < 0 else min(steps / MAX_DISTANCE, 1.0)
            row[GOAL_KIND + goal_kind(member, goal, self.chargers)] = 1.0
            row[ON_GOAL] = 1.0 if position == goal else 0.0
            row[BATTERY] = member.robot.battery_fraction(capacity)
            row[CARRYING] = 1.0 if member.robot.carrying else 0.0

        view[:, REFUSED] = self.refused
        view[:, STREAK] = np.minimum(self.streak / FULL_STREAK, 1.0)
        moved = np.nonzero(self.last_move >= 0)[0]
        view[moved, LAST_MOVE + self.last_move[moved]] = 1.0
        view[:, LEGAL:LEGAL + 4] = floor_map.legal[rows, cols]
        view[:, STATIC:PEERS] = floor_map.static[rows, cols]

        d_row = rows[None, :] - rows[:, None]
        d_col = cols[None, :] - cols[:, None]
        near = (np.abs(d_row) <= RADIUS) & (np.abs(d_col) <= RADIUS)
        np.fill_diagonal(near, False)
        me, other = np.nonzero(near)
        if len(me):
            cell = (d_row[me, other] + RADIUS) * (2 * RADIUS + 1) + d_col[me, other] + RADIUS
            moving = alive[other]
            sign = np.where(other < me, 1.0, -1.0)
            view[me[moving], PEERS + cell[moving]] = sign[moving]
            view[me[~moving], STATIC + cell[~moving]] = 1.0

            touching = moving & (np.abs(d_row[me, other]) + np.abs(d_col[me, other]) == 1)
            mine, theirs = me[touching], other[touching]
            step_row, step_col = d_row[mine, theirs], d_col[mine, theirs]
            towards = np.where(
                step_row == -1, 0, np.where(step_row == 1, 1, np.where(step_col == -1, 2, 3))
            )
            # Actions come in opposite pairs: up/down, left/right.
            facing = self.heading[theirs] == (towards ^ 1)
            view[mine[facing], FACING + towards[facing]] = 1.0

        for obstacle in self.sim.obstacles.obstacles:
            o_row, o_col = obstacle.position
            d_r, d_c = o_row - rows, o_col - cols
            close = np.nonzero((np.abs(d_r) <= RADIUS) & (np.abs(d_c) <= RADIUS))[0]
            if len(close):
                cell = (d_r[close] + RADIUS) * (2 * RADIUS + 1) + d_c[close] + RADIUS
                view[close, STATIC + cell] = 0.5

        for name in self.masked:
            start, stop = MASKS[name]
            view[:, start:stop] = 0.0
        if "sign" in self.masked:
            view[:, PEERS:PEERS + 25] = np.abs(view[:, PEERS:PEERS + 25])
        view[~alive] = 0.0
        return view

    def global_state(self, goals: dict[int, Position]) -> np.ndarray:
        """The critic's bird's-eye summary, one row per robot. Never seen at execution."""
        sim, view, n = self.sim, self.view, self.n
        alive = self.alive
        living = max(int(alive.sum()), 1)
        members = sim.members
        delivered = sum(m.counters.tasks_delivered for m in members.values())
        total = len(sim.queue.requests) if sim.queue is not None else delivered
        waiting = len(sim.queue.waiting()) if sim.queue is not None else 0
        summary = np.array(
            [
                n / FULL_FLEET,
                living / n,
                sum(m.task is not None for m in members.values() if m.alive) / living,
                view[:, CARRYING].sum() / living,
                view[:, ON_GOAL].sum() / living,
                view[:, GOAL_KIND + CHARGER].sum() / living,
                view[alive, BATTERY].mean() if alive.any() else 0.0,
                view[alive, BATTERY].min() if alive.any() else 0.0,
                waiting / FULL_QUEUE,
                (total - delivered) / FULL_QUEUE,
                self.refused.sum() / n,
                self.moved_share,
                sim._idle_streak / DEADLOCK_STREAK,
                0.0 if self.map.directions is None else 1.0,
            ],
            dtype=np.float32,
        )
        state = np.zeros((n, GLOBAL_SIZE), dtype=np.float32)
        state[:, : len(summary)] = np.clip(summary, 0.0, 1.0)
        if n > 1:
            d_row = (self.rows[None, :] - self.rows[:, None]).astype(np.float32)
            d_col = (self.cols[None, :] - self.cols[:, None]).astype(np.float32)
            separation = np.abs(d_row) + np.abs(d_col) + (~alive[None, :]) * 10_000.0
            np.fill_diagonal(separation, np.inf)
            nearest = np.argsort(separation, axis=1, kind="stable")[:, :NEIGHBOURS]
            for me in range(n):
                if not alive[me]:
                    continue
                for slot, other in enumerate(nearest[me]):
                    if not alive[other] or other == me:
                        continue
                    start = len(summary) + 6 * slot
                    state[me, start:start + 6] = (
                        1.0,
                        np.clip(d_row[me, other] / FAR, -1, 1),
                        np.clip(d_col[me, other] / FAR, -1, 1),
                        1.0 if other < me else -1.0,
                        view[other, CARRYING],
                        view[other, GOAL_DISTANCE],
                    )
        state[~alive] = 0.0
        return state
