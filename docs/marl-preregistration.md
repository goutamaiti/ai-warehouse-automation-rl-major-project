# Multi-agent RL: what was decided before training

Committed before the first training run, so that the claims cannot be fitted to the
results afterwards. The git history shows the order. Anything changed later goes in
the log at the bottom, with its date and reason.

## The question

A warehouse stops when two robots meet in a narrow aisle and neither gives way. Each
robot has a map with arrows to where it is going, and the arrows come from ordinary
shortest-path search. A map cannot say what to do when someone is in the way. So can
robots that see only the cells around them learn to share the floor?

What is learned is **traffic behaviour**, and only that:

- The route comes from the map. The arrows are a static shortest-path field and never
  change when other robots move. It may not be claimed that RL learned to navigate.
- The classical dispatcher assigns orders, and the classical rule chooses each robot's
  goal: its task, a charger or a waiting cell.
- A* keeps its advantage: it plans around every other robot's position. Beating A* is
  not a goal, and a result that beats it gets audited before it is believed.

## The method

One policy is shared by every robot. PPO trains it with each robot as one slot of a
Stable-Baselines3 vectorised environment, so no new algorithm code is needed.

- **MAPPO**: the critic also sees a summary of the whole floor during training. The
  actor never reads it, which a test proves, and it is zeros at execution.
- **IPPO**: the identical network with that summary blanked, so the only difference
  between the two is what the critic sees.

Five training seeds per arm (100-104), 10M robot-steps each. If validation is still
rising at 10M, every run in that arm is extended once to 15M, never only the promising
ones. Reward weights are reasoned starting values and may change in at most three
logged rounds, using tuning seeds only.

## Who it is compared with

Every run below gets the same floor, starting cells and 40 orders, with the same
dispatcher and goal rule:

| Driver | Learns | Knows |
|---|---|---|
| A* | No | The whole map and every robot |
| Single-robot PPO hybrid | Alone | Sees peers as moving obstacles |
| Follower: the arrows plus 10% random moves | No | Same view as the trained policy |
| Local rule: about 30 lines in `baselines/signpost_rules.py` | No | Same view as the trained policy |
| IPPO, MAPPO | Together | Its own view only |

The local rule was tuned on seeds 0-4 only and frozen here. It is strong: on those
seeds, against A*'s 428, 271 and 194 steps at 3, 5 and 8 robots, it finished 5/5, 5/5
and 4/5 runs at a median of 436, 301 and 212 steps. It must not be weakened later.

## Seeds

| Seeds | Use |
|---|---|
| 0-4 | Debugging and tuning |
| 1000-1009 | Tuning and choosing checkpoints |
| 2000-2009 | First test, opened once |
| 3000-3029 | Second test, opened once, after the first |
| 100-104 | Training runs, whose episodes use seeds above 10,000,000 |

If anything changes after the first test is opened, those seeds count as tuned on and
only the second test is an honest number.

## What is measured

- **Runs finished**, out of 10 or 30.
- **Median steps with failures counted at 6,000**, so a run that fails can never look
  fast. A median over finished runs alone is never reported by itself.
- Secondary: orders delivered, how each run ended, flat robots, refused moves,
  wrong-way attempts, and a two-robot head-on test in every corridor of the 21x15 floor.

Every training seed is shown. The headline is the median seed, never the best. With 10
seeds, 8/10 and 10/10 cannot be told apart statistically, so comparisons wait for the 40
seeds of both tests together.

## What counts as success, fixed now

The test that matters is the two-way 21x15 floor at 5 and 8 robots. The 46x30 floor is
secondary, because a follower with no learning already finishes there.

- **P1.** On seeds 2000-2009 the median training seed finishes at least 9/10 at 5 robots
  and 8/10 at 8 robots, with failure-counted medians below the hybrid's 431 and 501.
- **P2.** Over all 40 test seeds, at least 4 of 5 training seeds finish more runs than
  the hybrid at both sizes.
- **P3.** The same as P2, against the local rule.
- **P4.** No wrong-way move is executed, and flat robots are no worse than the hybrid.

## What may then be said

| Result | Claim |
|---|---|
| P1, P2, P3 and P4 | Robots learned traffic behaviour better than a written rule |
| P1, P2 and P4, not P3 | PPO learned what a short rule already does, and the rule is simpler |
| P1 or P2 fails | A negative result, published as one. The Live floor is not given this option |

MAPPO is called better than IPPO only if it finishes more runs at both sizes on the 40
seeds. Otherwise the report says no benefit was measured. Live-floor combinations are
limited to those that passed.

## Log of changes

- **2026-11-01.** The laptop crashed with Windows stop code 0x113, a graphics driver
  failure, with all five MAPPO runs at about 4.4M of 10M robot-steps. No test seed had
  been opened. The five IPPO runs had already finished and passed an integrity check,
  so they stand. All five MAPPO runs restarted from zero with the same seeds, so that
  every run is one uninterrupted training. The partial runs are kept as
  `crashed_mappo_s*` and are not used for anything.
- **2026-11-01.** The head-on test covers the 6 neighbouring corridor pairs on the 21x15
  floor with three free cells beyond each end, 10 repeats each, not every corridor cell
  as first written. It ran after both test sets. PPO drives the hybrid here because the
  trip is a task leg.
- **2026-11-01.** The Live floor model was chosen after the test sets had been run, using
  only tuning scores and the head-on test. The first choice, the top tuning score, was
  dropped when it resolved 15 of 60 head-on cases.

## Result

P1, P2 and P4 passed for both arms. P3 failed for both, because the written rule also
finished 40 of 40 at 5 robots. So the permitted claim is the second row of the table
above: PPO learned what a short rule already does, and the rule is simpler. MAPPO showed
no measured benefit over IPPO. Full tables are in `docs/experiments.md`.
