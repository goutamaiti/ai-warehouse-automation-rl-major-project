"""Train the shared fleet policy.

    python -m rl_agent.marl.train --arm mappo --seed 0 --steps 10000000
    python -m rl_agent.marl.train --arm ippo --seed 0 --steps 2000000 --tag gate1

``steps`` counts robot-steps. Each run stays on one CPU thread, because the PPO
update dominates and independent seeds are a better use of the cores than one run.
Models land in rl_agent/models/marl_runs/ and logs in data/logs/, both git-ignored.
"""

from __future__ import annotations

import argparse
import csv
import json
import platform
import subprocess
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import stable_baselines3
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback, CheckpointCallback

from .floor import RewardWeights
from .observation import LOCAL_SIZE
from .policy import SplitPolicy
from .vec_env import FLOOR_MIX, SMALL_ONLY, FleetVecEnv

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "rl_agent" / "models" / "marl_runs"
LOGS = ROOT / "data" / "logs"

#: Seeds set aside for tuning and testing. A training run may not use them.
RESERVED_SEEDS = frozenset([*range(5), *range(1000, 1010), *range(2000, 2010), *range(3000, 3030)])
#: Training seeds. Their episodes come from a separate range well above any of these.
TRAINING_SEEDS = (100, 101, 102, 103, 104)

N_STEPS = 256
BATCH_SIZE = 4096
N_EPOCHS = 5
CHECKPOINT_EVERY = 1_000_000


class TrainingLog(BaseCallback):
    """One CSV row per update, so a run can be judged while it trains."""

    def __init__(self, path: Path, env: FleetVecEnv) -> None:
        super().__init__()
        self.path = path
        self.fleet = env
        self.start = time.time()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.file = path.open("w", newline="", encoding="utf-8")
        self.writer = None

    def _on_step(self) -> bool:
        return True

    def _on_rollout_end(self) -> None:
        stats = self.fleet.collect_stats()
        row = {
            "robot_steps": self.num_timesteps,
            "seconds": round(time.time() - self.start, 1),
            "entropy_loss": self.logger.name_to_value.get("train/entropy_loss", ""),
            "explained_variance": self.logger.name_to_value.get("train/explained_variance", ""),
        }
        for size, counts in stats.items():
            ticks = max(counts["robot_ticks"], 1)
            row[f"{size}_deliveries_per_1k"] = round(1000 * counts["deliveries"] / ticks, 2)
            row[f"{size}_refused_share"] = round(counts["refused"] / ticks, 4)
            row[f"{size}_jam_ends"] = counts["jam_ends"]
            row[f"{size}_deaths"] = counts["deaths"]
            row[f"{size}_wrong_way"] = counts["wrong_way"]
            row[f"{size}_on_goal_share"] = round(counts["on_goal"] / ticks, 3)
        if self.writer is None:
            self.writer = csv.DictWriter(self.file, fieldnames=list(row))
            self.writer.writeheader()
        self.writer.writerow(row)
        self.file.flush()


def git_hash() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def train(
    arm: str,
    seed: int,
    steps: int,
    tag: str | None = None,
    small_only: bool = False,
    masked: tuple[str, ...] = (),
    weights: RewardWeights = RewardWeights(),
) -> Path:
    if seed in RESERVED_SEEDS:
        raise SystemExit(f"seed {seed} is reserved for tuning or testing")
    if arm not in ("ippo", "mappo"):
        raise SystemExit(f"unknown arm {arm!r}")
    torch.set_num_threads(1)

    tag = tag or f"{arm}_s{seed}"
    folder = RUNS / tag
    folder.mkdir(parents=True, exist_ok=True)
    env = FleetVecEnv(
        mix=SMALL_ONLY if small_only else FLOOR_MIX,
        seed=seed,
        blank_global=arm == "ippo",
        weights=weights,
        masked=masked,
    )
    rollout = env.num_envs * N_STEPS
    model = PPO(
        SplitPolicy,
        env,
        n_steps=N_STEPS,
        batch_size=BATCH_SIZE,
        n_epochs=N_EPOCHS,
        learning_rate=3e-4,
        gamma=0.99,
        gae_lambda=0.95,
        clip_range=0.2,
        ent_coef=0.01,
        vf_coef=0.5,
        max_grad_norm=0.5,
        seed=seed,
        device="cpu",
        verbose=0,
        policy_kwargs={
            "local_size": LOCAL_SIZE,
            "net_arch": {"pi": [128, 128], "vf": [256, 256]},
        },
    )
    checkpoints = CheckpointCallback(
        save_freq=max(CHECKPOINT_EVERY // env.num_envs, 1),
        save_path=str(folder / "checkpoints"),
        name_prefix="step",
    )
    log = TrainingLog(LOGS / f"marl_{tag}.csv", env)
    commit = git_hash()
    began = time.time()
    model.learn(total_timesteps=steps, callback=[checkpoints, log], progress_bar=False)
    seconds = time.time() - began
    model.save(folder / "final.zip")
    (folder / "run.json").write_text(
        json.dumps(
            {
                "arm": arm,
                "seed": seed,
                "robot_steps": int(model.num_timesteps),
                "seconds": round(seconds, 1),
                "robot_steps_per_second": round(model.num_timesteps / seconds),
                "rollout_size": rollout,
                "mix": [list(row) for row in (SMALL_ONLY if small_only else FLOOR_MIX)],
                "masked": list(masked),
                "weights": weights.to_dict(),
                "git": commit,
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
    print(f"{tag}: {model.num_timesteps} robot-steps in {seconds:.0f}s", flush=True)
    return folder / "final.zip"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=("ippo", "mappo"), required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--steps", type=int, default=10_000_000)
    parser.add_argument("--tag")
    parser.add_argument("--small-only", action="store_true")
    parser.add_argument("--mask", action="append", default=[], choices=("arrows", "sign", "facing"))
    parser.add_argument("--no-team-share", action="store_true")
    parser.add_argument("--no-traffic-costs", action="store_true")
    args = parser.parse_args()

    weights = RewardWeights()
    if args.no_team_share:
        weights = replace(weights, team_share=0.0)
    if args.no_traffic_costs:
        weights = replace(weights, refused=0.0, blocking=0.0)
    train(
        args.arm,
        args.seed,
        args.steps,
        tag=args.tag,
        small_only=args.small_only,
        masked=tuple(args.mask),
        weights=weights,
    )


if __name__ == "__main__":
    main()
