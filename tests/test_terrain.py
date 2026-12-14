from dataclasses import replace
from math import atan2, degrees, hypot

import pytest

from colony_core.model import Params, colony
from colony_core.sidecar import LIMITS, build, export_options


def metadata(plan, params):
    return build(plan, params, "4.3.2", export_options("colony.fbx"), "0"*64)


@pytest.mark.parametrize("outer,structures", [(400, True), (900, False)])
def test_sector_surfaces(outer, structures):
    p = Params(outer, 42, 1, 4, 12, structures, terrain=True, terrainMaxHeight=10)
    r = outer-p.tube
    plan = colony(p)
    data = metadata(plan, p)
    assert data["schemaVersion"] == "0.2.0"
    assert data["bounds"]["min"][1] == pytest.approx(-p.tube)
    assert Params(**data["generation"]["parameters"]) == p
    for key, limit in LIMITS.items():
        assert data["expected"][key] <= limit

    parts = {part.name: part for part in plan.parts}
    visible = set(parts["MOD_TERRAIN_RING"].vertices)
    flat = {v for name, part in parts.items() if name.startswith("COL_FLOOR_")
            for v in part.vertices}
    slopes = {c["id"] for c in data["colliders"] if c["id"].startswith("COL_TERRAIN_")
              and c["type"] == "mesh" and c["walkable"]}
    assert slopes == {f"COL_TERRAIN_SLOPE_{i:02}" for i in range(12)}
    for i in range(12):
        vertices = set(parts[f"COL_TERRAIN_SLOPE_{i:02}"].vertices)
        assert vertices <= visible
        adjacent = set(parts[f"COL_TERRAIN_SLOPE_{(i+1)%12:02}"].vertices)
        seam = vertices & adjacent
        assert {z for x, y, z in seam} == {-p.tube, p.tube}
        assert len(vertices & flat) == 4
        samples = set()
        for x, y, z in vertices:
            angle = (degrees(atan2(x, r-y))-30*i+180) % 360-180
            samples.add(round(angle, 6))
            u = (abs(angle)-5)/10
            assert -1e-9 <= u <= 1+1e-9
            assert r-hypot(x, r-y) == pytest.approx(10*u*u*(3-2*u), abs=1e-9)
            if (x, y, z) in seam:
                assert angle == pytest.approx(15)
        assert {-15, -10, -5, 5, 10, 15} <= samples


@pytest.mark.parametrize("density", [0, .5, 1])
def test_clearance_and_street(density):
    p = Params(400, 12, 1, 4, 12, terrain=True, barrierHeight=6, barrierDensity=density)
    r = p.outerRadius-p.tube
    plan = colony(p)
    walls = [b for b in plan.boxes if b["id"].startswith("COL_TERRAIN_")]
    assert len(walls) == (24 if density else 0)
    if density:
        for i in range(12):
            pair = [b for b in walls if b["id"].startswith(f"COL_TERRAIN_WALL_{i:02}_")]
            assert len(pair) == 2
            assert pair[0]["center"][2] == -pair[1]["center"][2]
            for b in pair:
                x, y, _ = b["center"]
                assert degrees(atan2(x, r-y)) % 360 == pytest.approx(30*i+15)
                assert r-hypot(x, r-y) == pytest.approx(p.terrainMaxHeight+3)
    for b in walls:
        assert b["size"] == pytest.approx((1, 6, (p.tube-2)*density))
    # All boxes rotate about Z. No solid obstacle enters the axial opening.
    for b in plan.boxes:
        assert abs(b["center"][2])-b["size"][2]/2 >= 2-1e-9
    blocks = [b for b in plan.boxes if b["id"].startswith("COL_BLOCK_")]
    original = colony(replace(p, terrain=False))
    old_vertices = next(part.vertices for part in original.parts if part.name == "MOD_BLOCK_RING")
    old_boxes = [b for b in original.boxes if b["id"].startswith("COL_BLOCK_")]
    expected = [b for i, b in enumerate(old_boxes)
                if all(abs((degrees(atan2(x, r-y))+15) % 30-15) <= 5
                       for x, y, z in old_vertices[8*i:8*i+8])]
    assert blocks == expected
    vertices = next(part.vertices for part in plan.parts if part.name == "MOD_BLOCK_RING")
    assert len(vertices) == 8*len(blocks) > 0
    for x, y, z in vertices:
        assert abs((degrees(atan2(x, r-y))+15) % 30-15) <= 5


@pytest.mark.parametrize("structures", [True, False])
def test_terrain_disabled(structures):
    p = Params(400, 42, .6, 4, 12, structures)
    off = replace(p, terrain=False, terrainMaxHeight=3, barrierHeight=7, barrierDensity=.2)
    legacy = colony(p)
    assert colony(off) == legacy
    data = metadata(legacy, p)
    assert metadata(colony(off), off) == data
    assert not any("TERRAIN" in part.name for part in legacy.parts)
    assert not any("TERRAIN" in b["id"] for b in legacy.boxes)
    keys = {"outerRadius", "seed", "density", "minHeight", "maxHeight"}
    assert set(data["generation"]["parameters"]) == keys | ({"structures"} if structures else set())


@pytest.mark.parametrize("options", [
    {"terrain": 1}, {"terrainMaxHeight": -1}, {"barrierDensity": 1.1},
    {"barrierHeight": 0}, {"terrainMaxHeight": 20, "barrierHeight": 5},
])
def test_invalid_terrain(options):
    with pytest.raises(ValueError):
        Params(400, 1, 1, 4, 12, **options)
