# Live Training View Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A "Train live" dashboard page that starts real PPO training in the backend. It shows two things while training runs:
- fixed-seed snapshot episodes of the current policy;
- raw exploration clips, alongside live curves.

**Architecture:**
- **Training.** `backend/services/live_training.py` owns one `LiveTrainingRun`. The run calls SB3 `PPO.learn` in a background thread with a `LiveCallback`.
- **What the callback records:**
  - every `snapshot_every` steps, a deterministic replay on seed 1000;
  - one `(timestep, reward, length)` point per finished training episode, taken from Monitor `info["episode"]`;
  - short clips captured from training env 0.
- **API.** A flag-gated router `/api/live` exposes the run. The React page polls it about once a second.

**Tech Stack:** FastAPI, Stable-Baselines3 PPO, gymnasium, pytest + FastAPI TestClient, React + Vite.

**Spec:** `docs/superpowers/specs/2026-12-02-live-training-design.md`. Read the "Decisions after the builder check" section; it overrides earlier lines.

## Global Constraints

- **No fabricated data.** Every frame and number comes from the current run. There is no demo or replay mode, no committed model used for a snapshot, and no server-side smoothing.
- **Write only under `data/live/<run-id>/`.** Add `data/live/` to `.gitignore`. Never write to `rl_agent/models/`, `data/results/`, `data/episodes/` or `data/logs/`.
- **Logging and saving.** No CheckpointCallback, no EvalCallback, no tensorboard. Load no model from disk (no `init_from`).
- **Floors are the keys of `scripts/run_experiments.py` `TRAINED_SCENARIOS`, with the same step budgets.** Import that dict; do not copy it.
  - `default`, `simple_static`, `complex_static`, `dynamic_obstacles` and `battery_constrained` keep their names.
  - `battery_tuned` is labelled "corrected battery".
- **PPO hyper-parameters are `PPOConfig()` defaults** (`n_envs=8`, `seed=0`, ...), with `scenario` and `total_timesteps` set.
- **Snapshot seed is `1000`.** Label: "Same task as test episode 1 in the paper (seed 1000)". Actions are deterministic.
- **`differs_from_paper`** is true if and only if `total_timesteps != TRAINED_SCENARIOS[scenario][1]`.
- **Long-run warning.** Show it when `total_timesteps > 600_000`: "Takes hours; lost if the backend restarts".
- **Router flag.** The `/api/live` router is registered only when the env var `WAREHOUSE_LIVE_TRAINING == "1"`.
- **Requests through the tunnel are refused.** Any request to `POST /api/live/start` or `/stop` carrying a `cf-connecting-ip`, `x-forwarded-for` or `forwarded` header gets a 403.
- **One run at a time.** A second start while running returns 409.
- **Leave alone:** `rl_agent/train.py` and `scripts/publish_cloudflare.ps1` are not modified.
- **Before any manual test, check `git status`.** Committed models and results must be byte-identical after a run.

## Review Focus

- Pressing Start twice quickly → exactly one run, and the second request gets 409. Test in Task 3: `test_second_start_conflicts`.
- Stop pressed in the middle of a snapshot episode → the run ends as `stopped` within about one snapshot, and the thread does not hang. Test in Task 2: `test_stop_ends_run`.
- An unknown scenario or nonsensical timesteps (0, negative, over 5,000,000) → 422 or 404, and no thread is started. Test in Task 3: `test_bad_start_requests_rejected`.
- Training crashes, for example an env error → status `failed` with the message, and a new run can start. Test in Task 2: `test_failure_is_reported`.
- The page is opened after a run finished → the full history of that run is still served until the next start. Test in Task 3: `test_history_survives_finish`.

---

### Task 1: Live run settings

**Files:**
- Create: `backend/services/live_training.py` (settings part only)
- Modify: `.gitignore` (add `data/live/`)
- Test: `tests/test_live_training.py`

**Interfaces:**
- Produces:
  - `LIVE_DIR: Path` = `REPO_ROOT / "data" / "live"`, overridable by the env var `WAREHOUSE_LIVE_DIR`.
  - `SNAPSHOT_SEED = 1000`
  - `MAX_LIVE_TIMESTEPS = 5_000_000`
  - `LONG_RUN_STEPS = 600_000`
  - `live_floors() -> list[dict]`. Each entry has keys `scenario`, `label`, `paper_timesteps`, `long_run: bool`.
  - `build_live_config(scenario: str, timesteps: int | None) -> tuple[PPOConfig, bool]`. It returns the config and `differs_from_paper`. It raises `ServiceError` for an unknown scenario, and `InvalidInputError` when timesteps are outside `1..MAX_LIVE_TIMESTEPS`. Both errors come from `backend/services/simulation_service.py`.

- [ ] **Step 1: Write failing tests**

```python
def test_floors_are_the_paper_floors():
    names = [f["scenario"] for f in live_floors()]
    assert names == list(TRAINED_SCENARIOS)
    tuned = next(f for f in live_floors() if f["scenario"] == "battery_tuned")
    assert tuned["label"] == "corrected battery" and tuned["paper_timesteps"] == 2_000_000 and tuned["long_run"]

def test_default_config_matches_paper():
    cfg, differs = build_live_config("default", None)
    assert cfg.total_timesteps == 300_000 and cfg.seed == 0 and cfg.n_envs == 8 and not differs
    assert cfg.init_from in (None, "")

def test_changed_steps_flag_differs():
    _, differs = build_live_config("default", 20_000)
    assert differs

def test_bad_inputs_rejected():
    with pytest.raises(ServiceError): build_live_config("nope", None)
    with pytest.raises(InvalidInputError): build_live_config("default", 0)
    with pytest.raises(InvalidInputError): build_live_config("default", 5_000_001)
```

- [ ] **Step 2:** Run `python -m pytest tests/test_live_training.py -q`. Expected: FAIL, import error.
- [ ] **Step 3:** Implement the settings in `backend/services/live_training.py`. Import `TRAINED_SCENARIOS` from `scripts.run_experiments`. If that import has side effects or argparse at import time, guard the import, but do not duplicate the dict. Add `data/live/` to `.gitignore`.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: live training floor and config resolution`.

### Task 2: The run and its callback

**Files:**
- Modify: `backend/services/live_training.py`
- Test: `tests/test_live_training.py`

**Interfaces:**
- Consumes: Task 1's `build_live_config`, `SNAPSHOT_SEED`, `LIVE_DIR`. Also:
  - `environment.make_env(scenario)`;
  - `analytics.runner.run_episode(env, policy, seed, record=True)`, which returns `(metrics, recorder)`, and `recorder.to_dict()`;
  - `rl_agent.evaluate.PPOPolicy(model, deterministic=True)`;
  - `simulation.renderer.EpisodeRecorder.for_simulation(sim, name, seed)`, `.capture(sim, events=..., reward=...)`, `.finalise(sim, extra=...)`, `.to_dict()`.
- Produces:
  - **`class LiveTrainingRun`:**
    - `__init__(scenario: str, timesteps: int | None, snapshot_every: int | None = None, clip_frames: int = 60, live_dir: Path = LIVE_DIR)`
    - `.start() -> None`, which starts the daemon thread
    - `.stop() -> None`
    - `.join(timeout: float | None = None) -> None`
    - `.status() -> dict` with keys `run_id`, `scenario`, `state` (`"running" | "finished" | "stopped" | "failed"`), `error`, `timesteps_done`, `timesteps_total`, `elapsed_s`, `steps_per_s`, `differs_from_paper`, `long_run`, `snapshot_seed`, `config` (dict of the PPOConfig fields)
    - `.snapshots(since: int = 0) -> list[dict]`. Each item: `index`, `timestep`, `success: bool`, `steps`, `reward`, `collisions`, `replay` (the `recorder.to_dict()`).
    - `.curve(since: int = 0) -> list[dict]`. Each item: `index`, `timestep`, `reward`, `length`.
    - `.latest_clip() -> dict | None`, with keys `timestep` and `replay`.
  - Default `snapshot_every` is `max(total // 20, n_envs * n_steps)`, giving about 20 snapshots.
  - Also take one snapshot at timestep 0, before learning, so the untrained policy is visible.

- [ ] **Step 1: Write failing tests** (tiny runs, `timesteps=8_192`, `snapshot_every=4_096`, `live_dir=tmp_path`)

```python
def test_tiny_run_produces_real_history(tmp_path):
    run = LiveTrainingRun("default", 8_192, snapshot_every=4_096, live_dir=tmp_path)
    run.start(); run.join(timeout=300)
    st = run.status()
    assert st["state"] == "finished" and st["timesteps_done"] >= 8_192
    snaps = run.snapshots()
    assert snaps[0]["timestep"] == 0 and len(snaps) >= 3
    assert all(s["replay"]["seed"] == 1000 for s in snaps)
    assert [s["timestep"] for s in snaps] == sorted(s["timestep"] for s in snaps)
    assert run.curve() and run.latest_clip()["replay"]["frames"]
    assert (tmp_path / st["run_id"] / "model.zip").exists()
    assert (tmp_path / st["run_id"] / "history.json").exists()

def test_committed_artifacts_untouched(tmp_path):
    before = {p: p.read_bytes() for p in Path("rl_agent/models").glob("*.zip")}
    run = LiveTrainingRun("default", 4_096, snapshot_every=4_096, live_dir=tmp_path); run.start(); run.join(300)
    assert {p: p.read_bytes() for p in Path("rl_agent/models").glob("*.zip")} == before

def test_stop_ends_run(tmp_path):
    run = LiveTrainingRun("default", 300_000, live_dir=tmp_path); run.start()
    wait_until(lambda: run.status()["timesteps_done"] > 0, 120); run.stop(); run.join(60)
    assert run.status()["state"] == "stopped"

def test_failure_is_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(live_training, "make_env", boom)  # boom raises RuntimeError("env broke")
    run = LiveTrainingRun("default", 4_096, live_dir=tmp_path); run.start(); run.join(60)
    assert run.status()["state"] == "failed" and "env broke" in run.status()["error"]
```

- [ ] **Step 2:** Run `python -m pytest tests/test_live_training.py -q`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement. Decisions:
  - The env comes from `make_vec_env(partial(make_env, scenario), n_envs, seed, DummyVecEnv, monitor_dir=<run>/monitor)`.
  - PPO is built with the same kwargs as in `rl_agent/train.py`, except `tensorboard_log=None` and `verbose=0`.
  - Stop works by returning `False` from `_on_step` once a stop flag is set. The snapshot episode runs on its own fresh `make_env` and never touches the training env.
  - Curve points come from `self.locals["infos"][i]["episode"]` (`r`, `l`).
  - **Clip:** when no clip is recording and `num_timesteps` has crossed the next clip mark (once per rollout, `n_envs*n_steps`), start an `EpisodeRecorder` on `self.training_env.envs[0].unwrapped.sim`. Capture each step from env 0 using `infos[0]["events"]` and `rewards[0]`. Finalise after `clip_frames` frames or when `dones[0]` is set, then keep it as `latest_clip`.
  - Guard lists with a `threading.Lock`.
  - When finished, write `model.zip` and `history.json` (status plus curve plus snapshot metrics without replays) under `live_dir/run_id`.
  - Catch exceptions in the thread, then set state `failed` and record the error.
- [ ] **Step 4:** Run the tests. Expected: PASS. Also measure steps/sec for a 50k `default` run with clips on and off, and note both numbers in the commit message. If clips cost more than 10%, lower the clip frequency.
- [ ] **Step 5:** Commit: `feat: live training run with snapshots, curve and exploration clips`.

### Task 3: API router

**Files:**
- Create: `backend/api/live.py`
- Modify: `backend/main.py` (register the router only under the flag)
- Test: `tests/test_live_api.py`

**Interfaces:**
- Consumes: Task 2's `LiveTrainingRun`, and Task 1's `live_floors` and `build_live_config`.
- Produces: routes under `/api/live`:
  - `GET /floors` returns `live_floors()`.
  - `POST /start` with body `{scenario: str, timesteps: int | None}` returns `status()`.
  - `POST /stop` returns `status()`.
  - `GET /status` returns `status()`, or `{"state": "idle"}` when no run exists yet.
  - `GET /snapshots?since=k`
  - `GET /curve?since=k`
  - `GET /exploration/latest`

  The module-level current run is replaced only by a new successful start. Tests inject a factory through `app.dependency_overrides` or a module attribute `RUN_FACTORY`, so API tests use tiny runs.

- [ ] **Step 1: Write failing tests**
  - `test_router_absent_without_flag`: `create_app()` without the env var, then `GET /api/live/status` returns 404.
  - `test_second_start_conflicts`: with the flag set, start, then start again returns 409.
  - `test_bad_start_requests_rejected`:
    - `{"scenario": "nope"}` returns 404;
    - `{"scenario": "default", "timesteps": 0}` returns 422;
    - in both cases `GET /status` is still idle.
  - `test_tunnel_requests_refused`: `POST /start` with header `cf-connecting-ip: 1.2.3.4` returns 403. Do the same for `x-forwarded-for`, and for `POST /stop`.
  - `test_history_survives_finish`: run a tiny run to the end, then `/snapshots` and `/curve` are non-empty and `/status` state is `finished`.
- [ ] **Step 2:** Run `python -m pytest tests/test_live_api.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement `backend/api/live.py` and register it in `create_app()` only when `os.getenv("WAREHOUSE_LIVE_TRAINING") == "1"`. Map `ServiceError` to 404 and `InvalidInputError` to 422, as `routes._handle` does.
- [ ] **Step 4:** Run `python -m pytest tests -q`. Expected: the full suite passes.
- [ ] **Step 5:** Commit: `feat: flag-gated /api/live router`.

### Task 4: "Train live" page

**Files:**
- Create: `frontend/src/components/LiveTrainingPage.jsx`
- Create: `frontend/src/lib/live.js` (fetch helpers using `API_BASE` from `lib/api.js`)
- Modify: `frontend/src/App.jsx` (nav item `train`, label "Train live", shown only when `GET /api/live/status` answers 200)
- Modify: `frontend/src/styles.css` as needed

**Interfaces:**
- Consumes: Task 3's routes. It reuses `WarehouseCanvas` and `PlaybackControls` to play a `replay` dict exactly as the existing episode pages do, and reuses the SVG chart approach from `TrainingCurves.jsx`.

- [ ] **Step 1: Build the page.**
  - **Controls:**
    - floor picker from `/floors`;
    - steps input, prefilled with `paper_timesteps`;
    - a read-only config table from `status.config`;
    - Start and Stop buttons.
  - **Badges:**
    - "differs from the paper's run" when the steps differ;
    - "Takes hours; lost if the backend restarts" when the run is longer than 600k steps.
  - **Main canvas:**
    - plays the latest snapshot by default;
    - a slider selects any snapshot;
    - label: `Policy at training step {timestep} · Same task as test episode 1 in the paper (seed 1000) · deterministic`.
  - **Toggle "Raw exploration":** plays `/exploration/latest`, labelled `What the learner is doing in training at step {timestep}, random exploration included`.
  - **Charts:**
    - Training-episode reward against timestep. Raw points are always drawn. An optional rolling mean is labelled "rolling mean of last 20".
    - Snapshot steps against timestep, with failed snapshots marked.
  - **Status line:** `{done}/{total} steps · {elapsed} · {steps/s} steps/s · {state}`.
  - **Judges' caption** (verbatim): "Training is running on this computer right now. Every few thousand steps we take the robot's current brain and give it the same test task, so you can see it improve. Nothing here is recorded in advance."
  - **Polling:** `/status` every 1 s. Fetch `/snapshots?since`, `/curve?since` and `/exploration/latest` incrementally. Stop polling once the state is not `running`, after a final fetch.
- [ ] **Step 2: Verify in the browser.**
  - Start the backend with `WAREHOUSE_LIVE_TRAINING=1` (no `--reload`) and the dashboard through `.claude/launch.json`.
  - Start `default` at 20,000 steps and confirm that the snapshots appear, the slider works, the exploration toggle plays a clip, the curves grow and Stop works.
  - Take a screenshot.
  - Then run `git status` and confirm that only source files changed and that `data/live/` is ignored.
- [ ] **Step 3:** Run `npm run build --prefix frontend`. Expected: it succeeds. Also run `python -m pytest tests -q`, which must pass.
- [ ] **Step 4:** Commit: `feat: Train live dashboard page`.

### Task 5: Docs and launch entry

**Files:**
- Modify: `docs/deployment.md`. Add a "Live training (local only)" section: how to start with the flag, a note that there is no `--reload`, and the tunnel refusal.
- Modify: `.claude/launch.json`. Add a `backend-live` entry that runs uvicorn with `WAREHOUSE_LIVE_TRAINING=1` set through `env`, on port 8000.
- Modify: `docs/CHANGELOG.md`. Add a row, per the project's push rule.

- [ ] **Step 1:** Write the docs and the launch entry. Run `python -m pytest tests -q`; it must PASS.
- [ ] **Step 2:** Commit: `docs: live training usage`.
