# AI-Based Warehouse Automation System Using Reinforcement Learning for Intelligent Robot Navigation

A simulated warehouse in which robots collect, deliver and charge, driven either by
a classical route planner or by a policy trained with reinforcement learning. The
site is one full-page 3D view of the floor, with the set-up, the controls and every
figure laid over it.

![The live floor with its overlays](docs/images/overview.jpg)

**Research question.** Can a reinforcement learning navigation policy match or
improve on conventional path planning for warehouse delivery tasks, and where does
each approach break down?

Everything is software: no physical robot, and no comparison with a real warehouse.

## Run it

Python 3.10 or newer and Node.js 20 or newer. Once:

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
npm install --prefix frontend
```

Then, in two terminals (on Windows, `.\start.ps1` does both):

```bash
uvicorn backend.main:app             # the simulator
npm run dev --prefix frontend        # the site, on http://localhost:5173
```

Without the simulator the site plays a recorded run. With it, **Set up a run**
chooses the floor, the controller, the robots, the battery, the traffic and the
orders. Click a robot to see its details, or a pick point to order from it.

A live run is a demonstration, not a measurement. The product weights and the 2%
extra battery per kg are assumptions (`simulation/products.py`) and no result below
uses them.

---

## Results

Numbers below are read from `data/results/`. 30 episodes per controller,
identical episode seeds (1000-1029) for every controller, so the comparison is
paired. Values are mean ± 95% confidence half-width; steps and path efficiency
are averaged over successful episodes only.

### Static warehouses - PPO matches optimal planning exactly

| Scenario | Controller | Success | Steps | Path efficiency | Collisions |
|---|---|---|---|---|---|
| `simple_static` (15x11) | PPO / A* / BFS | 30/30 each | 19.60 ± 1.84 | 1.00 | 0.00 |
| `default` (21x15) | PPO / A* / BFS | 30/30 each | 27.87 ± 2.43 | 1.00 | 0.00 |
| `complex_static` (31x21) | PPO / A* / BFS | 30/30 each | 44.37 ± 3.18 | 1.00 | 0.00 |

On all three static floors the three controllers are identical to the last
digit. PPO drives a shortest path on every episode without ever being given a route:
it sees a 5x5 patch around it plus a few numbers about its target, battery
and nearest charger (the 37-value observation, including the distance to the
target around the shelves), while A* searches the whole map. On a static grid A* is provably optimal, so this
is the ceiling: it can be matched, never beaten.

### Moving traffic (`dynamic_obstacles`) - a real trade-off appears

| Controller | Success | Steps | Path efficiency | Collisions | Reward |
|---|---|---|---|---|---|
| PPO | 30/30 | **28.93 ± 2.55** | **0.98 ± 0.01** | 0.47 ± 0.34 | 49.67 ± 2.22 |
| A* | 30/30 | 30.50 ± 3.12 | 0.93 ± 0.03 | **0.00** | 50.02 ± 2.26 |
| BFS | 30/30 | 31.57 ± 3.59 | 0.91 ± 0.03 | **0.00** | 49.95 ± 2.23 |

With eight moving obstacles PPO finishes about 1.6 steps sooner than A* because
it squeezes past traffic instead of routing around it, and pays for that with
0.47 collisions per episode where the replanning A* has none. Total reward is
statistically tied: the reward function prices exactly that trade-off.

### Battery - the failure, its diagnosis, and the fix

| Scenario | Controller | Success | Steps | Charging steps | Reward |
|---|---|---|---|---|---|
| `battery_constrained` (original reward) | PPO | **0/30** | n/a | 0.00 | 33.13 ± 3.44 |
| | A* / BFS | 30/30 | 70.50 ± 4.63 | 9.17 ± 0.94 | 97.50 ± 3.07 |
| `battery_tuned` (corrected reward) | PPO | **27/30** | 87.89 ± 4.90 | 15.43 ± 0.90 | 82.66 ± 9.88 |
| | A* / BFS | 30/30 | 70.50 ± 4.63 | 9.17 ± 0.94 | 94.21 ± 2.87 |

Same world in both rows: two tasks, 45% starting charge, 1.5% per move. Under
the original reward PPO never charged and died in all 30 episodes - and still
scored **+33** on average, because the -10 depletion penalty was cheaper than
the pickup, delivery and progress credit it could bank first. It was not
failing to learn; it had learnt that dying paid. `battery_tuned` raises the
depletion penalty to 60 (above anything an episode can bank), adds a
potential-based battery-reserve term and a higher wait price, and trains for
2M steps instead of 600k. PPO then charges and delivers in 27/30 episodes.

It is not a clean win: PPO charges more than it needs (15.4 vs 9.2 steps) and
drives longer routes (path efficiency 0.73 vs 0.91). The claim is that the
battery task became learnable, not that PPO beats the planner on it.

### Across training seeds

Every table above is one trained policy (training seed 0). Each was retrained
with seeds 1 and 2 using the identical command and evaluated on the same 30
episodes (`python scripts/run_seed_study.py`; results in `data/seeds/`):

| Scenario | Seed 0 (published) | Seed 1 | Seed 2 |
|---|---|---|---|
| `simple_static` | 30/30, 19.60 steps | 30/30, 19.60 | **28/30**, 27.64 |
| `default` | 30/30, 27.87 | 30/30, 27.87 | 30/30, 27.87 |
| `complex_static` | 30/30, 44.37 | 30/30, 44.37 | 30/30, 44.37 |
| `dynamic_obstacles` | 30/30, 28.93 steps, 0.47 collisions | 30/30, 29.37, 0.77 | 30/30, 29.07, 0.53 |
| `battery_constrained` (original reward) | 0/30 | 0/30 | 6/30 |
| `battery_tuned` (corrected reward) | 27/30 | 26/30 | **19/30** |

* **Holds on every seed:** the exact tie with A* on `default` and
  `complex_static`; on `dynamic_obstacles` PPO is faster than A* (30.50 steps)
  *and* collides on all three seeds; the original battery reward fails on all
  three.
* **Seed-dependent:** on `simple_static` seed 2 is not optimal (28/30, path
  efficiency 0.78 - two episodes wander until the battery runs out). On
  `battery_tuned` the fix holds on every seed but varies: seed 2 fell into
  *camping* in 10 episodes, sitting on a charger for all 600 steps without
  delivering. In total the corrected reward delivers in 72 of 90 episodes
  against 6 of 90 under the original one.

### Making the battery policy reliable

Every `battery_tuned` seed reached 100% evaluation success at some point in
training and then swung, so the run sometimes ended on a bad moment. Keeping
the **best checkpoint** (chosen on the training run's own random evaluation
episodes, never the test episodes) instead of the last one:

| Setting, 2M steps | Seeds 0 / 1 / 2 | Total |
|---|---|---|
| learning rate 3e-4, final policy (published) | 27 / 26 / 19 | 72/90 |
| learning rate 3e-4, **best checkpoint** | **30 / 27 / 25** | **82/90** - no camping on any seed |
| learning rate 1e-4, final policy | 6 / 30 / 0 | 36/90 - slower learning; seed 2 never learned |

Seed 0 now matches A* at 30/30. A lower learning rate was tried as a deeper fix
and made things worse at this budget, so it is reported, not adopted. Results:
`data/stability/summary.md`.

### Reward-weight ablation

PPO retrained on `dynamic_obstacles` with one reward term switched off at a
time, 3 seeds each, compared on task metrics (`data/ablation/summary.md`):

| Switched off | Success (of 90) | Collisions / episode |
|---|---|---|
| nothing (full reward) | 90 | 0.59 |
| progress shaping | **45** (and 3-7x longer paths) | 0.33 |
| collision penalty | 90 | **1.33** |
| energy / step / waiting | 90 each | 0.52 / 0.53 / 0.62 |

Progress shaping carries the learning; the collision penalty is what keeps
collisions down; the other three terms had no measurable effect on this
scenario.

The multi-robot studies, DQN, Dijkstra, the unseen-floor check, metric definitions
and the threats to validity are in [docs/experiments.md](docs/experiments.md).

---

## Scenarios

| Scenario | Warehouse | Obstacles | Battery | Point of the experiment |
|---

## Repository

```text
simulation/     the world: layout, robots, orders, traffic, dispatch
environment/    Gymnasium wrapper, the only place a reward is computed
rl_agent/       PPO, DQN and multi-agent training, evaluation, trained models
baselines/      A*, BFS, Dijkstra and the battery-aware classical controllers
analytics/      episode loop, metrics, result tables
backend/        FastAPI service that runs the live floor
frontend/       the 3D site (React, three.js)
configs/        one YAML file per scenario
data/           measured results, each with its seeds
scripts/        one script per study, and the checks
tests/          the test suite
docs/           architecture, RL formulation, experiments, deployment, change log
paper/          the two paper drafts
report/         the final project report
```

## Reproduce and check

```bash
pytest                                             # the test suite
python scripts/verify_results.py                   # re-runs all 540 published episodes
python scripts/verify_live_floor.py                # checks every order on eight live floors
python scripts/run_experiments.py --skip-training  # evaluates the committed models
python scripts/run_experiments.py                  # trains them again first
```

`run_experiments.py` replaces the files in `data/results/`, so run it on a clean
`git status`. CI has no torch, so it skips the tests that need a trained model.

Every number in `data/` comes from a run that happened, on the same seeds for every
controller. The classical planners see the whole map and every obstacle; PPO sees
only its 37-value observation.

## Known limits

* **Three training seeds per policy, not five.** The main findings hold on all
  three; `simple_static` and the battery result vary between seeds (see
  [Across training seeds](#across-training-seeds)).
* **Shaping is invariant only for the undiscounted return.** The progress term
  uses shaping gamma 1.0 (so that loitering cannot pay) while PPO optimises a
  0.99-discounted return, and the potential is not zeroed at a failed terminal
  state. Ng et al.'s policy-invariance guarantee therefore holds exactly only
  for the undiscounted objective. Fixing it means retraining every policy; see
  [docs/rl-formulation.md](docs/rl-formulation.md).
* **PPO on the battery task is learnable, not better** than the planner.
* **Learned robots choose moves, not goals.** Classical rules assign orders and
  goals, and routes come from the map. A short written rule matched the trained
  team at 5 robots, and it loses to A* in heavy moving traffic.
