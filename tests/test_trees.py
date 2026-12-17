"""Tree budgets, independent placement checks and pre-tree regression hashes."""
from collections import Counter, defaultdict
from dataclasses import replace
from hashlib import sha256
import json
from math import atan2, cos, degrees, dist, floor, hypot, sin
from pathlib import Path

import pytest

from colony_core.model import Params, colony, offset
from colony_core.sidecar import build, export_options
from sidecar_compat import as_v02


def example(name):
    path = Path(__file__).parents[1] / "examples" / f"params-{name}.json"
    return Params(**json.loads(path.read_text()))


def metadata(plan, p):
    return build(plan, p, "4.3.2", export_options("colony.fbx"), "0"*64)


# Captured before editing the examples on main (4210ef2), CPython/Linux.
# Kalpana updated from 44a9d03 for glass walls and opaque end cuts.
@pytest.mark.parametrize("name,digest", [
    ("default", "10d31b07963a9263d8eb607ac902eba1e57b94daea0df9aab3c18c6e8fc48782"),
    ("terrain", "f3b0b8d3b1832609f7e9a8e775cce50d9bde6fcd33e9d8d82eea345409e9702e"),
    ("kalpana", "056e14f555c023bca0fe44c51379cd4c95772d9f29710965960450294c51e36f"),
])
def test_disabled(name, digest):
    p = replace(example(name), trees=False)
    plan = colony(p)
    assert sha256(repr((plan, as_v02(metadata(plan, p)))).encode()).hexdigest() == digest
    with pytest.raises(ValueError):
        replace(p, trees=1)


def ground_index(plan, radius):
    """Index visible dry ground by whole degrees for independent root checks."""
    bins = defaultdict(list)
    for part in plan.parts:
        if not part.name.startswith(("MOD_GROUND_CITY", "MOD_GROUND_PARK", "MOD_DECK_", "COL_TERRAIN_SLOPE_")):
            continue
        for face in part.faces:
            if part.name.startswith("MOD_DECK_") and part.tints[face[0]] == (.18, .76, 1):
                continue  # water
            pts = [part.vertices[i] for i in face]
            angles = [degrees(atan2(x, radius-y)) % 360 for x, y, _ in pts]
            if max(angles)-min(angles) > 180:
                angles = [a-360 if a > 180 else a for a in angles]
            for degree in range(floor(min(angles)), floor(max(angles))+1):
                for i in range(2, len(pts)):
                    bins[degree % 360].append((pts[0], pts[i-1], pts[i]))
    return bins


def on_ground(root, angle, triangle):
    # Project into tangent and axial coordinates and interpolate radial height.
    x, y, z = root
    (a, b, h), (c, d, j), (e, f, k) = [
        ((u-x)*cos(angle)+(v-y)*sin(angle), w-z, (v-y)*cos(angle)-(u-x)*sin(angle))
        for u, v, w in triangle]
    det = (c-a)*(f-b)-(d-b)*(e-a)
    s, t = (b*e-a*f)/det, (a*d-b*c)/det
    if min(s, t, 1-s-t) < -1e-8 or abs(h+s*(j-h)+t*(k-h)) > 1e-7:
        return False
    assert hypot((j-h)*(f-b)-(k-h)*(d-b), (k-h)*(c-a)-(j-h)*(e-a)) <= .35*abs(det)
    return True


@pytest.mark.parametrize("name", ["default", "terrain", "kalpana"])
def test_placement(name):
    p = example(name)
    plan = colony(p)
    assert plan == colony(p)
    original = colony(replace(p, trees=False))
    assert [b for b in plan.boxes if not b["id"].startswith("COL_TREE_")] == original.boxes
    for part in original.parts:
        if part.name.startswith(("MOD_BLOCK_", "COL_", "MOD_DECK_", "MOD_GROUND_", "MOD_WATER_")):
            current = next(a for a in plan.parts if a.name == part.name)
            assert (current.vertices, current.faces) == (part.vertices, part.faces)
            if part.tints:
                assert current.tints == part.tints

    kalpana = p.shape == "kalpana"
    radius = p.radius if kalpana else p.outerRadius-p.tube
    ground = ground_index(plan, radius)
    buildings = [b for b in plan.boxes if b["id"].startswith("COL_BLOCK_")]
    roots, sectors, zones = [], Counter(), set()
    for box in plan.boxes:
        if not box["id"].startswith("COL_TREE_"):
            continue
        width, height, depth = box["size"]
        assert box["type"] == "box" and width == depth < 1 and 2 <= height <= 4.4
        angle = 2*atan2(*box["rotation"][2:])
        root = offset(box["center"], angle, 0, -height/2, 0)
        x, y, z = root
        sector = int(box["id"].split("_")[2])
        assert abs((degrees(angle)-30*sector+180) % 360-180) <= 13.5
        sectors[sector] += 1
        assert any(on_ground(root, angle, tri) for tri in ground[floor(degrees(angle)) % 360])
        assert all(dist(root, other) >= 4.5 for other in roots)
        roots.append(root)
        if abs(z) < (80 if kalpana else .58*p.tube):
            assert abs(z) > 2
            zones.add("city")
            for b in buildings:
                u, v, w = b["center"]
                a = 2*atan2(*b["rotation"][2:])
                if abs(z-w) <= b["size"][2]/2 and hypot(x-u, y-v) < 40:
                    assert abs((x-u)*cos(a)+(y-v)*sin(a)) > b["size"][0]/2
        else:
            if kalpana:
                assert 88 < abs(z) < 152
            zones.add("north" if z > 0 else "south")
    assert zones == {"city", "north", "south"}
    assert len(sectors) == 12
    trees = [a for a in plan.parts if a.name.startswith("MOD_TREE_")]
    assert len(trees) == 2
    assert sum(a.triangles for a in trees) == 48*len(roots)
    assert all(2500 <= count*48 <= 3000 for count in sectors.values())
    for part in trees:
        for x, y, z in part.vertices:
            assert abs((degrees(atan2(x, radius-y))+15) % 30-15) <= 13.5
            assert abs(z) > 2
            if kalpana:
                assert abs(z) < 80 or 88 < abs(z) < 152
            else:
                assert hypot(radius-hypot(x, radius-y), z) < p.tube


@pytest.mark.parametrize("name", ["default", "kalpana"])
def test_tree_overrides(name):
    opts = {m: {"shader": "lit", "color": [.25, .5, .75, 1]} for m in ("MAT_TRUNK", "MAT_LEAF")}
    p = replace(example(name), materials=opts)
    data = metadata(colony(p), p)
    assert "trees" not in data["generation"]["parameters"]
    expected = opts.copy()
    if name == "kalpana":
        expected["MAT_GLASS"] = {"color": [.68, .80, .88, .25], "alpha": .25}
    assert {m["id"]: m["overrides"] for m in data["materials"] if "overrides" in m} == expected
    assert data["expected"]["materials"] <= 12


def test_tree_seed_on_unchanged_flat_deck():
    p = Params(400, 0, 0, 4, 12, structures=False, trees=True)
    first, second = colony(p), colony(replace(p, seed=1))
    assert first.parts[:-2] == second.parts[:-2]
    assert first.parts[-2:] != second.parts[-2:]
    leaves = first.parts[-1]
    assert len(set(leaves.tints)) == 2
    # A reused sector pattern would have the same axial coordinates.
    patterns = defaultdict(list)
    for box in first.boxes:
        if box["id"].startswith("COL_TREE_"):
            patterns[box["id"].split("_")[2]].append(round(box["center"][2], 5))
    assert len({tuple(zs) for zs in patterns.values()}) == 12
