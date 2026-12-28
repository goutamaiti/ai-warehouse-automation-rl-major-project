# How the simulation works

Units are metres, seconds and radians. Every number below is in the code with its
source: the robot in [`simulation/robot.py`](../simulation/robot.py), the people in
[`simulation/core.py`](../simulation/core.py), the rules for orders and charging in
[`simulation/warehouse.py`](../simulation/warehouse.py).

## The robot

The robot is an **iRobot Create 3**, iRobot's research robot built on the Roomba
i-series, carrying a **Slamtec RPLIDAR A1**. That combination is sold as the
TurtleBot 4 Lite, so its figures are published.

| | Value | Source |
|---|---|---|
| Diameter | 342 mm | [TurtleBot 4 manual][tb] |
| Weight | 3.27 kg | [TurtleBot 4 manual][tb] |
| Largest load | 9 kg | [Create 3 documentation][mech] |
| Top speed | 0.46 m/s, or 0.306 m/s in safe mode | [Create 3 documentation][safety] |
| Turning | 1.9 rad/s | [TurtleBot 4 manual][tb] |
| Acceleration | 0.9 m/s² | [Create 3 documentation][safety] |
| Distance between wheels | 233 mm | [iRobot's own simulator][sim] |
| Battery | 26 Wh lithium-ion, 14.4 V | [Create 3 documentation][elec] |
| Runtime | 2.5 to 4 hours, depending on load | [TurtleBot 4 manual][tb] |
| Charging, empty to full | 2.5 hours | [TurtleBot 4 manual][tb] |
| Returns to its dock at | 10% | [Create 3 documentation][elec] |
| Lidar | 360°, 12 m, 5.5 scans a second, 1% error up to 3 m | [Slamtec][a1] |

[tb]: https://turtlebot.github.io/turtlebot4-user-manual/overview/features.html
[mech]: https://iroboteducation.github.io/create3_docs/hw/mechanical/
[safety]: https://iroboteducation.github.io/create3_docs/api/safety/
[elec]: https://iroboteducation.github.io/create3_docs/hw/electrical/
[sim]: https://github.com/iRobotEducation/create3_sim
[a1]: https://www.slamtec.com/en/lidar/a1spec

### What is estimated

These are not published. State them as assumptions when using results.

* **Power at a given moment.** The longest runtime (4 h) is read as standing still
  with the lidar on, which is 6.5 W. The shortest (2.5 h) is read as top speed with
  9 kg, which is 10.4 W. In between, drive power grows with speed and with total weight.
* **The shape of charging.** Steady to 80%, then slowing to a fifth of the rate at
  100%, as lithium-ion packs do. The total is the published 2.5 hours.
* **Handling.** 5 seconds to load and 5 to unload. Product weights are round numbers.
* **Back to work at 80%** after a robot had to charge.
* **People** walk at about 1.2 m/s on the right of the aisle, count as circles of
  22 cm radius, and stop for whatever is in front of them. Someone boxed in by robots
  for 8 seconds steps over one.
* **Reversing** is limited to 0.1 m/s.

A Roomba vacuum gets a shorter runtime from a battery like this one, because
suction and brushes use power that this robot does not spend.

## The floors

| Floor | What it is | Size |
|---|---|---|
| `fort_pierce` | A true-size slice of a real Amazon warehouse | 194.3 × 54.8 m |
| `large`, `small` | Drawn for this project; the drivers were trained and tuned on these | 46 × 30 m, 21 × 15 m |

### Amazon HFL1, Fort Pierce, Florida

A refrigerated grocery warehouse of 1,070,080 sq ft. The simulator holds the full
depth of the building and three of its column bays. It is a slice because a robot at
0.46 m/s would need 18 minutes just to cross the whole length.

![Dimensioned plan of the building and the slice](images/fort_pierce_plan.svg)

**Measured** on the [architect's floor plan][plan] (RSP Architects, sheet A1.01,
22 December 2025), or taken from the [city staff's presentation][staff] (13 April 2026):

| | |
|---|---|
| Building | 1,679 ft × 637 ft 4 in (511.8 × 194.3 m), 56 ft 6 in high |
| Columns | 59 ft 11 in × 48 ft apart; 78 ft in the end bays |
| Truck doors | 99 on the north side, 77 on the south, 8 ft 6 in wide, 13 ft apart within a group |
| In the slice | 10 north doors and 12 south doors, each where the plan has it |

**Estimated**, because the published plan leaves the inside of the building blank:

| | |
|---|---|
| Racking | Standard pallet racks, 8 ft 8 in for two back to back ([sizes][racks]), three double rows to a column bay |
| Aisles | 11 ft 4 in (3.45 m), what is left between those racks |
| Cross aisles | 12 ft, between blocks of 148 ft 9 in |
| Levels | Six, 5 ft apart |
| Work areas | Goods in at the north, orders out at the south; pick points, packing stations, chargers and conveyors placed by us |

Racks are kept on a grid of 4 inches, so a rack edge can be up to 2 inches off. Doors,
columns, stations and robots are not rounded. All of it is in
[`simulation/fort_pierce.py`](../simulation/fort_pierce.py); the plan is drawn from
the same numbers by `python scripts/draw_plan.py`.

This is a real building with an assumed inside, not a copy of how Amazon runs it. The
real one is refrigerated and moves pallets, which a robot that carries 9 kg cannot.

[plan]: https://public.destinyhosted.com/fortpdocs/2026/TRC/20260219_4609/28086_Floor_Plan.pdf
[staff]: https://public.destinyhosted.com/fortpdocs/2026/CPB/20260413_4577/28539_PZSITE2026-00001_-_PB_Staff_Presentation,_04-13-26.pdf
[racks]: https://handyequip.com/resources/warehouse-layout-guide/

### New floors

**New floors and tests**, under *Set up a run* on the site, makes a floor in one of
six styles, or reads one from a picture or a text file. It can be painted over, saved,
tested and watched in 3D. The same from a terminal:

```bash
python -m scripts.floors generate --style fishbone --size large --seed 10
python -m scripts.floors add my_plan.png --width 40
python -m scripts.floors test my_plan
```

One square is one metre, so racks and aisles are rounded to whole metres. A plan
without docks, packing stations or pick points gets them placed by rule, and the page
says so. A floor can be 100 × 60 m at most. In a text file `#` is wall, `R` racking,
`s` pick point, `P` packing, `D` dock and `.` floor.

A test runs the trained driver exactly as it is, on seeds 9400 to 9409, against the
other drivers with the same orders. A saved floor is never changed, so that results
stay true; painting on it makes a new one. Results:
[`unseen_floors.md`](../data/results/floors/unseen_floors.md).

## Movement and contact

A robot has a position and a heading, both continuous. Its driver asks for a forward
speed and a turn rate; the wheels follow within their acceleration. Neither wheel can
pass 0.46 m/s, so a robot slows down to turn. Motion is computed 20 times a second.
If a robot runs into racking, another robot or a person, its bumper stops it there
and one bump is counted. Aisles on the drawn floors are 1 m wide, so two robots can pass with about
30 cm to spare in total.

Wheel slip, uneven floor and errors in the robot's estimate of its own position are
not modelled.

## What a robot knows

* **Its lidar**, five times a second (the A1 manages 5.5): 180 distances with 1%
  noise. With 180° vision, only the front half. Robots and people hide what is behind them.
* **Its wheels**: present speed and turn rate.
* **A map of the building**, which gives the distance to its goal and two points on
  the way, 0.7 m and 2 m on. The map does not show robots or people.

It is never told where anyone else is. It has to see them.

## The three drivers

**Learned.** A network with two hidden layers (256 and 128 units), the same one for
every robot. It reads 103 numbers: the present scan and the one 0.4 s before, each
reduced to the nearest hit in 45 sectors of 8°, and 13 numbers for the route, speeds,
load and settings. It gives a forward speed and a turn rate.

**Dynamic window.** The dynamic window approach (Fox, Burgard and Thrun, 1997): try 90
arcs, drop those that would hit something the lidar sees, take the one that ends
nearest the goal. It backs up when it gets nowhere, and bears right when something is
close in front.

**A\*.** Mark everything the lidar sees on a 10 cm grid around the robot, run A* (Hart,
Nilsson and Raphael, 1968) to the goal through what is left, steer along the path that
comes out, and brake for what is in front. It backs up when it gets nowhere.

Both of these were tuned in the same way: a random search of 60 tries on the two drawn
floors, with seeds nothing else uses (`scripts/tune_classical.py`).

All three see exactly the same things, and all three are given the shortest way to the
goal from the same map, the one A* would find on it. So this compares ways of driving
along a route among moving robots and people, not ways of finding a route. Fixed
rules, the same for all, choose which robot takes an order (the nearest free one with
enough charge) and when it goes to charge.

## Training

Proximal policy optimisation (Stable-Baselines3) on 48 warehouses at once, 12 robots
in each, three quarters of them small floors. Each warehouse has its own number of
people, speed limit and field of view (40% see only the front). All 576 robots are
driven by the policy being trained, so it learns among others like itself. One run
is 20 million robot decisions, about 46 days of one robot driving, and takes about
7 minutes on 4 processor cores.

Reward for each fifth of a second (`training/world.py`):

| | |
|---|---|
| Getting closer to the goal along the route | +1 per metre |
| Arriving | +2 |
| Time | −0.02 |
| Touching racking / a robot / a person | −0.4 / −0.6 / −1.2 |
| Passing within 8 cm of anything | up to −0.12 |
| Swinging the wheel from side to side | up to −0.01 |
| No progress for 45 s | −3, and the robot is moved elsewhere |

## Slow speeds

A second learned driver, `driver_slow_seed0` to `2`, was trained in the same way and for as
long, except that half of its 48 warehouses had a speed limit drawn from 0.10 to 0.306 m/s:

```bash
python -m training.train --seed 0 --slow-share 0.5 --name driver_slow_seed0
python -m scripts.evaluate_speeds     # both versions, the dynamic window and A*, at five limits
```

Deliveries per robot per hour on Fort Pierce, which neither version trained on (18 robots,
12 people, 360° vision, six seeds, each version the average of three training runs):

| Speed limit | First version | Slow speeds too | Dynamic window | A* |
|---|---|---|---|---|
| 0.46 m/s | 7.60 | 7.55 | 7.48 | 7.55 |
| 0.306 m/s | 5.03 | 5.09 | 5.12 | 5.05 |
| 0.20 m/s | 2.52 | 3.19 | 3.23 | 3.21 |
| 0.15 m/s | 0.69 | 2.27 | 2.32 | 2.30 |
| 0.10 m/s | 0.04 | 1.35 | 1.45 | 1.45 |

The second version is level with the dynamic window, within 2%, at 0.15 and 0.20 m/s there,
and still 7% behind at 0.10 m/s. The cost is at full speed: 0.6 to 1.9% fewer deliveries than
the first version over the five set-ups, and 1.3 to 2.2 times as many bumps per km. A* bumps
least in nearly every set-up. All five set-ups are in
[`speeds.md`](../data/results/speeds.md).

The site and the tests of new floors still use the first version, `driver_seed0`.

## Limits

* The learned driver was trained on the two drawn floors, so the results there are from
  floors it knows, with other seeds, orders and people. Fort Pierce is an unseen
  floor, but a roomy one: 18 robots, one for each charger, seldom meet in aisles of
  3.45 m. Six tighter unseen floors, all generated by our own rules, are in
  [`unseen_floors.md`](../data/results/floors/unseen_floors.md).
* The learned driver the site uses trained at speed limits of 0.306 and 0.46 m/s only. Its
  results are at 0.46 m/s and do not hold at slower limits; see *Slow speeds*.
* The map and the robot's own position are exact.
* No result here was measured on a real robot.
