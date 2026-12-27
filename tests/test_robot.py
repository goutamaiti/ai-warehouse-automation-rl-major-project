"""The robot runs on its published figures."""

import pytest

from simulation import robot


def test_a_full_charge_takes_the_published_time():
    level, seconds = 0.0, 0
    while level < 0.9999:
        level += robot.charge_rate(level)
        seconds += 1
    assert seconds / 3600 == pytest.approx(robot.CHARGE_H, rel=0.01)
    assert robot.seconds_to_full(0.0) / 3600 == pytest.approx(robot.CHARGE_H, rel=1e-6)


def test_charging_slows_near_full():
    assert robot.charge_rate(0.3) == robot.charge_rate(0.8)
    assert robot.charge_rate(1.0) == pytest.approx(0.2 * robot.charge_rate(0.5))


def test_runtime_spans_the_published_range():
    assert robot.BATTERY_WH / robot.power_watts(0, 0) == pytest.approx(4.0)
    assert robot.BATTERY_WH / robot.power_watts(robot.MAX_SPEED, 9) == pytest.approx(2.5)
