"""The training world is the live floor, many times over. Needs PyTorch."""

import numpy as np
import pytest

pytest.importorskip("stable_baselines3")

from drivers import LearnedDriver  # noqa: E402
from drivers.view import SIZE  # noqa: E402
from simulation.warehouse import Setup, Warehouse  # noqa: E402
from training.world import TrainingWorld  # noqa: E402


def test_the_trained_policy_does_its_job_in_the_training_world():
    world, driver = TrainingWorld(floors=8, seed=99), LearnedDriver()
    seen = world.reset()
    assert seen.shape == (96, SIZE)
    for _ in range(600):
        x = seen
        for weight, bias in driver.layers[:-1]:
            x = np.maximum(x @ weight + bias, 0)
        weight, bias = driver.layers[-1]
        seen, reward, _, _ = world.step(x @ weight + bias)
        assert np.isfinite(seen).all() and np.isfinite(reward).all()
    tally = world.take_tally()
    assert tally["deliveries"] > 30 and tally["stuck"] < 10


def test_slow_floors_change_only_the_speed_limits():
    usual, slow = TrainingWorld(seed=5), TrainingWorld(seed=5, slow_share=0.5)
    changed = usual.limit != slow.limit
    assert changed.sum() == 24
    assert (slow.limit[changed] >= 0.1).all() and (slow.limit[changed] <= 0.306).all()
    assert (usual.rng == slow.rng).all() and (usual.front == slow.front).all()


@pytest.mark.parametrize("seed", range(3))
def test_the_policy_trained_at_slow_speeds_moves_slowly_and_delivers(seed):
    setup = Setup(robots=4, people=2, speed_limit=0.15, order_every=5, seed=7200)
    warehouse = Warehouse(setup, LearnedDriver(f"driver_slow_seed{seed}"))
    for _ in range(15 * 60 * 5):
        warehouse.tick()
        assert warehouse.vel[:, 0].max() <= 0.15 + 1e-9
    assert len(warehouse.done) >= 8
