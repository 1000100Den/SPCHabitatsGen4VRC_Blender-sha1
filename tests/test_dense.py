"""Budget and walkable surface checks for the shipped presets."""
from collections import Counter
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
@pytest.mark.parametrize("name,digest", [
    ("default", "4fe30b6c6e4bb6e9dce29d8f6d3d42d46adf54e882598775bd46c953e8638cc2"),
    ("terrain", "68bdccb5cb09132f8e2db045aeca61f5aeba9edc8cd03161fbccc85ebc86e1ea"),
    ("kalpana", "beb8bb836574f3388424ef1280b4b883d82ccc409ab1faaecdd7b14705cfe5f2"),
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
                assert abs((degrees(atan2(x, radius-y))+15) % 30 - 15) <= 5
    for b in plan.boxes:
        if b["id"].startswith("COL_TERRAIN_WALL_"):
            assert abs(b["center"][2])-b["size"][2]/2 == pytest.approx(2)

    prefix = "COL_FLOOR_" if kalpana else "COL_TERRAIN_SLOPE_"
    floors = [a for a in plan.parts if a.name.startswith(prefix)]
    assert len(floors) == 12
    for i, floor in enumerate(floors):
        seam = set(floor.vertices) & set(floors[i-1].vertices)
        assert len(seam) == (28 if kalpana else 20)
        for x, y, z in seam:
            assert hypot(x, radius-y) == pytest.approx(radius-p.terrainMaxHeight)

    def triangles(parts):
        return Counter(tuple(a.vertices[k] for k in f) for a in parts for f in a.faces if len(f) == 3)

    visible = ("MOD_GROUND_", "MOD_WATER_") if kalpana else "MOD_TERRAIN_RING"
    faces = triangles(floors)
    assert faces == triangles(a for a in plan.parts if a.name.startswith(visible))
    maximum = max(grade(*face, radius) for face in faces)
    print(name, counts, len(buildings), "buildings, maximum grade", maximum)
    assert maximum <= .6


@pytest.mark.parametrize("invalid", [
    {"terrainDense": 1}, {"buildingRows": True}, {"buildingRows": 3},
    {"buildingRows": 4, "shape": "kalpana"}, {"buildingSlots": 7},
    {"buildingSlots": 8, "shape": "kalpana"},
])
def test_dense_parameters(invalid):
    with pytest.raises(ValueError):
        Params(400, 0, .9, 4, 12, terrain=True, **invalid)
