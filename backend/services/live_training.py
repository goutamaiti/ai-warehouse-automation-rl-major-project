"""Live PPO training that the dashboard can watch while it happens.

Nothing here is recorded in advance. A run trains a fresh PPO policy with the
same settings as the paper's study for that floor, and while it trains it
records three things, all from this run only:

* a *snapshot*: every ``snapshot_every`` steps the current policy drives one
  deterministic episode on seed 1000 (test episode 1 in the paper);
* the *curve*: one point per finished training episode (Monitor stats);
* *exploration clips*: short stretches of what training env 0 is actually
  doing, random exploration included.

Outputs go to ``data/live/<run-id>/`` only, which is git-ignored, so a live
run can never touch the committed models or results.
"""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path
from typing import Any

from rl_agent.config import PPOConfig
from scripts.run_experiments import TRAINED_SCENARIOS

from .simulation_service import REPO_ROOT, InvalidInputError, ServiceError

LIVE_DIR = Path(os.getenv("WAREHOUSE_LIVE_DIR", REPO_ROOT / "data" / "live"))
SNAPSHOT_SEED = 1000
MAX_LIVE_TIMESTEPS = 5_000_000
LONG_RUN_STEPS = 600_000

_LABELS = {"battery_tuned": "corrected battery"}


def live_floors() -> list[dict[str, Any]]:
    """The floors the paper trained PPO on, with the paper's step budgets."""
    return [
        {
            "scenario": name,
            "label": _LABELS.get(name, name.replace("_", " ")),
            "paper_timesteps": steps,
            "long_run": steps > LONG_RUN_STEPS,
        }
        for name, (_tag, steps) in TRAINED_SCENARIOS.items()
    ]


def build_live_config(scenario: str, timesteps: int | None) -> tuple[PPOConfig, bool]:
    """The paper's PPO config for ``scenario``, and whether this run differs from it."""
    if scenario not in TRAINED_SCENARIOS:
        raise ServiceError(f"unknown live training floor {scenario!r}")
    paper_steps = TRAINED_SCENARIOS[scenario][1]
    steps = paper_steps if timesteps is None else timesteps
    if not 1 <= steps <= MAX_LIVE_TIMESTEPS:
        raise InvalidInputError(f"timesteps must be between 1 and {MAX_LIVE_TIMESTEPS}")
    config = replace(PPOConfig(), scenario=scenario, total_timesteps=steps, init_from=None)
    return config, steps != paper_steps
