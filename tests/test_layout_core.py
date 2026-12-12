import json
from collections import Counter
from itertools import combinations
from pathlib import Path

import pytest

from layout_core import layout

FIXTURES = Path(__file__).parent / "fixtures"
TOL = 1e-9


def read(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_standard():
    params = read("params/room-standard.json")
    golden = read("golden/room-standard-expected.json")
    items = layout(params)
    assert items == layout(read("params/room-standard.json"))
    assert params["room"] == golden["room"]
    assert len(items) == golden["counts"]["total"]
    assert Counter(i.kind for i in items) == {
        k: v for k, v in golden["counts"].items() if k != "total"
    }
    room = golden["room"]
    half_x, half_y = room["width"] / 2, room["depth"] / 2
    rules = {p["kind"]: p["rule"] for p in params["props"]}
    boxes = []
    grid = []
    for item in items:
        assert item.size == pytest.approx(golden["sizes"][item.kind], abs=TOL)
        x, y, z = item.position
        w, d, h = item.size
        left, right = x - w / 2, x + w / 2
        bottom, top = y - d / 2, y + d / 2
        assert -half_x - TOL <= left < right <= half_x + TOL
        assert -half_y - TOL <= bottom < top <= half_y + TOL
        assert z - h / 2 == pytest.approx(0, abs=TOL)
        assert z + h / 2 <= room["height"] + TOL
        half_aisle = params["walkwayWidth"] / 2
        assert top <= -half_aisle + TOL or bottom >= half_aisle - TOL
        boxes.append((left, right, bottom, top))
        if rules[item.kind] == "wall":
            assert min(bottom + half_y, half_y - top) == pytest.approx(0, abs=TOL)
        else:
            grid.append((x, y))
    for (l1, r1, b1, t1), (l2, r2, b2, t2) in combinations(boxes, 2):
        assert min(r1, r2) <= max(l1, l2) + TOL or min(t1, t2) <= max(b1, b2) + TOL
    grid.sort()
    for (x, y), (next_x, next_y) in zip(grid, grid[1:]):
        assert next_y == pytest.approx(y, abs=TOL)
        assert next_x - x == pytest.approx(room["width"] / len(grid), abs=TOL)


def test_too_small():
    with pytest.raises(ValueError, match="cannot place"):
        layout(read("params/room-too-small.json"))
