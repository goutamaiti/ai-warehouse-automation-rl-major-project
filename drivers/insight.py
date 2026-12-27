"""Why a watched robot drives as it does, for the site.

A network gives no reasons, so none are made up here. The driver is asked again with
one thing it sees taken away, and what changed in its command shows how much that
thing mattered. The driving itself is never affected.

The words for what is nearby ("person", "robot") come from the simulation. The
robot itself only gets distances.
"""

from __future__ import annotations

import math

import numpy as np

from simulation.core import P_X, P_Y
from simulation.robot import LIDAR_RANGE, MAX_REVERSE, MAX_TURN, RADIUS, RAYS
from simulation.warehouse import DRIVING

from .view import BESIDE, SECTORS

#: Smallest change in the command, as a share of its whole range, that counts.
MATTERS = 0.08
#: A robot must do something new for this long before it is called a change.
SETTLED_S = 0.6
KEPT = 6

RESTING = {
    "docked": "Charging at its dock",
    "loading": "Standing while it is loaded",
    "unloading": "Standing while it is unloaded",
    "off": "Out of charge",
}
MODES = {
    "hesitating": "No closer to its target for 8 s, so its commands are partly random until it is.",
    "recovering": "It got no closer to its target for a while, so it follows a fixed rule: back up and turn.",
}
DIRECTIONS = ("ahead", "ahead on the right", "on the right", "behind on the right",
              "behind", "behind on the left", "on the left", "ahead on the left")


def change(a: np.ndarray, b: np.ndarray, limit: float) -> np.ndarray:
    """How different two wheel commands are, 0 to 1."""
    speed = (a[..., 0] - b[..., 0]) / (limit + MAX_REVERSE)
    turn = (a[..., 1] - b[..., 1]) / (2 * MAX_TURN)
    return np.minimum(1.0, np.hypot(speed, turn))


def describe(command, limit: float) -> str:
    speed, turn = command
    side = "" if abs(turn) < 0.3 else " and turning " + ("right" if turn > 0 else "left")
    if speed < -0.02:
        return "Backing up" + side
    if speed < 0.04:
        return "Turning on the spot, to the " + ("right" if turn > 0 else "left") if side else "Standing"
    return ("Driving slowly" if speed < 0.6 * limit else "Driving") + side


def direction(angle: float) -> str:
    """Words for an angle to the right of the robot's nose."""
    return DIRECTIONS[round(angle / (math.pi / 4)) % 8]


def what_is_there(floor, i: int, k: int) -> str:
    """What ray ``k`` of robot ``i`` hit, from the simulation's own knowledge."""
    x, y, heading = floor.pose[i]
    angle = heading + 2 * math.pi * k / RAYS
    reach = floor.scan_now[i, k]
    px, py = x + reach * math.cos(angle), y + reach * math.sin(angle)
    others = [("robot", p[0], p[1]) for j, p in enumerate(floor.pose) if j != i]
    others += [("person", p[P_X], p[P_Y]) for p in floor.people]
    near = [(math.hypot(ox - px, oy - py), name) for name, ox, oy in others]
    # The body's radius, and a little for the lidar's noise and the angle between rays.
    near = [(gap, name) for gap, name in near if gap < 0.3 + 0.03 * reach]
    return min(near)[1] if near else "rack or wall"


def nearest_in(floor, i: int, rays) -> dict | None:
    """The closest thing in some of a robot's rays."""
    ranges = floor.scan_now[i]
    k = min(rays, key=lambda k: ranges[k])
    if ranges[k] >= LIDAR_RANGE * 0.98:
        return None
    return {
        "what": what_is_there(floor, i, k),
        "gap_m": round(max(0.0, float(ranges[k]) - RADIUS), 2),
        "where": direction(2 * math.pi * k / RAYS),
    }


def insight(floor, i: int) -> dict:
    """What robot ``i`` does next, and what that depends on."""
    out = {"nearest": nearest_in(floor, i, range(RAYS))}
    state = floor.state[i]
    if state not in DRIVING:
        return {**out, "doing": RESTING[state], "why": None}
    if not hasattr(floor.driver, "explain"):
        return {**out, "doing": describe(floor.vel[i], floor.speed_limit), "why": None}
    found = floor.driver.explain(floor, i)
    command, limit = found["command"], floor.speed_limit
    weights = change(found["sectors"], command, limit)
    without = {name: change(other, command, limit) for name, other in found["without"].items()}
    if found["mode"]:
        why = MODES[found["mode"]]
    elif max(without.get("lidar", 0.0), without.get("bends", 0.0)) < MATTERS:
        why = "Nothing in its way: it follows the route to its target."
    elif without.get("lidar", 0.0) >= without.get("bends", 0.0):
        s = int(weights.argmax())
        thing = nearest_in(floor, i, [k % RAYS for k in range(4 * (s - BESIDE) - 2, 4 * (s + BESIDE) + 2)])
        if thing is None or weights[s] < MATTERS / 2:
            why = "What the lidar sees matters most, with no single thing standing out."
        else:
            why = f"Mostly because of a {thing['what']} {thing['where']}, {thing['gap_m']:.1f} m away."
    else:
        why = "Mostly because its way to the target bends."
    return {
        **out,
        "doing": describe(command, limit),
        "why": why,
        "command": [round(float(v), 3) + 0.0 for v in command],
        "without": {
            name: [round(float(v), 3) + 0.0 for v in other] for name, other in found["without"].items()
        },
        "sectors": [round(float(w), 2) for w in weights],
    }


class Watcher:
    """Follows one robot and keeps its latest changes of behaviour."""

    def __init__(self, robot: int) -> None:
        self.robot = robot
        self.changes: list[dict] = []
        self.candidate: dict | None = None

    def look(self, floor) -> dict:
        now = insight(floor, self.robot)
        if self.candidate is None or now["doing"] != self.candidate["doing"]:
            # The reason is the one from the moment it changed.
            self.candidate = {"time": round(floor.time, 1), "doing": now["doing"], "why": now["why"]}
        settled = floor.time - self.candidate["time"] >= SETTLED_S - 1e-6
        if settled and (not self.changes or self.changes[0]["doing"] != now["doing"]):
            self.changes = [self.candidate, *self.changes][:KEPT]
        return {**now, "changes": self.changes}
