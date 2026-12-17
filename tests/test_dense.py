"""Budget and walkable surface checks for the shipped presets."""
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
from math import atan2, degrees, hypot
from pathlib import Path

import pytest

from colony_core.model import Params, colony
from colony_core.sidecar import LIMITS, build, export_options
from sidecar_compat import as_v02

ROOT = Path(__file__).parents[1]


def metadata(plan, p):
    return build(plan, p, "4.3.2", export_options("colony.fbx"), "0"*64)


# Full plans (including window tints) and sidecars captured on 265c139.
# Kalpana updated from 44a9d03 for glass walls and opaque end cuts.
@pytest.mark.parametrize("name,digest", [
    ("default", "4fe30b6c6e4bb6e9dce29d8f6d3d42d46adf54e882598775bd46c953e8638cc2"),
    ("terrain", "68bdccb5cb09132f8e2db045aeca61f5aeba9edc8cd03161fbccc85ebc86e1ea"),
    ("kalpana", "84e317f1f3dab6919947f6ff7e68541d897d944be824cae8ea709b6d0e7545dd"),
])
def test_previous_presets(name, digest):
    path = ROOT / "tests/fixtures/legacy" / f"params-{name}.json"
    p = Params(**json.loads(path.read_text()))
    plan = colony(p)
    assert sha256(repr((plan, as_v02(metadata(plan, p)))).encode()).hexdigest() == digest


def grade(a, b, c, radius):
    # Compare the face normal to the inward radius at all three corners.
    x, y, z = (v-w for v, w in zip(b, a))
    l, m, n = (v-w for v, w in zip(c, a))
    nx, ny, nz = y*n-z*m, z*l-x*n, x*m-y*l
    radial = min(abs(-nx*u+ny*(radius-v))/hypot(u, radius-v) for u, v, _ in (a, b, c))
    return (max(0, (hypot(nx, ny, nz)/radial)**2-1))**.5


@pytest.mark.parametrize("name", ["default", "terrain", "kalpana"])
def test_dense_examples(name):
    path = ROOT / "examples" / f"params-{name}.json"
    p = Params(**json.loads(path.read_text()), materials={"MAT_WINDOW": {"shader": "lit"}})
    plan = colony(p)
    data = metadata(plan, p)
    counts = data["expected"]
    trees = sum(a.triangles for a in plan.parts if a.name.startswith("MOD_TREE_"))
    assert 30000 <= trees <= 36000
    assert 90000 <= counts["triangles"]-trees <= 100000
    check_surfaces(plan, p, data)


def check_surfaces(plan, p, data):
    width = p.sectorWidthDegrees
    counts = data["expected"]
    for key, limit in LIMITS.items():
        assert counts[key] <= limit
    assert {"terrainDense", "buildingRows"}.isdisjoint(data["generation"]["parameters"])
    kalpana = p.shape == "kalpana"
    radius = p.radius if kalpana else p.outerRadius-p.tube
    buildings = [b for b in plan.boxes if b["id"].startswith("COL_BLOCK_")]
    assert len(buildings) > (210 if kalpana else 60)
    windows, = [a for a in plan.parts if a.material == "MAT_WINDOW"]
    assert windows.triangles == 8*len(buildings)
    for part in plan.parts:
        if part.material in ("MAT_BLOCK", "MAT_WINDOW"):
            for x, y, z in part.vertices:
                assert 2 <= abs(z) <= (80 if kalpana else .58*p.tube)
                assert abs((degrees(atan2(x, radius-y))+width/2) % width - width/2) <= min(5, width/6)
    for b in plan.boxes:
        if b["id"].startswith("COL_TERRAIN_WALL_"):
            assert abs(b["center"][2])-b["size"][2]/2 == pytest.approx(2)

    prefix = "COL_FLOOR_" if kalpana else "COL_TERRAIN_SLOPE_"
    floors = [a for a in plan.parts if a.name.startswith(prefix)]
    assert len(floors) == 360/width
    for i, floor in enumerate(floors):
        seam = set(floor.vertices) & set(floors[i-1].vertices)
        assert len(seam) == (28 if kalpana else 20)
        for x, y, z in seam:
            angle = degrees(atan2(x, radius-y))
            assert (angle - i*width + 180) % 360 - 180 == pytest.approx(-width/2)
            assert hypot(x, radius-y) == pytest.approx(radius-p.terrainMaxHeight)

    def triangles(parts):
        return Counter(tuple(a.vertices[k] for k in f) for a in parts for f in a.faces if len(f) == 3)

    visible = ("MOD_GROUND_", "MOD_WATER_") if kalpana else "MOD_TERRAIN_RING"
    faces = triangles(floors)
    assert faces == triangles(a for a in plan.parts if a.name.startswith(visible))
    maximum = max(grade(*face, radius) for face in faces)
    print(p.shape, width, counts, len(buildings), "buildings, maximum grade", maximum)
    assert maximum <= .6


@pytest.mark.parametrize("invalid", [
    {"terrainDense": 1}, {"buildingRows": True}, {"buildingRows": 3},
    {"buildingRows": 4, "shape": "kalpana"}, {"buildingSlots": 7},
    {"buildingSlots": 8, "shape": "kalpana"},
])
def test_dense_parameters(invalid):
    with pytest.raises(ValueError):
        Params(400, 0, .9, 4, 12, terrain=True, **invalid)


# Full plans and v0.3 sidecars captured from fb4b736 before changing sector math.
# Kalpana updated from 44a9d03 for glass walls and opaque end cuts.
@pytest.mark.parametrize("name,digest", [
    ("default", "1915698fedae83c3fadd514c67ee2431b21bc0ad37cecb3ea2709f043db662af"),
    ("terrain", "acc92eb22b87e5339cab64b60bca992d2af549920f4ae80ff99d7c3a56b29ccc"),
    ("kalpana", "91150261cbd6133c4cb2672f10009351c02376212fd73bf83f4fc1c7fdeed25d"),
])
def test_sector_default(name, digest):
    path = ROOT / "examples" / f"params-{name}.json"
    p = Params(**json.loads(path.read_text()))
    assert p == replace(p, sectorWidthDegrees=30)
    plan = colony(p)
    assert sha256(repr((plan, metadata(plan, p))).encode()).hexdigest() == digest


@pytest.mark.parametrize("width", [20, 45])
@pytest.mark.parametrize("name", ["default", "kalpana"])
def test_sector_geometry(name, width):
    path = ROOT / "examples" / f"params-{name}.json"
    p = replace(Params(**json.loads(path.read_text())), sectorWidthDegrees=width)
    plan = colony(p)
    data = metadata(plan, p)
    check_surfaces(plan, p, data)
    assert data["habitat"]["sectorWidthDegrees"] == width
    assert data["generation"]["parameters"]["sectorWidthDegrees"] == width
    radius = data["habitat"]["radius"]
    sectors = set(range(360//width))
    trees, water, streets = set(), set(), set()
    walls = Counter()
    for box in plan.boxes:
        x, y, _ = box["center"]
        angle = degrees(atan2(x, radius-y))
        if box["id"].startswith("COL_TREE_"):
            sector = int(box["id"].split("_")[2])
            trees.add(sector)
            assert abs((angle-sector*width+180) % 360-180) <= width/2-1.5
        if box["id"].startswith("COL_TERRAIN_WALL_"):
            sector = int(box["id"].split("_")[3])
            walls[sector] += 1
            assert (angle-sector*width+180) % 360-180 == pytest.approx(width/2)
    assert walls == {i: 2 for i in sectors}
    assert trees == sectors
    for part in plan.parts:
        if not part.name.startswith(("MOD_TREE_", "MOD_WATER_", "MOD_DECK_")):
            continue
        for j, (x, y, z) in enumerate(part.vertices):
            angle = degrees(atan2(x, radius-y))
            sector = round(angle/width)
            local = abs(angle-sector*width)
            if part.name.startswith("MOD_TREE_"):
                assert local <= width/2-1.5
            else:
                assert local <= min(5, width/6)+1e-9
                streets.add(sector % len(sectors))
                if part.material == "MAT_WATER" or part.tints[j] == (.18, .76, 1):
                    water.add(sector % len(sectors))
    assert streets == water == sectors


@pytest.mark.parametrize("shape", ["torus", "kalpana"])
@pytest.mark.parametrize("width", [0, -20, 21, 40, 120, 360, 720, True, "30", None,
                                  float("nan"), float("inf"), 360/2**31])
def test_invalid_sector_width(shape, width):
    with pytest.raises(ValueError, match="sectorWidthDegrees"):
        Params(400, 0, .9, 4, 12, shape=shape, sectorWidthDegrees=width)


@pytest.mark.parametrize("width", [7.5, 22.5, 180])
def test_sector_width_limits(width):
    p = Params(400, 0, 0, 4, 12, terrain=True, sectorWidthDegrees=width)
    data = metadata(colony(p), p)
    assert data["habitat"]["sectorWidthDegrees"] == width
