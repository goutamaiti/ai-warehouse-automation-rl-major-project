"""The training world is the live floor, many times over. Needs PyTorch."""

import numpy as np
import pytest

pytest.importorskip("stable_baselines3")

from drivers import LearnedDriver  # noqa: E402
from drivers.view import SIZE  # noqa: E402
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
