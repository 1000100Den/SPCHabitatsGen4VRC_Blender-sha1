from hashlib import sha256
from math import cos, pi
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
    assert data["bounds"]["min"] == pytest.approx([-radius, -t, -radius])
    assert data["bounds"]["max"] == pytest.approx([radius, t*cos(pi/8), radius])
    assert len(data["spawns"]) == 2
    assert len(data["modules"]) == 4 * (2+density)
    assert data["expected"]["objects"] == 1 + 2 + 4*(4+density)
    assert data["expected"]["triangles"] == 128 * (2 + 28*2 + density*12)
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
    cube = next(p for p in plan.parts if p.name == "MOD_CUBE")
    assert [max(axis)-min(axis) for axis in zip(*cube.vertices)] == [1,1,1]
    markers = {m["id"]: m["position"] for m in data["markers"]}
    assert markers["MARK_FIN"][2] > .5
    for i, axis in enumerate("XYZ"):
        position = markers["MARK_"+axis]
        assert position[i] > 0 and sum(position) == position[i]
    assert len({max(markers["MARK_"+a]) for a in "XYZ"}) == 3
