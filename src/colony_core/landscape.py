"""Seeded planting and water bands on walkable, flat surfaces."""
from math import atan2, cos, pi
from random import Random


DECK_BANDS = ("grass", "water", "grass", "street", "grass", "water", "grass")


def lake_cells(seed, sector, side):
    """Two staggered lobes on the existing 16 m grid, inside the flat ±5°."""
    rng = Random(f"landscape:kalpana:{seed}:{sector}:{side}")
    center = rng.randint(-2, 2)
    bend = rng.choice((-1, 1))
    start = rng.choice((88, 104, 120))
    cells = set()
    for row, z in ((-1, start), (1, start+16)):
        mid = center + bend * row
        # Overlap by at least one angular cell so the lake is connected.
        for degree in range(mid - rng.randint(1, 2) + 1, mid + 3):
            cells.add((degree, z))
    return cells


def plant_deck(deck, p, radius):
    """Split tangent quads outside building lots. Keep the original XY planes."""
    from .model import FLAT, SECTOR_ANGLE, WALK_SECTORS

    profiles = {}
    half_angle = FLAT if p.terrain else SECTOR_ANGLE / 2

    def banks(point, side):
        x, y, _ = point
        angle = atan2(x, radius-y)
        sector = round(angle / SECTOR_ANGLE)
        u = (angle - sector * SECTOR_ANGLE) / half_angle
        key = sector % WALK_SECTORS, side
        if key not in profiles:
            rng = Random(f"landscape:torus:{p.seed}:{key}")
            profiles[key] = rng.uniform(-.08, .08), rng.uniform(-.04, .04)
        shift, spread = profiles[key]
        # Taper to a common section at both ends, including the ring wrap.
        weight = 0 if abs(u) >= 1-1e-10 else cos(u*pi/2)**2
        center = .77 + shift*weight
        width = .07 + spread*weight
        return [side*p.tube*z for z in (center-width, center+width)]

    def column(point):
        t = p.tube
        return [(*point[:2], z) for z in
                (-t, *reversed(banks(point, -1)), -.58*t, .58*t, *banks(point, 1), t)]

    vertices = deck.vertices
    deck.vertices, deck.faces = [], []
    # Linear RGB multipliers for the existing deck material and AO attribute.
    colors = dict(grass=(.47, .92, .44), water=(.18, .76, 1), street=(1, 1, 1))
    for i in range(0, len(vertices), 4):
        left, right = column(vertices[i]), column(vertices[i+3])
        for j, band in enumerate(DECK_BANDS):
            deck.quad(left[j], left[j+1], right[j+1], right[j])
            deck.tints.extend([colors[band]]*4)
