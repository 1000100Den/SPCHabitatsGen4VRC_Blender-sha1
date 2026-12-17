from dataclasses import replace
from math import atan2, degrees, hypot

import pytest

from colony_core.model import Params, colony
from colony_core.sidecar import LIMITS, build, export_options
from sidecar_compat import as_v02


def metadata(plan, params):
    return build(plan, params, "4.3.2", export_options("colony.fbx"), "0"*64)


@pytest.mark.parametrize("outer,structures", [(400, True), (900, False)])
def test_sector_surfaces(outer, structures):
    p = Params(outer, 42, 1, 4, 12, structures, terrain=True, terrainMaxHeight=10)
    r = outer-p.tube
    plan = colony(p)
    data = metadata(plan, p)
    assert data["schemaVersion"] == "0.3.0"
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
    {"terrain": 1}, {"terrainSmooth": 1}, {"terrainMaxHeight": -1}, {"barrierDensity": 1.1},
    {"barrierHeight": 0}, {"terrainMaxHeight": 20, "barrierHeight": 5},
])
def test_invalid_terrain(options):
    with pytest.raises(ValueError):
        Params(400, 1, 1, 4, 12, **options)


def test_relief_period_and_random_stream():
    from colony_core.model import relief_grid

    p = Params(400, 42, 1, 4, 12, terrain=True, terrainAmplitude=2)
    grids = [relief_grid(p, i, 1) for i in range(12)]
    assert grids == [relief_grid(p, i+12, 1) for i in range(12)]
    assert len({tuple(rows[10]) for axis, rows in grids}) == 12
    assert grids[0] != relief_grid(replace(p, seed=43), 0, 1)
    assert grids[0] != relief_grid(replace(p, terrainRoughness=1), 0, 1)
    zero = replace(p, terrainAmplitude=0, terrainRoughness=1)
    legacy = Params(400, 42, 1, 4, 12, terrain=True)
    original = colony(legacy)
    assert colony(zero) == original
    assert metadata(original, zero) == metadata(original, legacy)
    assert "terrainAmplitude" not in metadata(original, zero)["generation"]["parameters"]
    noisy = colony(p)
    assert [b for b in noisy.boxes if b["id"].startswith("COL_BLOCK")] == [
        b for b in original.boxes if b["id"].startswith("COL_BLOCK")]
    assert next(m for m in noisy.parts if m.name == "MOD_BLOCK_RING") == next(
        m for m in original.parts if m.name == "MOD_BLOCK_RING")


@pytest.mark.parametrize("outer,amp,rough", [(400, 2, .5), (900, 100, 1), (400, .1, 0)])
def test_relief_mesh(outer, amp, rough):
    p = Params(outer, 7, 1, 4, 12, terrain=True, terrainAmplitude=amp,
               terrainRoughness=rough, terrainMaxHeight=outer*.073*.75-4)
    plan = colony(p)
    data = metadata(plan, p)
    assert data["bounds"]["min"][1] == pytest.approx(-p.tube)
    assert Params(**data["generation"]["parameters"]) == p
    assert all(data["expected"][k] <= limit for k, limit in LIMITS.items())
    for box in plan.boxes:
        x, y, z = box["center"]
        assert abs(z)-box["size"][2]/2 >= 2-1e-9
        if box["id"].startswith("COL_TERRAIN_WALL_"):
            h = outer-p.tube-hypot(x, outer-p.tube-y)
            assert h+box["size"][1]/2 == pytest.approx(.75*p.tube)
            assert h-box["size"][1]/2 < p.terrainMaxHeight

    def triangles(part):
        return {tuple(part.vertices[k] for k in f) for f in part.faces if len(f) == 3}

    ring = next(m for m in plan.parts if m.name == "MOD_TERRAIN_RING")
    visible = triangles(ring)
    slopes = [m for m in plan.parts if m.name.startswith("COL_TERRAIN_SLOPE")]
    assert len(slopes) == 12
    r = outer-p.tube
    for i, part in enumerate(slopes):
        seam = set(part.vertices) & set(slopes[(i+1)%12].vertices)
        assert len(seam) == 18
        samples = {}
        for x, y, z in set(part.vertices):
            angle = abs((degrees(atan2(x, r-y))-30*i+180) % 360-180)
            u = (angle-5)/10
            h = r-hypot(x, r-y)
            delta = h-p.terrainMaxHeight*u*u*(3-2*u)
            assert -1e-9 <= h <= p.terrainMaxHeight+1e-9
            assert abs(delta) <= amp+1e-9
            if abs(z) <= 2 or u < 1e-9 or (x, y, z) in seam:
                assert abs(delta) < 1e-9
            if abs(u-.5) < 1e-9 and z > 2:
                samples[z] = delta
        assert max(samples.values())-min(samples.values()) > 1e-6
        faces = triangles(part)
        assert len(faces) == 1360
        assert faces <= visible
        # Project each triangle normal onto the inward radius at its first vertex.
        for a, b, c in faces:
            x, y, z = (v-w for v, w in zip(b, a))
            l, m, n = (v-w for v, w in zip(c, a))
            nx, ny, nz = y*n-z*m, z*l-x*n, x*m-y*l
            radial = abs(-nx*a[0]+ny*(r-a[1]))/hypot(a[0], r-a[1])
            assert hypot(nx, ny, nz) <= radial*hypot(1, .6)


@pytest.mark.parametrize("kwargs", [{"terrainAmplitude": -1}, {"terrainRoughness": 1.1},
                                    {"terrainRoughness": -.1}])
def test_relief_params(kwargs):
    with pytest.raises(ValueError):
        Params(400, 0, 1, 4, 12, **kwargs)


def test_legacy_terrain_output():
    """Reference from 0f6f9b4, params-terrain.json before smoothing (CPython/Linux)."""
    import hashlib
    import json
    from pathlib import Path

    def digest(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

    options = json.loads((Path(__file__).parent / "fixtures/legacy/params-terrain.json").read_text())
    assert options.pop("buildingWindows") is True
    assert options.pop("landscape") is True
    assert options.pop("terrainSmooth") is True
    p = Params(**options, terrainSmooth=False)
    assert p == Params(**options)
    plan = colony(p)
    assert all(not part.smooth_angle for part in plan.parts)
    geometry = [(part.vertices, part.faces) for part in plan.parts]
    assert digest(geometry) == "4c3289f3417c7cd37991ee1276f70fc9fcd9b5795f1efca824e5f16e3421d78c"
    assert digest(as_v02(metadata(plan, p))) == "86cd09535eee6dc226f80b31a3c0aaf66ee4e422e694130f6c2f155e1b84c40c"


@pytest.mark.parametrize("amplitude", [0, 2])
def test_smoothing_preserves_collision_and_faces(amplitude):
    p = Params(400, 42, 1, 4, 12, terrain=True, terrainAmplitude=amplitude)
    smooth = replace(p, terrainSmooth=True)
    before, after = colony(p), colony(smooth)
    assert metadata(before, p)["colliders"] == metadata(after, smooth)["colliders"]
    for a, b in zip(before.parts, after.parts, strict=True):
        if a.name != "MOD_TERRAIN_RING":
            assert a == b
        else:
            assert [[a.vertices[i] for i in f] for f in a.faces] == [
                [b.vertices[i] for i in f] for f in b.faces]
