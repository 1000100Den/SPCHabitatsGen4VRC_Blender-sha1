from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path

import pytest

from colony_core.model import Params, Part, building, colony
from colony_core.sidecar import LIMITS, build, counts, export_options
from sidecar_compat import as_v02


def metadata(plan, p):
    return build(plan, p, "4.3.2", export_options("colony.fbx"), "0"*64)


# Geometry and complete sidecar captured on c87fd55, original examples, CPython/Linux.
# Kalpana updated from 44a9d03 for glass walls and opaque end cuts.
@pytest.mark.parametrize("name,digest", [
    ("default", "435b30e769e204a79cfb20a4a40c5c22383c541baf7b63a6dd9d92fcdb57f475"),
    ("terrain", "1fcef4700811ee8438fcabd32a99a9a2f1c63bb51e3f9cdee2398828a059b199"),
    ("kalpana", "fe6960bccf1652672a16f19aa8ca50b77b1bf3c7fac69a3e1c08789fac729d5c"),
])
def test_windows(name, digest):
    path = Path(__file__).parent / "fixtures/legacy" / f"params-{name}.json"
    options = json.loads(path.read_text())
    p = Params(**options)
    assert options.pop("buildingWindows") is True
    off = replace(p, buildingWindows=False)
    assert off == Params(**options)
    legacy = colony(off)
    geometry = [(a.vertices, a.faces) for a in legacy.parts]
    data = metadata(legacy, off)
    assert sha256(repr((geometry, as_v02(data))).encode()).hexdigest() == digest

    plan = colony(p)
    current = metadata(plan, p)
    assert current["generation"] == data["generation"]
    assert plan.boxes == legacy.boxes
    assert current["colliders"] == data["colliders"]

    def scenery(scene):
        return [a for a in scene.parts if a.material not in ("MAT_BLOCK", "MAT_WINDOW", "MAT_SOLAR")]

    def panels(scene):
        return [v for a in scene.parts if a.material == "MAT_SOLAR" for v in a.vertices]

    assert scenery(plan) == scenery(legacy)
    assert panels(plan) == panels(legacy)
    buildings = [b for b in plan.boxes if b["id"].startswith("COL_BLOCK_")]
    windows, = [a for a in plan.parts if a.material == "MAT_WINDOW"]
    assert windows.name.startswith("MOD_BLOCK_")
    assert len(windows.faces) == 4*len(buildings)
    assert len(windows.tints) == len(windows.vertices)
    assert len(set(windows.tints)) == 2
    assert counts(plan)["triangles"] - counts(legacy)["triangles"] == 16*len(buildings)
    for key, limit in LIMITS.items():
        assert current["expected"][key] <= limit

    for b in buildings:
        args = b["center"], b["size"], 0
        old, walls, panes = (Part("", ()) for _ in range(3))
        building(old, *args, off, b["id"])
        building(walls, *args, p, b["id"], panes)
        assert walls.triangles + panes.triangles - old.triangles == 16
        assert set(panes.vertices) <= set(walls.vertices)
        assert len(panes.faces) == 4


def test_lighting():
    def pattern(seed, sector):
        p = Params(400, seed, 1, 4, 12, buildingWindows=True)
        windows = Part("", ())
        for slot in range(8):
            building(Part("", ()), (0, 0, 0), (8, 10, 6), 0, p,
                     f"COL_BLOCK_{sector:02}_{slot:02}", windows)
        return tuple(windows.tints)

    assert pattern(0, 0) == pattern(0, 0)
    assert pattern(0, 0) != pattern(1, 0)
    assert len({pattern(0, sector) for sector in range(12)}) == 12


@pytest.mark.parametrize("shape", ["torus", "kalpana"])
def test_window_override(shape):
    opts = dict(color=[.1, .3, .7, 1], shader="lit")
    p = Params(400, 0, 1, 4, 12, shape=shape, buildingWindows=True,
               materials={"MAT_WINDOW": opts})
    with pytest.raises(ValueError):
        replace(p, buildingWindows=1)
    with pytest.raises(ValueError):
        replace(p, materials={"MAT_WINDOW": {"shader": "unknown"}})
    data = metadata(colony(p), p)
    window, = [m for m in data["materials"] if m["id"] == "MAT_WINDOW"]
    assert window["color"] == opts["color"][:3]
    assert window["overrides"] == opts
    assert all(a.material != "MAT_WINDOW" for a in colony(replace(p, density=0)).parts)


@pytest.mark.parametrize("name", ["default", "terrain", "kalpana"])
def test_dense_budget(name):
    path = Path(__file__).parents[1] / "examples" / f"params-{name}.json"
    p = Params(**json.loads(path.read_text()))
    dense = replace(p, density=1, buildingSlots=3, buildingDetail=1)
    assert counts(colony(dense))["triangles"] <= 150000
