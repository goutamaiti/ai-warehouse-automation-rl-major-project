# AI-Based Warehouse Automation System Using Reinforcement Learning for Intelligent Robot Navigation

A simulated warehouse in which small robots collect, deliver and charge. Each robot
drives freely in continuous space with the published speed, battery and charging time
of a real one (the iRobot Create 3, built on the Roomba i-series), finds its way with
a 360° lidar, and is driven either by a policy trained with reinforcement learning or
by a classical planner. The site is one full-page 3D view of the floor.

![The live floor with its overlays](docs/images/overview.jpg)

**Research question.** Can a policy trained with reinforcement learning drive a fleet
of warehouse robots as well as the classical dynamic window approach, seeing only what
its own lidar sees, and where does each break down?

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

The first start takes up to a minute longer while the motion code is compiled.

Without the simulator the site plays a recorded run. With it, **Set up a run** chooses
the floor, the driver, the robots' vision and speed limit, the people and the orders.
Click a robot to see its lidar scan, its planned way, its battery in watt-hours and its
power. Click a pick point to order from it.

A battery lasts hours, so the clock can run at real time or up to 40 times faster, and
**Skip 10 min** jumps ahead.

## The robot

| | Published figure |
|---|---|
| Size and weight | 342 mm across, 3.27 kg, carries up to 9 kg |
| Top speed | 0.46 m/s (0.306 m/s in safe mode) |
| Battery | 26 Wh, 2.5 to 4 hours depending on load |
| Charging | 2.5 hours from empty |
| Lidar | 360°, 12 m |

Sources, the power model and everything that is estimated are in
[docs/simulation.md](docs/simulation.md).

## Results

RESULTS

## Repository

```text
simulation/     the world: robot figures, motion, lidar, people, orders, batteries
drivers/        the learned and the classical driver, and the trained models
training/       reward and training (PPO)
backend/        FastAPI service that runs the live floor
frontend/       the 3D site (React, three.js)
data/           measured results, learning curves and the recorded run
scripts/        evaluation, tuning, recording, publishing
tests/          the test suite
docs/           how the simulation works, architecture, deployment, change log
paper/          the two paper drafts
report/         the final project report
```

The report and the two papers describe the earlier version, in which robots moved from
square to square. Its code, models and results are in the tag `checkpoint-4-final-exam`.

## Reproduce and check

```bash
pytest                                      # the test suite
python scripts/evaluate.py                  # the results above
pip install -r requirements-training.txt    # then, to train a driver again:
python -m training.train --seed 0
```
