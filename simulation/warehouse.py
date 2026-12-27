"""One running warehouse: robots, batteries, docks, people and orders.

Time moves in scan periods of 0.2 s. In each one every robot scans, its driver
picks a wheel command, and the wheels, batteries and people move on. Fixed rules
decide which robot takes which order and when a robot goes to charge; the driver
only decides how to get there.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import robot as spec
from .core import CLEAR, PERSON_COLUMNS, P_MOVING, P_X, P_Y, move, place_people, scan
from .floors import get_floor
from .orders import PRODUCT_MIXES, PRODUCTS, Order
from .rewards import RewardMeter
from .routes import distance, distance_maps, route

#: A robot has arrived when it is this close to the point and nearly standing.
ARRIVE_WITHIN = 0.15
ARRIVE_SPEED = 0.15
#: ASSUMED. Seconds to put a product on a robot, or take it off.
HANDLING_S = 5.0

#: A robot takes an order only if it should finish it, and get back to its dock,
#: with this much charge left (iRobot's advice is to dock at about 10%).
RESERVE = spec.RETURN_LEVEL
#: ASSUMED. A robot that had to charge goes back to work at this level.
BACK_TO_WORK = 0.8
#: The Create 3 switches itself off just below this level.
POWER_OFF = 0.02
#: ASSUMED. Typical share of the speed limit a robot averages on a trip, for
#: guessing how much charge a trip needs.
TRIP_PACE = 0.6

#: Seconds without getting closer to its goal after which a robot counts as stuck.
STUCK_AFTER = 60.0

#: Automatic orders pause while this many wait, and nobody can queue more than
#: the second number.
MAX_WAITING = 30
MAX_ORDERS_WAITING = 500
#: Finished orders sent with each frame.
RECENT = 40

DOCKED, TO_DOCK, TO_PICK, LOADING, TO_STATION, UNLOADING, OFF = (
    "docked", "to_dock", "to_pick", "loading", "to_station", "unloading", "off",
)
DRIVING = (TO_DOCK, TO_PICK, TO_STATION)


@dataclass(frozen=True)
class Setup:
    """Everything a run starts from. The same set-up always gives the same run."""

    floor: str = "large"
    robots: int = 10
    people: int = 6
    vision: int = 360             # degrees the lidar covers: 360, or the front 180
    speed_limit: float = spec.MAX_SPEED
    start_battery: float = 100.0  # percent
    order_every: float = 0.0      # seconds between automatic orders; 0 for none
    urgent_share: float = 0.0
    product_mix: str = "mixed"
    seed: int = 0


class SetupError(ValueError):
    """A set-up or an order that cannot be run, worded for a person."""


class Warehouse:
    def __init__(self, setup: Setup, driver) -> None:
        if setup.product_mix not in PRODUCT_MIXES:
            raise SetupError(f"unknown product mix {setup.product_mix!r}")
        if setup.vision not in (180, 360):
            raise SetupError("vision must be 180 or 360 degrees")
        if not 0.1 <= setup.speed_limit <= spec.MAX_SPEED:
            raise SetupError(f"the robot's speed is limited to 0.1 to {spec.MAX_SPEED} m/s")
        try:
            self.floor = floor = get_floor(setup.floor)
        except ValueError as problem:
            raise SetupError(str(problem)) from None
        if not 1 <= setup.robots <= len(floor.docks):
            raise SetupError(
                f"the {setup.floor} floor has {len(floor.docks)} charging docks, one for each "
                f"robot, so it holds 1 to {len(floor.docks)} robots"
            )
        self.setup, self.driver = setup, driver
        self.seed, self.n = setup.seed, setup.robots
        self.speed_limit = setup.speed_limit
        self.front_only = setup.vision == 180
        self.solid, self.no_go = floor.solid, floor.no_go
        self.fields, self.goals = distance_maps(setup.floor), floor.goals

        n = self.n
        # Docks are filled evenly along the wall, nose out into the floor.
        self.dock = [round(i * (len(floor.docks) - 1) / max(1, n - 1)) for i in range(n)]
        self.goal = np.array([floor.dock_goal(d) for d in self.dock])
        self.pose = np.column_stack([self.goals[self.goal], np.full(n, floor.dock_heading)])
        self.vel = np.zeros((n, 2))
        self.state = [DOCKED] * n
        self.held = np.ones(n, dtype=np.bool_)
        self.wait = np.zeros(n)
        self.load = np.zeros(n)
        self.battery = np.full(n, setup.start_battery / 100)
        self.watts = np.zeros(n)
        #: True while a robot is charging because it had to, not to pass the time.
        self.must_charge = np.zeros(n, dtype=bool)
        self.order: list[Order | None] = [None] * n
        self.delivered = np.zeros(n, dtype=int)
        self.driven = np.zeros(n)
        self.contacts = np.zeros(n, dtype=np.int64)
        self.touching = np.zeros(n, dtype=bool)
        self.touch_count = np.zeros(n, dtype=int)
        self.best = np.full(n, np.inf)
        self.since = np.zeros(n)
        self.stuck_count = 0

        self.rng = np.array([setup.seed * 2654435761 + 1], dtype=np.uint64)
        self.order_rng = np.random.default_rng(setup.seed)
        self.people = np.zeros((setup.people, PERSON_COLUMNS))
        place_people(self.no_go, self.pose, self.people, self.rng, floor.walk)
        self.orders: list[Order] = []
        self.done: list[Order] = []
        self.station_counts = [0] * len(floor.stations)
        self.next_order = 0.0
        self.ticks = 0
        self.events: list[tuple[int, str]] = []
        self.scans = np.zeros((3, n, spec.RAYS))
        self._scan(first=True)
        self.rewards = RewardMeter(self)
        driver.reset(self)

    # ------------------------------------------------------------------ sensing
    @property
    def time(self) -> float:
        return self.ticks * spec.SCAN_PERIOD

    @property
    def scan_now(self) -> np.ndarray:
        return self.scans[self.ticks % 3]

    @property
    def scan_before(self) -> np.ndarray:
        """The scan from 0.4 s ago."""
        return self.scans[(self.ticks + 1) % 3]

    def _scan(self, first: bool = False) -> None:
        now = self.scan_now
        for i in range(self.n):
            scan(self.solid, self.pose, i, self.people, spec.LIDAR_RANGE, self.rng, now[i],
                 self.floor.cell)
        if self.front_only:
            now[:, spec.RAYS // 4 + 1 : spec.RAYS - spec.RAYS // 4] = spec.LIDAR_RANGE
        if first:
            self.scans[:] = now

    # ------------------------------------------------------------------- orders
    def add_order(self, pickup: int, station: int, product: str, urgent: bool = False) -> Order:
        if not 0 <= pickup < len(self.floor.picks):
            raise SetupError(f"there is no pick point {pickup} on this floor")
        if not 0 <= station < len(self.floor.stations):
            raise SetupError(f"there is no packing station {station} on this floor")
        if product not in PRODUCTS:
            raise SetupError(f"unknown product {product!r}")
        if len(self.waiting()) >= MAX_ORDERS_WAITING:
            raise SetupError(f"{MAX_ORDERS_WAITING} orders are already waiting")
        order = Order(len(self.orders), pickup, station, product, urgent, self.time)
        self.orders.append(order)
        return order

    def add_random_order(self, urgent: bool | None = None) -> Order:
        rng = self.order_rng
        mix = PRODUCT_MIXES[self.setup.product_mix]
        pickup, station = rng.integers(len(self.floor.picks)), rng.integers(len(self.floor.stations))
        product, chance = mix[rng.integers(len(mix))], rng.random()
        if urgent is None:
            urgent = chance < self.setup.urgent_share
        return self.add_order(int(pickup), int(station), product, bool(urgent))

    def waiting(self) -> list[Order]:
        """Orders no robot has taken, urgent ones first, then oldest first."""
        return sorted(
            (o for o in self.orders if o.status == "waiting"), key=lambda o: (not o.urgent, o.id)
        )

    # ----------------------------------------------------------------- dispatch
    def _to_goal(self, i: int, goal: int) -> float:
        return float(distance(self.fields[goal], self.pose[i, 0], self.pose[i, 1]))

    def charge_needed(self, i: int, order: Order) -> float:
        """Share of a battery to do this order and get back to the dock."""
        floor = self.floor
        pick, station = floor.pick_goal(order.pickup), floor.station_goal(order.station)
        empty = self._to_goal(i, pick) + float(
            distance(self.fields[floor.dock_goal(self.dock[i])], *self.goals[station])
        )
        full = float(distance(self.fields[station], *self.goals[pick]))
        joules = 2 * HANDLING_S * spec.IDLE_WATTS
        for metres, load in ((empty, 0.0), (full, order.weight_kg)):
            pace = self.speed_limit * TRIP_PACE
            joules += metres / pace * spec.power_watts(pace, load)
        return joules / (spec.BATTERY_WH * 3600)

    def _dispatch(self) -> None:
        free = [
            i for i in range(self.n)
            if self.state[i] in (DOCKED, TO_DOCK) and not self.must_charge[i]
        ]
        for order in self.waiting():
            if not free:
                return
            pick = self.floor.pick_goal(order.pickup)
            for i in sorted(free, key=lambda i: self._to_goal(i, pick)):
                if self.battery[i] - self.charge_needed(i, order) >= RESERVE:
                    order.status, order.robot = "assigned", i
                    self.order[i] = order
                    free.remove(i)
                    self._send(i, TO_PICK, pick)
                    break
            else:
                # No free robot has the charge for it, so they charge until they do.
                for i in free:
                    self.must_charge[i] = self.battery[i] < BACK_TO_WORK

    def _send(self, i: int, state: str, goal: int) -> None:
        self.state[i], self.goal[i] = state, goal
        self.best[i], self.since[i] = np.inf, 0.0

    # ------------------------------------------------------------------ running
    def tick(self) -> None:
        """Run one scan period (0.2 s)."""
        every = self.setup.order_every
        while every > 0 and self.time >= self.next_order:
            self.next_order += every
            if len(self.waiting()) < MAX_WAITING:
                self.add_random_order()
        self._dispatch()

        driving = np.array([s in DRIVING for s in self.state])
        self.held = ~driving
        commands = self.driver.commands(self)
        limits = np.where(driving, self.speed_limit, 0.0)
        before = self.rewards.before(self)
        move(self.solid, self.no_go, self.pose, self.vel, commands, limits, self.people, self.rng, self.contacts,
             self.floor.cell, self.floor.walk)
        self.rewards.count(self, commands, before)
        self.driven += np.abs(self.vel[:, 0]) * spec.SCAN_PERIOD
        touching = self.contacts != CLEAR
        self.touch_count += touching & ~self.touching
        self.touching = touching

        self.ticks += 1
        for i in range(self.n):
            self._use_battery(i)
            if self.state[i] in DRIVING:
                self._check_arrival(i)
            elif self.state[i] in (LOADING, UNLOADING):
                self.wait[i] -= spec.SCAN_PERIOD
                if self.wait[i] <= 0:
                    self._handled(i)
        self._scan()

    def _use_battery(self, i: int) -> None:
        period = spec.SCAN_PERIOD
        if self.state[i] == OFF:
            self.watts[i] = 0.0
            return
        if self.state[i] == DOCKED:
            gained = spec.charge_rate(self.battery[i])
            self.battery[i] = min(1.0, self.battery[i] + gained * period)
            # Negative while power flows in. The dock also runs the robot itself.
            self.watts[i] = 0.0 if self.battery[i] >= 1 else -gained * spec.BATTERY_WH * 3600
            if self.battery[i] >= BACK_TO_WORK:
                self.must_charge[i] = False
            return
        self.watts[i] = spec.power_watts(self.vel[i, 0], self.load[i])
        self.battery[i] -= self.watts[i] * period / (spec.BATTERY_WH * 3600)
        if self.battery[i] <= POWER_OFF:
            self.state[i], self.load[i], self.vel[i] = OFF, 0.0, 0.0
            self.events.append((i, "off"))
            if (order := self.order[i]) is not None:
                order.status, order.robot, self.order[i] = "waiting", None, None

    def _check_arrival(self, i: int) -> None:
        left = self._to_goal(i, self.goal[i])
        if left < self.best[i] - 0.3:
            self.best[i], self.since[i] = left, 0.0
        else:
            before = self.since[i]
            self.since[i] += spec.SCAN_PERIOD
            self.stuck_count += int(before < STUCK_AFTER <= self.since[i])
        off = np.hypot(*(self.pose[i, :2] - self.goals[self.goal[i]]))
        if off > ARRIVE_WITHIN or abs(self.vel[i, 0]) > ARRIVE_SPEED:
            return
        self.vel[i] = 0.0
        self.since[i] = 0.0
        if self.state[i] == TO_DOCK:
            self.state[i] = DOCKED
            self.pose[i, :2] = self.goals[self.goal[i]]
            self.must_charge[i] |= self.battery[i] < 2 * RESERVE
        else:
            self.state[i] = LOADING if self.state[i] == TO_PICK else UNLOADING
            self.wait[i] = HANDLING_S

    def _handled(self, i: int) -> None:
        order = self.order[i]
        if self.state[i] == LOADING:
            order.status = "carried"
            self.load[i] = order.weight_kg
            self.events.append((i, "pickup"))
            self._send(i, TO_STATION, self.floor.station_goal(order.station))
            return
        order.status, order.delivered = "delivered", self.time
        self.done.append(order)
        self.station_counts[order.station] += 1
        self.order[i], self.load[i] = None, 0.0
        self.delivered[i] += 1
        self.events.append((i, "delivery"))
        self._send(i, TO_DOCK, self.floor.dock_goal(self.dock[i]))

    # ------------------------------------------------------------------- output
    @property
    def finished(self) -> str | None:
        """Why the run cannot go on, if it cannot."""
        if all(s == OFF for s in self.state):
            return "every robot ran out of charge"
        return None

    def robot(self, i: int) -> dict:
        order = self.order[i]
        level = float(self.battery[i])
        watts = float(self.watts[i])
        if self.state[i] == DOCKED:
            minutes = spec.seconds_to_full(level) / 60
        else:
            minutes = max(0.0, level - POWER_OFF) * spec.BATTERY_WH / max(watts, spec.IDLE_WATTS) * 60
        return {
            "id": i,
            "x": round(float(self.pose[i, 0]), 3),
            "y": round(float(self.pose[i, 1]), 3),
            "heading": round(float(self.pose[i, 2]), 3),
            "speed": round(float(self.vel[i, 0]), 3),
            "state": self.state[i],
            "battery": round(level * 100, 1),
            "watts": round(watts, 1),
            #: To full while docked, otherwise to empty at the present power.
            "minutes_left": round(minutes),
            "order": None if order is None else order.id,
            "load_kg": float(self.load[i]),
            "delivered": int(self.delivered[i]),
            "driven_m": round(float(self.driven[i]), 1),
            "touches": int(self.touch_count[i]),
            "stuck": bool(self.since[i] >= STUCK_AFTER),
        }

    def frame(self) -> dict:
        """The warehouse now, for the site. Clears the list of events."""
        events, self.events = self.events, []
        done = [o.delivered - o.placed for o in self.done]
        urgent = [o.delivered - o.placed for o in self.done if o.urgent]
        return {
            "time": round(self.time, 1),
            "robots": [self.robot(i) for i in range(self.n)],
            "people": [
                [round(float(p[P_X]), 3), round(float(p[P_Y]), 3), int(p[P_MOVING])] for p in self.people
            ],
            # Everything still to do, and the latest deliveries.
            "orders": [o.to_dict() for o in self.orders if o.status != "delivered"]
            + [o.to_dict() for o in self.done[-RECENT:]],
            "placed": len(self.orders),
            "delivered": len(self.done),
            "station_counts": self.station_counts,
            "events": events,
            "mean_delivery_s": round(sum(done) / len(done)) if done else None,
            "mean_urgent_s": round(sum(urgent) / len(urgent)) if urgent else None,
            "finished": self.finished,
        }

    def look(self, i: int) -> dict:
        """What one robot sees and where it is heading, for drawing."""
        driving = self.state[i] in DRIVING
        return {
            "robot": i,
            "vision": self.setup.vision,
            "ranges": [round(float(r), 2) for r in self.scan_now[i]],
            "route": route(self.fields[self.goal[i]], self.goals[self.goal[i]], *self.pose[i, :2])
            if driving else [],
            "reward": self.rewards.report(self, i),
        }

    def layout(self) -> dict:
        floor = self.floor
        return {
            "name": floor.name,
            "width": round(floor.width, 3),
            "height": round(floor.height, 3),
            "picks": np.round(floor.picks, 2).tolist(),
            "stations": np.round(floor.stations, 2).tolist(),
            "docks": np.round(floor.docks, 2).tolist(),
            "drawing": floor.drawing,
            "products": [PRODUCTS[p].to_dict() for p in PRODUCT_MIXES[self.setup.product_mix]],
            "robot": spec.spec(),
        }
