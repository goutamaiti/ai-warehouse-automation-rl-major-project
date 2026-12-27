"""Motion and sensing, compiled with Numba.

Everything here works in metres, seconds and radians on plain arrays, for one
floor at a time. The live floor and the training code call the same functions, so
a policy is trained in exactly the world it later drives in.

Array layouts
-------------
pose    (n, 3)  x, y, heading of each robot. Heading 0 points along +x and grows
                towards +y.
vel     (n, 2)  forward speed and turn rate now.
command (n, 2)  forward speed and turn rate asked for.
people  (p, 11) see the P_* columns.
solid   (h, w)  1 where there is a wall or racking, in squares of ``cell`` metres.
no_go   (h, w)  True where people do not walk: solid cells, docks and stations. On a
                mesh of its own, ``walk`` metres (down, across) to a cell.
"""

from __future__ import annotations

import math

import numpy as np
from numba import njit

from .robot import (
    LIDAR_NOISE, MAX_ACCEL, MAX_REVERSE, MAX_SPEED, MAX_TURN, MAX_TURN_ACCEL, RADIUS, RAYS,
    SCAN_PERIOD, WHEEL_TRACK,
)

SUBSTEPS = 4
DT = SCAN_PERIOD / SUBSTEPS

#: ESTIMATES. A person is a circle at lidar height, walks at an unhurried pace
#: and keeps to the right of the aisle.
PERSON_RADIUS = 0.22
PERSON_SPEED = 1.2
PERSON_SIDE = 0.24
#: A person stops when something is this close in front, and turns round after
#: waiting this long.
PERSON_GAP = 0.35
PERSON_PATIENCE = 4.0
#: Someone boxed in by robots for this long steps over one, which takes this long.
#: The robot is 9 cm high at the shell.
PERSON_BOXED = 8.0
PERSON_OVER = 1.5

P_X, P_Y, P_ROW, P_COL, P_DR, P_DC, P_WAIT, P_MOVING, P_SPEED, P_BOXED, P_OVER = range(11)
PERSON_COLUMNS = 11

STEP_ROW = np.array([0, 1, 0, -1])
STEP_COL = np.array([1, 0, -1, 0])

#: Contact codes returned by ``move``.
CLEAR, HIT_RACK, HIT_ROBOT, HIT_PERSON = 0, 1, 2, 3


@njit(cache=True)
def random(state: np.ndarray) -> float:
    """A number in [0, 1) from a one-element uint64 state (splitmix64)."""
    state[0] += np.uint64(0x9E3779B97F4A7C15)
    z = state[0]
    z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    z = z ^ (z >> np.uint64(31))
    return float(z >> np.uint64(11)) * (1.0 / 9007199254740992.0)


# --- sensing ------------------------------------------------------------------
@njit(cache=True)
def _ray(solid, x, y, dx, dy, limit, cell):
    """Distance along one ray to the first wall or rack."""
    x, y, reach = x / cell, y / cell, limit / cell
    row, col = int(y), int(x)
    step_c = 1 if dx > 0 else -1
    step_r = 1 if dy > 0 else -1
    per_c = abs(1.0 / dx) if dx != 0.0 else 1e30
    per_r = abs(1.0 / dy) if dy != 0.0 else 1e30
    next_c = ((col + 1 - x) if dx > 0 else (x - col)) * per_c
    next_r = ((row + 1 - y) if dy > 0 else (y - row)) * per_r
    while True:
        if next_c < next_r:
            distance = next_c
            next_c += per_c
            col += step_c
        else:
            distance = next_r
            next_r += per_r
            row += step_r
        if distance >= reach:
            return limit
        if solid[row, col]:
            return distance * cell


@njit(cache=True)
def _shade(out, x, y, heading, ox, oy, radius):
    """Shorten the rays that a round body standing at (ox, oy) gets in the way of."""
    dx, dy = ox - x, oy - y
    distance = math.sqrt(dx * dx + dy * dy)
    if distance <= radius or distance - radius >= out.max():
        return
    bearing = math.atan2(dy, dx) - heading
    half = math.asin(radius / distance)
    width = 2 * math.pi / RAYS
    for k in range(math.ceil((bearing - half) / width), math.floor((bearing + half) / width) + 1):
        off = k * width - bearing
        across = distance * math.sin(off)
        hit = distance * math.cos(off) - math.sqrt(max(0.0, radius * radius - across * across))
        i = k % RAYS
        if hit < out[i]:
            out[i] = hit


@njit(cache=True)
def scan(solid, pose, i, people, limit, rng, out, cell=1.0):
    """One lidar scan from robot ``i``. Ray k points k * 2 degrees from its nose."""
    x, y, heading = pose[i]
    for k in range(RAYS):
        angle = heading + k * 2 * math.pi / RAYS
        out[k] = _ray(solid, x, y, math.cos(angle), math.sin(angle), limit, cell)
    for j in range(pose.shape[0]):
        if j != i:
            _shade(out, x, y, heading, pose[j, 0], pose[j, 1], RADIUS)
    for j in range(people.shape[0]):
        _shade(out, x, y, heading, people[j, P_X], people[j, P_Y], PERSON_RADIUS)
    for k in range(RAYS):
        if out[k] < limit:
            out[k] *= 1.0 + LIDAR_NOISE * (2.0 * random(rng) - 1.0)


# --- robots -------------------------------------------------------------------
@njit(cache=True)
def rack_gap(solid, x, y, cell=1.0):
    """Distance from a point to the nearest wall or rack. Right up to 0.4 m; if
    nothing is found that near it may be more than the truth, and is 2 at most."""
    row, col = int(y / cell), int(x / cell)
    around = math.ceil(0.4 / cell)
    best = 2.0
    for r in range(row - around, row + around + 1):
        for c in range(col - around, col + around + 1):
            if r < 0 or c < 0 or r >= solid.shape[0] or c >= solid.shape[1] or solid[r, c]:
                dx = max(c * cell - x, 0.0, x - (c + 1) * cell)
                dy = max(r * cell - y, 0.0, y - (r + 1) * cell)
                best = min(best, math.sqrt(dx * dx + dy * dy))
    return best


@njit(cache=True)
def _contact(solid, pose, i, people, x, y, cell):
    """What robot ``i`` would push into by moving to (x, y). Moving away from
    something it already touches is always allowed."""
    ox, oy = pose[i, 0], pose[i, 1]
    gap = rack_gap(solid, x, y, cell)
    if gap < RADIUS and gap < rack_gap(solid, ox, oy, cell):
        return HIT_RACK
    for j in range(pose.shape[0]):
        if j == i:
            continue
        px, py = pose[j, 0], pose[j, 1]
        apart = (px - x) ** 2 + (py - y) ** 2
        if apart < (2 * RADIUS) ** 2 and apart < (px - ox) ** 2 + (py - oy) ** 2:
            return HIT_ROBOT
    reach = (RADIUS + PERSON_RADIUS) ** 2
    for j in range(people.shape[0]):
        if people[j, P_OVER] > 0.0:
            continue
        px, py = people[j, P_X], people[j, P_Y]
        apart = (px - x) ** 2 + (py - y) ** 2
        if apart < reach and apart < (px - ox) ** 2 + (py - oy) ** 2:
            return HIT_PERSON
    return CLEAR


@njit(cache=True)
def _towards(now, wanted, most):
    return now + min(max(wanted - now, -most), most)


@njit(cache=True)
def move(solid, no_go, pose, vel, command, limits, people, rng, contacts, cell=1.0, walk=(1.0, 1.0)):
    """Drive every robot and walk every person for one scan period.

    ``limits`` is each robot's speed limit. A robot held in place (loading, or out
    of charge) is given a limit of 0. ``contacts`` receives the worst contact of
    the period for each robot. The bumper stops the wheels, so a robot in contact
    stays where it is instead of sliding or overlapping.
    """
    contacts[:] = CLEAR
    for _ in range(SUBSTEPS):
        for i in range(pose.shape[0]):
            if limits[i] <= 0.0:
                vel[i, 0] = vel[i, 1] = 0.0
                continue
            v = min(max(command[i, 0], -MAX_REVERSE), limits[i])
            w = min(max(command[i, 1], -MAX_TURN), MAX_TURN)
            # Neither wheel can pass its own top speed, so a robot slows to turn.
            spare = MAX_SPEED - abs(w) * WHEEL_TRACK / 2
            v = min(max(v, -spare), spare)
            v = _towards(vel[i, 0], v, MAX_ACCEL * DT)
            w = _towards(vel[i, 1], w, MAX_TURN_ACCEL * DT)
            heading = pose[i, 2] + w * DT / 2
            x = pose[i, 0] + v * math.cos(heading) * DT
            y = pose[i, 1] + v * math.sin(heading) * DT
            hit = _contact(solid, pose, i, people, x, y, cell) if v != 0.0 else CLEAR
            if hit == CLEAR:
                pose[i, 0] = x
                pose[i, 1] = y
            else:
                v = 0.0
                contacts[i] = max(contacts[i], hit)
            turned = pose[i, 2] + w * DT
            pose[i, 2] = math.atan2(math.sin(turned), math.cos(turned))
            vel[i, 0] = v
            vel[i, 1] = w
        for j in range(people.shape[0]):
            _walk(no_go, pose, people, j, rng, walk)


# --- people -------------------------------------------------------------------
@njit(cache=True)
def _person_target(person, walk):
    """Where the person is walking to: the next cell, on the right of the aisle."""
    dr, dc = person[P_DR], person[P_DC]
    return (
        (person[P_COL] + 0.5) * walk[1] - dr * PERSON_SIDE,
        (person[P_ROW] + 0.5) * walk[0] + dc * PERSON_SIDE,
    )


@njit(cache=True)
def _choose_way(no_go, person, rng, back):
    """Pick the next cell: usually straight on, never straight back unless asked."""
    row, col = int(person[P_ROW]), int(person[P_COL])
    ahead_r, ahead_c = int(person[P_DR]), int(person[P_DC])
    if not back and not no_go[row + ahead_r, col + ahead_c] and random(rng) < 0.7:
        person[P_ROW] += ahead_r
        person[P_COL] += ahead_c
        return
    picked, seen = -1, 0
    for k in range(4):
        dr, dc = STEP_ROW[k], STEP_COL[k]
        if no_go[row + dr, col + dc] or (dr == -ahead_r and dc == -ahead_c):
            continue
        if back and dr == ahead_r and dc == ahead_c:
            continue
        seen += 1
        if random(rng) * seen < 1.0:
            picked = k
    if picked < 0:
        dr, dc = -ahead_r, -ahead_c
    else:
        dr, dc = STEP_ROW[picked], STEP_COL[picked]
    person[P_DR], person[P_DC] = dr, dc
    if not no_go[row + dr, col + dc]:
        person[P_ROW] += dr
        person[P_COL] += dc


@njit(cache=True)
def _walk(no_go, pose, people, j, rng, walk):
    """One substep of one person. People see robots and stop for them."""
    person = people[j]
    tx, ty = _person_target(person, walk)
    dx, dy = tx - person[P_X], ty - person[P_Y]
    left = math.sqrt(dx * dx + dy * dy)
    stride = person[P_SPEED] * DT
    person[P_MOVING] = 0.0
    person[P_OVER] = max(0.0, person[P_OVER] - DT)
    if left <= stride:
        person[P_X], person[P_Y] = tx, ty
        _choose_way(no_go, person, rng, False)
        person[P_MOVING] = 1.0
        return
    ux, uy = dx / left, dy / left
    blocked = False
    for k in range(pose.shape[0] + people.shape[0]):
        if k < pose.shape[0]:
            if person[P_OVER] > 0.0:
                continue
            ox, oy, radius = pose[k, 0], pose[k, 1], RADIUS
        else:
            if k - pose.shape[0] == j:
                continue
            ox, oy, radius = people[k - pose.shape[0], P_X], people[k - pose.shape[0], P_Y], PERSON_RADIUS
        rx, ry = ox - person[P_X], oy - person[P_Y]
        along = rx * ux + ry * uy
        across = abs(rx * uy - ry * ux)
        touch = radius + PERSON_RADIUS
        if 0.0 < along < touch + PERSON_GAP and across < touch:
            blocked = True
            break
    if not blocked:
        person[P_X] += ux * stride
        person[P_Y] += uy * stride
        person[P_WAIT] = 0.0
        person[P_BOXED] = max(0.0, person[P_BOXED] - 2 * DT)
        person[P_MOVING] = 1.0
        return
    person[P_WAIT] += DT
    person[P_BOXED] += DT
    if person[P_BOXED] > PERSON_BOXED:
        person[P_BOXED], person[P_OVER] = 0.0, PERSON_OVER
        return
    if person[P_WAIT] > PERSON_PATIENCE * (0.5 + random(rng)):
        person[P_WAIT] = 0.0
        # Head for a neighbour of the cell the person is standing in.
        person[P_ROW] = math.floor(person[P_Y] / walk[0])
        person[P_COL] = math.floor(person[P_X] / walk[1])
        _choose_way(no_go, person, rng, True)


@njit(cache=True)
def place_people(no_go, pose, people, rng, walk=(1.0, 1.0)):
    """Put every person in a free cell, away from the robots."""
    h, w = no_go.shape
    for j in range(people.shape[0]):
        person = people[j]
        for _ in range(1000):
            row, col = int(random(rng) * h), int(random(rng) * w)
            if no_go[row, col]:
                continue
            x, y = (col + 0.5) * walk[1], (row + 0.5) * walk[0]
            near = False
            for i in range(pose.shape[0]):
                near |= (pose[i, 0] - x) ** 2 + (pose[i, 1] - y) ** 2 < 1.0
            for i in range(j):
                near |= (people[i, P_X] - x) ** 2 + (people[i, P_Y] - y) ** 2 < 1.0
            if not near:
                break
        k = int(random(rng) * 4)
        person[:] = 0.0
        person[P_X], person[P_Y], person[P_ROW], person[P_COL] = x, y, row, col
        person[P_DR], person[P_DC] = STEP_ROW[k], STEP_COL[k]
        person[P_SPEED] = PERSON_SPEED * (0.8 + 0.4 * random(rng))
