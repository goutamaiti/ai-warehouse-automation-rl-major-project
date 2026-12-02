# Live training view: design

## Intent

Let the user start real PPO training from the dashboard and watch the robot improve as it learns.
Two audiences:

- the user, watching while experimenting;
- project judges, who must be able to see that the model is really training.

The non-negotiable rule is **no fabricated results or data**. Every frame, curve point and number on the page comes from the run that is happening right now. Nothing is pre-recorded, smoothed into a nicer shape, interpolated, sped up by swapping in a committed model, or labelled as something it is not.

## Goals

- A "Train live" page: pick a floor, press Start, and real PPO training begins in the backend.
- **Snapshot view (main view).** Every N training steps, the current policy drives one test episode on a fixed seed (deterministic actions). That episode plays on the warehouse canvas, labelled with the real training step it came from. Because the seed is fixed, the same task gets solved better as training goes on.
- **Raw exploration view (optional, toggle).** Shows the moves the learner is actually making in its training rollouts, exploration noise included, sampled from the live training environment.
- **Live curves** next to the canvas:
  - mean training-episode reward and length, from SB3's Monitor;
  - snapshot success and steps;
  - each point plotted at its real timestep.
- A status line: steps done / total, elapsed time, steps per second, and whether training is running, finished, stopped or failed.
- A Stop button. After a run finishes or is stopped, the history of that run stays viewable until the next run starts.

## Non-goals

- Fleet / multi-agent (IPPO, MAPPO) live training. Single robot PPO only.
- DQN live training.
- Hyper-parameter controls beyond floor and total steps.
- Several runs at once, or several viewers controlling one run.
- Running this on the public Cloudflare site. It is local only; the live backend there is a tunnel to this machine and training must not be startable from the internet.

## Anti-goals (failure even if it "works")

- Any number or frame not produced by the current run. This includes:
  - a committed model standing in for a snapshot;
  - a demo or replay mode presented as live;
  - curve smoothing presented as raw values.
- Overwriting committed evidence. The project rule: committed models in `rl_agent/models/` and the committed `data/results` / `data/episodes` must never change because of a live run.
- Training slowed to a crawl by the view. The raw exploration view is sampled, not a per-step stream.
- A misleading label. If a run is reused, resumed, or uses a different config from the committed studies, the page says so.

## Constraints

- **Stack.**
  - Backend: FastAPI (`backend/main.py`, `backend/api/routes.py`, `backend/services/`).
  - Frontend: React + Vite (`frontend/src`, pages routed in `App.jsx`).
  - Training: Stable-Baselines3 PPO (`rl_agent/train.py`).
  - Environment: `environment.WarehouseEnv` via `make_env(scenario)`.
  - Episode replay: `analytics.runner.run_episode(env, policy, seed, record=True)`, which returns the frame format the existing `WarehouseCanvas` already plays.
- **Training must use the same PPO config the project's studies use** (`rl_agent/config.py` via `build_config`). The page shows that config. A live run must not silently differ from what the paper reports.
- **Live run outputs go to a gitignored directory** (`data/live/`), never into `rl_agent/models/` or `data/results/`.
- **Hardware is one CPU.** Rough durations: static floors are about 300k steps, roughly minutes; the corrected battery scenario is 2M steps, roughly hours. The page states the expected budget before Start.

## Approaches considered

- **A. Train in a background thread inside the backend, streaming to a dashboard page.**
  - One click, and the most direct link between "running" and "what you see".
  - Cost: the run dies if the backend restarts.
- **B. Training as a separate CLI process writing to files, followed live by the dashboard.**
  - Survives restarts.
  - More moving parts, and Start is a terminal command.
- **C. Stream only the raw training moves.**
  - The most literal "as it trains".
  - Looks chaotic for a long time and slows training if drawn per step.

**Picked by the user: A, with C as an optional second view.**

## Design (decided)

### Backend

- **`backend/services/live_training.py`: one `LiveTrainingRun` at a time.**
  - It runs `PPO.learn` in a background thread (or process; builder's call, see below) with a custom SB3 callback.
  - The callback reads the model in place. It never trains a copy.
- **Every `snapshot_every` steps** (default: about 20 snapshots per run), the callback:
  1. runs one deterministic episode with the current policy on a fresh env, fixed snapshot seed, using `run_episode(..., record=True)`;
  2. stores the recorded frames, the timestep, success, steps, reward, collisions and wall-clock time;
  3. appends that to the run's history.
- **Training curve points** come from the Monitor episode stats of the training env. Each completed training episode adds `(timestep, reward, length)`. Nothing is smoothed server-side; if the client shows a rolling mean, it is labelled as one and the raw points are drawn too.
- **Raw exploration view.**
  - The callback samples the training env's state on `_on_step`. It records up to M consecutive frames from environment 0 of the vec env, about once per rollout.
  - That gives short real clips of exploration, each labelled with its timestep.
  - The latest clip is kept, plus a small ring buffer.
- **Endpoints** (under `/api/live`):
  - `POST /start {scenario, timesteps}` returns 409 if a run is active.
  - `POST /stop`
  - `GET /status`
  - `GET /snapshots?since=k`
  - `GET /curve?since=k`
  - `GET /exploration/latest`

  Polling (about once a second) is enough. Websockets/SSE are the builder's call.
- **The run writes its final model and a JSON history to `data/live/<run-id>/`** (gitignored), so a finished run can be inspected later. This is never used to stand in for a live run.

### Frontend

- **New nav item and page "Train live"** (`frontend/src/components/LiveTrainingPage.jsx`), routed in `App.jsx`.
- **Controls:**
  - floor picker (the single-robot scenarios from `/api/scenarios`);
  - total steps, defaulting to the study budget for that floor;
  - the PPO config shown read-only;
  - Start and Stop buttons.
- **Main panel.** The warehouse canvas plays the latest snapshot episode.
  - A timeline slider lets you pick any earlier snapshot ("step 20k", "step 40k", ...) and replay it, so you can compare early and late on the same seed.
  - Label: "Policy at training step N · fixed test seed S · deterministic".
- **Toggle "Raw exploration".** Swaps the canvas to the latest exploration clip.
  - Label: "What the learner is doing in training at step N, random exploration included".
- **Side panel.**
  - Reward-per-training-episode chart and snapshot success/steps chart, both against real timesteps.
  - Status line.
  - A plain-language caption for judges: what a snapshot is, and why it uses a fixed seed.

## Left to the builder

- Thread or subprocess for training.
  - A thread is simplest.
  - A subprocess isolates the GIL and keeps the API responsive.
  - Pick whichever keeps `/status` answering in under 200 ms during training.
- Exact `snapshot_every`, M and buffer sizes, within the "doesn't slow training" rule. Measure steps/sec with the view on and off and report it.
- Polling or SSE.
- Chart implementation (reuse whatever `TrainingCurves.jsx` uses).
- Tests:
  - the service against a tiny run (a few thousand steps);
  - committed models and results are untouched after a run;
  - 409 on a second start;
  - stop works.

## Decisions after the builder check

**The user's decisions:**

- **Snapshot seed.** Every snapshot runs on **seed 1000**, the first of the paper's 30 test episodes. The label says: "Same task as test episode 1 in the paper (seed 1000)."
- **Long runs.** It is acceptable for a backend restart to lose the run. No resume support. The page warns before a run over 600k steps: "Takes hours; lost if the backend restarts". Demos are steered to the quick floors.

**Claude's calls (correct if wrong):**

- **Floors and config.**
  - The floor picker lists only the floors in `scripts/run_experiments.py` `TRAINED_SCENARIOS`: default, simple, complex, dynamic, battery_constrained and battery_tuned (shown as "corrected battery").
  - Each floor uses that study's exact config: its step budget, `n_envs`, and the training seed the study used (seed 0). The read-only panel shows these values.
  - Changing total steps, or anything else, shows a "differs from the paper's run" badge.
- **Separate training function.** Live training gets its own function in `backend/services/live_training.py`, built from the same `PPOConfig` and env factory. `rl_agent/train.py` is not refactored, so the code behind the committed results stays untouched.
- **What a live run writes.** No CheckpointCallback, no EvalCallback and no TensorBoard. Snapshots replace periodic evaluation. Monitor output, the final model and the history JSON go to `data/live/<run-id>/` only, and `data/live/` is added to `.gitignore`.
- **No warm start.** `init_from` is forbidden for live runs. Every run starts from scratch.
- **Internet safety.**
  - `/api/live` routes are registered only when `WAREHOUSE_LIVE_TRAINING=1` is set; it is off by default.
  - Even then, `POST /start` and `POST /stop` are refused when the request carries Cloudflare or other forwarding headers (`cf-connecting-ip`, `x-forwarded-for`). Requests through the tunnel are therefore refused.
  - `publish_cloudflare.ps1` does not set the flag.
- **Restarts.** The backend for live training runs without `--reload`. The page notes this.
