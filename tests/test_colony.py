from hashlib import sha256
from math import atan2, hypot, cos, pi, sin, tan, radians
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
    p = Params(radius, 42, density, 4, 12, structures=False)
    t = radius * .073
    assert p.tube == pytest.approx(t)
    plan = colony(p)
    data = sidecar(plan, p)
    assert "structures" not in data["generation"]["parameters"]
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
    ("structures", 1), ("structures", "false"), ("structures", None),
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
    assert data["schemaVersion"] == "0.3.0"
    assert "habitat" not in data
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
    params = Params(outer, 42, 1, 4, 12, structures=False)
    t = params.tube
    radius = outer - t
    half = radius*tan(pi/128)
    plan = colony(params)
    parts = {part.name: part for part in plan.parts}
    data = sidecar(plan, params)
    assert data["schemaVersion"] == "0.3.0"
    assert data["gravityMode"] == "unity-down"
    assert data["habitat"] == {
        "shape": "torus", "radius": radius, "sectorWidthDegrees": 30,
        "gravity": {"mode": "unity-down", "center": [0, radius, 0], "axis": [0, 0, 1]},
    }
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


@pytest.mark.parametrize("outer", [400, 900])
def test_structures(outer):
    args = (outer, 42, 1, 4, 12)
    p = Params(*args, structures=True)
    plan = colony(p)
    assert colony(Params(*args)) == plan
    data = sidecar(plan, p)
    ring = Params(*args, structures=False)
    legacy = sidecar(colony(ring), ring)
    validate(legacy)
    for key in ("spawns", "colliders", "zones"):
        assert data[key] == legacy[key]
    assert data["expected"]["slots"] <= 16
    assert data["expected"]["triangles"] == sum(m["triangles"] for m in data["modules"])
    t = .073*outer
    r = outer-t
    assert data["bounds"]["min"] == pytest.approx((-outer, -t, -2*t-.2*outer))
    assert data["bounds"]["max"] == pytest.approx((outer, r+outer, .5*outer))
    positions = {m["id"]: m["position"] for m in data["modules"]}
    parts = {m.name: m for m in plan.parts}
    assert positions["MOD_HUB"] == pytest.approx((0, r, 0))
    assert positions["MOD_SUPPORT"] == pytest.approx((0, r, 0))
    for x, y, z in parts["MOD_HUB"].vertices:
        radius = hypot(x, y-r)
        if radius:
            assert radius == pytest.approx((.03 if abs(z) == 2*t else .06)*outer)
            assert abs(z) in (1.5*t, 2*t)

    for i, degrees in enumerate(range(30, 360, 60)):
        name = f"MOD_SPOKE_{i:02}"
        a = radians(degrees)
        mid = (.06*outer + r-t)/2
        assert positions[name] == pytest.approx((mid*sin(a), r-mid*cos(a), 0))
        distances = []
        for x, y, z in parts[name].vertices:
            assert abs(atan2(x, r-y)) > radians(15)
            distances.append(x*sin(a) + (r-y)*cos(a))
            radial = hypot(x*cos(a) + (y-r)*sin(a), z)
            assert radial < 1e-9 or radial == pytest.approx(.015*outer)
        assert (min(distances), max(distances)) == pytest.approx((.06*outer, r-t))

    assert positions["MOD_REFLECTOR"] == pytest.approx((0, r, .45*outer))
    mirror = parts["MOD_REFLECTOR"]
    assert mirror.vertices[0] == pytest.approx((0, r, .5*outer))
    for x, y, z in mirror.vertices[1:]:
        assert (hypot(x, y-r), z) == pytest.approx((.35*outer, .45*outer))
    for face in mirror.faces:
        a, b, c = (mirror.vertices[i] for i in face)
        assert (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0]) < 0

    assert positions["MOD_SOLAR_FURNACE"] == pytest.approx((0, r, .2*outer))
    furnace = parts["MOD_SOLAR_FURNACE"].vertices
    assert max(hypot(x, y-r) for x, y, z in furnace) == pytest.approx(.04*outer)
    assert max(z for x, y, z in furnace) - min(z for x, y, z in furnace) == pytest.approx(.08*outer)
    for side, sign in (("L", -1), ("R", 1)):
        name = "MOD_SOLAR_PANEL_" + side
        assert positions[name] == pytest.approx((sign*.31*outer, r, -2*t-.1*outer))
        xs, ys, zs = zip(*parts[name].vertices)
        assert max(xs)-min(xs) == pytest.approx(.5*outer)
        assert max(zs)-min(zs) == pytest.approx(.2*outer)


def test_material_overrides():
    options = {"color": [1, .5, 0, .25], "shader": "lit", "doubleSided": True}
    p = Params(400, 0, .6, 4, 12, materials={"MAT_SOLAR": options})
    data = sidecar(colony(p), p)
    validate(data)
    assert data["schemaVersion"] == "0.3.0"
    mats = {m["id"]: m for m in data["materials"]}
    assert mats["MAT_SOLAR"]["color"] == options["color"][:3]
    assert mats["MAT_SOLAR"]["overrides"] == options
    assert mats["MAT_DECK"] == dict(id="MAT_DECK", color=[.45, .5, .55],
                                    shader="unlit", vertexColor="AO", doubleSided=False)


@pytest.mark.parametrize("example", ["params-default.json", "params-terrain.json"])
def test_legacy_materials(example):
    import json
    from pathlib import Path

    source = Path(__file__).resolve().parents[1] / "examples" / example
    params = json.loads(source.read_text())
    params.pop("buildingWindows")
    params.pop("trees")
    p = Params(**params)
    empty = Params(**params, materials={})
    data = sidecar(colony(p), p)
    assert data == sidecar(colony(empty), empty)
    assert "materials" not in data["generation"]["parameters"]
    assert data["materials"] == [
        dict(id=name, color=color, shader="unlit", vertexColor="AO", doubleSided=False)
        for name, color in [
            ("MAT_DECK", [.45, .5, .55]), ("MAT_HULL", [.72, .78, .8]),
            ("MAT_BLOCK", [.52, .64, .73]), ("MAT_MIRROR", [.96, .98, 1]),
            ("MAT_SOLAR", [.025, .07, .22]), ("MAT_FURNACE", [.95, .42, .12]),
        ]
    ]


@pytest.mark.parametrize("materials", [
    None, {"MAT_UNKNOWN": {}}, {"MAT_DECK": {"shader": "unknown"}},
    {"MAT_BLOCK": {"color": [1, 0, 0]}}, {"MAT_BLOCK": {"color": [1, 0, 0, 2]}},
    {"MAT_SOLAR": {"doubleSided": 1}}, {"MAT_HULL": {"doubleSided": True}},
])
def test_invalid_materials(materials):
    with pytest.raises(ValueError):
        Params(400, 0, .6, 4, 12, materials=materials)


def test_habitat_validation():
    p = Params(400, 42, 0, 4, 12, structures=False)
    data = sidecar(colony(p), p)
    h = data.pop("habitat")
    with pytest.raises(ValidationError):
        validate(data)
    for invalid in (
        dict(h, shape="unknown"), dict(h, radius=0), dict(h, sectorWidthDegrees=0),
        dict(h, sectorWidthDegrees=361), dict(h, length=None), dict(h, shape="kalpana"),
        dict(h, shape="kalpana", length=-1), dict(h, gravity={}),
        dict(h, gravity=dict(h["gravity"], mode="radial")),
        dict(h, gravity=dict(h["gravity"], center=[0, 1])),
        dict(h, gravity=dict(h["gravity"], axis=[0, 0, 0])),
    ):
        with pytest.raises(ValidationError):
            validate(dict(data, habitat=invalid))
    with pytest.raises(ValueError, match="gravity center"):
        validate(dict(data, habitat=dict(h, gravity=dict(h["gravity"], center=[0, 400, 0]))))
