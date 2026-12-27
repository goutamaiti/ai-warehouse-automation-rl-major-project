"""Scenario files and trained models, found by name."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from simulation.config import ScenarioConfig, load_scenario

#: Repository root (backend/services/scenarios.py -> repo root).
REPO_ROOT = Path(__file__).resolve().parents[2]

CONFIGS_DIR = Path(os.getenv("WAREHOUSE_CONFIGS_DIR", REPO_ROOT / "configs"))
MODELS_DIR = Path(os.getenv("WAREHOUSE_MODELS_DIR", REPO_ROOT / "rl_agent" / "models"))


class ServiceError(Exception):
    """Raised for conditions the API turns into a 4xx response."""


def scenario_files() -> list[Path]:
    """Every rules file a floor can run, ``fleet/`` being the live floor's own."""
    return [
        path
        for folder in (CONFIGS_DIR, CONFIGS_DIR / "scenarios", CONFIGS_DIR / "fleet")
        for path in sorted(folder.glob("*.yaml"))
    ]


@lru_cache(maxsize=32)
def load_scenario_config(name: str) -> ScenarioConfig:
    """Load a scenario by name, cached because layouts are deterministic."""
    for path in scenario_files():
        if path.stem == name:
            return load_scenario(path)
    raise ServiceError(f"unknown scenario {name!r}")
