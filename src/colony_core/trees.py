"""Radial trees sampled on the finished walkable mesh, in Unity metres."""
from math import atan2, cos, dist, hypot, pi, radians, sin
from random import Random

from .landscape import DECK_BANDS
from .model import OPENING_HALF_WIDTH, TREE_COLORS, Part, offset, revolve

PER_SECTOR = 57
SPACING = 4.5
MAX_GRADE = .35
SEAM_MARGIN = radians(1.5)


def sample(face, rng, radius):
    """Uniform barycentric sample and grade relative to local radial up."""
    a, b, c = face
    u, v = rng.random(), rng.random()
    if u+v > 1:
        u, v = 1-u, 1-v
    point = tuple(i+u*(j-i)+v*(k-i) for i, j, k in zip(a, b, c))
    x, y, z = (j-i for i, j in zip(a, b))
    l, m, n = (j-i for i, j in zip(a, c))
    nx, ny, nz = y*n-z*m, z*l-x*n, x*m-y*l
    angle = atan2(point[0], radius-point[1])
    up = ny*cos(angle)-nx*sin(angle)
    if up > 0 and hypot(nx*cos(angle)+ny*sin(angle), nz) <= MAX_GRADE*up:
        return point, angle


def plots(plan, p, radius):
    """Group surface triangles and conservative lake bounds by angular sector."""
    ground = [[] for _ in range(p.sector_count)]
    water = [[] for _ in ground]
    for part in plan.parts:
        deck = part.name.startswith("MOD_DECK_")
        if not deck and not part.name.startswith(("COL_TERRAIN_SLOPE_", "MOD_GROUND_CITY",
                                                  "MOD_GROUND_PARK", "MOD_WATER_")):
            continue
        for index, face in enumerate(part.faces):
            points = [part.vertices[i] for i in face]
            angles = [atan2(x, radius-y) for x, y, _ in points]
            # Unwrap across pi before assigning the face to a sector.
            mid = atan2(sum(map(sin, angles)), sum(map(cos, angles)))
            sector = round(mid/p.sector_angle)
            key = sector % p.sector_count
            wet = deck and p.landscape and DECK_BANDS[index % len(DECK_BANDS)] == "water"
            if part.material == "MAT_WATER" or wet:
                arc = [(a-sector*p.sector_angle+pi) % (2*pi)-pi for a in angles]
                zs = [z for _, _, z in points]
                water[key].append((min(arc), max(arc), min(zs), max(zs)))
                continue
            for j in range(2, len(points)):
                ground[key].append((points[0], points[j-1], points[j]))
    return zip(ground, water)


def clear(point, angle, height, margin, buildings):
    """Test the crown against building footprints in each block's tangent frame."""
    x, y, z = point
    for block in buildings:
        w, _, d = block["size"]
        a, b, c = block["center"]
        if abs(z-c) >= d/2+margin:
            continue
        s, t = block["rotation"][2:]
        tangent = (x-a)*(1-2*s*s)+(y-b)*2*s*t
        if abs(tangent) < w/2+margin+height*abs(sin(angle-2*atan2(s, t))):
            return False
    return True


def locations(p, radius, sector, faces, lakes, buildings):
    if not faces or p.sector_angle/2 <= SEAM_MARGIN:
        return
    rng = Random(f"trees:{p.shape}:{p.seed}:{sector}")
    accepted = []
    kalpana = p.shape == "kalpana"
    city = 80 if kalpana else .58*p.tube
    low, high = (88, 152) if kalpana else (city, .94*p.tube)
    # Dense slopes have many more faces than the streets. Give vacant lots
    # an initial pass, falling back to parks even if every lot is occupied.
    streets = [f for f in faces if abs(sum(v[2] for v in f)) < 3*city
               and (not p.terrain or all(
                   abs((atan2(x, radius-y)-sector*p.sector_angle+pi) % (2*pi)-pi) <= p.flat+1e-9
                   for x, y, _ in f))]
    for attempt in range(PER_SECTOR*100):
        prefer_lot = bool(streets) and len(accepted) < 8 and attempt < 300
        hit = sample(rng.choice(streets if prefer_lot else faces), rng, radius)
        if not hit:
            continue
        point, angle = hit
        x, y, z = point
        local = (angle-sector*p.sector_angle+pi) % (2*pi)-pi
        pine = rng.random() < .45
        height = rng.uniform(5, 8) if pine else rng.uniform(4, 6)
        crown = rng.uniform(.85, 1.4) if pine else rng.uniform(1.2, 1.9)
        margin = crown+.25
        arc = margin/(hypot(x, radius-y)-height)
        # Leave room under the faceted tube even on raised outer banks.
        if not kalpana and hypot(radius-hypot(x, radius-y)+height, abs(z)+crown) > .99*p.tube:
            continue
        if abs(local)+arc > p.sector_angle/2 - SEAM_MARGIN:
            continue
        park = low+margin <= abs(z) <= high-margin
        lot = (OPENING_HALF_WIDTH+margin <= abs(z) <= city-margin
               and (not p.terrain or abs(local)+arc <= p.flat))
        if not lot and (prefer_lot or not park):
            continue
        if any(a-arc <= local <= b+arc and c-margin <= z <= d+margin
               for a, b, c, d in lakes):
            continue
        if lot and not clear(point, angle, height, margin, buildings):
            continue
        if any(dist(point, other) < SPACING for other in accepted):
            continue
        accepted.append(point)
        yield point, angle, height, crown, pine, rng.uniform(0, 2*pi)
        if len(accepted) == PER_SECTOR:
            break


def tree(plan, trunk, leaves, name, point, angle, height, crown, pine, phase):
    def vertex(h, x, z):
        return offset(point, angle, x*cos(phase)-z*sin(phase), h, -x*sin(phase)-z*cos(phase))

    # Sink the root slightly to close the uphill/downhill contact on slopes.
    r, top = height*.035, height*.55
    revolve(trunk, [(-.15, 0), (-.15, r), (top, r), (top, 0)], vertex, 6)
    plan.boxes.append(dict(id=name, type="box", center=offset(point, angle, 0, top/2, 0),
                           size=(2*r, top, 2*r), rotation=(0, 0, sin(angle/2), cos(angle/2))))
    layers = ((.28, .32, .68, 1), (.48, .52, .85, .8), (.67, .71, 1, .6)) if pine else (
        (.34, .56, .82, 1), (.55, .76, 1, .8))
    start = len(leaves.vertices)
    for a, b, c, scale in layers:
        revolve(leaves, [(height*a, 0), (height*b, crown*scale), (height*c, 0)],
                vertex, 4 if pine else 6)
    leaves.tints.extend([(.65, .77, .88) if pine else (1, 1, .85)]*(len(leaves.vertices)-start))


def share_colors(plan, priority):
    """Share unmodified solid colors through AO tints within the twelve-material cap."""
    used = {a.material for a in plan.parts if a.material}
    excess = len(used)+len(TREE_COLORS)-12
    if excess <= 0:
        return
    names = [m for m in priority if m in used and m not in plan.overrides][:excess+1]
    if len(names) <= excess:
        raise ValueError("Too many independent material overrides for trees (12 materials max)")
    parts = [a for a in plan.parts if a.material in names]
    base = names[0]
    rgb = tuple(map(max, zip(*(plan.colors[a.material] for a in parts))))
    for part in parts:
        tint = tuple(c/b for c, b in zip(plan.colors[part.material], rgb))
        if part.tints:
            part.tints = [tuple(x*y for x, y in zip(t, tint)) for t in part.tints]
        else:
            part.tints = [tint]*len(part.vertices)
        part.material = base
    plan.colors[base] = rgb


def plant(plan, p):
    radius = p.radius if p.shape == "kalpana" else p.outerRadius-p.tube
    origin = (0, radius, 0)
    trunk = Part("MOD_TREE_TRUNK", origin, "MAT_TRUNK")
    leaves = Part("MOD_TREE_LEAF", origin, "MAT_LEAF")
    buildings = [[] for _ in range(p.sector_count)]
    for box in plan.boxes:
        if box["id"].startswith("COL_BLOCK_"):
            x, y, _ = box["center"]
            buildings[round(atan2(x, radius-y)/p.sector_angle) % p.sector_count].append(box)
    for sector, (faces, lakes) in enumerate(plots(plan, p, radius)):
        for i, args in enumerate(locations(p, radius, sector, faces, lakes, buildings[sector])):
            tree(plan, trunk, leaves, f"COL_TREE_{sector:02}_{i:03}", *args)
    if trunk.faces:
        if p.shape == "kalpana":
            share_colors(plan, ("MAT_DECK", "MAT_PARK", "MAT_ROAD", "MAT_LIGHT",
                                "MAT_BLOCK", "MAT_HULL", "MAT_WATER", "MAT_WINDOW"))
        elif p.structures and p.buildingWindows:
            share_colors(plan, ("MAT_MIRROR", "MAT_FURNACE", "MAT_SOLAR", "MAT_HULL",
                                "MAT_BLOCK", "MAT_DECK", "MAT_WINDOW"))
        for name, color in TREE_COLORS.items():
            plan.colors[name] = tuple(p.materials.get(name, {}).get("color", color)[:3])
        plan.parts.extend((trunk, leaves))
