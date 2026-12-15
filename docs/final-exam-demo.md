# Final exam - story, slide outline and run sheet

For the external examiners. Written 2026-12-15 after the guides found the
earlier demos hard to follow. Every result quoted here comes from a file in
`data/`, named next to it. Decision speed was only checked quickly and not
saved, so it is not to be shown as a result. The unseen-floor check is saved
(`data/unseen_floor/`).

## Why the earlier demos were hard to follow

1. **Two stories at once.** The title promises reinforcement learning (RL) for
   robot navigation, but the website opened with FloorCheck, a fleet-planning
   tool driven by the classical planner. An examiner who reads the title asks
   "where is the RL?"
2. **Too many numbers, no headline.** The last deck showed about fifteen
   figures and no single finding.
3. **Different numbers in different places.** The test count was 299 on the
   slides and 391 in the README; it is 414 now.

The fix: **one question, three answers, then the practical use.**

## The story in one breath

> Warehouse robots have to deliver through changing aisles on a battery. The
> usual method, A*, searches the whole map for a route and replans every step.
> **Can a robot that is never given a route, only the cells around it and a
> few numbers about its target and battery, learn the same job by trial and
> error, and where does it fail?**

Say exactly what the robot sees, because examiners read the observation table:
a 5x5 patch of the cells around it, its own position, its target's position
and direction, the distance to the target *around the shelves*, its battery,
whether it carries a parcel, and the direction and distance to the nearest
charger (37 numbers, `docs/rl-formulation.md`). The two distances are worked
out from the floor plan, so the robot gets a hint of how far it is, but never
the route, and moving obstacles are not in that distance. Do not say "it sees
only a 5x5 patch".

Three answers, always in this order:

| # | Answer | Evidence |
|---|---|---|
| 1 | **Yes, on a fixed floor.** PPO drives the same shortest paths as A*, 30/30, on all three static floors. A* is provably optimal there, so matching it is the ceiling. | `data/results/` - 19.60 / 27.87 / 44.37 steps for both |
| 2 | **It trades safety for speed in traffic.** PPO is 1.6 steps quicker (28.93 vs 30.50) but bumps 0.47 times a run, against 0 for A*. Total reward is tied (49.67 vs 50.02). | `data/results/` |
| 3 | **A reward can teach the wrong thing.** With a tight battery the first reward made dying pay (+33 on average), so PPO never charged: 0/30. Fixing the reward took it to 27/30, and 82/90 over three seeds with the best checkpoint. A* is still better (30/30). | `data/results/`, `data/stability/` |

Then: **"Here is what this is for."** The simulator that made a fair
comparison possible is also a tool for checking a robot plan before buying
robots (FloorCheck). This is the practical-use slide; it is not the RL result.

### What not to say

- "RL beats A*." It does not, and the project never claims it.
- "RL is faster to compute." A quick check on 2026-12-15 (not saved in the
  repository) found A* quicker per move than PPO, and both well under a
  millisecond. Speed is no argument either way.
- "The team-trained robots beat the rule." The preregistered verdict allows
  only: *PPO learned what a short written rule already does, and the rule is
  simpler* (`docs/marl-preregistration.md`).
- "The fleet page is RL." By default it is A* with classical dispatch.
  Learned drivers can be chosen, but orders and charging are always classical.

## Slide outline (about 7 minutes)

Built on the coordinator's six headings, so it fits the guideline. Each member
presents some RL, because examiners ask RL questions to everyone.

| # | Heading (coordinator) | Slide | What it shows | Presenter |
|---|---|---|---|---|
| 1 | Title | Title | Title, team, USNs, guide, college | all |
| 2 | Problem and objectives | The problem | One picture of a warehouse floor. Robots, parcels, chargers, moving traffic. No RL words yet. | Goutam |
| 3 | Problem and objectives | The question | The one-breath question above, and the four objectives: simulator, RL formulation + PPO, fair comparison with A*, a website to show it. | Goutam |
| 4 | System design | How a robot learns here | State = 5x5 patch, position, target direction and around-the-shelves distance, battery, carrying flag, nearest charger (37 numbers). Actions = up, down, left, right, wait. Reward = progress, pickup +5, delivery +20, minus step, bump, energy, battery penalties. One diagram: robot acts, gets reward, PPO updates. | Goutam |
| 5 | System design | Architecture | Config -> simulator -> environment -> PPO / A* / BFS -> analytics -> website. One line: the simulator reports facts, only the environment gives reward, so every controller runs on identical dynamics. | Prerana |
| 6 | Results | Answer 1 and 2 | One table: static floors (tie), moving traffic (quicker but bumps). Note: A* gets the whole map and every moving obstacle; PPO gets its 37 numbers and no route, so the comparison favours A*. | Prerana |
| 7 | Results | Answer 3: the battery trap | Before: robot dies at step 30 with +21.60 reward on the screen, because dying paid. After: penalty 60 + reserve term, 0/30 -> 27/30. This is the slide examiners remember. | Prerana |
| 8 | Results | Is it reliable? | 3 training seeds per policy: findings hold. Ablation: without progress shaping 45/90 succeed instead of 90/90. DQN also 30/30, so the task is not tuned to PPO. 414 tests, 540/540 published episodes reproduce. | Srushti |
| 9 | Conclusion | What it is for | FloorCheck: Plan A battery (67 moves a charge) looks fine on paper, 0 of 90 test runs finish and 1,021 of 1,050 robots run flat; Plan B (175 moves) 90 of 90, none flat (`data/fleet/reliability.json`). | Srushti |
| 10 | Conclusion | Conclusion and limits | Three answers in one line each. Limits, said plainly: software only, never compared with a real warehouse; battery PPO 82/90, not 90/90; robots learn moves, rules still assign orders and charging. | Srushti |
| 11 | Work progress | Status | Built, tested, report written, everything in git. Future scope: obstacle-density sweep, learned dispatch and charging, real robots/ROS. | Srushti |

Optional slide: "It learned a skill, not a map". The policy trained only on
the 21x15 floor delivered 179 of 180 episodes on the two floors it never saw,
across three seeds; seed 0 matched A*'s 44.37 steps on the 31x21 floor. Say the
other half too: the policy trained on the small 15x11 floor did not carry over
(86 of 180). Source: `data/unseen_floor/summary.json`, run with
`scripts/run_unseen_floor_study.py`.

Rules for every slide: one message in the title, at most one table or picture,
no more than three numbers in large type.

## Live demo (about 6 minutes)

Start the app with live training switched on (see *On the day* below). Browser
at 100% zoom, full screen (F11). **Train live** must appear in the top menu:
it shows only when the backend is running with live training on.

| # | Who | Click | Say | If it goes wrong |
|---|---|---|---|---|
| 1 | Goutam | **Train live** -> Floor *default*, steps *300000* -> **Start training**. Let it run while you talk. | "Eight robots learning from scratch, on this laptop, now. The bold line is the current attempt. Watch the reward curve on the right climb." Takes about a minute and a half on the project laptop when plugged in. | If **Train live** is missing from the menu, the backend was started without live training: skip to step 2 and show the learning curve on **The research -> Findings** instead. |
| 2 | Goutam | **The research -> Findings** -> *2. Standard warehouse* -> **Trained AI** -> **Play**. Then **Route planner** -> **Play**. | "Same delivery, same 31 steps. A* searched the whole map for this route; PPO was never given a route, it picked each move from what is around it." | Recordings are files; works without the backend. |
| 3 | Prerana | Same page -> *4. Moving traffic* -> **Trained AI**, then **Route planner**. | "PPO squeezes past traffic and bumps; A* waits and goes round. Average: 28.93 vs 30.50 steps, 0.47 vs 0 bumps." | Same as 2. |
| 4 | Prerana | **The research -> How it was built** -> *Reward function, on a real episode* -> **5. Tight battery, first attempt** -> drag the step slider to the end. Then **5. Tight battery, after the fix**. | "Step 30: battery depleted, and the total is still +21.60. Dying paid, so the robot learned to die. We raised the penalty to 60: now it charges and delivers." | Static data; always works. |
| 5 | Prerana | Back to **Train live**: the run has finished. | "Ninety seconds ago these robots wandered. Now they drive straight to the goal. That is the learning." | If it is still running, say how far it has got and move on. |
| 6 | Srushti | **Watch it run** -> **Run the example**. | "Ten robots, the large floor, a tight battery, 20 orders. The nearest free robot takes each order. Driven by the route planner; this is the practical use, not the RL result." | Needs the backend. If it fails, show the recorded floor on **Home**. |
| 7 | Srushti | **Home** -> scroll to *Same warehouse. One change to the battery.* | "Plan A looks fine on paper and fails in every test run. That is what the simulator is for." | Static data; always works. |

Testing, if the examiners ask for it (the coordinator's guideline does):
`python -m pytest` in a terminal -> **414 passed**. Type it without `-q`: the
project already adds `-q`, and a second one hides the summary line.

## The night before: prove it works

From the repository root:

```powershell
git status                               # clean, apart from graphify-out/
python -m pytest                         # 414 passed
.\start_demo.ps1 -Verify                 # 8/8 live-floor scenarios, 540/540 episodes
```

`start_demo.ps1 -Verify` checks everything, then starts a backend (port 8000)
and the website (port 5190) **without live training**. When it has started,
stop both with the `Stop-Process -Id ...` line it prints. Then do one full
rehearsal using the steps below, on the laptop you will present from, with
the charger plugged in (training is slower on battery power).

## On the day: start the app with live training

Close every other copy of the project and anything on ports 8000 and 5173.
Then, from the repository root, in one PowerShell window (the backend):

```powershell
cmd /c "set WAREHOUSE_LIVE_TRAINING=1&& python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"
```

and in a second window (the website):

```powershell
npm run dev --prefix frontend
```

Open `http://localhost:5173`. **Train live** must be in the top menu. Do not
use `start_demo.ps1` on the day: it starts a second backend on port 8000
without live training. These two commands are the ones checked on
2026-12-15.

## Questions examiners are likely to ask

Every member should be able to answer all of these, not only the module owner.
Longer answers are in `docs/demo-script.md`.

| Question | Short answer |
|---|---|
| Where is the RL in FloorCheck? | The RL is the navigation research (answers 1-3). FloorCheck is the same simulator used as a planning tool; its fleet runs A* by default. |
| Why use RL if A* is optimal? | On a fixed, fully known map you would not. The question was whether a robot that is never given a route can learn to drive as well, and where it breaks. It matches A* on fixed floors; where it fails (battery, bumps) is a finding, not hidden. |
| Doesn't the distance in the observation give the map away? | Partly, and we say so. It is one number per step, the distance to the target around the shelves, computed from the floor plan. It tells the robot how far, not which way round, and moving obstacles are not in it. Without the progress reward built on it, only 45 of 90 runs succeed. |
| Didn't it just memorise the map? | Not when trained on the 21x15 floor: on the two floors it never saw it delivered 179 of 180 episodes across three seeds, and seed 0 matched A* on the larger 31x21 floor. Trained on the small 15x11 floor it did not carry over (86 of 180), so the training floor needs enough variety (`data/unseen_floor/`). |
| What is PPO? | An actor-critic method. The actor picks moves, the critic estimates how good a state is. The advantage says how much better an action was than expected. Updates are clipped so the policy changes only a little each time, which keeps training stable. |
| What is reward shaping? | Extra reward for getting closer to the target, from a potential function (Ng et al., 1999), so the robot gets feedback before it reaches the goal. Without it only 45 of 90 runs succeed. |
| Why did the battery fail first? | The -10 penalty for running flat was cheaper than the pickup and progress reward banked first, so dying scored +33 on average. The policy was right for that reward; the reward was wrong. |
| Is it one lucky run? | No. Three training seeds per policy, 30 paired test episodes each, 95% confidence intervals. |
| Why PPO and not DQN? | Stable with a dense reward and five actions, no replay buffer. DQN was tried as a check: 30/30 on three seeds. |
| Is the multi-robot part RL? | By default no: A*, nearest-robot dispatch, charging rules. A team-trained policy (IPPO/MAPPO) can drive instead. The Findings table shows it finishing more runs than the written rule at 8 robots (40 vs 34 of 40), but at 5 robots the rule also finished 40 of 40, and the test we fixed before training required a win at both sizes. So the only claim we make is that PPO learned what a short rule already does, and the rule is simpler (`docs/marl-preregistration.md`). |
| Is RL faster? | No. Both decide a move in well under a millisecond, and A* was the quicker of the two in a quick check. Speed is not the point of the comparison. |
| What is not done? | Real robots, real warehouse data, learned order assignment and charging, battery PPO at 90/90, an obstacle-density sweep. |
