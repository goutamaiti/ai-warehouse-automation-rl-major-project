"""Live PPO training that the dashboard can watch while it happens.

Nothing here is recorded in advance. A run trains a fresh PPO policy with the
same settings as the paper's study for that floor. While it trains, the page
can read, from this run only:

* the *live frame*: where each of the parallel training robots is right now,
  the path of its current attempt and the paths of its last few attempts,
  refreshed about ten times a second from the training loop itself;
* the *curve*: one point per finished training episode (Monitor stats).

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

from .simulation_service import REPO_ROOT, InvalidInputError, ServiceError, load_scenario_config

LIVE_DIR = Path(os.getenv("WAREHOUSE_LIVE_DIR", REPO_ROOT / "data" / "live"))
PAST_TRAILS = 5
FRAME_INTERVAL_S = 0.1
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


# --- the run -----------------------------------------------------------------

import json  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
from collections import deque  # noqa: E402
from dataclasses import asdict  # noqa: E402

from environment import make_env  # noqa: E402


def _pos(sim) -> list[int]:
    return [int(v) for v in sim.robot.position]


class LiveTrainingRun:
    """One real PPO training run in a background thread, observable while it runs."""

    def __init__(self, scenario: str, timesteps: int | None, live_dir: Path = LIVE_DIR) -> None:
        self.config, self.differs_from_paper = build_live_config(scenario, timesteps)
        self.scenario = scenario
        self.run_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        self.out_dir = Path(live_dir) / self.run_id
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._state = "running"
        self._error: str | None = None
        self._done = 0
        self._started = 0.0
        self._ended: float | None = None
        self._curve: list[dict[str, Any]] = []
        self._frame: dict[str, Any] | None = None

    # -- control --------------------------------------------------------------
    def start(self) -> None:
        self._started = time.time()
        self._thread = threading.Thread(target=self._main, name=f"live-{self.run_id}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def join(self, timeout: float | None = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout)

    # -- views ----------------------------------------------------------------
    def status(self) -> dict[str, Any]:
        with self._lock:
            end = self._ended or time.time()
            elapsed = max(end - self._started, 0.0) if self._started else 0.0
            return {
                "run_id": self.run_id,
                "scenario": self.scenario,
                "state": self._state,
                "error": self._error,
                "timesteps_done": self._done,
                "timesteps_total": self.config.total_timesteps,
                "elapsed_s": round(elapsed, 1),
                "steps_per_s": round(self._done / elapsed, 1) if elapsed > 0 else 0.0,
                "differs_from_paper": self.differs_from_paper,
                "long_run": self.config.total_timesteps > LONG_RUN_STEPS,
                "n_robots": self.config.n_envs,
                "past_trails": PAST_TRAILS,
                "config": {k: (list(v) if isinstance(v, tuple) else v) for k, v in asdict(self.config).items()},
            }

    def curve(self, since: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._curve[since:])

    def frame(self) -> dict[str, Any] | None:
        """Latest live picture of every training robot (None before training starts)."""
        with self._lock:
            return self._frame

    # -- training thread ------------------------------------------------------
    def _main(self) -> None:
        try:
            self._train()
            state = "stopped" if self._stop.is_set() else "finished"
            with self._lock:
                self._state = state
        except Exception as exc:  # noqa: BLE001 - reported to the page, not hidden
            with self._lock:
                self._state = "failed"
                self._error = f"{type(exc).__name__}: {exc}"
        finally:
            with self._lock:
                self._ended = time.time()
            self._write_history()

    def _train(self) -> None:
        from stable_baselines3 import PPO
        from stable_baselines3.common.callbacks import BaseCallback
        from stable_baselines3.common.env_util import make_vec_env
        from stable_baselines3.common.vec_env import DummyVecEnv

        cfg = self.config
        self.out_dir.mkdir(parents=True, exist_ok=True)
        scenario = self.scenario
        train_env = make_vec_env(
            lambda: make_env(load_scenario_config(scenario)),
            n_envs=cfg.n_envs,
            seed=cfg.seed,
            vec_env_cls=DummyVecEnv,
            monitor_dir=str(self.out_dir / "monitor"),
        )
        model = PPO(
            "MlpPolicy",
            train_env,
            learning_rate=cfg.learning_rate,
            n_steps=cfg.n_steps,
            batch_size=cfg.batch_size,
            n_epochs=cfg.n_epochs,
            gamma=cfg.gamma,
            gae_lambda=cfg.gae_lambda,
            clip_range=cfg.clip_range,
            ent_coef=cfg.ent_coef,
            vf_coef=cfg.vf_coef,
            max_grad_norm=cfg.max_grad_norm,
            policy_kwargs=cfg.policy_kwargs(),
            seed=cfg.seed,
            tensorboard_log=None,
            verbose=0,
        )
        run = self

        class LiveCallback(BaseCallback):
            """Follows every training robot; publishes a frame about 10 times a second."""

            def _sims(self):
                return [env.unwrapped.sim for env in self.training_env.envs]

            def _on_training_start(self) -> None:
                sims = self._sims()
                self.paths = [[_pos(sim)] for sim in sims]
                self.past = [deque(maxlen=PAST_TRAILS) for _ in sims]
                self.episodes = [0 for _ in sims]
                self.last_publish = 0.0
                self._publish(0)

            def _publish(self, t: int) -> None:
                robots = []
                for i, sim in enumerate(self._sims()):
                    robots.append(
                        {
                            "layout": sim.layout.to_dict(),
                            "frame": sim.snapshot([]),
                            "path": list(self.paths[i]),
                            # oldest first; the page draws older ones fainter
                            "past": [list(p) for p in self.past[i]],
                            "episodes": self.episodes[i],
                        }
                    )
                with run._lock:
                    run._frame = {"timestep": int(t), "robots": robots}
                self.last_publish = time.monotonic()

            def _on_step(self) -> bool:
                t = self.num_timesteps
                infos, dones = self.locals["infos"], self.locals["dones"]
                sims = self._sims()
                for i, sim in enumerate(sims):
                    if dones[i]:
                        # The vec env has already reset this robot: its finished
                        # path becomes history and a new path starts here.
                        self.past[i].append(self.paths[i])
                        self.paths[i] = [_pos(sim)]
                        self.episodes[i] += 1
                    else:
                        p = _pos(sim)
                        if p != self.paths[i][-1]:
                            self.paths[i].append(p)
                with run._lock:
                    run._done = t
                    for info in infos:
                        ep = info.get("episode")
                        if ep:
                            run._curve.append(
                                {"index": len(run._curve), "timestep": t, "reward": float(ep["r"]), "length": int(ep["l"])}
                            )
                if time.monotonic() - self.last_publish >= FRAME_INTERVAL_S:
                    self._publish(t)
                return not run._stop.is_set()

        failed = False
        try:
            model.learn(total_timesteps=cfg.total_timesteps, callback=LiveCallback())
        except BaseException:
            failed = True
            raise
        finally:
            # A failure while saving must not hide the error that ended training.
            try:
                model.save(str(self.out_dir / "model.zip"))
            except Exception:
                if not failed:
                    raise
            finally:
                train_env.close()

    def _write_history(self) -> None:
        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            history = {"status": self.status(), "curve": self.curve()}
            (self.out_dir / "history.json").write_text(json.dumps(history, indent=1), encoding="utf-8")
        except OSError:
            pass
