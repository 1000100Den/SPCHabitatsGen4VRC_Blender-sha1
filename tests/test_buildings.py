from dataclasses import replace
from itertools import product
import json
from math import atan2, cos, pi, sin
from pathlib import Path
from random import Random

import pytest

from colony_core.model import Params, Part, box, building, colony, offset
from colony_core.sidecar import build, counts, export_options

SAMPLE = replace(Params(**json.loads((Path(__file__).parent / "fixtures/legacy/params-terrain.json").read_text())),
                 buildingWindows=False)


def blocks(plan):
    return [b for b in plan.boxes if b["id"].startswith("COL_BLOCK_")]


def test_original_layout():
    # Replay the original 128 draws and reconstruct the complete block mesh.
    p = Params(400, 0, .6, 4, 12, terrain=True)
    plan = colony(p)
    assert plan == colony(replace(p, buildingDetail=0, buildingSlots=1))
    radius = p.outerRadius - p.tube
    step = 2*pi/128
    rng = Random(p.seed)
    mesh = Part("MOD_BLOCK_RING", (0, radius, 0), "MAT_BLOCK")
    expected = []
    for i in range(128):
        angle = i*step
        if rng.random() >= p.density:
            continue
        h = rng.uniform(4, 12)
        z = rng.choice((-1, 1))*p.tube*.45
        size = (radius*step*.55, h, p.tube*.25)
        if abs(angle-round(angle/(pi/6))*(pi/6))+atan2(size[0]/2, radius-h) > pi/36:
            continue
        floor = offset(mesh.position, angle, 0, -radius, 0)
        center = offset(floor, angle, 0, h/2, z)
        box(mesh, center, size, angle)
        expected.append(dict(id=f"COL_BLOCK_{i//32:02}_{i%32:02}", type="box",
                             center=center, size=size, rotation=(0, 0, sin(angle/2), cos(angle/2))))
    assert len(expected) == 19
    assert blocks(plan) == expected
    assert mesh in plan.parts
    data = build(plan, p, "4.3.2", export_options("colony.fbx"), "0"*64)
    assert {"buildingDetail", "buildingSlots"}.isdisjoint(data["generation"]["parameters"])


def test_details():
    plan = colony(SAMPLE)
    assert plan.boxes == colony(replace(SAMPLE, buildingDetail=0)).boxes
    assert 54 <= len(blocks(plan)) <= 66
    mesh = Part("MOD_BLOCK_RING", (0, SAMPLE.outerRadius-SAMPLE.tube, 0), "MAT_BLOCK")
    costs = set()
    for b in blocks(plan):
        angle = 2*atan2(*b["rotation"][2:])
        piece = Part("", ())
        building(piece, b["center"], b["size"], angle, SAMPLE, b["id"])
        assert piece.triangles - 12 <= 60
        costs.add(piece.triangles)
        for v in piece.vertices:
            x, y, z = (a-c for a, c in zip(v, b["center"]))
            local = (x*cos(angle)+y*sin(angle), y*cos(angle)-x*sin(angle), z)
            assert all(abs(a) <= s/2+1e-9 for a, s in zip(local, b["size"]))
        mesh.vertices.extend(piece.vertices)
    assert costs == {24, 60, 72}
    actual = next(m for m in plan.parts if m.name == mesh.name)
    assert actual.material == "MAT_BLOCK"
    for a, b in zip(actual.vertices, mesh.vertices, strict=True):
        assert a == pytest.approx(b, abs=1e-9)


@pytest.mark.parametrize("terrain,slots", [(True, 3), (False, 2), (False, 3)])
def test_clearance_and_budget(terrain, slots):
    p = replace(SAMPLE, density=1, terrain=terrain, buildingSlots=slots,
                minHeight=SAMPLE.tube*.75, maxHeight=SAMPLE.tube*.75)
    plan = colony(p)
    assert counts(plan)["triangles"] <= 150000
    # Disjoint angular intervals suffice even across the ring seam.
    intervals = []
    for b in blocks(plan):
        w, h, d = b["size"]
        assert abs(b["center"][2])-d/2 >= 2
        angle = 2*atan2(*b["rotation"][2:])
        angles = []
        for sx, sy in product((-1, 1), repeat=2):
            x, y, _ = offset(b["center"], angle, sx*w/2, sy*h/2, 0)
            a = atan2(x, p.outerRadius-p.tube-y)
            if terrain:
                assert abs(a-round(a/(pi/6))*(pi/6)) <= pi/36
            angles.append(a+round((angle-a)/(2*pi))*2*pi)
        intervals.append((min(angles), max(angles)))
    intervals.sort()
    assert intervals[-1][1] < intervals[0][0]+2*pi
    assert all(a[1] < b[0] for a, b in zip(intervals, intervals[1:]))
