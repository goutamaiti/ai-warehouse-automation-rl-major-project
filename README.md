# AI-Based Warehouse Automation System Using Reinforcement Learning for Intelligent Robot Navigation

A simulated warehouse in which small robots collect, deliver and charge. Each robot
drives freely in continuous space with the published speed, battery and charging time
of a real one (the iRobot Create 3, built on the Roomba i-series), finds its way with
a 360° lidar, and is driven either by a policy trained with reinforcement learning or
by a classical planner (A* or the dynamic window approach). The site is one full-page 3D view of the floor.

![The live floor with its overlays](docs/images/overview.jpg)

**Research question.** Can a policy trained with reinforcement learning drive a fleet
of warehouse robots as well as classical planners do (A* and the dynamic window approach), seeing only what
its own lidar sees, and where does each break down?

Everything is software: no physical robot, and no data from a working warehouse.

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

## The floors

The main floor is a true-size slice, 194 × 55 m, of a real Amazon grocery warehouse in
Fort Pierce, Florida. The walls, columns and truck doors are measured from the
architect's plan in the city's public record. That plan leaves the inside blank, so the
racks and aisles are estimated from standard pallet racking. Two smaller floors were
drawn for this project; the drivers were trained and tuned on those.

![Dimensioned plan of the Fort Pierce floor](docs/images/fort_pierce_plan.svg)

## Results

Three drivers served the same orders in the same warehouses, 30 warehouse minutes a run,
ten runs each, on seeds that training and tuning never used. All three get the same
shortest route from the same map and see the same lidar; what differs is how they drive
it. Training was repeated from three random seeds; the site uses seed 0, chosen before
measuring. The learned driver never trained on the Fort Pierce floor, and the other two
were not tuned on it.

Deliveries per robot per hour, 360° vision, mean and 95% interval:

| Floor | Learned (PPO), three trainings | A* | Dynamic window |
|---|---|---|---|
| Small, 4 robots, 2 people | 54.7 to 55.3 | 51.6 ± 1.1 | 50.7 ± 1.2 |
| Small, 8 robots, 4 people | 51.4 to 52.0 | 47.0 ± 0.6 | 41.7 ± 1.7 |
| Large, 10 robots, 4 people | 24.8 to 25.2 | 24.3 ± 0.4 | 24.2 ± 0.4 |
| Large, 20 robots, 12 people | 23.9 to 24.3 | 22.7 ± 0.3 | 20.8 ± 2.7 |
| Fort Pierce, 9 robots, 6 people | 7.0 to 7.0 | 7.0 ± 0.3 | 7.0 ± 0.3 |
| Fort Pierce, 18 robots, 12 people | 7.1 to 7.1 | 7.0 ± 0.3 | 6.9 ± 0.3 |

Bumps per km:

| Floor | Learned (PPO), three trainings | A* | Dynamic window |
|---|---|---|---|
| Small, 4 robots, 2 people | 2.26 to 5.65 | 0.45 | 12.16 |
| Small, 8 robots, 4 people | 8.33 to 14.16 | 1.40 | 19.89 |
| Large, 10 robots, 4 people | 1.06 to 2.97 | 0.06 | 5.06 |
| Large, 20 robots, 12 people | 3.17 to 6.14 | 0.59 | 10.62 |
| Fort Pierce, 9 robots, 6 people | 0.03 to 0.44 | 0.01 | 0.29 |
| Fort Pierce, 18 robots, 12 people | 0.07 to 0.92 | 0.00 | 0.81 |

* **On the unseen Fort Pierce floor PPO and A\* are level.** The learned driver needs no new
  training there, and nobody got stuck. It delivered about 1% more than A* with 18
  robots and the same with 9. The aisles are wide and robots seldom meet, so there is
  little for a better driver to gain.
* **On the drawn floors, where it trained, PPO delivers more**: 2 to 7% more than A* on
  quiet floors and the busy large one, and 9 to 11% more on the busy small one. The dynamic window
  driver falls further behind in traffic (15 to 25%).
* **A\* bumps into things least**, by a wide margin, on every floor with 360° vision.
* With 180° vision PPO delivers as much as with 360°. A* and the dynamic window driver
  lose robots to jams on the busy drawn floors. Both were tuned with 360° vision.
* The learned driver still bumps into people. It is not a safety system.

Every set-up, with 180° vision and stuck robots: [data/results/drivers.md](data/results/drivers.md).
A* and the dynamic window driver each have settings from a 60-try search; a better planner may do better.

## Repository

```text
simulation/     the world: robot figures, motion, lidar, people, orders, batteries
drivers/        the learned, dynamic window and A* drivers, and the trained models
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
python -m scripts.floors --help             # new floors, and the trained driver on them
pip install -r requirements-training.txt    # then, to train a driver again:
python -m training.train --seed 0
```
