# Project status - phase by phase

Checked against the project memo's 10-week plan on 2026-10-30; test count,
report and live-training items brought up to date on 2026-12-15. `[x]` means built
and verified; `[ ]` means not done, with the reason. Numbers come from
`data/results/`, `data/seeds/`, `data/training/` or the verify scripts.

## Week 1 - Research and setup
- [x] Research question and scope fixed (software-only; PPO primary, A* main baseline)
- [x] Literature survey - 7 papers (Demo-1 and Demo-2 decks, slides 5-7)
- [x] Architecture designed and documented (`docs/architecture.md`)
- [x] Git repository, `requirements.txt`, `pyproject.toml`, CI (`.github/workflows/ci.yml`: pytest + dashboard build)

## Week 2 - Simulator
- [x] 2D grid warehouse: walls, shelves, aisles, storage/pick points, packing stations, charging stations
- [x] Procedural layouts driven by one YAML file per scenario (`configs/`)
- [x] Robot movement, collision detection, layout validation (reachability)
- [x] Terminal renderer (`simulation/renderer.py`)
- [x] Hand-drawn layouts (`layout_from_grid`, Test a plan page)

## Week 3 - RL environment
- [x] Gymnasium environment, passes the API checker
- [x] 37-value local observation (5x5 patch + scalars), 5 discrete actions
- [x] Shaped reward with 10 terms, potential-based progress term
- [x] Two reward traps found and fixed (loitering bonus, delivery-step penalty), with regression tests
- [x] Shaping-invariance limit identified and documented (gamma 1.0 vs PPO 0.99)

## Week 4 - RL training
- [x] PPO (Stable-Baselines3) training pipeline, model save/load, checkpoints, best-model
- [x] Six policies trained, one per scenario
- [x] Learning curves exported from the training logs (3 runs with logs kept)
- [x] DQN validation on `default`: 30/30 on training seeds 0, 1 and 2, same budget as PPO (`data/dqn/`)

## Week 5 - Tasks
- [x] Pickup and delivery, task generation, task completion
- [x] Multiple tasks per episode (battery scenarios: 2)
- [x] Task queue (multi-robot Live floor)
- [x] Task priorities: normal/urgent; urgent dispatched first; per-priority turnaround (urgent 57.7 vs 194.0 ticks under load)

## Week 6 - Advanced navigation
- [x] Static obstacles
- [x] Dynamic obstacles (8 moving, random walk)
- [x] Battery: capacity, per-move and idle cost, charging stations, charging process
- [x] Battery-aware classical controller (detours to charge)
- [x] Battery-aware RL - diagnosed (dying paid under the original reward) and fixed: 0/30 -> 27/30

## Week 7 - Evaluation
- [x] A* and BFS baselines (full map, replanning every step)
- [x] Paired evaluation: 30 episodes, seeds 1000-1029, identical for every controller
- [x] Metrics: success, steps, path length/efficiency, collisions, energy, charging, idle, reward, 95% CIs
- [x] Six scenarios in complexity order
- [x] Three training seeds per policy (`data/seeds/summary.md`)
- [x] All 540 published episodes reproduce exactly with the current code
- [x] Reward-weight ablation: 5 terms x 3 seeds on `dynamic_obstacles` - progress shaping (45/90 without it) and collision penalty (2.3x collisions without it) matter; energy/step/waiting no measurable effect (`data/ablation/`)
- [x] Unseen-floor check: trained on 21x15, 179 of 180 delivered on the two floors it never saw; trained on 15x11, 86 of 180 (`data/unseen_floor/`)
- [x] Dijkstra baseline: identical routes to BFS on all 180 episodes; A* searches 2.8-4.0x fewer cells (`data/dijkstra/`)

## Week 8 - Dashboard
- [x] React website under the working name FloorCheck: Home, Test a plan, Watch it run, The research, in plain language
- [x] Dashboard: replays, per-step reward breakdown, results chart (one metric at a time, 95% CI brackets), learning curves
- [x] Live floor: multiple robots, add a product, nearest-robot dispatch, live stream
- [x] Live-floor queue table: every product in order with pickup, station, robot and status, ticked when delivered
- [x] Battery-constrained rules refused on the 46x30 floor (battery too small: median cycle 66 moves vs 67 on a full charge; measured 0 of 90 runs finished; the floor now has its own rules)
- [x] Editor: paint a warehouse, run it (backend or in-browser sandbox)
- [x] Info: method explained, reward walked step by step on a real recording, results read live
- [x] One shared cell vocabulary (marks, not shades) across every map

## Week 9 - Integration and testing
- [x] FastAPI backend (16 endpoints), hostile-input hardened (fuzzed: no 5xx, no traceback leaks, no path traversal)
- [x] 414 automated tests, including a 50-test frozen-contract tripwire (re-counted 2026-12-15)
- [x] `run_test_cases.py` - 27 demo test cases (functional, input validation, error handling), expected vs actual, against the live API: 27/27 (`docs/test-cases.md`)
- [x] `verify_live_floor.py` - 8 scenarios, 112/112 products, nearest robot, correct cells
- [x] `verify_single_robot.py` - every scenario x controller, same PPO models as published, 540/540 episodes
- [x] `stress_live_floor.py` - 120 runs (3-8 robots, 3 arrival patterns, 4 seeds, both floors): 120/120
- [x] Bug sweep: 13 defects found and fixed across fleet, engine, API and validators

## Week 10 - Documentation and demo
- [x] README with status, results, limitations
- [x] `docs/`: architecture, RL formulation, experiments, deployment, demo run sheet, this status
- [x] Demo-2 deck, 21 slides (`presentation/Second_Project_Demo.pptx`)
- [x] Final-demo deck, 6 slides per the coordinator's guideline, with real portal screenshots; checklist in `docs/final-demo.md`
- [x] One-command demo launcher with port checks and `-Verify` (`start_demo.ps1`)
- [x] Viva question bank with measured answers (`docs/demo-script.md`)
- [x] Final project report - written in the department template (kept outside the repository, under `Project_Report/ECE_format/`); guide's designation still to be filled in
- [x] Architecture diagrams as images for the report - system architecture, experiment data flow, use case and Live-floor sequence diagrams are figures in the report
- [x] Final-exam demo plan and slide outline for the external examiners (`docs/final-exam-demo.md`)

## Extensions beyond the plan
- [x] Multi-robot fleet (classical): shared queue, nearest-robot dispatch by path distance, charger zones and waiting points, deadlock detection, yielding, battery hysteresis
- [x] Realistic 46x30 robotic-fulfilment floor: 300 pods, 306 pick points, 8 stations, 8 chargers, one-way lanes (no blocking benefit once counted fairly, about 6% less throughput; the earlier 5.8x was withdrawn)
- [x] 46x30 traffic rules, stuck-robot warning and its own battery rules: 90/90 held-out runs delivered everything, 0 of 1,050 robots flat (`data/fleet/`)
- [x] Deployed to Vercel from `main` (static; the Live floor needs the local backend)
- [x] Single-robot PPO on the Live floor as a hybrid, 21x15 floor only, measured against A* (`data/fleet/ppo_fleet.json`)
- [x] Multi-agent RL: IPPO and MAPPO trained and tested on 40 unseen seeds, preregistered in `docs/marl-preregistration.md`, results in `data/marl/`
- [ ] Learned order assignment and charging - future scope
- [x] Battery policy reliability: best-checkpoint selection 72/90 -> 82/90 (30 / 27 / 25), camping gone; seed 0 matches A* (`data/stability/`)
- [ ] Battery policy at 90/90 - lower learning rate tried and rejected (36/90); longer runs / more seeds are future scope

## Explicitly out of scope
Physical robots, ESP32/Arduino/Raspberry Pi, sensors, ROS/ROS2, 3D simulation,
computer vision. Software simulation only, by design.
