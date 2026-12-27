"""New floors: generated, drawn and read from pictures."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

import backend.main as server
from drivers import LearnedDriver
from simulation import designs, floors, picture
from simulation.routes import FAR, distance, distance_maps
from simulation.warehouse import Setup, Warehouse

SKETCH = """
............
  RRRR  RRRR

  RRRR  RRRR

............
"""


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(designs, "FOLDER", tmp_path)
    monkeypatch.setattr(server, "RESULTS", tmp_path)
    # Floors are remembered by name, and every test has its own folder.
    floors.get_floor.cache_clear()
    distance_maps.cache_clear()
    yield tmp_path
    floors.get_floor.cache_clear()
    distance_maps.cache_clear()


@pytest.mark.parametrize("style", designs.STYLES)
def test_every_style_makes_floors_a_robot_can_work_on(style):
    for seed in range(8):
        name, notes = designs.save(style, designs.generate(style, "small", seed))
        assert notes == []
        floor = floors.get_floor(name)
        for field in distance_maps(name):
            assert max(distance(field, x, y) for x, y in floor.goals) < FAR
    warehouse = Warehouse(Setup(floor=name, robots=2, people=1, order_every=20), LearnedDriver())
    for _ in range(8 * 300):
        warehouse.tick()
    assert warehouse.done


def test_the_same_seed_gives_the_same_floor():
    assert designs.generate("islands", "medium", 7) == designs.generate("islands", "medium", 7)
    assert designs.generate("islands", "medium", 7) != designs.generate("islands", "medium", 8)


def test_a_bare_sketch_gets_what_it_lacks():
    drawing, notes = designs.tidy(SKETCH)
    assert all(symbol in drawing for symbol in "#RsPD") and len(notes) == 4
    # What is already complete is left alone.
    assert designs.tidy(drawing) == (drawing, [])


def test_points_no_robot_can_reach_are_removed():
    drawing, notes = designs.tidy("""
############
#D.......P.#
#..RRRR....#
#..RssR....#
#..RRRR....#
#...s......#
#..........#
############
""")
    assert drawing.count("s") == 1 and "Removed 2" in notes[0]


@pytest.mark.parametrize("text, problem", [
    ("", "empty"), ("RxR", "x"), ("...\n...", "at least"), ("." * 20 + "\n" * 1 + "\n".join(["." * 20] * 9), "no racking"),
    ("\n".join(["R" * 150] * 12), "at most"),
])
def test_a_design_that_cannot_work_is_refused(text, problem):
    with pytest.raises(designs.DesignError, match=problem):
        designs.tidy(text)


def test_a_saved_floor_is_never_overwritten():
    first, _ = designs.save("My plan", designs.generate("rows", "small", 1))
    again, _ = designs.save("My plan", designs.generate("rows", "small", 1))
    other, _ = designs.save("My plan", designs.generate("rows", "small", 2))
    assert (first, again, other) == ("my_plan", "my_plan", "my_plan_2")
    assert designs.save("small", designs.generate("rows", "small", 1))[0] == "small_2"
    assert designs.load("../my_plan") is None


def draw(drawing, kind="PNG"):
    lines = drawing.split("\n")
    image = Image.new("RGB", (len(lines[0]) * 14, len(lines) * 14), "white")
    pen = ImageDraw.Draw(image)
    for r, line in enumerate(lines):
        for c, symbol in enumerate(line):
            if symbol != designs.FLOOR:
                pen.rectangle([c * 14, r * 14, c * 14 + 13, r * 14 + 13], fill=picture.COLOURS[symbol])
    data = io.BytesIO()
    image.save(data, kind)
    return data.getvalue()


@pytest.mark.parametrize("style", designs.STYLES)
def test_a_picture_in_the_key_colours_reads_back_as_drawn(style):
    drawing = designs.generate(style, "medium", 0)
    assert picture.read(draw(drawing, "JPEG"), drawing.index("\n")) == drawing


def test_an_outline_drawing_is_read_as_a_building_with_racks():
    image = Image.new("RGB", (900, 600), "white")
    pen = ImageDraw.Draw(image)
    # An L-shaped building in thin lines, with four outlined racks.
    pen.line([(50, 40), (500, 40), (500, 200), (850, 200), (850, 560), (50, 560), (50, 40)], fill=(40, 40, 40), width=5)
    for y in range(230, 480, 70):
        pen.rectangle([120, y, 780, y + 34], outline=(40, 40, 40), width=2)
    data = io.BytesIO()
    image.save(data, "PNG")
    lines = picture.read(data.getvalue(), 36).split("\n")
    assert lines[0] == lines[-1] == "#" * 36
    assert lines[3][30] == "#" and lines[3][10] == "."
    assert sum("RRRRRRRRRR" in line for line in lines) in (4, 5, 6)


def test_the_site_can_make_read_save_and_run_a_floor():
    server.live.warehouse = None
    client = TestClient(server.app)
    made = client.post("/api/floors/generate", json={"style": "zones", "size": "small", "seed": 3}).json()
    sent = client.post(f"/api/floors/read?width={made['drawing'].index(chr(10))}", content=draw(made["drawing"])).json()
    assert sent["drawing"] == made["drawing"]
    assert client.post("/api/floors/read", content=b"\x89not a picture").status_code == 400
    name = client.post("/api/floors", json={"name": "Zones!", "drawing": made["drawing"]}).json()["id"]
    listed = client.get("/api/floors").json()["floors"]
    assert [floor["id"] for floor in listed] == [name] and listed[0]["result"] is None
    assert client.post("/api/start", json={"floor": name, "robots": 3}).status_code == 200
    assert client.post("/api/start", json={"floor": "nowhere"}).status_code == 400
    assert client.post("/api/floors/test", json={"floor": "nowhere"}).status_code == 404
