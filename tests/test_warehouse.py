"""Orders, batteries and docks on a running floor."""

import numpy as np
import pytest

from drivers import AStarDriver, ClassicalDriver, LearnedDriver
from simulation import robot
from simulation.floors import get_floor
from simulation.routes import FAR, distance, distance_maps, route
from simulation.warehouse import HANDLING_S, OFF, Setup, SetupError, Warehouse

DRIVERS = [LearnedDriver, ClassicalDriver, AStarDriver]


def run(warehouse, minutes):
    for _ in range(round(minutes * 300)):
        warehouse.tick()
    return warehouse


@pytest.mark.parametrize("name", ["small", "large", "fort_pierce"])
def test_every_point_can_be_reached_from_every_other(name):
    floor, maps = get_floor(name), distance_maps(name)
    for field in maps:
        assert max(distance(field, x, y) for x, y in floor.goals) < FAR


def test_routes_stay_out_of_the_racking():
    floor, maps = get_floor("large"), distance_maps("large")
    goal = 40
    points = route(maps[goal], floor.goals[goal], *floor.goals[-1])
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        for t in np.linspace(0, 1, 20):
            blocked = floor.solid[int(ay + t * (by - ay)), int(ax + t * (bx - ax))]
            assert not blocked


@pytest.mark.parametrize("driver", DRIVERS)
@pytest.mark.parametrize("vision", [360, 180])
def test_a_lone_robot_delivers(driver, vision):
    warehouse = Warehouse(Setup(robots=1, people=0, vision=vision), driver())
    order = warehouse.add_order(120, 3, "books")
    run(warehouse, 6)
    assert order.status == "delivered"
    assert warehouse.state[0] in ("to_dock", "docked")


def test_a_trip_takes_as_long_as_the_robots_speed_says():
    warehouse = Warehouse(Setup(robots=1, people=0), LearnedDriver())
    order = warehouse.add_order(120, 3, "books")
    while order.delivered is None:
        warehouse.tick()
    pace = warehouse.driven[0] / (order.delivered - 2 * HANDLING_S)
    assert 0.6 * robot.MAX_SPEED < pace <= robot.MAX_SPEED


@pytest.mark.parametrize("driver", DRIVERS)
def test_a_busy_floor_keeps_working_and_robots_never_overlap(driver):
    warehouse = Warehouse(Setup(floor="small", robots=8, people=4, order_every=10, seed=5), driver())
    for _ in range(10 * 300):
        warehouse.tick()
        x = warehouse.pose[:, :2]
        gaps = np.linalg.norm(x[:, None] - x[None], axis=2) + 9 * np.eye(warehouse.n)
        assert gaps.min() >= 2 * robot.RADIUS - 1e-6
    assert len(warehouse.done) > 10


def test_the_same_setup_gives_the_same_run():
    setup = Setup(floor="small", robots=4, people=2, order_every=15, seed=11)
    first, second = (run(Warehouse(setup, LearnedDriver()), 3).frame() for _ in range(2))
    assert first == second


def test_a_low_robot_charges_instead_of_taking_an_order():
    warehouse = Warehouse(Setup(robots=1, people=0, start_battery=11), LearnedDriver())
    order = warehouse.add_order(200, 0, "water")
    run(warehouse, 5)
    assert order.status == "waiting"
    assert warehouse.battery[0] == pytest.approx(0.11 + 300 * robot.charge_rate(0.11), abs=1e-3)
    # 80% is reached after about an hour and a half, and then it goes.
    run(warehouse, 105)
    assert order.status != "waiting"


def test_an_empty_robot_stops_and_its_order_goes_back():
    warehouse = Warehouse(Setup(robots=1, people=0), LearnedDriver())
    order = warehouse.add_order(120, 3, "books")
    run(warehouse, 0.5)
    warehouse.battery[0] = 0.0201
    run(warehouse, 1)
    assert warehouse.state[0] == OFF and order.status == "waiting"
    assert warehouse.finished


def test_urgent_orders_go_first():
    warehouse = Warehouse(Setup(robots=1, people=0), LearnedDriver())
    normal = warehouse.add_order(5, 0, "books")
    urgent = warehouse.add_order(200, 0, "books", urgent=True)
    warehouse.tick()
    assert (urgent.status, normal.status) == ("assigned", "waiting")


@pytest.mark.parametrize("setup", [
    Setup(robots=21), Setup(floor="small", robots=9), Setup(floor="moon"), Setup(vision=90), Setup(speed_limit=2.0),
])
def test_impossible_setups_are_refused(setup):
    with pytest.raises(SetupError):
        Warehouse(setup, ClassicalDriver())


def test_the_real_floor_keeps_the_measurements_of_the_building():
    floor, inch = get_floor("fort_pierce"), 0.0254
    assert floor.width == pytest.approx((637 * 12 + 4) * inch)
    columns = np.array(floor.drawing["columns"])
    assert np.diff(np.unique(columns[:, 0])) == pytest.approx(14.63, abs=0.01)    # 48 ft
    assert np.diff(np.unique(columns[:, 1])) == pytest.approx(18.26, abs=0.01)    # 59 ft 11 in
    assert len(floor.drawing["north_doors"]) == 10 and len(floor.drawing["south_doors"]) == 12
    # No column stands in an aisle: every one is in a rack or beyond the ends of them.
    racks = np.array(floor.drawing["racks"])
    for x, y in columns:
        inside = (racks[:, 0] <= x) & (x <= racks[:, 2]) & (racks[:, 1] - 0.01 <= y) & (y <= racks[:, 3] + 0.01)
        assert inside.any() or x < racks[:, 0].min() or x > racks[:, 2].max()


def test_robots_and_people_stay_out_of_the_racking_of_the_real_floor():
    warehouse = Warehouse(Setup(floor="fort_pierce", robots=18, people=12, order_every=5, seed=3), LearnedDriver())
    floor = warehouse.floor
    for _ in range(1500):
        warehouse.tick()
        for x, y in np.concatenate([warehouse.pose[:, :2], warehouse.people[:, :2]]):
            assert not floor.solid[int(y / floor.cell), int(x / floor.cell)]
    assert warehouse.done
