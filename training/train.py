"""Train the driving policy with PPO, and save it for the live floor.

    python -m training.train --seed 0 --steps 20000000
    python -m training.train --seed 0 --slow-share 0.5 --name driver_slow_seed0

Writes ``drivers/models/driver_seed<N>.npz`` (the policy's weights, which the
live floor runs without PyTorch) and ``data/training/seed<N>.json`` (the curve).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback

from training.world import TrainingWorld

ROOT = Path(__file__).resolve().parents[1]
HIDDEN = [256, 128]


class Curve(BaseCallback):
    """One row per rollout: what the robots managed, not only their reward."""

    def __init__(self, world: TrainingWorld) -> None:
        super().__init__()
        self.world = world
        self.rows: list[dict] = []
        self.started = time.time()

    def _on_step(self) -> bool:
        return True

    def _on_rollout_end(self) -> None:
        tally = self.world.take_tally()
        hours = self.model.n_steps * 0.2 / 3600 * self.world.num_envs
        row = {
            "steps": int(self.num_timesteps),
            "reward": round(float(self.model.rollout_buffer.rewards.mean()), 4),
            "deliveries_per_robot_hour": round(tally["deliveries"] / hours, 2),
            "touches_per_km": round(tally["touches_per_km"], 1),
            "stuck_per_robot_hour": round(tally["stuck"] / hours, 3),
            "speed": round(tally["km"] * 1000 / (hours * 3600), 3),
        }
        self.rows.append(row)
        if len(self.rows) % 10 == 0:
            print(f"{time.time() - self.started:6.0f}s", row, flush=True)


def save_policy(model: PPO, path: Path) -> None:
    """The layers that turn a view into a command, as plain arrays."""
    layers = [m for m in model.policy.mlp_extractor.policy_net if hasattr(m, "weight")]
    layers.append(model.policy.action_net)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path,
        **{f"w{i}": m.weight.detach().numpy() for i, m in enumerate(layers)},
        **{f"b{i}": m.bias.detach().numpy() for i, m in enumerate(layers)},
        spread=model.policy.log_std.detach().exp().numpy(),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--steps", type=int, default=20_000_000)
    parser.add_argument("--name", help="file name of the result; default driver_seed<N>")
    parser.add_argument("--slow-share", type=float, default=0.0,
                        help="share of the warehouses with a speed limit below 0.306 m/s")
    args = parser.parse_args()
    name = args.name or f"driver_seed{args.seed}"

    world = TrainingWorld(seed=args.seed, slow_share=args.slow_share)
    model = PPO(
        "MlpPolicy", world, seed=args.seed, device="cpu",
        n_steps=100, batch_size=9600, n_epochs=4, gamma=0.99, gae_lambda=0.95,
        learning_rate=lambda left: 3e-4 * max(left, 0.03), ent_coef=0.001, clip_range=0.2,
        policy_kwargs={"net_arch": HIDDEN, "activation_fn": torch.nn.ReLU, "log_std_init": -0.5},
    )
    curve = Curve(world)
    model.learn(args.steps, callback=curve)

    save_policy(model, ROOT / "drivers" / "models" / f"{name}.npz")
    out = ROOT / "data" / "training" / f"{name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"seed": args.seed, "steps": args.steps, "slow_share": args.slow_share, "curve": curve.rows}) + "\n")


if __name__ == "__main__":
    main()
