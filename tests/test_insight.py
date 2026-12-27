"""What the site shows about one robot: its reward and what drives it."""

import numpy as np
import pytest

from drivers import AStarDriver, ClassicalDriver, LearnedDriver
from drivers.insight import Watcher, insight
from simulation.rewards import ARRIVAL, TERMS, TIME
from simulation.robot import SCAN_PERIOD
from simulation.warehouse import Setup, Warehouse

DRIVERS = [LearnedDriver, ClassicalDriver, AStarDriver]


def test_a_trips_reward_adds_up_to_the_way_driven():
    warehouse = Warehouse(Setup(robots=1, people=0), LearnedDriver())
    warehouse.add_order(120, 3, "books")
    warehouse.tick()
    start = warehouse._to_goal(0, warehouse.goal[0])
    while warehouse.state[0] != "loading":
        warehouse.tick()
    trip = dict(zip(TERMS, warehouse.rewards.trip[0]))
    assert trip["progress"] == pytest.approx(start, abs=0.3)
    assert trip["arrival"] == ARRIVAL and trip["touching"] == trip["stuck"] == 0
    assert trip["time"] == pytest.approx(-TIME * warehouse.time / SCAN_PERIOD)
    report = warehouse.rewards.report(warehouse, 0)
    assert report["trip_total"] == pytest.approx(sum(trip.values()), abs=0.01)
    for _ in range(10):
        warehouse.tick()
    # Nothing is earned while it is loaded.
    assert warehouse.rewards.report(warehouse, 0)["second"] == dict.fromkeys(TERMS, 0.0)
    # The next trip starts from nothing.
    while warehouse.state[0] == "loading":
        warehouse.tick()
    warehouse.tick()
    assert abs(warehouse.rewards.trip[0].sum()) < 0.2


@pytest.mark.parametrize("driver", DRIVERS)
def test_watching_a_robot_does_not_change_the_run(driver):
    runs = []
    for watched in (False, True):
        warehouse = Warehouse(Setup(floor="small", robots=6, people=4, order_every=10, seed=8), driver())
        watcher = Watcher(2)
        for _ in range(400):
            warehouse.tick()
            if watched:
                watcher.look(warehouse)
        runs.append(warehouse.pose.copy())
    assert np.array_equal(*runs)


@pytest.mark.parametrize("driver", DRIVERS)
def test_the_explained_command_is_the_one_carried_out(driver):
    warehouse = Warehouse(Setup(floor="small", robots=1, people=0), driver())
    warehouse.add_order(5, 1, "books")
    warehouse.tick()
    for _ in range(30):
        said = warehouse.driver.explain(warehouse, 0)["command"]
        assert warehouse.driver.commands(warehouse)[0] == pytest.approx(said, abs=1e-5)
        warehouse.tick()


@pytest.mark.parametrize("driver", DRIVERS)
def test_a_person_in_the_way_is_named_as_the_reason(driver):
    warehouse = Warehouse(Setup(robots=1, people=1), driver())
    warehouse.add_order(120, 3, "books")
    for _ in range(100):
        warehouse.tick()
    x, y, heading = warehouse.pose[0]
    warehouse.people[0, :2] = x + 0.7 * np.cos(heading), y + 0.7 * np.sin(heading)
    warehouse._scan(first=True)
    found = insight(warehouse, 0)
    assert found["nearest"]["what"] == "person"
    assert "person" in found["why"] and "ahead" in found["why"]
