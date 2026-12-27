"""A true-size slice of a real Amazon warehouse: HFL1, Fort Pierce, Florida.

The building is a refrigerated grocery warehouse of 1,070,080 sq ft that the city
approved in 2026. The slice is three column bays wide (grid lines L to O) and the
full depth of the building, from the truck doors on the north side to those on the
south side. x runs from north to south and y from east (grid line O) to west (grid
line L), which is the plan turned a quarter turn.

MEASURED figures are printed on, or measured from, the architect's floor plan (RSP
Architects, sheet A1.01, 22 December 2025, in the city's public record):
https://public.destinyhosted.com/fortpdocs/2026/TRC/20260219_4609/28086_Floor_Plan.pdf

The plan leaves the inside blank, so the racking is ESTIMATED: standard pallet
racking, laid out so that it fits the measured column grid. Rack sizes are from
https://handyequip.com/resources/warehouse-layout-guide/

Everything is in inches here and in metres once built.
"""

from __future__ import annotations

import numpy as np

INCH = 0.0254

# --- MEASURED on the plan -----------------------------------------------------
BUILDING_WIDTH = 1679 * 12
BUILDING_DEPTH = 637 * 12 + 4
WALL = 8                          # outer face to the first grid line
BAY = 59 * 12 + 11                # between lettered grid lines
END_BAY = 78 * 12                 # grid lines 1 to 2, and 12 to 13: the dock areas
MIDDLE_BAY = 48 * 12              # between grid lines 2 to 12
MIDDLE_BAYS = 10
COLUMN = 12                       # a column is a foot square
DOOR_WIDTH = 102
#: Door centres in feet from the building's west face, for the doors in the slice.
GRID_L = 11 * BAY + WALL
NORTH_DOORS = (667.92, 680.92, 719.92, 732.92, 745.92, 758.92, 771.92, 784.92, 797.92, 810.92)
SOUTH_DOORS = (667.92, 680.92, 693.92, 706.92, 732.92, 745.92, 758.92, 771.92, 784.92, 797.92,
               810.92, 823.92)
#: From the city's staff presentation, 13 April 2026.
BUILDING_HEIGHT = 56 * 12 + 6

SLICE_BAYS = 3

# --- ESTIMATED ----------------------------------------------------------------
#: Two 48 in pallets back to back with an 8 in gap.
RACK_DEPTH = 104
#: Three rows of racking to a column bay put every column inside a rack. That
#: leaves aisles of 135.7 in (3.45 m), between the usual 114 in for a reach truck
#: and 144 in for a counterbalance truck.
ROWS_PER_BAY = 3
#: Eighteen 96 in beams, each with a 3 in upright, and one more upright.
RACK_LENGTH = 18 * 99 + 3
CROSS_AISLE = 144
BLOCKS = 3
#: Where a robot is loaded: the middle of every sixth rack bay.
PICKS_PER_BLOCK = 3
#: A pallet for a lorry is made up this far inside its door.
STAGING = 16 * 12
CHARGERS_PER_ROW = 3
CHARGER_GAP = 34

#: Racking and walls are held as squares of this size, so an edge can be up to 2 in
#: from its true place. Positions of doors, stations and robots are not rounded.
CELL = 4


def _rounded(rect):
    return [round(v / CELL) for v in rect]


def build() -> dict:
    """Every part of the slice, in metres, and the fine map of what is solid."""
    pitch = BAY / ROWS_PER_BAY
    rows = SLICE_BAYS * ROWS_PER_BAY
    width, height = BUILDING_DEPTH, SLICE_BAYS * BAY + 2 * WALL
    grid_2 = WALL + END_BAY
    grid_12 = grid_2 + MIDDLE_BAYS * MIDDLE_BAY
    used = BLOCKS * RACK_LENGTH + (BLOCKS - 1) * CROSS_AISLE
    first = grid_2 + (grid_12 - grid_2 - used) / 2
    blocks = [first + k * (RACK_LENGTH + CROSS_AISLE) for k in range(BLOCKS)]

    racks = []
    for x in blocks:
        for row in range(rows + 1):
            middle = WALL + row * pitch
            top = max(WALL, middle - RACK_DEPTH / 2)
            bottom = min(height - WALL, middle + RACK_DEPTH / 2)
            racks.append((x, top, x + RACK_LENGTH, bottom))

    columns = [
        (grid_2 + i * MIDDLE_BAY, WALL + j * BAY)
        for i in range(MIDDLE_BAYS + 1) for j in range(SLICE_BAYS + 1)
    ]

    solid = np.zeros((round(height / CELL), round(width / CELL)), dtype=np.uint8)
    edge = round(WALL / CELL)
    solid[:edge] = solid[-edge:] = 1
    solid[:, :edge] = solid[:, -edge:] = 1
    posts = [(x - COLUMN / 2, y - COLUMN / 2, x + COLUMN / 2, y + COLUMN / 2) for x, y in columns]
    for rect in racks + posts:
        x0, y0, x1, y1 = _rounded(rect)
        solid[max(0, y0):y1, x0:x1] = 1

    # A robot stops 30 cm from the pallets, as on the other floors.
    stand_off = 0.3 / INCH
    picks = [
        (x + RACK_LENGTH * (k + 0.5) / PICKS_PER_BLOCK, y)
        for row in range(rows)
        for y in (WALL + row * pitch + RACK_DEPTH / 2 + stand_off,
                  WALL + (row + 1) * pitch - RACK_DEPTH / 2 - stand_off)
        for x in blocks for k in range(PICKS_PER_BLOCK)
    ]

    def door(feet):
        return GRID_L + SLICE_BAYS * BAY + WALL - feet * 12

    stations = [(width - WALL - STAGING, door(feet)) for feet in SOUTH_DOORS]
    # Chargers stand against the south ends of the rack rows that have no column
    # in front of them.
    end = blocks[-1] + RACK_LENGTH + 0.24 / INCH + 4
    docks = [
        (end, WALL + row * pitch + side * CHARGER_GAP)
        for row in range(rows + 1) if row % ROWS_PER_BAY
        for side in range(-(CHARGERS_PER_ROW // 2), CHARGERS_PER_ROW // 2 + 1)
    ]

    # People walk from point to point of a mesh with a line along every aisle.
    lane = pitch / 3
    step = 48
    cols = int((width - 2 * WALL) // step)
    no_go = np.zeros((3 * rows, cols), dtype=bool)
    for r in range(no_go.shape[0]):
        for c in range(cols):
            x, y = (c + 0.5) * step, (r + 0.5) * lane
            reach = 0.46 / INCH + 2
            x0, y0, x1, y1 = (int(v // CELL) for v in (x - reach, y - reach, x + reach, y + reach))
            no_go[r, c] = solid[max(0, y0):y1 + 1, max(0, x0):x1 + 1].any()
            for px, py in stations + docks:
                no_go[r, c] |= abs(px - x) < 30 and abs(py - y) < 30
    # Along the two free-standing lines of columns people only cross, in step with
    # the aisles, or they would walk into a column on their way sideways.
    for x in (grid_2, grid_12):
        c = int(x // step)
        no_go[[r for r in range(3 * rows) if r % 3 != 1], c] = True
    no_go[[0, -1]] = True
    no_go[:, [0, -1]] = True

    def metres(items):
        return np.array(items, dtype=float) * INCH

    return {
        "size": (width * INCH, height * INCH),
        "solid": solid, "cell": CELL * INCH,
        "no_go": no_go, "walk": (lane * INCH, step * INCH),
        "picks": metres(picks), "stations": metres(stations), "docks": metres(docks),
        "racks": metres(racks), "columns": metres(columns),
        "north_doors": metres([door(f) for f in NORTH_DOORS]),
        "south_doors": metres([door(f) for f in SOUTH_DOORS]),
    }
