"""A warehouse that keeps running, and the requests people drop into it.

Why this is not ``run_live_episode``
------------------------------------
``simulation_service.run_live_episode`` runs a whole episode and hands back the
finished recording for the browser to replay. That is the right shape for "show
me what happened", and it is how every number in ``data/results/`` is produced.

It cannot do what the dashboard's product-location card needs: a floor that is
*already running* when someone adds a product, so the nearest free robot starts
moving on the next tick. That needs a simulation that outlives a single request,
which is what a :class:`FleetSession` is.

What this module is careful about
---------------------------------
* **It never resets.** A delivery completes and the robot takes the next
  request; the warehouse does not stop between products.
* **It is not a source of reported results.** The committed tables come from the
  offline pipeline on fixed seeds. A session is interactive, its tick count
  depends on how long someone leaves the page open, and requests arrive when a
  person decides to add them - none of which is a controlled experiment. The API
  says so, so a live number is never mistaken for a measured one.
* **PPO here is not multi-agent RL, and the floor says so.** A trained policy can
  drive task legs (:mod:`rl_agent.fleet_policy`), but it has never seen another
  robot and the classical rules still assign orders and send robots to charge.
  The ``driver`` field of every frame states that, so a comparison with A* is
  never read as more than it is.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from baselines.fleet_controller import FleetPlannerController
from simulation.config import ScenarioConfig
from simulation.dispatch import TaskQueue
from simulation.fleet import FleetSimulation
from simulation.navigation import Position
from simulation.products import LOAD_COST_PER_KG, PRODUCT_MIXES, PRODUCTS
from simulation.rmfs import RmfsConfig, build_rmfs_layout, direction_summary
from simulation.warehouse import CellType, WarehouseLayout

#: Upper bound on queued-but-unserved requests. Not a limit on the warehouse -
#: a bound on what one browser session can pile up, so a stuck page cannot grow
#: the queue without end.
MAX_PENDING_REQUESTS = 500

#: Ticks a single advance() call may cover, so one HTTP request cannot occupy
#: the server for an unbounded time.
MAX_TICKS_PER_CALL = 200

#: Rulesets whose battery cannot serve the realistic floor. Measured, not
#: guessed (data/fleet/reliability.json): with 45% start and 1.5% per move, 0 of
#: 90 runs delivered everything and 1,021 of 1,050 robots ran flat.
BATTERY_RULES_TOO_SMALL_FOR_RMFS = frozenset({"battery_constrained", "battery_tuned"})

#: Rulesets scaled to the realistic floor. On the 21x15 floor the same battery is
#: not a constraint at all, so the choice would look like a test and not be one.
RULES_SIZED_FOR_RMFS = frozenset({"battery_large_floor"})

#: The only floor size a trained policy has seen. Its inputs are scaled to the
#: floor, so on the 46x30 floor every position means something else: measured in
#: data/fleet/ppo_fleet.json.
POLICY_FLOOR_SHAPE = (15, 21)

#: Rules the trained policy can work under. On the tight battery it wastes the
#: range a route planner would not: 0 of 10 runs finished with 5 robots, and 40
#: of 50 robots ran flat (data/fleet/ppo_fleet.json).
POLICY_RULES = frozenset({"default", "dynamic_obstacles"})

#: The largest fleet the trained team was tested with on each floor, by shape. It
#: is refused beyond these, because nothing has been measured there.
TEAM_MAX_ROBOTS = {(15, 21): 8, (30, 46): 20}

#: What each driving method is, in the frame itself.
DRIVERS = {
    "ppo": (
        "trained policy on task legs, trained alone and seeing other robots as "
        "moving obstacles; classical rules assign orders and drive charging trips"
    ),
    "marl": (
        "one policy shared by every robot, trained together, deciding each move from "
        "route arrows and the cells around it; classical rules assign orders and "
        "choose each robot's goal"
    ),
}


class FleetSessionError(Exception):
    """Raised for conditions the API turns into a 4xx response."""


#: Automatic orders stop arriving while this many are still waiting, so a floor
#: that cannot keep up shows a full queue instead of an endless one.
MAX_AUTO_WAITING = 30


@dataclass(frozen=True)
class FloorSettings:
    """What a person can vary on the live floor, on top of its rules.

    Every default leaves the rules exactly as they are, so a floor started
    without settings is the floor the fleet studies measured.
    """

    #: People and forklifts sharing the aisles. None keeps the rules' own number.
    n_traffic: int | None = None
    #: Charge every robot starts with. None keeps the rules' own level.
    start_battery: float | None = None
    #: Ticks between automatic orders. 0 means orders only arrive by hand.
    order_every: int = 0
    #: Chance that an automatic order is urgent.
    urgent_share: float = 0.0
    #: Key into PRODUCT_MIXES.
    product_mix: str = "mixed"

    def apply(self, config: ScenarioConfig) -> ScenarioConfig:
        if self.product_mix not in PRODUCT_MIXES:
            raise FleetSessionError(
                f"unknown product mix {self.product_mix!r}; expected one of "
                f"{sorted(PRODUCT_MIXES)}"
            )
        if self.n_traffic is not None:
            config = replace(
                config, obstacles=replace(config.obstacles, n_dynamic=self.n_traffic)
            )
        if self.start_battery is not None:
            config = replace(
                config, battery=replace(config.battery, start_level=self.start_battery)
            )
        return config


class FleetSession:
    """One continuously running warehouse floor."""

    def __init__(
        self,
        config: ScenarioConfig,
        n_robots: int = 3,
        controller: str = "astar",
        layout: WarehouseLayout | None = None,
        seed: int = 0,
        floor: str = "default",
        settings: FloorSettings | None = None,
    ) -> None:
        self.settings = settings or FloorSettings()
        config = self.settings.apply(config)
        self.config = config
        self.seed = int(seed)
        self.floor = floor
        #: One-way lane directions, when the floor has them. Only the controller
        #: reads this; the engine's movement rules are unchanged, so a policy is
        #: never silently overridden by the floor.
        self.directions = None
        if floor == "rmfs":
            if layout is not None:
                raise FleetSessionError(
                    "the realistic floor generates its own layout; it cannot be "
                    "combined with a hand-drawn one"
                )
            if config.name in BATTERY_RULES_TOO_SMALL_FOR_RMFS:
                raise FleetSessionError(
                    f"the {config.name!r} rules are sized for the 21x15 floor: a "
                    "full battery covers 67 moves, but on the 46x30 floor the "
                    "median charger-pickup-station-charger cycle is 66 moves and "
                    "only 160 of 306 pick points fit at all; use them on the "
                    "default floor"
                )
            layout, self.directions = build_rmfs_layout(RmfsConfig())
        elif floor != "default":
            raise FleetSessionError(
                f"unknown floor {floor!r}; expected 'default' or 'rmfs'"
            )
        elif config.name in RULES_SIZED_FOR_RMFS:
            raise FleetSessionError(
                f"the {config.name!r} rules are sized for the 46x30 floor; use "
                "them with floor 'rmfs'"
            )
        self.queue = TaskQueue()
        try:
            self.sim = FleetSimulation(
                config,
                n_robots=n_robots,
                layout=layout,
                task_queue=self.queue,
                directions=self.directions,
                # Weightless packages, which is what an order without a product
                # is, cost nothing extra whatever this is set to.
                load_cost_per_kg=LOAD_COST_PER_KG,
            )
        except ValueError as exc:
            # Includes the unplaceable-fleet message, which names how many
            # robots the floor can actually hold.
            raise FleetSessionError(str(exc)) from exc
        self.sim.reset(seed=self.seed)
        if controller == "ppo":
            self.controller = self._trained_controller()
        elif controller == "marl":
            self.controller = self._team_controller(layout)
        else:
            try:
                self.controller = FleetPlannerController(
                    planner=controller, directions=self.directions
                )
            except ValueError as exc:
                raise FleetSessionError(str(exc)) from exc
        self.controller.reset(self.sim)
        self.ticks = 0
        #: Separate from the simulation's generator, so automatic orders never
        #: change how the people and forklifts move.
        self._order_rng = np.random.default_rng(self.seed)

    def _trained_controller(self):
        if self.sim.layout.shape != POLICY_FLOOR_SHAPE:
            raise FleetSessionError(
                "the trained policy has only seen the 21x15 floor; on any other "
                "size its inputs mean something else, so use the route planner"
            )
        if self.config.name not in POLICY_RULES:
            raise FleetSessionError(
                f"the trained policy cannot work under the {self.config.name!r} "
                "rules: on the tight battery most robots run flat, so use the "
                "route planner"
            )
        # Imported here so the classical floor never pays for torch.
        from backend.services.simulation_service import MODELS_DIR
        from rl_agent.fleet_policy import FLEET_POLICY, FleetPPOController

        path = MODELS_DIR / f"{FLEET_POLICY}.zip"
        if not path.exists():
            raise FleetSessionError(f"no trained policy at {path}")
        return FleetPPOController.load(path, seed=self.seed)

    def _team_controller(self, layout: WarehouseLayout | None):
        limit = TEAM_MAX_ROBOTS.get(self.sim.layout.shape)
        if limit is None or (layout is not None and self.floor == "default"):
            raise FleetSessionError(
                "the trained team has only been tested on the 21x15 and 46x30 "
                "floors, so use the route planner on this one"
            )
        if self.sim.n_robots > limit:
            raise FleetSessionError(
                f"the trained team was tested with up to {limit} robots on this "
                "floor; use fewer, or the route planner"
            )
        # Imported here so the classical floor never pays for torch.
        from backend.services.simulation_service import MODELS_DIR
        from rl_agent.marl.controller import FleetMARLController

        path = MODELS_DIR / "marl_fleet.zip"
        if not path.exists():
            raise FleetSessionError(f"no trained team at {path}")
        return FleetMARLController.load(path, seed=self.seed, directions=self.directions)

    # ------------------------------------------------------------------
    # requests
    # ------------------------------------------------------------------
    def add_request(
        self,
        pickup: Position,
        dropoff: Position,
        priority: str = "normal",
        product: str | None = None,
    ) -> dict[str, Any]:
        """Queue a product. The nearest idle robot takes it on the next tick."""
        if product is not None and product not in PRODUCTS:
            raise FleetSessionError(
                f"unknown product {product!r}; expected one of {sorted(PRODUCTS)}"
            )
        pending = len(self.queue.waiting())
        if pending >= MAX_PENDING_REQUESTS:
            raise FleetSessionError(
                f"{pending} requests are already waiting (limit "
                f"{MAX_PENDING_REQUESTS}); let the fleet catch up before adding more"
            )

        pickup = self._validate_cell(pickup, "pickup")
        dropoff = self._validate_cell(dropoff, "dropoff")
        if pickup == dropoff:
            raise FleetSessionError("pickup and dropoff cannot be the same cell")
        if self.sim.path_distance(pickup, dropoff) < 0:
            raise FleetSessionError(
                f"no route from pickup {list(pickup)} to dropoff {list(dropoff)}"
            )

        try:
            request = self.queue.add(
                pickup,
                dropoff,
                step=self.ticks,
                priority=priority,
                product=product,
                weight_kg=PRODUCTS[product].weight_kg if product else 0.0,
            )
        except ValueError as exc:
            raise FleetSessionError(str(exc)) from exc
        return request.to_dict()

    def _validate_cell(self, cell: Any, label: str) -> Position:
        """Reject anything a robot could not actually use, with a usable message."""
        # The length is checked before unpacking. Indexing cell[0] and cell[1]
        # alone catches "too few" through IndexError but accepts "too many" and
        # silently drops the rest: [1, 2, 3] was taken as [1, 2] and the caller
        # got a confident 200 for a cell they did not ask for. A coordinate with
        # a spare element is exactly the kind of thing this method exists to
        # refuse, so it says so instead of guessing.
        try:
            length = len(cell)
        except TypeError as exc:
            raise FleetSessionError(
                f"{label} must be a [row, column] pair, got {cell!r}"
            ) from exc
        if length != 2:
            plural = "value" if length == 1 else "values"
            raise FleetSessionError(
                f"{label} must be a [row, column] pair, got {length} {plural}: {cell!r}"
            )
        try:
            row, col = int(cell[0]), int(cell[1])
        except (TypeError, ValueError, IndexError) as exc:
            raise FleetSessionError(
                f"{label} must be a [row, column] pair, got {cell!r}"
            ) from exc

        position = (row, col)
        height, width = self.sim.layout.shape
        if not (0 <= row < height and 0 <= col < width):
            raise FleetSessionError(
                f"{label} {list(position)} is outside the {height}x{width} warehouse"
            )
        if not self.sim.layout.is_walkable(position):
            kind = self.sim.layout.cell(position).name.lower()
            raise FleetSessionError(
                f"{label} {list(position)} is a {kind} cell; a robot cannot stand there"
            )
        return position

    def _add_automatic_order(self) -> None:
        """One random order, when the settings say the next one is due."""
        every = self.settings.order_every
        if every <= 0 or self.ticks % every != 0:
            return
        if len(self.queue.waiting()) >= MAX_AUTO_WAITING:
            return
        rng = self._order_rng
        layout = self.sim.layout
        pickup = layout.storage_points[int(rng.integers(len(layout.storage_points)))]
        dropoff = layout.packing_stations[int(rng.integers(len(layout.packing_stations)))]
        mix = PRODUCT_MIXES[self.settings.product_mix]
        urgent = rng.random() < self.settings.urgent_share
        self.add_request(
            pickup,
            dropoff,
            priority="urgent" if urgent else "normal",
            product=mix[int(rng.integers(len(mix)))],
        )

    # ------------------------------------------------------------------
    # running
    # ------------------------------------------------------------------
    def tick(self) -> dict[str, Any]:
        """Advance one tick and return the resulting frame."""
        if self.sim.done:
            # A finished floor is reported, not silently restarted: whoever is
            # watching needs to know it stopped and why.
            return self.state(stopped_reason=self._stopped_reason())
        self._add_automatic_order()
        actions = self.controller.act(self.sim)
        outcome = self.sim.step(actions)
        self.ticks += 1
        return self.state(events=outcome.events())

    def advance(self, ticks: int = 1) -> dict[str, Any]:
        """Advance several ticks and return only the final frame."""
        if ticks < 1:
            raise FleetSessionError("ticks must be at least 1")
        if ticks > MAX_TICKS_PER_CALL:
            raise FleetSessionError(
                f"cannot advance {ticks} ticks in one call (limit "
                f"{MAX_TICKS_PER_CALL}); call repeatedly or use the stream"
            )
        frame = self.state()
        for _ in range(ticks):
            frame = self.tick()
            if self.sim.done:
                break
        return frame

    def _stopped_reason(self) -> str | None:
        if not self.sim.done:
            return None
        counters = self.sim.fleet_counters()
        if counters["robots_alive"] == 0:
            return "every robot ran out of charge"
        return "the fleet deadlocked with work outstanding"

    # ------------------------------------------------------------------
    # state
    # ------------------------------------------------------------------
    def state(
        self,
        events: list[tuple[int, str]] | None = None,
        stopped_reason: str | None = None,
    ) -> dict[str, Any]:
        snapshot = self.sim.snapshot(events)
        snapshot.update(
            {
                "ticks": self.ticks,
                "scenario": self.config.name,
                "floor": self.floor,
                "controller": self.controller.name,
                "driver": DRIVERS.get(self.controller.name),
                "n_robots": self.sim.n_robots,
                "fleet": self.sim.fleet_counters(),
                "stopped": self.sim.done,
                "stopped_reason": stopped_reason or self._stopped_reason(),
                # Stated in the payload itself so a live figure is never
                # mistaken for a measured one from data/results/.
                "provenance": (
                    "live interactive session - not a measured result; reported "
                    "numbers come from the offline pipeline on fixed seeds"
                ),
            }
        )
        return snapshot

    def layout(self) -> dict[str, Any]:
        """The static map plus the zones, for drawing the floor once."""
        payload = self.sim.layout.to_dict()
        payload["zones"] = [z.to_dict(include_cells=True) for z in self.sim.zones]
        # Convenient for a UI that offers "pick a storage point" rather than
        # making someone type coordinates.
        # The realistic floor has 306 pick points; a dropdown of all of them is
        # useless, so the UI gets a readable sample plus the full count.
        storage = self.sim.layout.storage_points
        step = max(1, len(storage) // 24)
        payload["pickup_choices"] = [list(p) for p in storage[::step]][:24]
        payload["pickup_total"] = len(storage)
        payload["dropoff_choices"] = [
            list(p) for p in self.sim.layout.packing_stations
        ]
        payload["floor"] = self.floor
        payload["products"] = [
            PRODUCTS[name].to_dict() for name in PRODUCT_MIXES[self.settings.product_mix]
        ]
        if self.directions is not None:
            # Sent once with the layout, never per frame: 1,380 integers is
            # fine alongside the grid and wasteful ten times a second.
            payload["directions"] = self.directions.astype(int).tolist()
            payload["direction_summary"] = direction_summary(self.directions)
        return payload


#: The process-wide session. One warehouse, because the dashboard shows one
#: floor and a second would quietly compete for the same CPU.
_session: FleetSession | None = None


def current() -> FleetSession:
    if _session is None:
        raise FleetSessionError(
            "no warehouse is running; start one with POST /api/fleet/start"
        )
    return _session


def start(
    config: ScenarioConfig,
    n_robots: int = 3,
    controller: str = "astar",
    layout: WarehouseLayout | None = None,
    seed: int = 0,
    floor: str = "default",
    settings: FloorSettings | None = None,
) -> FleetSession:
    """Start a warehouse, replacing any already running."""
    global _session
    _session = FleetSession(
        config,
        n_robots=n_robots,
        controller=controller,
        layout=layout,
        seed=seed,
        floor=floor,
        settings=settings,
    )
    return _session


def stop() -> None:
    global _session
    _session = None


def is_running() -> bool:
    return _session is not None
