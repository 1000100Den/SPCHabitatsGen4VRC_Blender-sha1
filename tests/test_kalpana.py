import json
from dataclasses import replace
from math import atan2, degrees, hypot
from pathlib import Path

import pytest

from colony_core.model import Params, colony
from colony_core.sidecar import LIMITS, build, export_options


def example(name, *, legacy=False):
    base = Path(__file__).parents[1]
    path = base / ("tests/fixtures/legacy" if legacy else "examples") / f"params-{name}.json"
    return Params(**json.loads(path.read_text()))


def metadata(plan, p):
    return build(plan, p, "4.3.2", export_options("colony.fbx"), "0"*64)


@pytest.fixture(scope="module", params=[True, False], ids=["legacy", "current"])
def habitat(request):
    p = example("kalpana", legacy=request.param)
    plan = colony(p)
    return {part.name: part for part in plan.parts}, metadata(plan, p), p


def test_legacy_default():
    default = example("default", legacy=True)
    explicit = replace(default, shape="torus")
    plan = colony(default)
    assert plan == colony(explicit)
    data = metadata(plan, default)
    assert data == metadata(colony(explicit), explicit)
    assert data["generation"]["parameters"] == dict(
        outerRadius=400, seed=0, density=.6, minHeight=4, maxHeight=12, structures=True)
    with pytest.raises(ValueError):
        replace(default, shape="unknown")


def test_budget_and_sidecar(habitat):
    parts, data, p = habitat
    params = data["generation"]["parameters"]
    assert "landscape" not in params
    assert Params(**params, landscape=True, buildingWindows=True, terrainDense=p.terrainDense, trees=p.trees) == p
    assert (params["shape"], params["radius"], params["length"],
            params["sectorWidthDegrees"]) == ("kalpana", 250, 325, 30)
    assert data["schemaVersion"] == "0.3.0"
    assert data["gravityMode"] == "unity-down"
    assert data["habitat"] == {
        "shape": "kalpana", "radius": 250, "length": 325, "sectorWidthDegrees": 30,
        "gravity": {"mode": "unity-down", "center": [0, 250, 0], "axis": [0, 0, 1]},
    }
    assert data["bounds"] == {"min": [-251, -1, -227.5], "max": [251, 501, 227.5]}
    if p.terrainDense:
        trees = sum(a.triangles for a in parts.values() if a.name.startswith("MOD_TREE_"))
        assert 90000 <= data["expected"]["triangles"]-trees <= 100000
    else:
        assert 45000 <= data["expected"]["triangles"] <= 60000
    for key, limit in LIMITS.items():
        assert data["expected"][key] <= limit
    # The origin is the midpoint of the edge spanning the central passage.
    road = parts["MOD_GROUND_ROAD"]
    assert min(y for _, y, _ in road.vertices) == 0
    assert any({(0, 0, -2), (0, 0, 2)} <= {road.vertices[i] for i in face}
               for face in road.faces)
    for spawn in data["spawns"]:
        x, y, z = spawn["position"]
        assert abs(x) < 2 and 0 < y <= .5 and z == 0
        assert spawn["rotation"] == [0, 0, 0, 1]


def test_lots_and_zones(habitat):
    parts, data, _ = habitat
    for name, low, high in (("MOD_GROUND_CITY", 2, 80), ("MOD_GROUND_PARK", 88, 152),
                            ("MOD_WATER_LAKE", 88, 152)):
        values = [abs(z) for _, _, z in parts[name].vertices]
        assert (min(values), max(values)) == (low, high)
    assert {abs(z) for _, _, z in parts["MOD_GROUND_ROAD"].vertices} == {
        2, 80, 88, 152, 162.5}
    buildings = [c for c in data["colliders"] if c["id"].startswith("COL_BLOCK_")]
    assert buildings and parts["MOD_BLOCK_CITY"].triangles > 12*len(buildings)
    for c in buildings:
        assert c["type"] == "box"
        z, half = abs(c["center"][2]), c["size"][2]/2
        assert 2 <= z-half < z+half <= 80
    for x, y, z in parts["MOD_BLOCK_CITY"].vertices:
        assert 2 <= abs(z) <= 80
        assert abs((degrees(atan2(x, 250-y))+15) % 30 - 15) <= 5


def test_envelope_and_collision(habitat):
    parts, data, _ = habitat
    visible = {v for name, part in parts.items()
               if name.startswith(("MOD_GROUND_", "MOD_WATER_")) for v in part.vertices}
    assert parts["MOD_GROUND_PARK"].smooth_angle > 0
    floors = [set(parts[f"COL_FLOOR_{i:02}"].vertices) for i in range(12)]
    assert set.union(*floors) == visible
    for i, floor in enumerate(floors):
        seam = floor & floors[i-1]
        zs = {z for _, _, z in floor}
        assert {z for _, _, z in seam} == zs
        assert {-162.5, -120, -80, -2, 2, 80, 120, 162.5} <= zs
        assert all(hypot(x, 250-y) == pytest.approx(242) for x, y, z in seam)
        slopes = set()
        for x, y, z in floor:
            angle = abs((degrees(atan2(x, 250-y))-30*i+180) % 360-180)
            h = 250-hypot(x, 250-y)
            if angle <= 5.00001:
                assert h == pytest.approx(0)
            if 10 < angle < 14 and 0 < h < 8:
                slopes.add(z)
        assert slopes == zs
    barriers = [c for c in data["colliders"] if c["id"].startswith("COL_TERRAIN_WALL_")]
    assert len(barriers) == 24
    for c in barriers:
        assert abs(c["center"][2])-c["size"][2]/2 == 2


def test_ends_and_axis(habitat):
    parts, data, _ = habitat
    for tag, sign in (("A", -1), ("B", 1)):
        wall = next(c for c in data["colliders"] if c["id"] == "COL_CAP_"+tag)
        assert wall["type"] == "box"
        assert sign*wall["center"][2]-wall["size"][2]/2 == 162.5
        assert parts["INT_CAP_WALL_"+tag].faces
        pole = (0, 250, sign*227.5)
        assert pole in parts["INT_CAP_DOME_"+tag].vertices
        dock = parts["MOD_AXIS_DOCK"]
        assert pole in dock.vertices
        assert max(sign*z for _, _, z in dock.vertices) == 227.5
        # A full-width sleeve must bridge the gap, not just a single tip.
        for z in (165.5, 227.5):
            assert (7, 250, sign*z) in dock.vertices
    for key in ("MOD_AXIS_LIGHT", "MOD_AXIS_DOCK"):
        assert parts[key].faces
        assert max(hypot(x, y-250) for x, y, z in parts[key].vertices) <= 12.001


def test_relief_is_stronger_in_parks(habitat):
    parts, _, p = habitat
    flat = colony(replace(p, terrainAmplitude=0, terrainSmooth=False))
    deviations = {}
    for part in flat.parts:
        if part.name.startswith("COL_FLOOR_"):
            for (x, y, z), (a, b, _) in zip(parts[part.name].vertices, part.vertices):
                deviations.setdefault(abs(z), []).append(hypot(x-a, y-b))
    assert max(deviations[2]) == 0
    assert 0 < max(deviations[48]) <= .2*p.terrainAmplitude
    assert max(deviations[120]) > .4
