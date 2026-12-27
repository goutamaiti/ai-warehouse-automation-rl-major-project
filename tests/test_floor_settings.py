"""The live floor's settings: traffic, starting charge, order flow and products.

Two promises matter. Leaving every setting alone gives exactly the floor the
fleet studies measured, and changing one really changes the simulation rather
than only the picture of it.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.services import fleet_session as service
from backend.services.fleet_session import FleetSession, FleetSessionError, FloorSettings
from backend.services.simulation_service import load_scenario_config
from simulation.products import LOAD_COST_PER_KG, PRODUCTS, PRODUCT_MIXES


def session(settings: FloorSettings | None = None, scenario: str = "default", **kwargs):
    return FleetSession(load_scenario_config(scenario), seed=1000, settings=settings, **kwargs)


def deliver_one(product: str | None) -> FleetSession:
    floor = session(n_robots=1)
    layout = floor.sim.layout
    floor.add_request(layout.storage_points[0], layout.packing_stations[0], product=product)
    for _ in range(200):
        floor.tick()
        if floor.queue.stats()["delivered"]:
            return floor
    raise AssertionError("the order was never delivered")


def test_default_settings_leave_the_rules_untouched():
    for name in ("default", "dynamic_obstacles", "battery_tuned"):
        assert FloorSettings().apply(load_scenario_config(name)) == load_scenario_config(name)


def test_an_order_without_a_product_costs_what_it_always_did():
    counters = deliver_one(None).sim.members[0].counters
    battery = load_scenario_config("default").battery
    idle = counters.steps - counters.moves
    assert counters.energy_consumed == pytest.approx(
        counters.moves * battery.move_cost + idle * battery.idle_cost
    )


def test_a_heavier_product_drains_more_battery_over_the_same_route():
    light, heavy = deliver_one("clothing"), deliver_one("water")
    a, b = light.sim.members[0].counters, heavy.sim.members[0].counters
    assert a.moves == b.moves
    loaded_moves = light.sim.path_distance(
        light.sim.layout.storage_points[0], light.sim.layout.packing_stations[0]
    )
    extra_kg = PRODUCTS["water"].weight_kg - PRODUCTS["clothing"].weight_kg
    move_cost = light.config.battery.move_cost
    assert b.energy_consumed - a.energy_consumed == pytest.approx(
        loaded_moves * move_cost * LOAD_COST_PER_KG * extra_kg
    )


def test_the_heaviest_load_stays_inside_the_planners_battery_margin():
    from baselines.fleet_controller import DEFAULT_SAFETY_FACTOR

    heaviest = max(p.weight_kg for p in PRODUCTS.values())
    assert 1 + LOAD_COST_PER_KG * heaviest < DEFAULT_SAFETY_FACTOR


def test_traffic_and_starting_charge_reach_the_simulation():
    floor = session(FloorSettings(n_traffic=5, start_battery=60), n_robots=2)
    frame = floor.state()
    assert len(frame["obstacles"]) == 5
    assert [r["battery"] for r in frame["robots"]] == [60, 60]
    assert session(FloorSettings(n_traffic=0), scenario="dynamic_obstacles").state()["obstacles"] == []


def test_automatic_orders_arrive_on_time_and_use_the_chosen_products():
    floor = session(FloorSettings(order_every=10, product_mix="heavy"), n_robots=3)
    floor.advance(100)
    orders = floor.state()["requests"]
    assert [o["created_step"] for o in orders] == list(range(0, 100, 10))
    assert {o["product"] for o in orders} <= set(PRODUCT_MIXES["heavy"])
    assert all(o["weight_kg"] == PRODUCTS[o["product"]].weight_kg for o in orders)


@pytest.mark.parametrize("share, expected", [(0.0, {"normal"}), (1.0, {"urgent"})])
def test_urgent_share(share, expected):
    floor = session(FloorSettings(order_every=5, urgent_share=share))
    floor.advance(50)
    assert {o["priority"] for o in floor.state()["requests"]} == expected


def test_automatic_orders_pause_when_the_queue_is_full():
    floor = session(FloorSettings(order_every=1), n_robots=1)
    floor.advance(200)
    assert floor.queue.stats()["waiting"] <= service.MAX_AUTO_WAITING


def test_the_same_seed_gives_the_same_orders_and_movement():
    settings = FloorSettings(n_traffic=4, order_every=7, urgent_share=0.5)
    assert session(settings).advance(120) == session(settings).advance(120)


def test_unknown_names_are_refused():
    with pytest.raises(FleetSessionError, match="product mix"):
        session(FloorSettings(product_mix="gold"))
    floor = session()
    layout = floor.sim.layout
    with pytest.raises(FleetSessionError, match="unknown product"):
        floor.add_request(layout.storage_points[0], layout.packing_stations[0], product="gold")


def test_settings_over_http():
    client = TestClient(app)
    try:
        body = {"n_robots": 2, "n_traffic": 3, "start_battery": 70, "order_every": 5,
                "product_mix": "light"}
        payload = client.post("/api/fleet/start", json=body).json()
        assert len(payload["state"]["obstacles"]) == 3
        assert [p["id"] for p in payload["layout"]["products"]] == ["clothing", "electronics"]
        pickup, dropoff = payload["layout"]["pickup_choices"][0], payload["layout"]["dropoff_choices"][0]
        task = client.post(
            "/api/fleet/task", json={"pickup": pickup, "dropoff": dropoff, "product": "books"}
        )
        assert task.json()["request"]["weight_kg"] == PRODUCTS["books"].weight_kg
        assert client.post("/api/fleet/start", json={"start_battery": 5}).status_code == 422
        assert client.post("/api/fleet/start", json={"n_traffic": 500}).status_code == 422
    finally:
        service.stop()
