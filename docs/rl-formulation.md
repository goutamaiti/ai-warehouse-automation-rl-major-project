# RL formulation

This document is the reference for the viva: it states the MDP precisely and
explains *why* each design choice was made.

## The MDP

| Element | Definition here |
|---|---|
| Agent | One virtual warehouse robot |
| Environment | A 2D grid warehouse with shelves, stations and moving traffic |
| State (internal) | Robot cell, battery, payload flag, task status, obstacle cells, step count |
| Observation | 37-dimensional vector (below) - strictly less than the full state |
| Action | 5 discrete actions: up, down, left, right, wait |
| Reward | Weighted sum of the terms below |
| Episode end | All tasks delivered (success), battery empty (failure), or step budget exhausted (truncation) |
| Discount | gamma = 0.99 during PPO training |

The problem is *partially observable*: the agent sees a 5x5 patch around itself
plus a handful of task/battery scalars, not the whole map. Two of those scalars,
the shortest-path distances to the target and to the nearest charger (indices 6
and 11), are worked out from the floor plan, so the agent knows how far it has
to go but is never given a route, and moving obstacles are not part of that
distance. This is deliberate - it is close to a real robot that has a floor plan
and local sensing, and it keeps the comparison against a full-information A*
planner meaningful.

## Observation vector (37 values)

| Index | Feature | Range | Why it is there |
|---|---|---|---|
| 0-1 | Robot row, column (normalised) | [0, 1] | Absolute position in the warehouse |
| 2-3 | Target row, column (normalised) | [0, 1] | Where the current leg ends |
| 4-5 | Target offset (target - robot) | [-1, 1] | Direction to drive, the most useful single cue |
| 6 | Shortest-path distance to target | [0, 1] | Distance *around* shelves, not through them |
| 7 | Battery level / capacity | [0, 1] | Needed for any battery-aware behaviour |
| 8 | Carrying a package | {0, 1} | Distinguishes the pickup leg from the delivery leg |
| 9-10 | Offset to the nearest charger | [-1, 1] | Lets the policy find a charger without a map |
| 11 | Shortest-path distance to that charger | [0, 1] | Together with 7, enough to decide "charge now?" |
| 12-36 | 5x5 local occupancy patch | {0, 0.5, 1} | 0 free, 0.5 dynamic obstacle, 1 wall/shelf/out of bounds |

`WarehouseEnv.observation_labels()` returns exactly this list, so any index can
be named at run time.

Everything is normalised into [-1, 1] so no feature dominates the input scale
of the network. The distance normaliser is a constant computed once from the
static map (the longest station-to-cell distance), never a per-episode value -
otherwise the same physical distance would mean different numbers in different
episodes.

## Action space

`0 up, 1 down, 2 left, 3 right, 4 wait`.

Pickup, delivery and charging happen **automatically** when the robot stands on
the right cell. Explicit actions for them were considered and rejected: they
would enlarge the action space by 60% without changing the navigation problem
that this project studies, and they introduce a failure mode ("robot on the
right cell that never presses the button") that is not interesting research.

`wait` is kept because it is genuinely useful - it is the correct action when a
moving obstacle blocks the only aisle, and it is how the robot charges.

## Reward function

```text
r = - step_penalty
    + progress_weight * (gamma_s * Phi(s') - Phi(s))     [potential shaping]
    + (gamma_s * Phi_b(s') - Phi_b(s))                   [battery reserve, optional]
    + pickup_reward        if a package was picked up
    + delivery_reward      if a package was delivered
    - collision_penalty    if the robot drove into a wall, shelf or obstacle
    - wait_penalty         if the action was "wait"
    - energy_weight * energy_used_this_step
    - battery_depleted_penalty   if the battery hit zero
    - timeout_penalty            if the step budget ran out
```

Default weights (`configs/default.yaml`): step 0.05, progress 1.0, pickup 5,
delivery 20, collision 1.0, wait 0.1, energy 0.02, battery 10, timeout 5.

**These are starting values chosen by reasoning, not the output of a
hyper-parameter search.** Any claim that they are good must come from an
ablation experiment that is actually run.

### Potential-based shaping, and the trap in it

The progress term uses `Phi(s) = -shortest_path_distance(s, target)`. Ng,
Harada and Russell (1999) proved that a shaping term of the form
`F(s, s') = gamma * Phi(s') - Phi(s)` does not change the optimal policy, which
is why this form was chosen over an ad-hoc "reward for getting closer".

Two traps were found and fixed while building this, both worth being able to
explain:

1. **`gamma_s < 1` pays the robot to loiter.** If the robot does not move,
   `F = gamma*(-d) - (-d) = d * (1 - gamma)`. With `d = 20` and
   `gamma = 0.99` that is `+0.2` per step, which is *more* than the 0.05 step
   penalty: standing far away from the goal becomes profitable. The project
   therefore uses `shaping_gamma = 1.0`, so standing still is worth exactly 0
   and the step penalty dominates. Regression test:
   `tests/test_env.py::test_waiting_far_from_the_goal_is_never_profitable`.
2. **A goal that jumps breaks the telescoping sum.** When the target changes
   (pickup completed, or a new task is generated) the potentials of the old and
   the new goal are not comparable, so the shaping term is skipped on that
   step. For the same reason a finished task keeps reporting its drop-off as
   the target instead of falling back to the pickup point - otherwise the
   delivery step would be charged for "moving away" from the goal it just
   reached, cancelling the delivery reward. Regression test:
   `tests/test_env.py::test_delivery_step_is_not_punished_by_the_shaping_term`.

### The limit of the invariance guarantee (known, not fixed)

Ng et al.'s result has two conditions this project does not fully meet, and an
examiner may reasonably ask about both:

1. **The shaping gamma must equal the learner's gamma.** Trap 1 above is
   avoided by setting `shaping_gamma = 1.0`, but PPO optimises a return
   discounted at `gamma = 0.99`. The shaping therefore telescopes exactly for
   the *undiscounted* return only. Under the discounted return it does not
   cancel out, and it can prefer some trajectories over others with the same
   start and end. A code audit measured this: three A* trajectories with
   identical start and end states, differing only in 0, 20 or 60 leading WAIT
   actions, all collect +38.0 of undiscounted shaping, but 31.6, 25.9 and 17.3
   discounted at 0.99.
2. **The potential must be zero at terminal states.** On a successful delivery
   it is (the robot stands on its target, so `Phi = 0`). On a failed one
   (battery flat or timeout) the robot is somewhere else, so `Phi != 0` and the
   episode keeps a shaping total of `d0 - dT` that depends on where it stopped.
   The same holds for the battery-reserve potential below.

So the honest statement is: **the shaping is policy-invariant for the
undiscounted objective, and close to it, but not exactly, for the 0.99-discounted
objective PPO actually optimises.** The trade was deliberate - matching the
gammas brings back the loitering trap unless the step penalty is raised above
`max_distance * (1 - gamma)` (0.27 on `default`, 0.45 on `complex_static`, vs
the 0.05 used) - but it was not quantified when the reward was designed.

Correcting it means changing the reward (shaping gamma 0.99 with a larger step
penalty, and `Phi = 0` on terminal transitions) and **retraining every policy**,
so every committed result would change. That has not been done; every number in
`data/results/` was measured with the reward exactly as described on this page.

### The second potential: battery reserve

`battery_reserve_weight` is 0 in `configs/default.yaml` and in every scenario
that predates it, so the term is inert unless a scenario switches it on
(`battery_tuned.yaml` does). When active:

```text
Phi_b(s) = -w * max(0, safety * d_charger(s) * move_cost - battery(s)) / capacity
```

Read it as *the charge the robot is short of what it needs to still reach a
charging station*, as a fraction of a full battery. It is exactly 0 while a
charger is comfortably in reach, so it contributes nothing during ordinary
navigation - measured: on an A* episode of the battery world the term is 0 on all
64 steps, while on the old failing PPO policy it fires on 12-20 steps out of 30.

It is a function of state alone, so it is a legitimate potential and the Ng,
Harada & Russell (1999) result applies to it as well, within the limit set out
above: for the undiscounted objective **it cannot change which policy is
optimal.** What it changes is the credit-assignment distance. Without
it, "drove past the last charger at 12% charge" and "battery flat" are forty
steps apart; with it, the mistake is charged immediately.

Why not simply pay a bonus for charging? Because that is farmable: the robot
could step off a charger and back on to collect the bonus repeatedly. A
potential-based term telescopes, so any loop returning to the same state pays
exactly zero. Regression test:
`tests/test_env.py::test_battery_reserve_shaping_cannot_be_farmed_by_a_round_trip`.

### Why the depletion penalty had to change

Potential-based shaping cannot rescue a broken objective, and on
`battery_constrained` the objective was broken: dying was *profitable*. The
measured evidence is in `data/results/battery_constrained_ppo_vs_baselines.json`
- 30/30 episodes ended in `battery_depleted`, zero charging events ever, and yet
every episode scored positively (21.6 to 44.6, mean 33.13). With the old penalty
of 10 already subtracted, a dying episode banked up to 54.6 beforehand: one
pickup (5), one delivery (20) and roughly 27 of accumulated progress shaping.

So the agent was not failing to learn. It was correctly maximising a reward
function that paid it to deliver one package and expire. The penalty has to
exceed everything an episode can bank, which is what
`battery_tuned.yaml` sets it to (60).

This is the only part of the fix that moves the optimum. The shaping term
deliberately cannot, which is why the two are separated into two scenarios and
measured independently - see `docs/experiments.md`.

### Reward-hacking checklist

| Question | Answer in this design |
|---|---|
| Can the agent farm the progress term by oscillating? | No: shaping telescopes, a step towards and a step back sum to 0, and each step costs `step_penalty`. |
| Can it profit from standing still? | No, see trap 1 above. |
| Can it profit from colliding? | No: a collision costs reward and makes no progress. |
| Can it avoid the timeout penalty by dying early? | Battery depletion costs more (10) than a timeout (5). |
| Is charging exploitable? | Charging gives no reward of its own; it is only worth it because it prevents the depletion penalty. |
| Can it profit by dying after partial progress? | Not under `battery_tuned`. Under the original `battery_constrained` weights it **could**, and did - see above. |
| Can it farm the battery-reserve term? | No: it is potential-based, so any state cycle sums to 0. |

## Algorithms

| Algorithm | Role |
|---|---|
| **PPO** | The main learned policy. Actor-critic, clipped objective, MLP (128, 128) over the 37-value observation. |
| A* | Classical baseline with full map knowledge, replans every step around visible obstacles. |
| BFS | Uninformed baseline; same path length as A* on a uniform-cost grid, used to measure what the heuristic saves. |
| Random | Sanity floor: shows the task is not solvable by chance. |

PPO was chosen over DQN because the action space is small but the reward is
dense and shaped: PPO's on-policy updates are stable with dense rewards, need
no replay buffer, and Stable-Baselines3's implementation is well documented,
which matters for a project that has to be explained rather than just run.

## What PPO cannot be expected to beat

A* is optimal on a static grid with full knowledge. On the static scenarios the
honest expectation is that PPO *matches* it at best. The interesting question
is what happens when the world moves and the planner's assumptions weaken - see
`docs/experiments.md` for what was actually measured.
