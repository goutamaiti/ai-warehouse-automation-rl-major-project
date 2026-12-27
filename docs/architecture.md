# Architecture

## Layering

The system is built as five layers. Each one only knows about the layer below
it, which is what makes it possible to swap the controller (PPO, A*, BFS,
random) without touching the world, and to run training with rendering off.

```text
   Measured results                         Live floor

   analytics/runner, data/results           3D site (frontend/)
          |                                        |  HTTP, event stream
   Controllers (PPO, A*, BFS)               FastAPI (backend/)
          |                                        |
   Gymnasium environment                    Fleet controllers (A*, PPO, multi-agent RL)
   (observation + reward)                          |
          |                                        |
   simulation/engine.py                     simulation/fleet.py + dispatch.py
   one robot                                many robots, one order queue
          +--------------------+-------------------+
                               |
            layout  |  robot  |  tasks  |  obstacles
```

### Who owns what

| Concern | Module | Notes |
|---|---|---|
| Static map (walls, shelves, stations) | `simulation/warehouse.py` | Immutable for the whole episode |
| Grid helpers, BFS distance fields | `simulation/navigation.py` | Shared by env, planners and analytics |
| Robot state and battery bookkeeping | `simulation/robot.py` | Holds state, never decides anything |
| Delivery tasks | `simulation/tasks.py` | Seeded generation, status transitions |
| Moving traffic | `simulation/obstacles.py` | Random walk or patrol |
| **All dynamics** (move, collide, pick up, deliver, charge, time out) | `simulation/engine.py` | Returns facts, not rewards |
| Observation vector and **reward** | `environment/warehouse_env.py` | The only place a reward exists |
| Classical planners | `baselines/astar.py`, `baselines/bfs.py` | Pure functions on a blocked grid |
| Classical controller (battery-aware, replanning) | `baselines/controller.py` | Drives the env like a policy |
| PPO training / evaluation | `rl_agent/` | Stable-Baselines3 |
| Episode loop, metrics, reports | `analytics/` | One loop shared by every controller |
| Text and JSON rendering | `simulation/renderer.py` | Read-only consumer of the state |
| Several robots on one floor | `simulation/fleet.py`, `simulation/dispatch.py`, `simulation/zones.py` | Shared order queue, nearest free robot, charger zones |
| Live floor | `backend/services/fleet_session.py` | One running floor; served by `backend/api/fleet.py` |
| 3D scene | `frontend/src/floor3d/` | Draws the simulator's frames and decides nothing |
| Panels over the scene | `frontend/src/App.jsx`, `frontend/src/components/` | Set-up, controls, figures, robots, orders |
| Recorded run | `data/fleet/recorded_run.json` | Played when no simulator is running; `scripts/run_fleet_studies.py recorded_run` |

## Why the reward lives outside the engine

`WarehouseSimulation.step()` returns a `StepOutcome` - a record of *what
happened* (moved, collided with a wall, picked up, delivered, energy used,
distance before/after). It contains no reward.

The environment converts that record into a scalar. Two consequences:

* Reward-shaping experiments only ever touch `environment/warehouse_env.py`
  and `configs/*.yaml`; the physics cannot drift while you tune the reward.
* The classical controllers run on the same engine and are scored by the same
  metrics, so "PPO vs A*" compares controllers, not implementations.

## Data flow of an experiment

```text
configs/<scenario>.yaml
        |
        v
ScenarioConfig -> WarehouseSimulation -> WarehouseEnv
                                            |
                        +-------------------+-------------------+
                        |                                       |
                 rl_agent/train.py                    analytics/runner.py
                        |                                       |
             rl_agent/models/*.zip  --------------------->  EpisodeMetrics
                                                                |
                                                    analytics/metrics.summarise
                                                                |
                                                    data/results/*.json + *.md
```

Every artefact under `data/` is produced by a real run and carries the seeds
and the timestamp that produced it. `scripts/run_experiments.py` regenerates
all of them with one command.

## Reproducibility

An experiment is fully described by `(scenario file, first seed, number of
episodes)`:

* the layout is a deterministic function of the layout config;
* task sampling, obstacle placement and obstacle movement all draw from one
  `numpy.random.Generator` seeded per episode;
* `env.reset(seed=k)` therefore reconstructs episode *k* exactly;
* every controller is evaluated on the same seed list, so comparisons are
  paired.
