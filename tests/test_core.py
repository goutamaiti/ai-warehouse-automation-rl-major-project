"""Motion, contact and sensing in continuous space."""

import math

import numpy as np
import pytest

from simulation import core, robot
from simulation.core import HIT_PERSON, HIT_RACK, HIT_ROBOT, move, scan

NOBODY = np.zeros((0, core.PERSON_COLUMNS))


def room(size=12):
    solid = np.zeros((size, size), dtype=np.uint8)
    solid[0] = solid[-1] = solid[:, 0] = solid[:, -1] = 1
    return solid


def drive(pose, command, seconds, solid=None, people=NOBODY, limit=robot.MAX_SPEED):
    solid = room() if solid is None else solid
    pose = np.array(pose, dtype=float)
    vel, contacts = np.zeros((len(pose), 2)), np.zeros(len(pose), dtype=np.int64)
    worst, speeds = contacts.copy(), []
    command = np.broadcast_to(np.array(command, dtype=float), (len(pose), 2)).copy()
    for _ in range(round(seconds / robot.SCAN_PERIOD)):
        move(solid, solid == 1, pose, vel, command, np.full(len(pose), limit), people,
             np.array([1], dtype=np.uint64), contacts)
        worst = np.maximum(worst, contacts)
        speeds.append(vel.copy())
    return pose, np.array(speeds), worst


def person(x, y):
    row = np.zeros((1, core.PERSON_COLUMNS))
    row[0, [core.P_X, core.P_Y, core.P_ROW, core.P_COL, core.P_DC]] = x, y, int(y), int(x), 1
    return row


def test_speed_and_acceleration_stay_within_the_robots_limits():
    _, speeds, _ = drive([[2, 6, 0]], [5.0, 0.0], 5)
    forward = speeds[:, 0, 0]
    assert forward.max() == pytest.approx(robot.MAX_SPEED)
    assert forward[0] == pytest.approx(robot.MAX_ACCEL * robot.SCAN_PERIOD)


def test_a_robot_moves_in_any_direction_not_along_a_grid():
    heading = 0.6
    pose, _, _ = drive([[3, 3, heading]], [0.46, 0.0], 5)
    assert math.atan2(pose[0, 1] - 3, pose[0, 0] - 3) == pytest.approx(heading, abs=1e-6)


def test_it_slows_down_to_turn_because_each_wheel_has_a_top_speed():
    _, speeds, _ = drive([[6, 6, 0]], [0.46, 1.9], 3)
    v, w = speeds[-1, 0]
    assert w == pytest.approx(1.9)
    assert v + w * robot.WHEEL_TRACK / 2 == pytest.approx(robot.MAX_SPEED)


def test_the_speed_limit_holds():
    _, speeds, _ = drive([[2, 6, 0]], [0.46, 0.0], 5, limit=robot.SAFE_SPEED)
    assert speeds.max() == pytest.approx(robot.SAFE_SPEED)


def test_a_wall_stops_the_robot_at_its_bumper():
    pose, _, worst = drive([[9, 6, 0]], [0.46, 0.0], 12)
    assert worst[0] == HIT_RACK
    assert 11 - pose[0, 0] == pytest.approx(robot.RADIUS, abs=0.03)


def test_robots_never_overlap():
    pose, _, worst = drive([[4, 6, 0], [7, 6, math.pi]], [0.46, 0.0], 12)
    apart = math.dist(pose[0, :2], pose[1, :2])
    assert HIT_ROBOT in worst
    assert 2 * robot.RADIUS <= apart < 2 * robot.RADIUS + 0.05


def test_people_stop_for_a_robot_but_can_be_bumped():
    someone = person(6.5, 6.5)
    someone[0, core.P_SPEED] = 0.0
    _, _, worst = drive([[4, 6.5, 0]], [0.46, 0.0], 12, people=someone)
    assert worst[0] == HIT_PERSON
    walker = person(3.0, 6.5)
    walker[0, core.P_SPEED] = 1.2
    pose, _, worst = drive([[5, 6.74, 0]], [0.0, 0.0], 3, people=walker)
    assert worst[0] == 0
    assert math.dist(walker[0, :2], pose[0, :2]) > robot.RADIUS + core.PERSON_RADIUS


def test_someone_boxed_in_by_robots_steps_over_one():
    corridor = np.ones((3, 12), dtype=np.uint8)
    corridor[1, 1:-1] = 0
    someone = person(6.0, 1.74)
    someone[0, core.P_SPEED] = 1.2
    drive([[5.3, 1.5, 0], [7.2, 1.5, 0]], [0.0, 0.0], 12, solid=corridor, people=someone)
    assert not 5.3 < someone[0, core.P_X] < 7.2


def look(pose, people=NOBODY):
    out = np.zeros(robot.RAYS)
    scan(room(), np.array(pose, dtype=float), 0, people, robot.LIDAR_RANGE,
         np.array([1], dtype=np.uint64), out)
    return out


def test_the_lidar_sees_all_the_way_round():
    ranges = look([[4, 5, 0]])
    ahead, right, behind, left = ranges[[0, 45, 90, 135]]
    assert [ahead, right, behind, left] == pytest.approx([7, 6, 3, 4], rel=0.011)


def test_the_lidar_sees_robots_and_people_but_not_through_them():
    assert look([[4, 5, 0], [6, 5, 0]])[0] == pytest.approx(2 - robot.RADIUS, rel=0.011)
    assert look([[4, 5, 0]], person(4, 8))[45] == pytest.approx(3 - core.PERSON_RADIUS, rel=0.011)
