"""Floor layout in metres, with the origin at the room's floor centre."""
from dataclasses import dataclass
from itertools import combinations
from math import isfinite
from random import Random

EPS = 1e-9


@dataclass(frozen=True)
class Placement:
    kind: str
    name: str
    position: tuple[float, float, float]
    size: tuple[float, float, float]
    rotation: tuple[float, float, float] = (0, 0, 0)


def validate(items, width, depth, height, aisle):
    for item in items:
        x, y, z = item.position
        w, d, h = item.size
        if (abs(x) + w / 2 > width / 2 + EPS
                or abs(y) + d / 2 > depth / 2 + EPS
                or z - h / 2 < -EPS or z + h / 2 > height + EPS):
            raise ValueError(f"{item.name} outside room")
        if abs(y) - d / 2 < aisle / 2 - EPS:
            raise ValueError(f"{item.name} blocks walkway")
    for a, b in combinations(items, 2):
        if all(abs(x - y) < (s + t) / 2 - EPS
               for x, y, s, t in zip(a.position, b.position, a.size, b.size)):
            raise ValueError(f"{a.name} overlaps {b.name}")


def layout(params):
    room = params["room"]
    width, depth, height = (room[k] for k in ("width", "depth", "height"))
    aisle = params["walkwayWidth"]
    if not all(isfinite(v) and v > 0 for v in (width, depth, height, aisle)) or aisle > depth:
        raise ValueError("invalid room or walkway")
    rng = Random(params["seed"])
    sides = [-1, 1]
    rng.shuffle(sides)
    band = (depth - aisle) / 2
    used = {side: 0.0 for side in sides}
    reserved = {side: 0.0 for side in sides}
    items = []
    # Pack wall props first. Each grid group then uses full rows inward.
    for prop in sorted(params["props"], key=lambda p: p["rule"] != "wall"):
        kind, rule, count = prop["kind"], prop["rule"], prop["count"]
        w, d, h = size = tuple(prop["size"])
        if rule not in ("wall", "grid") or type(count) is not int or count < 0:
            raise ValueError(f"invalid rule or count for {kind}")
        if not all(isfinite(v) and v > 0 for v in size):
            raise ValueError(f"invalid size for {kind}")
        remaining = count
        for side in sides:
            if not remaining:
                break
            if rule == "wall":
                if d > band + EPS:
                    continue
                slots = min(remaining, int((width - used[side] + EPS) / w))
                centers = [(used[side] + (i + 0.5) * w - width / 2,
                            side * (depth - d) / 2) for i in range(slots)]
                used[side] += slots * w
                if slots:
                    reserved[side] = max(reserved[side], d)
            else:
                columns = int((width + EPS) / w)
                rows = int((band - reserved[side] + EPS) / d)
                slots = min(remaining, columns * rows)
                if not slots:
                    continue
                columns = min(columns, slots)
                centers = [(((i % columns + 0.5) / columns - 0.5) * width,
                            side * (depth / 2 - reserved[side] - (i // columns + 0.5) * d))
                           for i in range(slots)]
                reserved[side] += ((slots + columns - 1) // columns) * d
            for x, y in centers:
                items.append(Placement(kind, f"{kind}_{len(items)}", (x, y, h / 2), size))
            remaining -= slots
        if remaining:
            raise ValueError(f"cannot place {kind}")
    validate(items, width, depth, height, aisle)
    return items
