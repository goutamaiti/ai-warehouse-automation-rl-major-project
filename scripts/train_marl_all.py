"""Train every run the preregistration calls for, five at a time.

    python scripts/train_marl_all.py

Five seeds of IPPO, then five of MAPPO, 10M robot-steps each. One core is left free.
A run that already finished is skipped, so this can be restarted.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rl_agent.marl.train import RUNS, TRAINING_SEEDS  # noqa: E402

STEPS = 10_000_000


def main() -> None:
    for arm in ("ippo", "mappo"):
        batch = []
        for seed in TRAINING_SEEDS:
            if (RUNS / f"{arm}_s{seed}" / "run.json").exists():
                print(f"{arm}_s{seed} already trained", flush=True)
                continue
            log = (ROOT / "data" / "logs" / f"marl_{arm}_s{seed}.out").open("w", encoding="utf-8")
            batch.append(
                subprocess.Popen(
                    [sys.executable, "-m", "rl_agent.marl.train", "--arm", arm,
                     "--seed", str(seed), "--steps", str(STEPS)],
                    cwd=ROOT,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    env={**os.environ, "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"},
                )
            )
        codes = [process.wait() for process in batch]
        print(arm, "exit codes", codes, flush=True)
        if any(codes):
            raise SystemExit(f"{arm}: a training run failed")


if __name__ == "__main__":
    main()
