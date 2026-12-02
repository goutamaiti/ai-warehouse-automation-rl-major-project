"""Tests for the live training service (real, tiny PPO runs)."""

from __future__ import annotations

import pytest

from backend.services.live_training import build_live_config, live_floors
from backend.services.simulation_service import InvalidInputError, ServiceError
from scripts.run_experiments import TRAINED_SCENARIOS


def test_floors_are_the_paper_floors():
    names = [f["scenario"] for f in live_floors()]
    assert names == list(TRAINED_SCENARIOS)
    tuned = next(f for f in live_floors() if f["scenario"] == "battery_tuned")
    assert tuned["label"] == "corrected battery"
    assert tuned["paper_timesteps"] == 2_000_000 and tuned["long_run"]


def test_default_config_matches_paper():
    cfg, differs = build_live_config("default", None)
    assert cfg.total_timesteps == 300_000 and cfg.seed == 0 and cfg.n_envs == 8
    assert not differs
    assert cfg.init_from in (None, "")


def test_changed_steps_flag_differs():
    _, differs = build_live_config("default", 20_000)
    assert differs


def test_bad_inputs_rejected():
    with pytest.raises(InvalidInputError):
        build_live_config("default", 0)
    with pytest.raises(InvalidInputError):
        build_live_config("default", 5_000_001)
    with pytest.raises(ServiceError) as exc:
        build_live_config("nope", None)
    assert not isinstance(exc.value, InvalidInputError)
