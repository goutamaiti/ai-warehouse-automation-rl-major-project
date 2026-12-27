"""Draw the Fort Pierce floor as a dimensioned plan.

    python scripts/draw_plan.py

Writes docs/images/fort_pierce_plan.svg. The slice is drawn from the same numbers the
simulator drives on (``simulation/fort_pierce.py``). Blue dimensions are measured on the
architect's drawing, orange ones are estimated.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from simulation import fort_pierce as fp  # noqa: E402

#: Every truck door of the building: centres in feet from its west face, measured on
#: the plan to the nearest half foot.
NORTH = (
    18.0, 31.0, 44.0, 57.0, 83.0, 96.0, 109.0, 135.0, 148.0, 161.0, 174.0, 187.0, 213.0,
    226.0, 252.0, 265.0, 278.0, 291.0, 304.0, 317.0, 330.0, 343.0, 369.0, 382.0, 395.0,
    408.0, 421.0, 434.0, 447.0, 460.0, 486.0, 499.0, 512.0, 525.0, 551.0, 564.0, 577.0,
    603.0, 616.0, 629.0, 642.0, 655.0, 668.0, 681.0, 720.0, 733.0, 746.0, 759.0, 772.0,
    785.0, 798.0, 811.0, 954.0, 967.0, 980.0, 993.0, 1006.0, 1019.0, 1032.0, 1045.0, 1071.0,
    1084.0, 1097.0, 1110.0, 1123.0, 1136.0, 1149.0, 1188.0, 1201.0, 1214.0, 1227.0, 1240.0,
    1253.0, 1266.0, 1279.0, 1305.0, 1318.0, 1331.0, 1344.0, 1357.0, 1370.0, 1383.0, 1396.0,
    1422.0, 1435.0, 1448.0, 1461.0, 1474.0, 1487.0, 1500.0, 1513.0, 1539.0, 1552.0, 1565.0,
    1578.0, 1591.0, 1604.0, 1617.0, 1630.0,
)
SOUTH = (
    382.0, 395.0, 408.0, 421.0, 434.0, 447.0, 460.0, 473.0, 499.0, 512.0, 525.0, 551.0,
    564.0, 577.0, 590.0, 616.0, 629.0, 642.0, 655.0, 668.0, 681.0, 694.0, 707.0, 733.0,
    746.0, 759.0, 772.0, 785.0, 798.0, 811.0, 824.0, 850.0, 863.0, 876.0, 889.0, 902.0,
    915.0, 928.0, 941.0, 1097.0, 1110.0, 1123.0, 1136.0, 1149.0, 1162.0, 1175.0, 1188.0,
    1214.0, 1227.0, 1240.0, 1253.0, 1266.0, 1279.0, 1292.0, 1305.0, 1331.0, 1344.0, 1357.0,
    1370.0, 1383.0, 1396.0, 1409.0, 1422.0, 1461.0, 1474.0, 1487.0, 1500.0, 1513.0, 1526.0,
    1539.0, 1565.0, 1578.0, 1591.0, 1604.0, 1617.0, 1630.0, 1643.0,
)
FT = 12
MEASURED, ESTIMATED, INK = "#1d4ed8", "#c2570c", "#17212b"
WIDTH = 1920


def feet(inches: float) -> str:
    whole, rest = divmod(round(inches), 12)
    return f"{whole:,} ft {rest} in" if rest else f"{whole:,} ft"


def both(inches: float) -> str:
    return f"{feet(inches)} ({inches * fp.INCH:.{1 if inches > 400 else 2}f} m)"


class Drawing:
    def __init__(self) -> None:
        self.parts: list[str] = []

    def rect(self, x, y, w, h, fill="none", stroke="none", width=1, extra=""):
        self.parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
                          f'fill="{fill}" stroke="{stroke}" stroke-width="{width}" {extra}/>')

    def line(self, x0, y0, x1, y1, stroke=INK, width=1.0, extra=""):
        self.parts.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" '
                          f'stroke="{stroke}" stroke-width="{width}" {extra}/>')

    def text(self, x, y, words, size=17, fill=INK, anchor="middle", weight=400, turn=0):
        turned = f' transform="rotate({turn} {x:.1f} {y:.1f})"' if turn else ""
        self.parts.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
                          f'text-anchor="{anchor}" font-weight="{weight}"{turned}>{words}</text>')

    def across(self, x0, x1, y, words, colour, size=16, lift=-7):
        self.line(x0, y, x1, y, colour, 1.4)
        for x in (x0, x1):
            self.line(x, y - 7, x, y + 7, colour, 1.4)
        self.text((x0 + x1) / 2, y + lift, words, size, colour, weight=600)

    def down(self, y0, y1, x, words, colour, size=16):
        self.line(x, y0, x, y1, colour, 1.4)
        for y in (y0, y1):
            self.line(x - 7, y, x + 7, y, colour, 1.4)
        self.text(x + 12, (y0 + y1) / 2 + 5, words, size, colour, anchor="start", weight=600)


def building(d: Drawing, left: float, top: float) -> None:
    """The whole building, seen as the architect draws it: north at the top."""
    s = 1350 / fp.BUILDING_WIDTH
    w, h = fp.BUILDING_WIDTH * s, fp.BUILDING_DEPTH * s
    d.rect(left, top, w, h, "#f8fafc", INK, 3)
    lines = [fp.WALL] + [fp.WALL + fp.END_BAY + k * fp.MIDDLE_BAY for k in range(11)]
    lines.append(fp.BUILDING_DEPTH - fp.WALL)
    for k in range(29):
        x = left + (fp.WALL + k * fp.BAY) * s
        for y in lines[1:-1]:
            d.rect(x - 1.3, top + y * s - 1.3, 2.6, 2.6, "#64748b")
    for doors, y in ((NORTH, top - 8), (SOUTH, top + h)):
        for door in doors:
            d.rect(left + (door * FT - fp.DOOR_WIDTH / 2) * s, y, fp.DOOR_WIDTH * s, 8, "#334155")
    x0 = left + fp.GRID_L * s
    d.rect(x0, top - 12, fp.SLICE_BAYS * fp.BAY * s, h + 24, "#facc15", "#b45309", 2, 'fill-opacity="0.35"')
    d.text(x0 + fp.SLICE_BAYS * fp.BAY * s / 2, top + h / 2 + 5, "This slice", 17, "#7c2d12", weight=700)
    d.across(left, left + w, top - 38, both(fp.BUILDING_WIDTH), MEASURED)
    d.down(top, top + h, left + w + 24, both(fp.BUILDING_DEPTH), MEASURED)
    d.text(left - 14, top + 4, "North", 15, anchor="end")
    d.text(left - 14, top + h + 4, "South", 15, anchor="end")
    d.text(left + w / 4, top + h + 32, f"{len(NORTH)} truck doors on the north side, {len(SOUTH)} on the south side, "
           f"each {feet(fp.DOOR_WIDTH)} wide", 16, MEASURED, weight=600)


def slice_plan(d: Drawing, left: float, top: float) -> None:
    parts = fp.build()
    s = 1640 / fp.BUILDING_DEPTH
    m = s / fp.INCH
    w, h = parts["size"][0] * m, parts["size"][1] * m
    d.rect(left, top, w, h, "#f8fafc")
    for x in (left, left + w - fp.WALL * s):
        d.rect(x, top, fp.WALL * s, h, INK)
    for y in (top, top + h):
        d.line(left, y, left + w, y, "#64748b", 2, 'stroke-dasharray="14 6"')
    for x0, y0, x1, y1 in parts["racks"]:
        d.rect(left + x0 * m, top + y0 * m, (x1 - x0) * m, (y1 - y0) * m, "#fde3c8", "#c2570c", 1)
    for x, y in parts["columns"]:
        d.rect(left + x * m - 2.5, top + y * m - 2.5, 5, 5, INK)
    for doors, x in ((parts["north_doors"], left - 9), (parts["south_doors"], left + w)):
        for y in doors:
            d.rect(x, top + (y * m - fp.DOOR_WIDTH * s / 2), 9, fp.DOOR_WIDTH * s, "#334155")
    for x, y in parts["picks"]:
        d.rect(left + x * m - 1.8, top + y * m - 1.8, 3.6, 3.6, "#16a34a")
    for x, y in parts["stations"]:
        d.rect(left + x * m - 5, top + y * m - 5, 10, 10, "#dc2626")
    for x, y in parts["docks"]:
        d.rect(left + x * m - 3, top + y * m - 3, 6, 6, "#7c3aed")

    grid = [fp.WALL, fp.WALL + fp.END_BAY]
    grid += [grid[1] + k * fp.MIDDLE_BAY for k in range(1, fp.MIDDLE_BAYS + 1)]
    grid.append(fp.BUILDING_DEPTH - fp.WALL)
    d.across(left, left + w, top - 78, both(fp.BUILDING_DEPTH), MEASURED)
    for a, b in zip(grid, grid[1:]):
        d.across(left + a * s, left + b * s, top - 38, feet(b - a), MEASURED, 14)
    for number, x in enumerate(grid, 1):
        d.text(left + x * s, top - 14, str(number), 13, "#64748b")
    d.down(top, top + h, left + w + 26, feet(fp.SLICE_BAYS * fp.BAY), MEASURED)
    d.text(left + w + 38, top + h / 2 + 26, f"({fp.SLICE_BAYS * fp.BAY * fp.INCH:.1f} m)", 16, MEASURED, "start", 600)
    for k, name in enumerate("ONML"):
        d.text(left - 22, top + (fp.WALL + k * fp.BAY) * s + 5, name, 15, "#64748b")

    block, y = parts["racks"][0] / fp.INCH, top + h + 26
    pitch = fp.RACK_LENGTH + fp.CROSS_AISLE
    d.across(left + block[0] * s, left + block[2] * s, y, both(fp.RACK_LENGTH), ESTIMATED, 15, 22)
    d.across(left + block[2] * s, left + (block[0] + pitch) * s, y, feet(fp.CROSS_AISLE), ESTIMATED, 15, 22)
    d.across(left + (fp.BUILDING_DEPTH - fp.WALL - fp.STAGING) * s, left + (fp.BUILDING_DEPTH - fp.WALL) * s, y,
             feet(fp.STAGING), ESTIMATED, 15, 22)
    legend = [("#fde3c8", "Pallet racking"), (INK, "Building column"), ("#334155", "Truck door"),
              ("#16a34a", "Pick point"), ("#dc2626", "Packing station"), ("#7c3aed", "Robot charger")]
    x = left
    for colour, words in legend:
        d.rect(x, y + 44, 16, 16, colour, "#94a3b8")
        d.text(x + 24, y + 58, words, 16, anchor="start")
        x += 48 + 9.2 * len(words)


def detail(d: Drawing, left: float, top: float) -> None:
    """One column bay across the racks, large enough to dimension."""
    s = 900 / fp.BAY
    pitch = fp.BAY / fp.ROWS_PER_BAY
    d.parts.append(f'<clipPath id="bay"><rect x="{left}" y="{top}" width="900" height="120"/></clipPath>')
    d.rect(left, top, 900, 120, "#f8fafc", "#cbd5e1")
    for row in range(fp.ROWS_PER_BAY + 1):
        middle = left + row * pitch * s
        for side in (-1, 1):
            x = middle + (4 if side > 0 else -52) * s
            d.rect(x, top, 48 * s, 120, "#fde3c8", "#c2570c", 1.2, 'clip-path="url(#bay)"')
        if row % fp.ROWS_PER_BAY == 0:
            d.rect(middle - 6 * s, top + 52, 12 * s, 12 * s, INK, extra='clip-path="url(#bay)"')
    robot = left + (pitch / 2 + 20) * s
    d.parts.append(f'<circle cx="{robot:.1f}" cy="{top + 60}" r="{0.171 / fp.INCH * s:.1f}" fill="#38bdf8" stroke="{INK}"/>')
    d.text(robot, top + 92, "Robot, 342 mm", 15)
    d.across(left, left + 900, top - 34, f"Column to column: {both(fp.BAY)}", MEASURED)
    half = fp.RACK_DEPTH / 2
    d.across(left + half * s, left + (pitch - half) * s, top + 146, f"Aisle {both(pitch - 2 * half)}", ESTIMATED, 15, 24)
    d.across(left + (pitch - half) * s, left + (pitch + half) * s, top + 190, f"Two pallets, back to back: {both(2 * half)}", ESTIMATED, 15, 24)


def main() -> None:
    d = Drawing()
    d.rect(0, 0, WIDTH, 1560, "#ffffff")
    d.text(60, 58, "Amazon grocery warehouse HFL1, Fort Pierce, Florida", 32, anchor="start", weight=700)
    d.text(60, 92, "Blue: measured on the architect&#8217;s plan (RSP Architects, sheet A1.01, 22 December 2025).", 18, MEASURED, "start", 600)
    d.text(60, 118, "Orange: estimated. The plan leaves the inside blank, so the racking is standard pallet racking fitted to the real columns.", 18, ESTIMATED, "start", 600)
    d.text(60, 170, "1. The whole building", 23, anchor="start", weight=700)
    building(d, 130, 246)
    d.text(60, 860, "2. The slice in the simulator, from truck doors to truck doors (north is on the left, west at the bottom)", 23, anchor="start", weight=700)
    slice_plan(d, 60, 975)
    d.text(60, 1590, "3. One column bay, across the racks", 23, anchor="start", weight=700)
    detail(d, 60, 1680)
    height = 1920
    d.parts[0] = f'<rect width="{WIDTH}" height="{height}" fill="#ffffff"/>'
    out = ROOT / "docs" / "images" / "fort_pierce_plan.svg"
    out.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" '
        f'font-family="Noto Sans, Arial, sans-serif">\n' + "\n".join(d.parts) + "\n</svg>\n"
    )
    print(out)


if __name__ == "__main__":
    main()
