"""Multi-agent RL on the Live floor.

Most of these pin the things that would quietly invalidate a result: the actor
reading anything global, training and the Live floor seeing different numbers, a
policy breaking a one-way lane that A* obeys, or a reward a robot can farm.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

# GitHub CI installs a light set of packages without torch (see ci.yml); these
# tests run locally, where the full requirements.txt is installed.
torch = pytest.importorskip("torch")
pytest.importorskip("stable_baselines3")

from fastapi.testclient import TestClient
from stable_baselines3 import PPO

from backend.main import app
from backend.services import fleet_session as service
from backend.services.simulation_service import load_scenario_config
from baselines.fleet_controller import astar_directed
from baselines.signpost_rules import SignpostController
from rl_agent.marl.controller import FleetMARLController
from rl_agent.marl.floor import (
    FIRST_EPISODE_SEED,
    TRAINING_STALL_TICKS,
    CachedFleet,
    TrainingFloor,
)
from rl_agent.marl.observation import (
    ARROWS,
    FACING,
    GLOBAL_LABELS,
    GLOBAL_SIZE,
    LOCAL_SIZE,
    PEERS,
    STATIC,
    FloorMap,
    FleetObserver,
    enforce_lanes,
    local_labels,
)
from rl_agent.marl.policy import SplitPolicy
from rl_agent.marl.train import RESERVED_SEEDS, TRAINING_SEEDS, train
from rl_agent.marl.vec_env import FleetVecEnv
from simulation.dispatch import TaskQueue
from simulation.engine import Action
from simulation.fleet import FleetSimulation, FleetStepOutcome, RobotStepOutcome
from simulation.rmfs import allows, build_rmfs_layout

CENTRE = 12
UP, DOWN, LEFT, RIGHT = 0, 1, 2, 3
ABOVE, BELOW, BESIDE_LEFT, BESIDE_RIGHT = 7, 17, 11, 13
SMALL_MIX = (("small", "default", 3, 1), ("small", "default", 2, 1))
TWO_FLOORS = (("small", "default", 2, 1), ("large", "battery_large_floor", 3, 1))


def small_fleet(n_robots: int = 2, rules: str = "default") -> tuple[FleetSimulation, FloorMap]:
    sim = FleetSimulation(load_scenario_config(rules), n_robots=n_robots, task_queue=TaskQueue())
    sim.reset(seed=0)
    return sim, FloorMap(sim.walkable)


def training_floor(n_robots: int = 2, rules: str = "default") -> TrainingFloor:
    layout = FleetSimulation(load_scenario_config("default"), n_robots=1).layout
    return TrainingFloor(
        load_scenario_config(rules), n_robots, FloorMap(layout.walkable_mask()), layout, None,
        "small", seed=7, shared_fields={},
    )


def waiting_goals(sim: FleetSimulation) -> dict:
    return {i: m.position for i, m in sim.members.items() if m.alive}


# ------------------------------------------------------------------ what a robot sees


def test_every_index_of_the_view_has_a_name():
    assert len(local_labels()) == LOCAL_SIZE
    assert len(GLOBAL_LABELS) == GLOBAL_SIZE
    assert local_labels()[ARROWS] == "arrow_up"
    assert local_labels()[PEERS + CENTRE] == "peer[+0,+0]"


def test_a_neighbour_with_a_lower_id_outranks_me():
    sim, floor_map = small_fleet()
    sim.members[0].robot.position = (11, 5)
    sim.members[1].robot.position = (11, 6)
    view = FleetObserver(sim, floor_map).local(waiting_goals(sim))
    assert view[1, PEERS + BESIDE_LEFT] == 1.0
    assert view[0, PEERS + BESIDE_RIGHT] == -1.0
    assert view[0, PEERS + CENTRE] == 0.0


def test_a_flat_robot_is_part_of_the_scenery_and_its_own_row_is_empty():
    sim, floor_map = small_fleet()
    sim.members[0].robot.position = (11, 5)
    sim.members[1].robot.position = (11, 6)
    sim.members[1].alive = False
    view = FleetObserver(sim, floor_map).local(waiting_goals(sim))
    assert view[0, STATIC + BESIDE_RIGHT] == 1.0
    assert view[0, PEERS + BESIDE_RIGHT] == 0.0
    assert not view[1].any()


def test_the_view_shows_who_is_facing_me_in_a_head_on():
    sim, floor_map = small_fleet()
    sim.members[0].robot.position = (11, 5)
    sim.members[1].robot.position = (11, 6)
    observer = FleetObserver(sim, floor_map)
    observer.note_actions({0: int(Action.RIGHT), 1: int(Action.LEFT)})
    sim.step({0: int(Action.RIGHT), 1: int(Action.LEFT)})
    view = observer.local(waiting_goals(sim))
    assert view[0, FACING + RIGHT] == 1.0
    assert view[1, FACING + LEFT] == 1.0
    assert view[0, FACING + LEFT] == 0.0


def test_the_view_is_the_same_on_a_floor_of_any_size():
    small, small_map = small_fleet(1)
    layout, directions = build_rmfs_layout()
    large = FleetSimulation(load_scenario_config("default"), n_robots=1, layout=layout)
    large.reset(seed=0)
    large_map = FloorMap(large.walkable)
    # A pair of free cells, one per floor, with the same 5x5 surroundings.
    cell_small = cell_large = None
    for row, col in np.argwhere(small.walkable):
        same = (large_map.static == small_map.static[row, col]).all(axis=2) & large.walkable
        if same.any():
            cell_small = (int(row), int(col))
            cell_large = tuple(int(v) for v in np.argwhere(same)[0])
            break
    assert cell_small is not None
    small.members[0].robot.position = cell_small
    large.members[0].robot.position = cell_large
    a = FleetObserver(small, small_map).local({0: cell_small})
    b = FleetObserver(large, large_map).local({0: cell_large})
    np.testing.assert_array_equal(a, b)


def test_the_arrows_follow_the_legal_route_on_the_one_way_floor():
    layout, directions = build_rmfs_layout()
    walkable = layout.walkable_mask()
    floor_map = FloorMap(walkable, directions)
    cells = [tuple(int(v) for v in c) for c in np.argwhere(walkable)]
    rng = np.random.default_rng(0)
    for _ in range(30):
        start = cells[int(rng.integers(len(cells)))]
        goal = cells[int(rng.integers(len(cells)))]
        distance, arrows = floor_map.field(goal)
        assert distance[start] == len(astar_directed(~walkable, directions, start, goal)) - 1
        cell = start
        for _ in range(int(distance[start])):
            best = int(np.argmin(arrows[cell]))
            d_row, d_col = ((-1, 0), (1, 0), (0, -1), (0, 1))[best]
            following = (cell[0] + d_row, cell[1] + d_col)
            assert allows(directions, cell, following)
            cell = following
        assert cell == goal


def test_a_wrong_way_move_becomes_a_wait_and_is_counted():
    layout, directions = build_rmfs_layout()
    sim = FleetSimulation(
        load_scenario_config("default"), n_robots=1, layout=layout, directions=directions
    )
    sim.reset(seed=0)
    floor_map = FloorMap(sim.walkable, directions)
    sim.members[0].robot.position = (5, 6)
    assert not floor_map.legal[5, 6, LEFT]
    assert sim.walkable[5, 5]
    actions, wrong_way = enforce_lanes(floor_map, sim, {0: int(Action.LEFT)})
    assert actions[0] == int(Action.WAIT)
    assert wrong_way == {0}


# ---------------------------------------------------------------------------- reward


def test_driving_in_a_circle_pays_nothing():
    floor = training_floor(1)
    floor.saturated = False
    sim, weights = floor.sim, floor.weights
    sim.members[0].robot.position = (11, 5)
    goal = (11, 9)
    earned = 0.0
    for action in (Action.RIGHT, Action.LEFT, Action.RIGHT, Action.LEFT):
        floor.goal_of = {0: goal}
        sim.members[0].task = None
        rewards, _, _ = floor.step(np.array([int(action)]))
        earned += float(rewards[0]) + weights.step
    assert earned == pytest.approx(0.0)


def test_a_robot_parked_on_its_goal_pays_no_time_cost():
    floor = training_floor(1)
    sim = floor.sim
    sim.members[0].robot.position = (11, 5)
    floor.goal_of = {0: (11, 5)}
    rewards, _, _ = floor.step(np.array([int(Action.WAIT)]))
    assert rewards[0] == 0.0


def test_standing_in_the_way_costs_the_robot_that_stands_there():
    floor = training_floor(2)
    sim = floor.sim
    sim.members[0].task = sim.members[1].task = None
    sim.members[0].robot.position = (11, 5)
    sim.members[1].robot.position = (11, 6)
    floor.goal_of = {0: (11, 9), 1: (11, 6)}
    rewards, _, _ = floor.step(np.array([int(Action.RIGHT), int(Action.WAIT)]))
    weights = floor.weights
    assert rewards[1] == pytest.approx(-weights.blocking)
    assert rewards[0] == pytest.approx(-weights.step - weights.refused)


def test_a_robot_charging_is_not_blamed_for_the_queue_behind_it():
    floor = training_floor(2)
    sim = floor.sim
    charger = sim.layout.charging_stations[0]
    row, col = charger
    sim.members[0].robot.position = (row, col + 1)
    sim.members[1].robot.position = charger
    sim.members[1].robot.battery = 50.0
    sim.members[0].task = sim.members[1].task = None
    floor.goal_of = {0: charger, 1: charger}
    rewards, _, _ = floor.step(np.array([int(Action.LEFT), int(Action.WAIT)]))
    assert rewards[1] == 0.0


def test_the_deliverer_keeps_its_pay_and_the_rest_get_a_share():
    floor = training_floor(3)
    weights = floor.weights
    floor.goal_of = {i: m.position for i, m in floor.sim.members.items()}
    outcome = FleetStepOutcome()
    for robot_id in range(3):
        outcome.robots[robot_id] = RobotStepOutcome(robot_id=robot_id)
    outcome.robots[0].delivered = True
    actions = {i: int(Action.WAIT) for i in range(3)}
    rewards = floor._rewards(outcome, actions, dict(floor.goal_of), set())
    assert rewards[0] == pytest.approx(weights.delivery)
    assert rewards[1] == pytest.approx(weights.team_share / 2)
    assert rewards[2] == pytest.approx(weights.team_share / 2)


def test_a_jam_beside_a_charging_robot_still_ends_a_training_episode():
    """Charging counts as progress to the engine, so it hides a jam from it."""
    floor = training_floor(3)
    sim = floor.sim
    charger = sim.layout.charging_stations[0]
    sim.members[0].robot.position = (11, 5)
    sim.members[1].robot.position = (11, 6)
    sim.members[2].robot.position = charger
    sim.members[2].robot.battery = 5.0
    floor.queue.add(sim.layout.storage_points[0], sim.layout.packing_stations[0], step=0)
    floor.saturated = False
    for tick in range(1, 13):
        floor.goal_of = {0: (11, 9), 1: (11, 1), 2: charger}
        _, terminated, _ = floor.step(
            np.array([int(Action.RIGHT), int(Action.LEFT), int(Action.WAIT)])
        )
        if terminated:
            break
    assert terminated
    assert tick == TRAINING_STALL_TICKS
    assert not sim.done, "the engine's own check should not have seen this"


# ---------------------------------------------------------------------------- training


def test_all_robots_on_a_floor_finish_together_with_a_terminal_view():
    env = FleetVecEnv(mix=SMALL_MIX, seed=100)
    env.floors[0].horizon = 3
    env.reset()
    for _ in range(3):
        _, _, dones, infos = env.step(np.zeros(env.num_envs, dtype=int))
    assert dones[:3].all() and not dones[3:].any()
    assert infos[0]["terminal_observation"].shape == (LOCAL_SIZE + GLOBAL_SIZE,)
    assert infos[0]["TimeLimit.truncated"] is True


def test_a_reset_carries_nothing_over():
    floor = training_floor(2)
    floor.step(np.array([0, 1]))
    floor.observer.streak[:] = 3
    floor.reset()
    assert floor.tick == 0
    assert not floor.observer.streak.any()
    assert all(r.created_step == 0 for r in floor.queue.requests.values())


def test_the_same_seed_gives_the_same_episode():
    def stream(seed: int) -> list[bytes]:
        env = FleetVecEnv(mix=SMALL_MIX, seed=seed)
        rng = np.random.default_rng(0)
        out = [env.reset().tobytes()]
        for _ in range(60):
            rows, rewards, _, _ = env.step(rng.integers(0, 5, env.num_envs))
            out.append(rows.tobytes() + rewards.tobytes())
        return out

    assert stream(100) == stream(100)
    assert stream(100) != stream(101)


def test_training_episodes_cannot_use_a_reserved_seed():
    assert FIRST_EPISODE_SEED > max(RESERVED_SEEDS)
    assert not set(TRAINING_SEEDS) & RESERVED_SEEDS
    floor = training_floor(1)
    assert all(floor.next_seed() >= FIRST_EPISODE_SEED for _ in range(50))
    with pytest.raises(SystemExit):
        train("ippo", 2000, 100)


def test_the_cached_fleet_runs_the_same_as_the_real_one():
    from baselines.fleet_controller import FleetPlannerController

    def trail(cls, **extra) -> list:
        config = load_scenario_config("default")
        queue = TaskQueue()
        sim = cls(config, n_robots=3, task_queue=queue, **extra)
        sim.reset(seed=3)
        controller = FleetPlannerController()
        controller.reset(sim)
        rng = np.random.default_rng(3)
        points, stations = sim.layout.storage_points, sim.layout.packing_stations
        for _ in range(10):
            queue.add(points[int(rng.integers(len(points)))], stations[0], step=0)
        out = []
        for _ in range(200):
            sim.step(controller.act(sim))
            out.append([(m.position, round(m.robot.battery, 6)) for m in sim.members.values()])
        return out

    assert trail(FleetSimulation) == trail(CachedFleet, shared_fields={})


# ---------------------------------------------------------------------------- policy


@pytest.fixture(scope="module")
def tiny():
    env = FleetVecEnv(mix=TWO_FLOORS, seed=100)
    return PPO(
        SplitPolicy, env, n_steps=8, batch_size=20, n_epochs=1, device="cpu", seed=100,
        policy_kwargs={"local_size": LOCAL_SIZE, "net_arch": {"pi": [32], "vf": [32]}},
    )


def test_the_actor_cannot_see_the_global_state(tiny):
    rows = torch.zeros((4, LOCAL_SIZE + GLOBAL_SIZE), requires_grad=True)
    with torch.no_grad():
        rows[:, :LOCAL_SIZE] = torch.rand(4, LOCAL_SIZE)
    other = rows.detach().clone()
    other[:, LOCAL_SIZE:] = torch.rand(4, GLOBAL_SIZE)

    def probabilities(batch):
        return tiny.policy.get_distribution(batch).distribution.probs

    assert torch.equal(probabilities(rows), probabilities(other))
    probabilities(rows).sum().backward()
    assert rows.grad[:, LOCAL_SIZE:].abs().sum() == 0.0


def test_the_critic_can_see_the_global_state(tiny):
    rows = torch.zeros((4, LOCAL_SIZE + GLOBAL_SIZE))
    other = rows.clone()
    other[:, LOCAL_SIZE:] = torch.rand(4, GLOBAL_SIZE)
    assert not torch.equal(tiny.policy.predict_values(rows), tiny.policy.predict_values(other))


def test_a_trained_model_can_be_saved_and_loaded_with_no_environment(tiny, tmp_path):
    tiny.learn(40)
    path = tmp_path / "team.zip"
    tiny.save(path)
    loaded = PPO.load(path, device="cpu")
    rows = torch.rand(3, LOCAL_SIZE + GLOBAL_SIZE)
    assert torch.equal(
        tiny.policy.get_distribution(rows).distribution.probs,
        loaded.policy.get_distribution(rows).distribution.probs,
    )


def test_ippo_and_mappo_differ_only_in_the_blanked_summary():
    plain = FleetVecEnv(mix=SMALL_MIX, seed=100).reset()
    blanked = FleetVecEnv(mix=SMALL_MIX, seed=100, blank_global=True).reset()
    np.testing.assert_array_equal(plain[:, :LOCAL_SIZE], blanked[:, :LOCAL_SIZE])
    assert plain[:, LOCAL_SIZE:].any()
    assert not blanked[:, LOCAL_SIZE:].any()


# ---------------------------------------------------------------------------- execution


def run_controller(tiny, floor: str, n_robots: int, seed: int = 1, ticks: int = 30):
    layout, directions = build_rmfs_layout() if floor == "large" else (None, None)
    queue = TaskQueue()
    sim = FleetSimulation(
        load_scenario_config("default"), n_robots=n_robots, layout=layout,
        task_queue=queue, directions=directions,
    )
    sim.reset(seed=seed)
    queue.add(sim.layout.storage_points[0], sim.layout.packing_stations[0], step=0)
    controller = FleetMARLController(tiny, seed=seed, directions=directions)
    controller.reset(sim)
    trail = []
    for _ in range(ticks):
        actions = controller.act(sim)
        trail.append(tuple(sorted(actions.items())))
        sim.step(actions)
    return controller, sim, trail


@pytest.mark.parametrize("floor,robots", [("small", 1), ("small", 5), ("large", 3), ("large", 20)])
def test_one_policy_runs_any_fleet_on_either_floor(tiny, floor, robots):
    _, _, trail = run_controller(tiny, floor, robots, ticks=5)
    assert all(len(step) == robots for step in trail)


def test_every_living_robot_is_asked_even_on_its_goal(tiny):
    class Everyone:
        observation_space = tiny.observation_space
        policy = tiny.policy
        calls: list[int] = []

    sim, _ = small_fleet(2)
    controller = FleetMARLController(Everyone, seed=0)
    controller.reset(sim)
    original = controller._choose
    controller._choose = lambda rows: (Everyone.calls.append(len(rows)), original(rows))[1]
    controller.goals._goal_for = lambda s, robot_id: s.members[robot_id].position
    controller.act(sim)
    assert Everyone.calls == [2]


def test_the_live_floor_sees_exactly_what_training_saw():
    floor = training_floor(3)
    for _ in range(25):
        floor.step(np.array([0, 2, 3]))
        floor.observe()

    class Stub:
        observation_space = FleetVecEnv(mix=SMALL_MIX, seed=100).observation_space

    controller = FleetMARLController(Stub, seed=0)
    controller.map = floor.map
    controller.observer = FleetObserver(floor.sim, floor.map)
    controller.observer.refused = floor.observer.refused.copy()
    controller.observer.streak = floor.observer.streak.copy()
    controller.observer.last_move = floor.observer.last_move.copy()
    controller.observer.heading = floor.observer.heading.copy()
    np.testing.assert_array_equal(
        controller.observer.local(floor.goal_of), floor.observe()
    )


def test_a_run_repeats_from_its_seed(tiny):
    assert run_controller(tiny, "small", 3, seed=1)[2] == run_controller(tiny, "small", 3, seed=1)[2]
    assert run_controller(tiny, "small", 3, seed=1)[2] != run_controller(tiny, "small", 3, seed=2)[2]


def test_the_classical_traffic_rules_are_never_used(tiny):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("classical traffic rules must not drive a learned fleet")

    sim, _ = small_fleet(3)
    controller = FleetMARLController(tiny, seed=0)
    controller.reset(sim)
    controller.goals._make_way = forbidden
    controller.goals._hold_reversals = forbidden
    controller.goals._act_one = forbidden
    for _ in range(10):
        sim.step(controller.act(sim))


def test_no_wrong_way_move_is_ever_executed(tiny):
    layout, directions = build_rmfs_layout()
    sim = FleetSimulation(
        load_scenario_config("default"), n_robots=5, layout=layout,
        task_queue=TaskQueue(), directions=directions,
    )
    sim.reset(seed=1)
    controller = FleetMARLController(tiny, seed=1, directions=directions)
    controller.reset(sim)
    for _ in range(150):
        before = {i: m.position for i, m in sim.members.items()}
        sim.step(controller.act(sim))
        for robot_id, member in sim.members.items():
            if member.position != before[robot_id]:
                assert allows(directions, before[robot_id], member.position)


# ---------------------------------------------------------------------------- baselines


@pytest.mark.parametrize("rule", [False, True])
def test_the_no_learning_fleets_read_the_same_view_and_repeat(rule):
    def trail(seed: int) -> list:
        queue = TaskQueue()
        sim = FleetSimulation(load_scenario_config("default"), n_robots=3, task_queue=queue)
        sim.reset(seed=1)
        queue.add(sim.layout.storage_points[0], sim.layout.packing_stations[0], step=0)
        controller = SignpostController(local_rule=rule, seed=seed)
        controller.reset(sim)
        out = []
        for _ in range(40):
            actions = controller.act(sim)
            out.append(tuple(sorted(actions.items())))
            sim.step(actions)
        return out

    assert trail(1) == trail(1)
    assert trail(1) != trail(2)


# ---------------------------------------------------------------------------- live floor


@pytest.fixture
def client():
    service.stop()
    yield TestClient(app)
    service.stop()


def start_team(client, **fields):
    body = {"scenario": "default", "n_robots": 3, "controller": "marl", **fields}
    return client.post("/api/fleet/start", json=body)


def test_the_trained_team_runs_on_the_live_floor_and_says_what_it_is(client):
    response = start_team(client)
    assert response.status_code == 200, response.text
    state = response.json()["state"]
    assert state["controller"] == "marl"
    assert "trained together" in state["driver"]
    assert "classical rules assign orders" in state["driver"]
    frame = client.post("/api/fleet/advance", json={"ticks": 5}).json()
    assert frame["ticks"] == 5


def test_the_trained_team_also_runs_on_the_large_floor(client):
    response = start_team(client, floor="rmfs", scenario="battery_large_floor", n_robots=20)
    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    "fields,limit", [({"n_robots": 9}, 8), ({"floor": "rmfs", "n_robots": 21}, 20)]
)
def test_the_trained_team_is_refused_past_what_was_tested(client, fields, limit):
    response = start_team(client, **fields)
    assert response.status_code == 400
    assert f"up to {limit} robots" in response.json()["detail"]


def test_the_deployed_model_is_the_one_that_was_chosen():
    root = Path(__file__).resolve().parents[1] / "rl_agent" / "models"
    record = json.loads((root / "marl_fleet.json").read_text(encoding="utf-8"))
    assert hashlib.sha256((root / "marl_fleet.zip").read_bytes()).hexdigest() == record["sha256"]
