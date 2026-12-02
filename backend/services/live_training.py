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

from .simulation_service import REPO_ROOT, InvalidInputError, ServiceError, load_scenario_config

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


# --- the run -----------------------------------------------------------------

import json  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
from dataclasses import asdict  # noqa: E402

from analytics.runner import run_episode  # noqa: E402
from environment import make_env  # noqa: E402
from simulation.renderer import EpisodeRecorder  # noqa: E402

CLIP_CONTROLLER = "ppo (training, exploring)"


class LiveTrainingRun:
    """One real PPO training run in a background thread, observable while it runs."""

    def __init__(
        self,
        scenario: str,
        timesteps: int | None,
        snapshot_every: int | None = None,
        clip_frames: int = 60,
        live_dir: Path = LIVE_DIR,
    ) -> None:
        self.config, self.differs_from_paper = build_live_config(scenario, timesteps)
        self.scenario = scenario
        rollout = self.config.n_envs * self.config.n_steps
        self.snapshot_every = snapshot_every or max(self.config.total_timesteps // 20, rollout)
        self.clip_every = rollout
        self.clip_frames = clip_frames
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
        self._snapshots: list[dict[str, Any]] = []
        self._curve: list[dict[str, Any]] = []
        self._clip: dict[str, Any] | None = None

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
                "snapshot_seed": SNAPSHOT_SEED,
                "snapshot_every": self.snapshot_every,
                "config": {k: (list(v) if isinstance(v, tuple) else v) for k, v in asdict(self.config).items()},
            }

    def snapshots(self, since: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._snapshots[since:])

    def curve(self, since: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._curve[since:])

    def latest_clip(self) -> dict[str, Any] | None:
        with self._lock:
            return self._clip

    # -- training thread ------------------------------------------------------
    def _snapshot(self, model, timestep: int) -> None:
        from rl_agent.evaluate import PPOPolicy

        if self._stop.is_set():
            return  # a stop should not wait for one more test episode
        env = make_env(load_scenario_config(self.scenario))
        metrics, recorder = run_episode(env, PPOPolicy(model, deterministic=True), seed=SNAPSHOT_SEED, record=True)
        m = metrics.to_dict() if hasattr(metrics, "to_dict") else asdict(metrics)
        with self._lock:
            self._snapshots.append(
                {
                    "index": len(self._snapshots),
                    "timestep": int(timestep),
                    "success": bool(m.get("success")),
                    "steps": m.get("steps"),
                    "reward": m.get("total_reward"),
                    "collisions": m.get("collisions"),
                    "replay": recorder.to_dict(),
                }
            )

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
            def __init__(self) -> None:
                super().__init__()
                self.next_snapshot = run.snapshot_every
                self.next_clip = 0
                self.clip: EpisodeRecorder | None = None
                self.clip_start = 0

            def _on_training_start(self) -> None:
                run._snapshot(self.model, 0)

            def _sim(self):
                return self.training_env.envs[0].unwrapped.sim

            def _end_clip(self) -> None:
                if self.clip is not None and self.clip.frames:
                    self.clip.summary = {"controller": CLIP_CONTROLLER, "from_timestep": self.clip_start}
                    with run._lock:
                        run._clip = {"timestep": self.clip_start, "replay": self.clip.to_dict()}
                self.clip = None

            def _on_step(self) -> bool:
                t = self.num_timesteps
                infos, dones, rewards = self.locals["infos"], self.locals["dones"], self.locals["rewards"]
                with run._lock:
                    run._done = t
                    for info in infos:
                        ep = info.get("episode")
                        if ep:
                            run._curve.append(
                                {"index": len(run._curve), "timestep": t, "reward": float(ep["r"]), "length": int(ep["l"])}
                            )
                # Exploration clip from training env 0. When env 0 finishes an
                # episode the vec env has already reset it, so that frame is
                # not captured: the clip ends on the last real state.
                if self.clip is not None:
                    if dones[0]:
                        self._end_clip()
                    else:
                        self.clip.capture(self._sim(), events=infos[0].get("events", []), reward=rewards[0])
                        if len(self.clip.frames) >= run.clip_frames:
                            self._end_clip()
                elif t >= self.next_clip and not dones[0]:
                    sim = self._sim()
                    self.clip = EpisodeRecorder.for_simulation(sim, CLIP_CONTROLLER, -1)
                    self.clip.capture(sim, events=["clip start"])
                    self.clip_start = t
                    self.next_clip = t + run.clip_every
                if t >= self.next_snapshot:
                    run._snapshot(self.model, t)
                    self.next_snapshot += run.snapshot_every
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
            history = {
                "status": self.status(),
                "curve": self.curve(),
                "snapshots": [{k: v for k, v in s.items() if k != "replay"} for s in self.snapshots()],
            }
            (self.out_dir / "history.json").write_text(json.dumps(history, indent=1), encoding="utf-8")
        except OSError:
            pass
