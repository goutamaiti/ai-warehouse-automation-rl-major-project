"""The robot: an iRobot Create 3 carrying a 360 degree lidar.

The Create 3 is iRobot's research robot, built on the drive base, battery and dock
of the Roomba i-series. With the lidar and computer used here it is sold as the
TurtleBot 4 Lite, so the figures below are published for this exact combination.

Sources
-------
[1] TurtleBot 4 user manual, hardware specifications
    https://turtlebot.github.io/turtlebot4-user-manual/overview/features.html
[2] iRobot Create 3 documentation (safety, electrical and mechanical pages)
    https://iroboteducation.github.io/create3_docs/
[3] iRobot's own Create 3 simulator, control.yaml
    https://github.com/iRobotEducation/create3_sim
[4] Slamtec RPLIDAR A1 specification
    https://www.slamtec.com/en/lidar/a1spec

Anything marked ESTIMATE is not published and was worked out here.
"""

from __future__ import annotations

import math

# --- body and drive ----------------------------------------------------------
RADIUS = 0.171            # m, half of the 342 mm length [1]
WHEEL_TRACK = 0.233       # m between the wheels [3]
WEIGHT = 3.27             # kg [1]
MAX_PAYLOAD = 9.0         # kg [1][2]
MAX_SPEED = 0.46          # m/s, true maximum [1][2]
SAFE_SPEED = 0.306        # m/s, limit while the cliff safety is on [2]
MAX_TURN = 1.9            # rad/s [1][3]
MAX_ACCEL = 0.9           # m/s^2 [2][3]
MAX_TURN_ACCEL = 7.725    # rad/s^2 [3]
#: ESTIMATE. The robot may back up a little; the documentation gives no speed.
MAX_REVERSE = 0.1

# --- battery -----------------------------------------------------------------
BATTERY_WH = 26.0         # Wh, lithium-ion, 14.4 V nominal [1][2]
RUNTIME_LIGHT_H = 4.0     # h, "2.5 to 4 hours, depending on load" [1]
RUNTIME_HEAVY_H = 2.5
CHARGE_H = 2.5            # h from empty to full [1]
RETURN_LEVEL = 0.10       # iRobot advises docking at about 10% [2]

#: ESTIMATE. The longest runtime is read as standing still with the lidar and
#: computer on, the shortest as driving flat out with the largest payload.
IDLE_WATTS = BATTERY_WH / RUNTIME_LIGHT_H
HEAVY_WATTS = BATTERY_WH / RUNTIME_HEAVY_H
#: ESTIMATE. Drive power grows with speed and with the weight moved, as rolling
#: resistance does. Watts per (kg * m/s).
DRIVE_WATTS = (HEAVY_WATTS - IDLE_WATTS) / ((WEIGHT + MAX_PAYLOAD) * MAX_SPEED)

#: ESTIMATE. Lithium-ion packs charge at a steady rate and then taper. The shape
#: is assumed (steady to 80%, then falling to a fifth of the rate at 100%); the
#: total is fixed to the published 2.5 hours.
TAPER_FROM = 0.8
TAPER_TO = 0.2
_STEADY_RATE = (
    TAPER_FROM + (1 - TAPER_FROM) * math.log(1 / TAPER_TO) / (1 - TAPER_TO)
) / CHARGE_H              # share of the battery per hour

# --- lidar -------------------------------------------------------------------
LIDAR_RANGE = 12.0        # m [1][4]
LIDAR_NOISE = 0.01        # share of the distance, up to 3 m [4]
#: Seconds between scans. The A1 turns at 5.5 Hz [4]; rounded to 5 Hz.
SCAN_PERIOD = 0.2
#: Rays kept per scan, one every 2 degrees. The A1 measures about one per degree.
RAYS = 180


def power_watts(speed: float, load_kg: float) -> float:
    """Electrical power while driving at ``speed`` with ``load_kg`` on top."""
    return IDLE_WATTS + DRIVE_WATTS * (WEIGHT + load_kg) * abs(speed)


def charge_rate(level: float) -> float:
    """Share of the battery gained per second on the dock, at this level (0-1)."""
    rate = _STEADY_RATE / 3600
    if level <= TAPER_FROM:
        return rate
    taper = (min(level, 1.0) - TAPER_FROM) / (1 - TAPER_FROM)
    return rate * (1 - (1 - TAPER_TO) * taper)


def seconds_to_full(level: float) -> float:
    """Time on the dock to reach 100% from this level (0-1)."""
    rate = _STEADY_RATE / 3600
    slope = (1 - TAPER_TO) / (1 - TAPER_FROM)
    steady = max(0.0, TAPER_FROM - level) / rate
    taper = 1 - slope * max(0.0, min(level, 1.0) - TAPER_FROM)
    return steady + math.log(taper / TAPER_TO) / (slope * rate)


def spec() -> dict:
    """The figures the site shows."""
    return {
        "name": "iRobot Create 3 with RPLIDAR A1",
        "radius_m": RADIUS,
        "max_speed": MAX_SPEED,
        "safe_speed": SAFE_SPEED,
        "battery_wh": BATTERY_WH,
        "charge_hours": CHARGE_H,
        "runtime_hours": [RUNTIME_HEAVY_H, RUNTIME_LIGHT_H],
        "max_payload_kg": MAX_PAYLOAD,
        "lidar_range_m": LIDAR_RANGE,
    }
