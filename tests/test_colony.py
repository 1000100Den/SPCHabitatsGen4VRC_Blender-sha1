from hashlib import sha256
from math import cos, pi, sin, tan, radians
import re

import pytest
from jsonschema import ValidationError

from colony_core.model import Params, colony, golden
from colony_core.sidecar import build, validate, export_options


def sidecar(plan, params):
    return build(plan, params, "4.3.2", export_options("colony.fbx" if params else "golden.fbx"), sha256(b"").hexdigest())


@pytest.mark.parametrize("radius", [400, 900])
@pytest.mark.parametrize("density", [0, 1])
def test_dimensions_and_counts(radius, density):
    p = Params(radius, 42, density, 4, 12)
    t = radius * .073
    assert p.tube == pytest.approx(t)
    plan = colony(p)
    data = sidecar(plan, p)
    assert data["bounds"]["min"] == pytest.approx([-radius, -t, -t])
    assert data["bounds"]["max"] == pytest.approx([radius, 2*radius-t, t])
    assert len(data["spawns"]) == 2
    assert len(data["modules"]) == 4 * (2+density)
    assert data["expected"]["objects"] == 1 + 2 + 4*(4+density)
    assert data["expected"]["triangles"] == 128 * (2 + 2*26*2 + density*12)
    assert data["expected"]["colliderTriangles"] == 128*2
    assert sum(c["id"].startswith("COL_BLOCK_") for c in data["colliders"]) == 128*density


@pytest.mark.parametrize("field,value", [
    ("outerRadius", 399.99), ("outerRadius", 900.01), ("outerRadius", float("nan")),
    ("density", -.1), ("density", 1.1), ("seed", True), ("seed", .5),
    ("minHeight", 0), ("minHeight", 13), ("maxHeight", 30),
])
def test_invalid(field, value):
    args = dict(outerRadius=400, seed=0, density=.5, minHeight=4, maxHeight=12)
    args[field] = value
    with pytest.raises(ValueError):
        Params(**args)


def test_seed_and_names():
    p = Params(650, 12, .5, 3, 10)
    plan = colony(p)
    assert plan == colony(p)
    assert plan.boxes != colony(Params(650, 13, .5, 3, 10)).boxes
    data = sidecar(plan, p)
    assert data == sidecar(colony(p), p)
    ids = []
    for key, prefix in (("modules", "MOD|INT|EXT"), ("zones", "ZONE"),
                        ("spawns", "SPAWN"), ("colliders", "COL"), ("materials", "MAT")):
        for item in data[key]:
            assert re.fullmatch(f"({prefix})_[A-Z0-9_]+", item["id"])
            ids.append(item["id"])
    assert sorted(ids) == sorted([part.name for part in plan.parts] +
                                 [b["id"] for b in plan.boxes] + list(plan.colors))
    assert len(set(ids)) == len(ids)


def test_schema():
    p = Params(400, 0, 0, 4, 12)
    data = sidecar(colony(p), p)
    validate(dict(data, future=True))
    for key in data:
        with pytest.raises(ValidationError):
            validate({k: v for k, v in data.items() if k != key})
    with pytest.raises(ValidationError):
        validate(dict(data, spawns=data["spawns"][:1]))
    with pytest.raises(ValueError):
        validate(dict(data, modules=data["modules"]*2))
    data["generation"]["exporter"]["embed_textures"] = True
    with pytest.raises(ValidationError):
        validate(data)
    data["generation"]["exporter"]["embed_textures"] = False
    del data["generation"]["parameters"]["seed"]
    with pytest.raises(ValidationError):
        validate(data)


def test_golden_geometry():
    plan = golden()
    data = sidecar(plan, None)
    assert data["schemaVersion"] == "0.2.0"
    assert data["root"] == "COLONY_ROOT"
    cube = next(p for p in plan.parts if p.name == "MOD_CUBE")
    assert [max(axis)-min(axis) for axis in zip(*cube.vertices)] == [1,1,1]
    markers = {m["id"]: m["position"] for m in data["markers"]}
    assert markers["MARK_CUBE"] == [0, .5, 0]
    assert markers["MARK_FIN"][2] > .5
    for i, axis in enumerate("XYZ"):
        position = markers["MARK_"+axis]
        assert position[i] > 0 and sum(position) == position[i]
    assert len({max(markers["MARK_"+a]) for a in "XYZ"}) == 3


@pytest.mark.parametrize("outer", [400, 900])
def test_radial_geometry_and_spawns(outer):
    params = Params(outer, 42, 1, 4, 12)
    t = params.tube
    radius = outer - t
    half = radius*tan(pi/128)
    plan = colony(params)
    parts = {part.name: part for part in plan.parts}
    data = sidecar(plan, params)
    assert data["schemaVersion"] == "0.2.0"
    assert data["gravityMode"] == "unity-down"
    with pytest.raises(ValidationError):
        validate(dict(data, schemaVersion="0.1.0"))
    assert len({tuple(s["position"]) for s in data["spawns"]}) >= 2
    for spawn in data["spawns"]:
        x, y, z = spawn["position"]
        assert abs(x) < half and abs(z) < t
        assert y == pytest.approx(.1)
        assert spawn["rotation"] == [0, 0, 0, 1]

    boxes = {b["id"]: b for b in data["colliders"] if b["type"] == "box"}
    for i in range(128):
        tag, j = f"{i//32:02}", i%32
        a = i*pi/64
        c, s = cos(a), sin(a)

        def local(point):
            x, y, z = point
            y -= radius
            return (x*c+y*s, radius-x*s+y*c, z)

        floor = parts["COL_FLOOR_"+tag]
        deck = parts["MOD_DECK_"+tag]
        assert floor.vertices == deck.vertices and floor.faces == deck.faces
        for index, expected in zip(deck.faces[j], [(-half,0,-t), (-half,0,t),
                                                   (half,0,t), (half,0,-t)]):
            assert local(deck.vertices[index]) == pytest.approx(expected)
        # The two lips bound a virtual opening. Its normal is the cross
        # product of the axial span and the tangent between lip samples.
        hull = parts["INT_HULL_"+tag]
        first = hull.faces[j*52]
        last = hull.faces[j*52+25]
        lower, upper, previous = (local(hull.vertices[k]) for k in
                                  (first[3], last[2], first[0]))
        assert lower == pytest.approx((0, t*cos(radians(50)), -t*sin(radians(50))))
        assert upper == pytest.approx((0, lower[1], -lower[2]))
        normal_y = (upper[2]-lower[2]) * (lower[0]-previous[0])
        assert normal_y > 0
        for side in (0, 1):
            wall = boxes[f"COL_WALL_{tag}_{j:02}_{side}"]
            assert local(wall["center"]) == pytest.approx((0,t/4,(2*side-1)*t))
            assert wall["size"] == pytest.approx((2*half,t/2,t*.08))
            assert wall["rotation"] == pytest.approx((0,0,sin(a/2),cos(a/2)))
        block = boxes[f"COL_BLOCK_{tag}_{j:02}"]
        x, y, z = local(block["center"])
        assert (x, y, abs(z)) == pytest.approx((0, block["size"][1]/2, .45*t))
        assert block["rotation"] == pytest.approx((0,0,sin(a/2),cos(a/2)))
        vertices = parts["MOD_BLOCK_"+tag].vertices[8*j:8*j+8]
        for k, point in enumerate(vertices):
            assert local(point)[1] == pytest.approx(0 if k < 4 else 2*y)
