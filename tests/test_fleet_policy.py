"""The trained policy on the Live floor.

The first test matters most. A policy is only meaningful on the inputs it was
trained on, so a robot on the floor has to see exactly what the single-robot
environment would have shown it. Everything measured in data/fleet/ppo_fleet.json
depends on that being true.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

# GitHub CI installs a light set of packages without torch (see ci.yml); these
# tests run locally, where the full requirements.txt is installed.
pytest.importorskip("torch")

from fastapi.testclient import TestClient

from backend.main import app
from backend.services import fleet_session as service
from backend.services.simulation_service import load_scenario_config
from environment import make_env
from rl_agent.fleet_policy import (
    FLEET_POLICY,
    BLOCKED,
    MOVING,
    FleetPPOController,
    distance_scale,
    local_patch,
    observation,
)
from simulation.dispatch import TaskQueue
from simulation.engine import Action
from simulation.fleet import FleetSimulation

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "rl_agent" / "models" / f"{FLEET_POLICY}.zip"


@pytest.fixture(autouse=True)
def _no_leftover_warehouse():
    service.stop()
    yield
    service.stop()


@pytest.fixture(scope="module")
def trained():
    return FleetPPOController.load(POLICY)


def fleet(n_robots: int, rules: str = "default", seed: int = 0) -> tuple[FleetSimulation, TaskQueue]:
    queue = TaskQueue()
    sim = FleetSimulation(load_scenario_config(rules), n_robots=n_robots, task_queue=queue)
    sim.reset(seed=seed)
    return sim, queue


def add_orders(sim: FleetSimulation, queue: TaskQueue, count: int, seed: int = 0) -> None:
    rng = np.random.default_rng(seed)
    points, stations = sim.layout.storage_points, sim.layout.packing_stations
    for _ in range(count):
        queue.add(
            points[int(rng.integers(len(points)))],
            stations[int(rng.integers(len(stations)))],
            step=0,
        )


@pytest.mark.parametrize("scenario", ["default", "dynamic_obstacles"])
def test_a_floor_robot_sees_exactly_what_the_environment_shows(scenario):
    env = make_env(scenario, configs_dir=ROOT / "configs")
    states = 0
    for seed in range(5):
        env.reset(seed=seed)
        sim = FleetSimulation(env.config, n_robots=1, layout=env.sim.layout)
        sim.reset(seed=seed)
        sim.obstacles = env.sim.obstacles
        scale = distance_scale(sim)
        rng = np.random.default_rng(seed)
        for _ in range(40):
            expected, _reward, terminated, truncated, _info = env.step(int(rng.integers(5)))
            if terminated or truncated:
                break
            member = sim.members[0]
            member.robot.position = env.sim.robot.position
            member.robot.battery = env.sim.robot.battery
            member.robot.carrying = env.sim.robot.carrying
            seen = observation(sim, 0, env.sim.task.target, scale, env.config.observation_window)
            np.testing.assert_array_equal(seen, expected)
            states += 1
    assert states > 50


def test_other_robots_appear_as_moving_and_a_flat_one_as_solid():
    sim, _ = fleet(2)
    sim.members[0].robot.position = (11, 5)
    sim.members[1].robot.position = (11, 6)
    centre = 12  # row 2, column 2 of a 5x5 patch
    assert local_patch(sim, 0, 5)[centre + 1] == MOVING
    sim.members[1].alive = False
    assert local_patch(sim, 0, 5)[centre + 1] == BLOCKED


def test_every_living_robot_gets_an_action_and_one_on_its_goal_waits(trained):
    sim, queue = fleet(3)
    add_orders(sim, queue, 1)
    trained.reset(sim)
    sim.step(trained.act(sim))
    sim.members[2].alive = False
    actions = trained.act(sim)
    assert set(actions) == {0, 1}
    idle = [rid for rid in (0, 1) if sim.members[rid].task is None]
    assert idle
    for rid in idle:
        if sim.members[rid].position == sim.target_for(rid):
            assert actions[rid] == int(Action.WAIT)


def test_the_planner_drives_a_robot_that_needs_to_charge():
    class NeverAskMe:
        def predict(self, *_args, **_kwargs):
            raise AssertionError("PPO must not drive a charging trip")

    sim, _ = fleet(1)
    controller = FleetPPOController(NeverAskMe(), deterministic=True)
    controller.reset(sim)
    sim.members[0].robot.position = (11, 5)
    sim.members[0].robot.battery = 40.0
    assert controller.act(sim)[0] != int(Action.WAIT)


def test_the_same_seed_repeats_a_run_exactly(trained):
    def trail(seed: int) -> list[tuple[int, int]]:
        sim, queue = fleet(3)
        add_orders(sim, queue, 3)
        controller = FleetPPOController(trained.model, seed=seed)
        controller.reset(sim)
        cells = []
        for _ in range(30):
            sim.step(controller.act(sim))
            cells.append(tuple(sim.members[0].position))
        return cells

    assert trail(1) == trail(1)
    assert trail(1) != trail(2)


def run_to_the_end(model, seed: int, orders: int = 6) -> FleetSimulation:
    sim, queue = fleet(3)
    add_orders(sim, queue, orders)
    controller = FleetPPOController(model, seed=seed)
    controller.reset(sim)
    for _ in range(600):
        if sim.done or sim.fleet_counters()["tasks_delivered"] == orders:
            break
        sim.step(controller.act(sim))
    return sim


def test_a_small_fleet_can_deliver_a_small_queue(trained):
    sim = run_to_the_end(trained.model, seed=1)
    assert sim.fleet_counters()["tasks_delivered"] == 6
    assert sim.fleet_counters()["robots_alive"] == 3


def test_a_head_on_jam_stops_the_floor_and_is_not_hidden(trained):
    """The known limit. Robots trained alone never learned to give way."""
    sim = run_to_the_end(trained.model, seed=0)
    assert sim.done
    assert sim.fleet_counters()["tasks_delivered"] < 6
    assert sim.fleet_counters()["robots_alive"] == 3


def test_the_live_floor_can_be_driven_by_the_trained_policy():
    client = TestClient(app)
    response = client.post(
        "/api/fleet/start", json={"scenario": "default", "n_robots": 3, "controller": "ppo"}
    )
    assert response.status_code == 200, response.text
    state = response.json()["state"]
    assert state["controller"] == "ppo"
    assert "trained alone" in state["driver"]
    assert "classical rules" in state["driver"]


def test_a_classical_floor_makes_no_claim_about_learning():
    client = TestClient(app)
    response = client.post("/api/fleet/start", json={"scenario": "default", "n_robots": 3})
    assert response.json()["state"]["driver"] is None


def test_the_trained_policy_is_refused_on_a_floor_it_has_never_seen():
    client = TestClient(app)
    response = client.post(
        "/api/fleet/start",
        json={"scenario": "default", "n_robots": 5, "controller": "ppo", "floor": "rmfs"},
    )
    assert response.status_code == 400
    assert "21x15" in response.json()["detail"]


def test_the_trained_policy_is_refused_on_the_tight_battery():
    client = TestClient(app)
    response = client.post(
        "/api/fleet/start",
        json={"scenario": "battery_tuned", "n_robots": 3, "controller": "ppo"},
    )
    assert response.status_code == 400
    assert "tight battery" in response.json()["detail"]
