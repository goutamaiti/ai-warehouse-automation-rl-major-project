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


# --- the run itself: real, tiny PPO runs --------------------------------------

import time
from pathlib import Path

from backend.services import live_training
from backend.services.live_training import LiveTrainingRun


def wait_until(check, timeout):
    end = time.time() + timeout
    while time.time() < end:
        if check():
            return True
        time.sleep(0.2)
    return False


def test_tiny_run_produces_real_history(tmp_path):
    run = LiveTrainingRun("default", 8_192, snapshot_every=4_096, live_dir=tmp_path)
    run.start()
    run.join(timeout=300)
    st = run.status()
    assert st["state"] == "finished", st
    assert st["timesteps_done"] >= 8_192
    snaps = run.snapshots()
    assert snaps[0]["timestep"] == 0 and len(snaps) >= 3
    assert all(s["replay"]["seed"] == 1000 for s in snaps)
    assert [s["timestep"] for s in snaps] == sorted(s["timestep"] for s in snaps)
    assert run.curve()
    assert run.latest_clip()["replay"]["frames"]
    assert (tmp_path / st["run_id"] / "model.zip").exists()
    assert (tmp_path / st["run_id"] / "history.json").exists()


def test_committed_artifacts_untouched(tmp_path):
    models = Path(__file__).resolve().parents[1] / "rl_agent" / "models"
    before = {p: p.read_bytes() for p in models.glob("*.zip")}
    run = LiveTrainingRun("default", 4_096, snapshot_every=4_096, live_dir=tmp_path)
    run.start()
    run.join(300)
    assert {p: p.read_bytes() for p in models.glob("*.zip")} == before


def test_stop_ends_run(tmp_path):
    run = LiveTrainingRun("default", 300_000, live_dir=tmp_path)
    run.start()
    assert wait_until(lambda: run.status()["timesteps_done"] > 0, 120)
    run.stop()
    run.join(60)
    assert run.status()["state"] == "stopped"


def test_failure_is_reported(tmp_path, monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("env broke")

    monkeypatch.setattr(live_training, "make_env", boom)
    run = LiveTrainingRun("default", 4_096, live_dir=tmp_path)
    run.start()
    run.join(60)
    assert run.status()["state"] == "failed"
    assert "env broke" in run.status()["error"]


def test_no_snapshot_after_stop(tmp_path):
    run = LiveTrainingRun("default", 4_096, live_dir=tmp_path)
    run.stop()
    run._snapshot(None, 5)  # would crash on a None model if it ran
    assert run.snapshots() == []


def test_failure_message_keeps_original_cause(tmp_path, monkeypatch):
    from stable_baselines3 import PPO

    def learn(*_a, **_k):
        raise RuntimeError("learn broke")

    def save(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(PPO, "learn", learn)
    monkeypatch.setattr(PPO, "save", save)
    run = LiveTrainingRun("default", 4_096, live_dir=tmp_path)
    run.start()
    run.join(120)
    assert run.status()["state"] == "failed"
    assert "learn broke" in run.status()["error"]
