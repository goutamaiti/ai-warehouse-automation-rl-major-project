# Experiments

Everything in this document was produced by `python scripts/run_experiments.py`
on the machine described under [Setup](#setup). The raw files are in
`data/results/` (JSON with per-episode rows, plus a markdown table).

## Method

* **Episodes:** 30 per controller per scenario.
* **Seeds:** 1000-1029, the *same list for every controller*, so the comparison
  is paired - controller A and controller B face identical task instances,
  identical obstacle placements and identical obstacle movement.
* **Episode loop:** one shared implementation (`analytics/runner.py`), so no
  controller can benefit from a different stopping rule or metric definition.
* **Information asymmetry (deliberate):** A* and BFS receive the full map and
  every obstacle position each step; PPO receives only its 37-value
  observation (a 5x5 local patch plus task/battery scalars).

### Metrics

| Metric | Definition | Averaged over |
|---|---|---|
| Success rate | Episodes where every task was delivered | all episodes |
| Steps | Simulated time steps until the episode ended | successful episodes |
| Path length | Number of executed moves (waits and blocked moves excluded) | successful episodes |
| Path efficiency | Shortest possible path length / path actually driven | successful episodes |
| Collisions | Attempts to enter a wall, shelf or occupied cell | all episodes |
| Energy | Battery percentage points consumed | all episodes |
| Charging events | Steps spent taking charge at a station | all episodes |
| Reward | Total shaped reward of the episode | all episodes |

"Shortest possible path length" is computed with a BFS distance field on the
static map, ignoring dynamic obstacles - it is a lower bound no controller can
beat, which is why path efficiency can be below 1.0 but never above.

Numbers are reported as `mean ± half-width of the 95% confidence interval`.
Metrics restricted to successful episodes report `n/a` when nothing succeeded.

### Setup

| Item | Value |
|---|---|
| Python | 3.12.4 |
| Stable-Baselines3 | 2.9.0 |
| PyTorch | 2.13.0 (CPU) for the first policies, 2.14.0 (CPU) for later ones; each model file records its own |
| Gymnasium | 1.3.0 |
| Platform | Windows 11, CPU only |

## Training

| Scenario | Model | Timesteps | Wall clock |
|---|---|---|---|
| `simple_static` | `ppo_simple` | 300,000 | 136.5 s |
| `default` | `ppo_default` | 300,000 | ~113 s |
| `complex_static` | `ppo_complex` | 600,000 | 265.8 s |
| `dynamic_obstacles` | `ppo_dynamic` | 400,000 | ~150 s |
| `battery_constrained` | `ppo_battery` | 600,000 | ~230 s |
| `battery_tuned` | `ppo_battery_long_s0` | 2,000,000 | 915.7 s |

PPO hyper-parameters are in `rl_agent/config.py` (8 parallel environments,
rollout 512 steps each, batch 1024, 10 epochs, lr 3e-4, gamma 0.99, GAE lambda
0.95, clip 0.2, entropy bonus 0.01, MLP 128x128). They are Stable-Baselines3
defaults for discrete actions apart from the rollout length and the entropy
bonus; **no hyper-parameter search was run.** Every policy uses training seed 0.

## Results

All tables: 30 episodes per controller, seeds 1000-1029, `mean ± 95% CI`,
read from the named file in `data/results/`. Steps and path efficiency are
averaged over successful episodes only. Every committed episode reproduces
exactly with the current code (`python scripts/verify_single_robot.py`).

### 1. `simple_static` - sanity check

`data/results/simple_static_ppo_vs_baselines.md`

| Controller | Success | Steps | Path efficiency | Collisions | Reward |
|---|---|---|---|---|---|
| ppo | 30/30 | 19.60 ± 1.84 | 1.00 ± 0.00 | 0.00 | 42.42 ± 1.73 |
| astar | 30/30 | 19.60 ± 1.84 | 1.00 ± 0.00 | 0.00 | 42.42 ± 1.73 |
| bfs | 30/30 | 19.60 ± 1.84 | 1.00 ± 0.00 | 0.00 | 42.42 ± 1.73 |

### 2. `default` - PPO vs classical planning, static

`data/results/default_ppo_vs_baselines.md`

| Controller | Success | Steps | Path efficiency | Collisions | Reward |
|---|---|---|---|---|---|
| ppo | 30/30 | 27.87 ± 2.43 | 1.00 ± 0.00 | 0.00 | 50.19 ± 2.28 |
| astar | 30/30 | 27.87 ± 2.43 | 1.00 ± 0.00 | 0.00 | 50.19 ± 2.28 |
| bfs | 30/30 | 27.87 ± 2.43 | 1.00 ± 0.00 | 0.00 | 50.19 ± 2.28 |

### 3. `complex_static` - longer paths, denser shelving

`data/results/complex_static_ppo_vs_baselines.md`

| Controller | Success | Steps | Path efficiency | Collisions | Reward |
|---|---|---|---|---|---|
| ppo | 30/30 | 44.37 ± 3.18 | 1.00 ± 0.00 | 0.00 | 65.70 ± 2.99 |
| astar | 30/30 | 44.37 ± 3.18 | 1.00 ± 0.00 | 0.00 | 65.70 ± 2.99 |
| bfs | 30/30 | 44.37 ± 3.18 | 1.00 ± 0.00 | 0.00 | 65.70 ± 2.99 |

**On all three static floors PPO is exactly optimal on all 30 episodes.** The
three rows are identical to the last digit because all three controllers drove
a shortest path in every episode. This is the expected ceiling and answers the
first research question: a policy that is never given a route, and sees a 5x5
local view plus task/battery scalars (including the around-the-shelves distance
to its target), reproduces full-information shortest-path planning on a static
warehouse. It cannot do better, because A* is already optimal there.

### 4. `dynamic_obstacles` - where the approaches diverge

`data/results/dynamic_obstacles_ppo_vs_baselines.md`

| Controller | Success | Steps | Path efficiency | Collisions | Reward |
|---|---|---|---|---|---|
| ppo | 30/30 | **28.93 ± 2.55** | **0.98 ± 0.01** | 0.47 ± 0.34 | 49.67 ± 2.22 |
| astar | 30/30 | 30.50 ± 3.12 | 0.93 ± 0.03 | **0.00** | 50.02 ± 2.26 |
| bfs | 30/30 | 31.57 ± 3.59 | 0.91 ± 0.03 | **0.00** | 49.95 ± 2.23 |

* PPO completes deliveries in **1.6 fewer steps** than A* (28.93 vs 30.50) and
  stays closer to the shortest possible path (efficiency 0.98 vs 0.93).
* PPO pays for this with **0.47 collisions per episode**; A* has none.
* The mechanism is visible in the replays: the replanning A* controller routes
  *around* any cell an obstacle occupies, which costs a detour whenever traffic
  sits in a narrow aisle; PPO keeps pushing along the direct route and
  occasionally bumps into an obstacle that moved into its path.
* Total reward is statistically indistinguishable (49.67 vs 50.02): the time
  PPO saves is almost exactly cancelled by the collision penalty. That is the
  reward function pricing the trade-off as designed.

A* also beats BFS here (30.50 vs 31.57 steps) even though both return shortest
paths: they break ties differently, and under replanning a different tie-break
leads into a different amount of traffic.

### 5. `battery_constrained` - the failure

`data/results/battery_constrained_ppo_vs_baselines.md`

| Controller | Success | Steps | Charging steps | Energy used | Reward |
|---|---|---|---|---|---|
| ppo | **0/30** | n/a | 0.00 ± 0.00 | 45.00 ± 0.00 | 33.13 ± 3.44 |
| astar | 30/30 | 70.50 ± 4.63 | 9.17 ± 0.94 | 94.22 ± 6.02 | 97.50 ± 3.07 |
| bfs | 30/30 | 70.50 ± 4.63 | 9.17 ± 0.94 | 94.22 ± 6.02 | 97.50 ± 3.07 |

Two tasks, 45% starting charge, 1.5% per move. PPO trained for 600,000 steps
**never charged**: zero charging steps, and exactly 45.00 ± 0.00 energy used -
its entire starting charge - in every episode. Every episode ended in
`battery_depleted`.

The diagnosis is in the reward, not the learner. Every one of those failing
episodes still scored **+33** on average: the -10 depletion penalty was cheaper
than the credit a policy could bank first (one pickup +5, one delivery +20, and
roughly 27 of accumulated progress shaping). Under that reward, delivering one
package and dying is a correct maximisation, not a failure to learn.

### 6. `battery_tuned` - the fix

`data/results/battery_tuned_ppo_vs_baselines.md`

The same world as `battery_constrained`; only the reward and training budget
change:

| Change | Value | Reason |
|---|---|---|
| `battery_depleted_penalty` | 10 -> **60** | above everything an episode can bank before dying, so dying never pays |
| `battery_reserve_weight` | 0 -> 10 (safety 2.0) | potential-based term: zero while a charger is comfortably in reach, negative as the margin runs out |
| `wait_penalty` | 0.1 -> 0.5 | stops camping on a charger from being the safe option |
| training budget | 600k -> **2M** steps | the corrected reward was given a longer training run |

| Controller | Success | Steps | Path efficiency | Charging steps | Reward |
|---|---|---|---|---|---|
| ppo | **27/30** | 87.89 ± 4.90 | 0.73 ± 0.02 | 15.43 ± 0.90 | 82.66 ± 9.88 |
| astar | 30/30 | 70.50 ± 4.63 | 0.91 ± 0.01 | 9.17 ± 0.94 | 94.21 ± 2.87 |
| bfs | 30/30 | 70.50 ± 4.63 | 0.91 ± 0.01 | 9.17 ± 0.94 | 94.21 ± 2.87 |

PPO now charges and delivers both packages in 27/30 episodes (3 still end in
`battery_depleted`). It is **not** a win over the planner: it charges more than
it needs (15.4 vs 9.2 steps), drives longer routes (0.73 vs 0.91 path
efficiency) and is slower (87.9 vs 70.5 steps). The claim is that the battery
task became learnable once the reward stopped paying for death, not that RL
beats a battery-aware planner on it.

## Across training seeds

Every result above uses one trained policy (training seed 0). Each policy was
retrained with seeds 1 and 2 - the identical command, only `--seed` changed -
and evaluated on the same 30 episodes. Source: `data/seeds/summary.md`,
produced by `python scripts/run_seed_study.py`, which writes only to
`data/seeds/` and checks that `data/results` and `data/episodes` are unchanged.

| Scenario | Seed 0 (published) | Seed 1 | Seed 2 |
|---|---|---|---|
| `simple_static` | 30/30, 19.60 steps | 30/30, 19.60 | **28/30**, 27.64 |
| `default` | 30/30, 27.87 | 30/30, 27.87 | 30/30, 27.87 |
| `complex_static` | 30/30, 44.37 | 30/30, 44.37 | 30/30, 44.37 |
| `dynamic_obstacles` | 30/30, 28.93 steps, 0.47 collisions | 30/30, 29.37, 0.77 | 30/30, 29.07, 0.53 |
| `battery_constrained` (original reward) | 0/30 | 0/30 | 6/30 |
| `battery_tuned` (corrected reward) | 27/30 | 26/30 | **19/30** |

What holds on every seed:

* PPO is identical to A* on `default` and `complex_static` (every episode).
* On `dynamic_obstacles` PPO is faster than A* (28.93 / 29.37 / 29.07 vs 30.50
  steps) and collides on every seed (0.47 / 0.77 / 0.53 per episode). The
  trade-off is a property of the method, not of one run.
* The original battery reward fails: 0, 0 and 6 of 30.

What does not:

* `simple_static` seed 2 delivers 28/30 at path efficiency 0.78; in the two
  failures the robot wanders for the full 200 steps and runs flat. So "exactly
  optimal on static floors" is true for 8 of the 9 static runs, not all 9.
* `battery_tuned` gives 27, 26 and 19 of 30. Seed 1's four failures deliver
  one package and then run flat. Seed 2's ten failures are the camping local
  optimum: the robot sits on a charger for all 600 steps (600 charging steps,
  nothing delivered) and times out. The corrected reward delivers in 72 of 90
  episodes against 6 of 90 under the original reward - the fix is real - but
  how well it works depends on the seed.

## Reward-weight ablation

Which reward terms actually matter? Each arm retrains PPO on
`dynamic_obstacles` - the scenario where every term is active - with exactly
one term switched off (`configs/ablation/no_*.yaml`; each file differs from the
scenario in that one weight). Same world, 400k steps, hyper-parameters and
training seeds 0/1/2; evaluated on episodes 1000-1029. Arms are compared on
task metrics only, never on reward, because each arm is scored by a different
reward function. Source: `data/ablation/summary.md`, produced by
`python scripts/run_reward_studies.py --study ablation`.

| Switched off | Success /30 (seeds 0/1/2) | Mean steps | Collisions / episode |
|---|---|---|---|
| nothing (full reward) | 30 / 30 / 30 | 28.93 / 29.37 / 29.07 | 0.47 / 0.77 / 0.53 |
| progress shaping | **19 / 7 / 19** | 81.42 / 204.43 / 122.42 | 0.33 / 0.00 / 0.67 |
| collision penalty | 30 / 30 / 30 | 30.07 / 29.03 / 29.03 | **1.93 / 1.10 / 0.97** |
| energy cost | 30 / 30 / 30 | 29.10 / 29.90 / 29.17 | 0.50 / 0.63 / 0.43 |
| step cost | 30 / 30 / 30 | 29.00 / 29.07 / 29.33 | 0.53 / 0.60 / 0.47 |
| waiting penalty | 30 / 30 / 30 | 29.27 / 29.47 / 28.93 | 0.80 / 0.47 / 0.60 |

* **Progress shaping carries the learning.** Without it PPO succeeds in 45 of
  90 episodes instead of 90 of 90, and the successful ones take 3-7x as many
  steps (path efficiency 0.19-0.57 against 0.98). The sparse pickup and
  delivery rewards alone are not enough within 400k steps.
* **The collision penalty is what keeps collisions down.** Removing it leaves
  success untouched but raises collisions from 0.59 to 1.33 per episode
  (averaged over the three seeds), about 2.3x.
* **Energy, step and waiting terms show no measurable effect here.** Success,
  steps and collisions stay within the spread between seeds. On this scenario
  they are redundant with the progress term, which already rewards short
  paths. This does not show they are useless everywhere: the waiting penalty
  was raised to stop charger camping on the battery scenario, which this
  ablation does not test.

## Making the battery policy reliable

The seed study left `battery_tuned` at 27, 26 and 19 of 30. The training logs
(`data/logs/*/eval/evaluations.npz`) show why: every seed reached **100%
evaluation success at some checkpoint**, then swung (seed 1: 100% at 1.4M,
20% at 1.6M, 100% at 1.8M). The policy was learned; the run simply ended on a
worse moment for some seeds. Two remedies were measured on the same 30 test
episodes. Source: `data/stability/summary.md`
(`python scripts/run_reward_studies.py --study battery-lr`).

| Setting (2M steps, seeds 0/1/2) | Success /30 | Total | Outcomes of the failures |
|---|---|---|---|
| learning rate 3e-4, final policy (published) | 27 / 26 / 19 | 72/90 | 8 ran flat; 10 camped on a charger until timeout |
| learning rate 3e-4, **best checkpoint** | **30 / 27 / 25** | **82/90** | 8 ran flat; no camping |
| learning rate 1e-4, final policy | 6 / 30 / 0 | 36/90 | 24 ran flat; 30 timed out without delivering |
| learning rate 1e-4, best checkpoint | 5 / 30 / 0 | 35/90 | 25 ran flat; 30 timed out without delivering |

* **Keeping the best checkpoint works.** The checkpoint is chosen by the
  training run's own evaluation environment, whose episodes are drawn at random
  and are not the test episodes 1000-1029, so the choice does not peek at the
  test set. It lifts the total from 72 to 82 of 90, brings seed 0 to 30/30 -
  equal to A* - and removes camping on every seed.
* **A lower learning rate made it worse.** At 1e-4 learning is slower, and
  2M steps is not enough: seed 2 never succeeded in a single evaluation, seed 0
  peaked at 50%. Seed 1, the one seed that did learn (from about 1.4M steps),
  then stayed at 95-100% - so a lower rate may be steadier once learned, but
  at this budget it costs far more than it gains. The hypothesis is rejected
  for this budget; the recommended setting is 3e-4 with best-checkpoint
  selection.
* **Still below the planner.** A* and BFS deliver 30/30 on every seed.

## Dijkstra, the third classical planner

`baselines/dijkstra.py` expands cells in order of the cost spent to reach them.
Every move on this grid costs one, so it must return paths of the same length as
BFS and A*. It was run on the same 30 episodes of all six scenarios with
`python scripts/run_dijkstra_dqn_study.py dijkstra`, after A* and BFS reproduced
their committed figures exactly (`data/dijkstra/summary.json`).

| Scenario | Success (all three) | Steps, A* | Steps, BFS and Dijkstra | Cells searched, A* | Cells searched, BFS and Dijkstra |
|---|---|---|---|---|---|
| `simple_static` | 30/30 | 19.60 | 19.60 | 214.0 | 597.0 |
| `default` | 30/30 | 27.87 | 27.87 | 489.0 | 1,719.1 |
| `complex_static` | 30/30 | 44.37 | 44.37 | 1,203.2 | 4,831.6 |
| `dynamic_obstacles` | 30/30 | 30.50 | 31.57 | 633.6 | 1,954.6 |
| `battery_constrained` and `battery_tuned` | 30/30 | 70.50 | 70.50 | 1,015.9 | 3,666.9 |

* **Dijkstra drove exactly the same route as BFS in every one of the 180
  episodes.** On a grid where every move costs the same, the two algorithms are
  the same search, so the choice between them cannot change any result above.
* **A* searches 2.8x to 4.0x fewer cells for the same route.** That is what its
  distance estimate buys. It is a saving in planning work, not in the route.
* Dijkstra is not offered in the app's controller list: it adds nothing a user
  could see that BFS does not already show.

## DQN, a second learning algorithm

Did PPO succeed because of something special about PPO, or because the task and
reward can be learned? `rl_agent/train_dqn.py` trains a DQN on `default` with the
same observation, the same reward and the same 300,000-step budget as
`ppo_default`, on training seeds 0, 1 and 2. Its settings are Stable-Baselines3
defaults except a smaller replay buffer, 5,000 random steps first and exploration
over the first 30% of training; no search was run. Each run took about 290 s.
Evaluated with `python scripts/run_dijkstra_dqn_study.py dqn` on episodes
1000-1029, after A* and `ppo_default` reproduced their committed figures
(`data/dqn/summary.json`).

| Controller | Success | Steps | Path efficiency | Reward |
|---|---|---|---|---|
| A* | 30/30 | 27.87 | 1.000 | 50.19 |
| PPO, seeds 0 / 1 / 2 | 30/30 each | 27.87 each | 1.000 each | 50.19 each |
| DQN seed 0, final | 30/30 | 28.00 | 0.997 | 50.19 |
| DQN seed 1, final | 30/30 | 27.87 | 1.000 | 50.19 |
| DQN seed 2, final | 30/30 | 27.87 | 1.000 | 50.19 |
| DQN, best checkpoint, seeds 0 / 1 / 2 | 30/30 each | 27.87 each | 1.000 each | 50.19 each |

* **DQN learned the task on every seed.** Five of the six DQN models drove a
  shortest path in all 30 episodes. The sixth, seed 0's final model, took four
  extra steps in total across the 30 episodes.
* So the environment and reward are learnable by a value-based method as well as
  by PPO; the static-floor result is not a property of one algorithm.
* This is the easiest learned scenario. DQN was not trained on the moving
  traffic or battery scenarios, so nothing is claimed about it there. The DQN
  model files are not committed (`.gitignore`); each run's settings and library
  versions are in `data/dqn/run_metadata_s*.json`.

## Floors the robot never saw

Each static floor has a fixed layout and a small pool of tasks, so a policy
could in principle have memorised its training floor. To test that, every
static-floor policy (three training seeds each) drove all three static floors on
episodes 1000-1029, with A* for reference. Run with
`python scripts/run_unseen_floor_study.py`, after every seed-0 policy on its own
floor and A* reproduced their committed figures (`data/unseen_floor/summary.json`).
Success is out of 30; steps are averaged over successful episodes only.

| Trained on | Tested on | Seed 0 | Seed 1 | Seed 2 | A* steps |
|---|---|---|---|---|---|
| `simple_static` 15x11 | `default` 21x15 | 18/30, 30.33 | 23/30, 28.83 | 6/30, 24.33 | 27.87 |
| `simple_static` 15x11 | `complex_static` 31x21 | 8/30, 46.25 | 27/30, 45.85 | 4/30, 48.75 | 44.37 |
| `default` 21x15 | `simple_static` 15x11 | 30/30, 19.60 | 30/30, 19.60 | 30/30, 19.60 | 19.60 |
| `default` 21x15 | `complex_static` 31x21 | 30/30, 44.37 | 29/30, 49.31 | 30/30, 44.50 | 44.37 |
| `complex_static` 31x21 | `simple_static` 15x11 | 30/30, 22.80 | 30/30, 32.00 | 30/30, 35.27 | 19.60 |
| `complex_static` 31x21 | `default` 21x15 | 30/30, 31.47 | 30/30, 51.20 | 30/30, 27.87 | 27.87 |

* **The policy trained on `default` did not memorise its floor.** On the two
  floors it never saw it delivered 179 of 180 episodes across three seeds, and
  seed 0 drove a shortest path in every one, including on the larger 31x21
  floor.
* **The policy trained on `complex_static` always delivers on smaller floors**
  (180 of 180) but often by a longer route, up to 51.20 steps where A* needs
  27.87.
* **The policy trained on the small 15x11 floor does not transfer.** It
  delivered 86 of 180 on the larger floors and varies widely by seed. Its step
  averages cover only the episodes it finished, which are mostly the short ones,
  so a figure below A*'s is not a shorter route.
* Our reading, not a measured cause: the small floor offers too little variety
  for a general skill to form; the 21x15 floor is enough. Only the static floors
  were tested, all with the same style of shelving; nothing is claimed for moving
  traffic, battery or other layouts.

## Multi-robot Live floor (demonstration, not a measured result)

The Live floor runs several robots on a shared task queue. By default the classical
battery-aware controller drives it, and two learned options are measured below. Its
live numbers depend on how long a page is left running, so they are not part of the
comparison above.
Its correctness is checked instead: `python scripts/verify_live_floor.py`
drives the fleet API exactly as the browser does across 8 scenarios (21x15
floor with idle gaps and bursts, the 46x30 robotic-fulfilment floor on four
seeds, battery rules, moving traffic) and proves, against an independent BFS,
that every product is delivered by the nearest idle robot standing on the
pickup and drop-off cells, with no two robots ever on one cell, no deaths and
no deadlocks. Current result: 8/8 scenarios, 112/112 products.

A wider stress sweep, `python scripts/stress_live_floor.py` (and `... rmfs`),
runs 3, 4, 5, 6 and 8 robots against a burst of products, steady arrivals and
long idle gaps on four seeds - 60 runs per floor. It found that the original
controller deadlocked or left a product undelivered in **14 of 60** runs on the
21x15 floor, in three distinct ways: idle robots parked in a wall around the
charger and station corner and never moved for anyone; a robot bouncing on
the "enough charge to finish?" threshold occupied the charger while others ran
flat; and robots queued to enter a charger blocked a full one trying to leave
it. Three rules fixed them - an idle robot with charge to spare (or one
head-on with the robot it blocks) steps aside; a robot below the low-battery
threshold is not given new work; and a robot that decides to charge charges to
90% before resuming. Now: **60/60 on the 21x15 floor and 60/60 on the 46x30
floor.**

### Task priorities

A product can be queued as **normal** or **urgent** (`priority` on
`POST /api/fleet/task`; a Normal/Urgent choice on the Live-floor card). Dispatch
serves every waiting urgent request before any normal one, first come first
served within each level. Priority decides who is served next; it never takes a
package off a robot already carrying one. The card reports mean turnaround per
priority, and a waiting urgent product is drawn with a ring around its marker.

Measured on the 21x15 floor, 4 robots, a backlog of 20 normal products, then 5
more products added 10 ticks later - once marked urgent, once marked normal,
same products, seeds 0-4:

| The 5 late products marked | Their mean turnaround | The 20-product backlog's mean turnaround |
|---|---|---|
| urgent | **57.7 ticks** | 116.6 ticks |
| normal | 194.0 ticks | **90.6 ticks** |

Urgent products arrive about 3.4x faster; the backlog waits about 29% longer
to pay for it. Priority moves waiting time, it does not create capacity. All 25
products were delivered on every seed.

One-way lanes on the 46x30 floor, 200-product backlog, 400 ticks, seeds
1000-1004 (`data/fleet/one_way.json`):

| Floor | Robots | Robot-on-robot refusals (mean) | Products delivered (mean) |
|---|---|---|---|
| one-way lanes | 12 | 27.4 | 54.6 |
| two-way | 12 | **24.0** | **58.0** |
| one-way lanes | 20 | 102.0 | 86.4 |
| two-way | 20 | **75.2** | **91.8** |

**One-way lanes do not reduce blocking on this floor, and they deliver about 6%
less.** This replaces an earlier claim of 5.8x less blocking, which was wrong in
how it counted: on the one-way floor a boxed-in robot waited silently, while on
the two-way floor the same robot attempted the move and was refused, so only the
two-way floor recorded its congestion. With both counted alike the gap is gone.
Two earlier figures (a hundredfold cut, then 2.5x) were withdrawn for other
reasons. Each time the controller changed, the measurement was rerun rather than
kept. These are 400-tick runs; long-run reliability of the two-way floor has not
been measured.

### Traffic and battery on the 46x30 floor

The battery rules were first refused on this floor because a full charge covers
67 moves against a median 66-move cycle. That was true but it was not the whole
problem. Over 200-product runs on the 200-move rules, only 5 of 10 runs delivered
everything, and 31 of 33 dead robots had stood still for at least 40 ticks: they
were jammed, and draining flat where they stood. Four causes, each traced on a
real run and each with a rule and a test in `tests/test_fleet_traffic.py`:

| Trap | What happened | Rule |
|---|---|---|
| Head-on jam | Two robots with tasks wanted each other's cells, and only idle robots gave way | A boxed-in robot attempts the move, and a working robot steps aside if head-on or stuck for 4 ticks |
| Charger queue | Six robots queued for one charger while six of eight stood empty | Each robot claims the nearest free charger it can reach |
| Dodging in step | Two robots in a two-wide corridor dodged to the same side for ever, each still moving | A robot about to reverse waits one tick if a lower-numbered robot is close |
| Shadowed exit | A robot beside another on a parallel lane found every exit occupied and was carried past each one until it ran flat | If a detour is over 2 moves longer than the route ignoring peers, try that route and queue |

`DEADLOCK_STREAK` only fires when the whole fleet stops, so none of this was
reported. A new warning, `stalled_robots`, names any working robot that has got
no closer to its target for 60 ticks, and the Live floor shows it.

`configs/fleet/battery_large_floor.yaml` then adds battery rules for this floor:
`battery_constrained` with its move and idle costs divided by 2.64, the ratio of
the two floors' median cycles (66 moves against 25), so the battery is as tight
here as it is on the small floor. It is a fleet-only ruleset with no PPO policy.

Held-out test, `python scripts/run_fleet_studies.py reliability`. 5, 10 and 20
robots; a burst of 40, a burst of 200, and a steady flow of 200 at about 80% of
capacity; 10 runs of each, 90 per ruleset, 1,050 robots. Seeds 2000-2009 played
no part in tuning: seeds 0-4 and 1000-1009 did (`data/fleet/reliability.json`).

| Rules | Runs delivering everything | Robots flat | Runs stopped early |
|---|---|---|---|
| `battery_tuned` (67 moves, 45% start), still refused in the app | **0 / 90** | 1,021 / 1,050 | 90 |
| `battery_large_floor` (175 moves, 45% start) | **90 / 90** | 0 / 1,050 | 0 |
| `default` (200 moves, 100% start) | **90 / 90** | 1 / 1,050 | 0 |

The one flat robot was in a 20-robot steady run, which still delivered all 200.
It was not chased, because tuning against these seeds would end their use as a
test. Eight chargers were enough, so the floor itself did not change. The 1,050
is simulated robots across simulated runs: none of this has been compared with a
real warehouse.

### Multi-agent RL on the Live floor

Robots trained together learned to share the floor. The claims, seeds and comparisons
were committed before training (`docs/marl-preregistration.md`), and the result is
limited to what that table allows: **PPO learned what a short rule already does, and
the rule is simpler.**

One policy is shared by every robot, each robot being one slot of a Stable-Baselines3
vectorised environment (`rl_agent/marl/`). IPPO and MAPPO are the same network, and
only MAPPO's critic sees a summary of the floor during training. Robots learn movement
only: route arrows come from the static map, and classical rules assign orders and
choose each robot's goal. Five training seeds per arm, 10M robot-steps each, about 37
minutes per run. A checkpoint was chosen for each seed on tuning seeds, and the choices
were committed before any test seed was opened.

Test seeds 2000-2009 and 3000-3029, 40 orders. Each cell is runs finished of 40, with
median steps in brackets, counting an unfinished run as 6,000 steps
(`data/marl/summary.json`, `python scripts/read_marl_study.py first second`). A*
reproduced the earlier committed figures exactly, and all drivers got identical orders.

| Floor | Robots | A* | Written rule | Hybrid | Follower | IPPO, median seed | MAPPO, median seed |
|---|---|---|---|---|---|---|---|
| 21x15 | 3 | 40 (438) | 40 (446) | 37 (596) | 14 (6000) | 40 (432), range 39-40 | 40 (430), range 40-40 |
| 21x15 | 5 | 40 (275) | 40 (296) | 31 (504) | 18 (6000) | 40 (268), range 40-40 | 40 (268), range 40-40 |
| 21x15 | 8 | 40 (188) | 34 (340) | 17 (6000) | 14 (6000) | 40 (174), range 39-40 | 40 (172), range 38-40 |
| 21x15, moving traffic | 5 | 40 (316) | 23 (711) | 30 (452) | 15 (6000) | 34 (298), range 32-35 | 37 (294), range 32-39 |
| 21x15, moving traffic | 8 | 38 (243) | 15 (6000) | 16 (6000) | 15 (6000) | 32 (222), range 26-39 | 33 (200), range 29-38 |
| 21x15, tight battery | 5 | 40 (345) | 35 (384) | 2 (6000) | 16 (6000) | 40 (337), range 38-40 | 40 (334), range 40-40 |
| 21x15, tight battery | 8 | 40 (242) | 24 (320) | 0 (6000) | 4 (6000) | 36 (244), range 36-40 | 39 (240), range 13-40 |
| 46x30, tight battery | 10 | 40 (413) | 40 (412) | n/a | 40 (488) | 40 (404), range 40-40 | 40 (400), range 40-40 |
| 46x30, tight battery | 20 | 40 (240) | 40 (237) | n/a | 40 (302) | 39 (238), range 37-40 | 39 (232), range 38-40 |
| Unseen 31x21 two-way | 5 | 40 (419) | 38 (444) | n/a | 24 (710) | 39 (421), range 36-40 | 40 (408), range 39-40 |
| Unseen 34x22 one-way | 10 | 40 (270) | 40 (272) | n/a | 40 (377) | 40 (266), range 39-40 | 39 (260), range 34-40 |

Against the preregistered tests, on the 21x15 floor at 5 and 8 robots:

| Test | IPPO | MAPPO |
|---|---|---|
| P1: median seed finishes at least 9/10 and 8/10, below the hybrid's medians | Pass | Pass |
| P2: at least 4 of 5 seeds finish more runs than the hybrid | Pass, 5 of 5 | Pass, 5 of 5 |
| P3: at least 4 of 5 seeds finish more runs than the written rule | **Fail** | **Fail** |
| P4: no wrong-way move, flat robots no worse than the hybrid | Pass | Pass |

P3 failed at 5 robots, where the written rule also finished 40 of 40, so nothing could
finish more. At 8 robots all ten trained models finished more runs than its 34 of 40.
That is reported as seen but does not change the result. **MAPPO showed no measured
benefit over IPPO:** both had a median seed of 40 of 40 at both sizes. Its critic
predicted better, with a mean explained variance of 0.95 against 0.87.

Other findings, none of which were among the preregistered tests:

- **Steps beat A* at 8 robots**, 174 and 172 against 188. A rule audit
  (`scripts/audit_marl_fleet.py`) checked every robot on every tick of the Live floor
  model in 50 runs on seeds 2000-2009, with A* as a control, and found no breach. The
  gain comes from convoys: at 8 robots that model entered a cell another robot was
  leaving 115 times a run, against 12 for A*, whose planner treats any occupied cell as
  blocked. That is legal here but relies on every robot moving at the same instant, so
  it may not survive in real hardware.
- **Moving traffic is its weakness.** A* finished 38-40 of 40, the trained team 32-37.
- **Results depend on the seed.** The range column shows it: one MAPPO seed finished 13
  of 40 on the tight battery at 8 robots. The median hides this, so all seeds are stored.
- **The head-on test separates the models.** Two robots placed face to face in a
  corridor, 60 cases: four trained models resolved all 60 and two resolved under 20, yet
  all ten finished at least 38 of 40 at 8 robots. Fleet results alone do not prove a
  model can give way. A* scored 0 here, which should not be read as failure, because the
  test invents goals for robots holding no task and A* finishes every fleet run.
- **It generalises.** The 31x21 and 34x22 floors were never trained on, and the median
  seed finished 39-40 of 40 on them.

The Live floor uses `rl_agent/models/marl_fleet.zip`, MAPPO seed 100 at 8M robot-steps.
It was picked from tuning scores and the head-on test only, as the fastest model to
score 50 of 50 and 60 of 60. On the test seeds: 21x15 at 3: 40/40, 21x15 at 5: 40/40, 21x15 at 8: 40/40, 21x15, moving traffic at 5: 34/40, 21x15, moving traffic at 8: 31/40, 21x15, tight battery at 5: 40/40, 21x15, tight battery at 8: 30/40, 46x30, tight battery at 10: 40/40, 46x30, tight battery at 20: 39/40. It is allowed only on the two
floors above, up to 8 and 20 robots. All of this is simulation, with goals chosen by
classical rules, and none of it has been compared with a real warehouse.

### A trained policy on the Live floor

Single-robot PPO can drive task legs on the 21x15 floor without retraining
(`rl_agent/fleet_policy.py`). **This is a hybrid, not multi-agent RL.** Every
robot runs `ppo_dynamic`, trained alone. It sees other robots only as the moving
obstacles it already knows; the classical dispatcher assigns orders, and classical
rules decide when to charge. The view was checked against the environment and is
identical (`tests/test_fleet_policy.py`).

Two choices were made on seeds 0-4 and tested on held-out seeds 2000-2009: moves
are sampled instead of taken greedily, and the route planner drives trips to
chargers and waiting cells, because PPO was never trained to reach those.

Held-out test, `python scripts/run_fleet_studies.py ppo_fleet`: 40 orders, 10 runs
per row, same seeds and orders for both (`data/fleet/ppo_fleet.json`). Steps are
the median over runs that finished, so PPO's figure leaves out its failures.

| Robots | A* finished | PPO finished | A* steps | PPO steps | PPO, moving traffic | PPO, tight battery |
|---|---|---|---|---|---|---|
| 1 | 10/10 | **9/10** | 1245.0 | 1547.0 | 10/10 | 2/10 |
| 3 | 10/10 | **9/10** | 433.0 | 597.0 | 9/10 | 8/10 |
| 5 | 10/10 | **8/10** | 272.0 | 385.5 | 7/10 | 0/10 |
| 8 | 10/10 | **6/10** | 187.0 | 266.5 | 3/10 | 0/10 |

**On normal batteries PPO usually finishes but A* always does, and PPO takes 24%
to 43% more steps.** Most unfinished runs end the same way: two robots meet
head-on in a narrow aisle, neither gives way, and the floor stops. Those robots
never learned to yield, which is what multi-agent training would have to teach.
The classical traffic rules are deliberately not added back, because they are
what is being compared against.

Why the Live floor uses both choices (runs finished at 1, 3, 5 and 8 robots):
greedy moves 2/10, 7/10, 6/10, 2/10; no planner trips 0/10, 3/10, 4/10, 7/10.

Two combinations are refused in the app, on these measurements. The tight battery
finished 0 of 10 runs with 5 and 8 robots. The 46x30 floor finished 0 of 10,
delivering 1.7 of 40 on average, because a policy's inputs are scaled to
a floor it has never seen. Tuning seeds looked better than these figures (5 of 5
runs at 5 robots), which is why the held-out seeds are reported.

## Summary against the research question

| Question | Evidence |
|---|---|
| Can PPO match classical planning on static warehouse navigation? | Yes - identical to optimal A* on 30/30 episodes on all three static floors. |
| Does RL help when the warehouse is dynamic? | It is faster (28.93 vs 30.50 steps) but collides 0.47 times per episode where A* never does. No net reward advantage. |
| Does RL handle battery constraints? | Not under the original reward (0/30: dying paid; 6 of 90 across three seeds). After correcting the depletion penalty and training for 2M steps, 27/30 - and 72 of 90 across three seeds (27, 26, 19). Keeping the best checkpoint raises it to 82 of 90 (30, 27, 25) and removes camping. Learnable, seed-dependent, and still below the planner's 30/30. |
| Which reward terms matter? | Progress shaping (45 of 90 without it, against 90 of 90) and the collision penalty (2.3x more collisions without it). Energy, step and waiting terms had no measurable effect on `dynamic_obstacles`. |
| Does the result depend on the algorithm? | No on `default`: DQN also reached 30/30 on three seeds, five of six models on a shortest path every episode. Dijkstra drove exactly BFS's routes on all 180 episodes. |
| Is the comparison fair? | The planners have the advantage: they get the full map and every obstacle position and replan every step. PPO is never given a route; it gets a 5x5 patch plus scalars, two of which (the shortest-path distances to its target and to the nearest charger) are worked out from the floor plan, ignoring moving obstacles. So PPO knows how far it has to go, but not which way around the shelves. |
| Did PPO just memorise its training floor? | Not when trained on the 21x15 floor: 179 of 180 episodes delivered on the two floors it never saw, across three seeds. The policy trained on the small 15x11 floor does not transfer (86 of 180). See "Floors the robot never saw". |

## Threats to validity

1. **Three training seeds per scenario.** The headline tables use seed 0;
   seeds 1 and 2 are reported above. Three seeds show which findings are
   robust and which vary, but are too few for formal significance tests.
2. **Reward weights were not searched.** The weights are reasoned starting
   values; only the battery depletion penalty was changed, and it was derived
   from the measured reward of the failing policy rather than tuned. The
   ablation switches terms off one at a time on one scenario; it does not
   search values, and it does not test interactions between terms.
3. **Shaping is policy-invariant only for the undiscounted return.** Progress
   shaping uses gamma 1.0 while PPO optimises a 0.99-discounted return, and the
   potential is not zeroed at a failed terminal state. Ng et al.'s guarantee
   therefore holds exactly only for the undiscounted objective; under the
   discounted one the shaping can favour some trajectories over others.
   Correcting it requires retraining every policy.
4. **The obstacle model is benign.** Obstacles never step onto the robot, so
   collisions can only be caused by the controller. A harsher model would
   change the collision metric for every controller.
5. **A* is given an advantage.** Full map, full obstacle visibility, replanning
   every single step. This is the strongest reasonable classical baseline, so
   the comparison is conservative with respect to the RL side.
6. **Fleet results are measured separately.** See the multi-agent RL section
   below, whose learned robots use route arrows from the map and classical goals.
