"""Train a DQN policy on the same environment PPO uses, to validate the RL setup.

    python -m rl_agent.train_dqn --seed 0
    python -m rl_agent.train_dqn --seed 1 --timesteps 300000

DQN learns a value for each of the five actions and acts greedily on it, where
PPO learns the action probabilities directly. Both see the same 37-number
observation and earn the same reward, so a DQN that also learns the task shows
the environment and reward are learnable, not tuned to PPO.

The budget matches ``ppo_default`` (300,000 steps on ``default``). The settings
below are Stable-Baselines3 DQN defaults except where noted, and no search was
run over them.
"""

from __future__ import annotations

import argparse
import json
import platform
import time
from pathlib import Path

import numpy as np
import stable_baselines3
import torch
from stable_baselines3 import DQN
from stable_baselines3.common.callbacks import EvalCallback
from stable_baselines3.common.monitor import Monitor

from environment import make_env

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "rl_agent" / "models"
LOGS = ROOT / "data" / "logs"

SETTINGS = {
    "learning_rate": 1e-4,
    #: Smaller than the default million: 300,000 steps would never fill it.
    "buffer_size": 100_000,
    #: Random moves first, so the first updates are not all from one corner.
    "learning_starts": 5_000,
    "batch_size": 64,
    "gamma": 0.99,
    "train_freq": 4,
    "gradient_steps": 1,
    "target_update_interval": 2_000,
    #: Explore for the first 30% of training rather than the default 10%: the
    #: floor has long corridors and a robot must find a pickup to learn anything.
    "exploration_fraction": 0.3,
    "exploration_final_eps": 0.05,
}


def train(scenario: str, seed: int, timesteps: int) -> Path:
    torch.set_num_threads(1)
    tag = f"dqn_{scenario}_s{seed}"
    log_dir = LOGS / tag
    log_dir.mkdir(parents=True, exist_ok=True)
    env = Monitor(make_env(scenario, configs_dir=str(ROOT / "configs")), filename=str(log_dir / "monitor"))
    eval_env = Monitor(make_env(scenario, configs_dir=str(ROOT / "configs")))
    model = DQN(
        "MlpPolicy",
        env,
        policy_kwargs={"net_arch": [128, 128]},
        seed=seed,
        device="cpu",
        verbose=0,
        **SETTINGS,
    )
    callback = EvalCallback(
        eval_env,
        best_model_save_path=str(MODELS / f"{tag}_best"),
        log_path=str(log_dir / "eval"),
        eval_freq=25_000,
        n_eval_episodes=20,
        deterministic=True,
    )
    began = time.time()
    model.learn(total_timesteps=timesteps, callback=callback)
    seconds = time.time() - began
    path = MODELS / f"{tag}.zip"
    model.save(path)
    (log_dir / "run_metadata.json").write_text(
        json.dumps(
            {
                "tag": tag,
                "scenario": scenario,
                "seed": seed,
                "timesteps": timesteps,
                "seconds": round(seconds, 1),
                "settings": SETTINGS,
                "net_arch": [128, 128],
                "python": platform.python_version(),
                "torch": torch.__version__,
                "stable_baselines3": stable_baselines3.__version__,
                "numpy": np.__version__,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"{tag}: {timesteps} steps in {seconds:.0f}s -> {path}", flush=True)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", default="default")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--timesteps", type=int, default=300_000)
    args = parser.parse_args()
    train(args.scenario, args.seed, args.timesteps)


if __name__ == "__main__":
    main()
