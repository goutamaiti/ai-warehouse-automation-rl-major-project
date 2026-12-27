"""The reward the learned driver was trained on, one term at a time.

Training adds these terms up (``training/world.py``). The live floor counts the
same terms so they can be watched. A driver never sees them while it drives: they
only shaped the network during training, and are no measure of the warehouse.
"""

from __future__ import annotations

import math

import numpy as np
from numba import njit

from .core import CLEAR, HIT_PERSON, HIT_ROBOT
from .robot import MAX_TURN, RADIUS, SCAN_PERIOD
from .routes import distance

#: A robot has arrived when it is this close to its goal and nearly standing.
ARRIVE_WITHIN = 0.15
ARRIVE_SPEED = 0.15

#: Scans a robot may go without getting this much closer to its goal before it
#: pays for being stuck (45 s).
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

#: The terms, in the order they are added up.
TERMS = ("progress", "time", "swerving", "touching", "too_close", "arrival", "stuck")
ARRIVAL_TERM, STUCK_TERM = TERMS.index("arrival"), TERMS.index("stuck")

#: What the live floor remembers.
HISTORY_S = 60
SCANS_PER_SECOND = round(1 / SCAN_PERIOD)


@njit(cache=True)
def scan_terms(out, before, now, turn, last_turn, contact, nearest):
    """Fill ``out`` for one scan of driving, all but arriving and being stuck.

    ``before`` and ``now`` are metres left to the goal, ``turn`` the share of a full
    turn asked for, ``nearest`` the shortest range in the scan the command was
    based on."""
    out[0] = PROGRESS * (before - now)
    out[1] = -TIME
    out[2] = -JERK * ((turn - last_turn) / 2) ** 2
    out[3] = 0.0
    if contact != CLEAR:
        out[3] = -(
            TOUCH_PERSON if contact == HIT_PERSON
            else TOUCH_ROBOT if contact == HIT_ROBOT else TOUCH_RACK
        )
    out[4] = -CLOSE * max(0.0, 1 - max(0.0, nearest - RADIUS) / CLOSE_GAP)
    out[ARRIVAL_TERM] = 0.0
    out[STUCK_TERM] = 0.0


@njit(cache=True)
def _count(terms, trip, seconds, second, fields, goals, goal, held, before, pose, vel, commands,
           contacts, scans, last_turn, best, since):
    for i in range(goal.shape[0]):
        if held[i]:
            continue
        now = distance(fields[goal[i]], pose[i, 0], pose[i, 1])
        turn = min(max(commands[i, 1] / MAX_TURN, -1.0), 1.0)
        scan_terms(terms, before[i], now, turn, last_turn[i], contacts[i], scans[i].min())
        last_turn[i] = turn
        if now < best[i] - GIVE_UP_GAIN:
            best[i], since[i] = now, 0
        else:
            since[i] += 1
        off = math.sqrt((pose[i, 0] - goals[goal[i], 0]) ** 2 + (pose[i, 1] - goals[goal[i], 1]) ** 2)
        if off < ARRIVE_WITHIN and abs(vel[i, 0]) < ARRIVE_SPEED:
            terms[ARRIVAL_TERM] = ARRIVAL
        elif since[i] > GIVE_UP:
            # Training then moves the robot elsewhere. Here it stays, and pays
            # again if it is still stuck after as long again.
            terms[STUCK_TERM] = -STUCK
            best[i], since[i] = 1e9, 0
        trip[i] += terms
        seconds[i, second] += terms


class RewardMeter:
    """Counts the training reward of every robot on a running floor."""

    def __init__(self, floor) -> None:
        n = floor.n
        self.goal = floor.goal.copy()
        self.trip = np.zeros((n, len(TERMS)))
        self.seconds = np.zeros((n, HISTORY_S + 1, len(TERMS)))
        self.last_turn = np.zeros(n)
        self.best = np.full(n, 1e9)
        self.since = np.zeros(n, dtype=np.int64)
        self._terms = np.zeros(len(TERMS))

    def before(self, floor) -> np.ndarray:
        """Metres left for each robot, to be handed to ``count`` after it moved."""
        fresh = floor.goal != self.goal
        self.trip[fresh], self.best[fresh], self.since[fresh] = 0.0, 1e9, 0
        self.goal = floor.goal.copy()
        return np.array([distance(floor.fields[g], p[0], p[1]) for g, p in zip(floor.goal, floor.pose)])

    def count(self, floor, commands: np.ndarray, before: np.ndarray) -> None:
        """Count one scan. Call it after the move and before the next scan."""
        second = floor.ticks // SCANS_PER_SECOND % (HISTORY_S + 1)
        if floor.ticks % SCANS_PER_SECOND == 0:
            self.seconds[:, second] = 0.0
        _count(self._terms, self.trip, self.seconds, second, floor.fields, floor.goals, floor.goal,
               floor.held, before, floor.pose, floor.vel, commands, floor.contacts, floor.scan_now,
               self.last_turn, self.best, self.since)

    def report(self, floor, i: int) -> dict:
        """For the site: the last whole second and this trip by term, and the total
        of each of the last whole seconds, oldest first."""
        whole = floor.ticks // SCANS_PER_SECOND
        rows = [s % (HISTORY_S + 1) for s in range(max(0, whole - HISTORY_S), whole)]
        past = self.seconds[i, rows]
        last = past[-1] if rows else np.zeros(len(TERMS))
        # Adding zero turns -0.0 into 0.0.
        return {
            "second": {t: round(float(v), 3) + 0.0 for t, v in zip(TERMS, last)},
            "trip": {t: round(float(v), 2) + 0.0 for t, v in zip(TERMS, self.trip[i])},
            "trip_total": round(float(self.trip[i].sum()), 2) + 0.0,
            "history": [round(float(v), 3) + 0.0 for v in past.sum(axis=1)],
        }
