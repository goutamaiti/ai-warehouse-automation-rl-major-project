# Architecture

```text
   Training (offline)                     Measuring (offline)         Live floor

   training/train.py  (PPO)               scripts/evaluate.py         3D site (frontend/)
          |                                        |                        |  HTTP, event stream
   training/world.py                               |                  backend/main.py
   48 warehouses at once                           |                        |
          |                                simulation/warehouse.py  --------+
          |                                orders, batteries, docks, dispatch
          |                                        |
          |                                drivers/ (learned, dynamic window, A*)
          +--------------------+-------------------+
                               |
                simulation/core.py     motion, contact, lidar, people
                simulation/routes.py   distance to every goal from anywhere
                simulation/robot.py    the robot's published figures
                simulation/floors.py   the three floors
```

| Concern | Where |
|---|---|
| The robot's speed, battery, charging and lidar, with sources | `simulation/robot.py` |
| Motion, contact, lidar and people, compiled with Numba | `simulation/core.py` |
| Floor plans, pick points, stations, docks | `simulation/floors.py` |
| The real Amazon building, measured and estimated figures | `simulation/fort_pierce.py`; drawn by `scripts/draw_plan.py` |
| Map distances and the way to a goal | `simulation/routes.py` |
| A running warehouse: orders, batteries, who does what | `simulation/warehouse.py` |
| What a driver sees | `drivers/view.py` |
| The trained driver, run on NumPy | `drivers/learned.py`, `drivers/models/` |
| The dynamic window driver | `drivers/classical.py` |
| The A* driver | `drivers/astar.py` |
| The reward, term by term, for training and for watching | `simulation/rewards.py` |
| Why a watched robot drives as it does | `drivers/insight.py`, and `explain` in each driver |
| Training | `training/` |
| The live server, one warehouse at a time | `backend/main.py` |
| The 3D scene, which draws frames and decides nothing | `frontend/src/floor3d/` |
| Panels over the scene | `frontend/src/App.jsx`, `frontend/src/components/` |

Training and the live floor call the same motion, lidar and observation functions,
so a driver is trained in exactly the world it later works in.

## The live server

The event stream is the warehouse's clock: closing it pauses the floor. `speed` is
warehouse seconds per real second. At most 20 frames a second are sent, so the
faster speeds run several scan periods per frame, and none are left out of the
simulation.

| Call | Does |
|---|---|
| `POST /api/start` | Start a warehouse, replacing any other |
| `GET /api/stream?speed=4` | Frames, for as long as someone listens |
| `POST /api/order`, `/api/orders` | Add one chosen order, or some random ones |
| `POST /api/skip` | Run some minutes ahead at full speed |
| `POST /api/watch` | Add one robot's lidar scan, route, reasons and reward to every frame |
| `GET /api/state`, `POST /api/stop` | The frame now; stop |

## What a robot sees, and why it drives as it does

Selecting a robot in a live run opens a panel with three parts.

**Its scan**, seen from above with its nose up, to 6 m. That is as far as the trained
driver looks; the lidar itself reaches 12 m.

**What drives its command.** A network gives no reasons. Instead the driver is asked
again with one thing taken away, and the difference in its command is how much that
thing mattered: the whole scan emptied, everything standing still (the older scan
replaced with the present one), its way straight ahead, and 40° of the scan emptied
around each direction in turn (the outer ring). The sentence names the larger of scan and route, and for the
scan the nearest thing in the 40° that change the command most. This is an interpretation: each test
changes one thing at a time, so things that matter only together can be missed. The
two planning drivers get the scan tests only. Words such as "person" come from the
simulation; the robot gets distances. The policy's own randomness from training is the
same everywhere, so it says nothing about how sure the network is and is not shown.

**Its reward**: the training reward, counted on the live floor by the same code. No
driver reads it while driving and nothing is learned from it there. In training a robot
that is stuck for 45 s is moved elsewhere; on the live floor it stays and pays again
after another 45 s. For the planning drivers it is only a score.

## Reproducing a run

A set-up and its seed decide a run completely: orders, people and lidar noise all
draw from generators seeded by it (`tests/test_warehouse.py` checks this). The site
starts each live run on a new seed.
