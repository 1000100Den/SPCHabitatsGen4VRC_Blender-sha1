import hashlib
import json
from collections import Counter
from dataclasses import replace
from math import atan2, degrees
from pathlib import Path
from statistics import mean

import pytest

from colony_core.model import Params, colony
from colony_core.sidecar import LIMITS, build, export_options
from sidecar_compat import as_v02


def example(name, *, legacy=False):
    base = Path(__file__).parents[1]
    path = base / ("tests/fixtures/legacy" if legacy else "examples") / f"params-{name}.json"
    return Params(**json.loads(path.read_text()))


def metadata(plan, p):
    return build(plan, p, "4.3.2", export_options("colony.fbx"), "0"*64)


# Captured on e0f46fa with the original example files, CPython/Linux.
# Kalpana refreshed after verifying only MOD_AXIS_DOCK geometry changed from 04be58e.
# Kalpana updated from 44a9d03 for glass walls and opaque end cuts.
@pytest.mark.parametrize("name,digest", [
    ("default", "75ff06dbce73c6037559f30c73869dd07b304c5eaa8172724c80ed9d65b8d0c8"),
    ("kalpana", "038eeb1320c0021982c23a3ebed1e902625e3de85f139edc23cc916775836ebb"),
    ("terrain", "db0373c00636bce3f9834314a44f08c8525db6ffc126bc7afb9ff18d041de75a"),
])
def test_landscape_compatibility(name, digest):
    p = replace(example(name, legacy=True), buildingWindows=False)
    assert p.landscape
    with pytest.raises(ValueError):
        replace(p, landscape=1)
    off = replace(p, landscape=False)
    legacy = colony(off)
    data = metadata(legacy, off)
    geometry = [(a.vertices, a.faces) for a in legacy.parts]
    assert hashlib.sha256(repr((geometry, as_v02(data))).encode()).hexdigest() == digest
    if name == "kalpana":
        water = next(a for a in legacy.parts if a.name == "MOD_WATER_LAKE")
        assert {abs(z) for _, _, z in water.vertices} == {104, 120, 136}
    plan = colony(p)
    assert plan == colony(p)
    assert plan.boxes == legacy.boxes
    assert [a for a in plan.parts if a.name.startswith(("MOD_BLOCK", "MOD_TERRAIN", "COL_TERRAIN"))] == [
        a for a in legacy.parts if a.name.startswith(("MOD_BLOCK", "MOD_TERRAIN", "COL_TERRAIN"))]
    current = metadata(plan, p)
    assert current["generation"] == data["generation"]
    for key, limit in LIMITS.items():
        assert current["expected"][key] <= limit


def faces(parts):
    return Counter(tuple(a.vertices[i] for i in f) for a in parts for f in a.faces)


def test_kalpana_lakes():
    p = example("kalpana")
    parts = colony(p).parts
    assert faces(a for a in parts if a.name.startswith("COL_FLOOR")) == faces(
        a for a in parts if a.name.startswith(("MOD_GROUND", "MOD_WATER")))
    water = next(a for a in parts if a.name == "MOD_WATER_LAKE")
    assert water != next(a for a in colony(replace(p, seed=1)).parts if a.name == water.name)
    samples = [[] for _ in range(12)]
    for face in water.faces:
        for index in face:
            x, y, z = water.vertices[index]
            angle = degrees(atan2(x, 250-y))
            sector = round(angle/30)
            assert abs(angle-30*sector) <= 5.00001
            if z > 0:
                samples[sector % 12].append(z)
    centers = [round(mean(row), 2) for row in samples]
    print("Kalpana +Z centers (m)", centers)
    assert max(centers) - min(centers) >= 16
    assert len(set(map(len, samples))) > 1


@pytest.mark.parametrize("name", ["terrain", "default"])
def test_torus_banks(name):
    p = example(name)
    parts = colony(p).parts
    deck = next(a for a in parts if a.name == "MOD_DECK_RING")
    assert faces([deck]) == faces(a for a in parts if a.name.startswith("COL_FLOOR"))
    assert len(deck.tints) == len(deck.vertices)
    assert len(set(deck.tints)) == 3
    assert deck != next(a for a in colony(replace(p, seed=1)).parts if a.name == deck.name)
    banks = set()
    for (_, _, z), tint in zip(deck.vertices, deck.tints):
        if tint == (1, 1, 1):
            assert abs(z) == .58*p.tube
        else:
            assert .58*p.tube <= abs(z) <= p.tube
            banks.add(abs(z))
    assert len(banks) > 12


@pytest.mark.parametrize("width", [20, 45])
def test_flat_banks_meet_at_sector_edges(width):
    from math import radians
    from colony_core.landscape import plant_deck
    from colony_core.model import Part, deck_point, strip

    p = Params(400, 0, 0, 4, 12, landscape=True, sectorWidthDegrees=width)
    radius = p.outerRadius - p.tube
    centers = set()
    for i in range(360//width):
        deck = Part("MOD_DECK_TEST", (0, radius, 0))
        center = deck_point(radius, radians(i*width))
        edge = deck_point(radius, radians((i+.5)*width))
        strip(deck, center, edge, p.tube)
        plant_deck(deck, p, radius)
        # Water on +Z meets the common profile at every edge, including the wrap.
        water = [(x, y, z/p.tube) for (x, y, z), tint in zip(deck.vertices, deck.tints)
                 if tint == (.18, .76, 1) and z > 0]
        assert sorted(z for x, y, z in water if (x, y) == edge) == pytest.approx([.70, .84])
        centers.add(tuple(z for x, y, z in water if (x, y) == center))
    assert len(centers) == 360//width
