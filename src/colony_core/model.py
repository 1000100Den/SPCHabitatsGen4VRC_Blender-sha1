"""Geometry is in Unity metres. Faces use mathematical cross products."""
from dataclasses import dataclass, field
from math import cos, sin, isfinite, pi, tan, radians, dist, atan2, floor, ceil
from random import Random


COLORS = {
    "MAT_DECK": (.45, .5, .55),
    "MAT_HULL": (.72, .78, .8),
    "MAT_BLOCK": (.52, .64, .73),
    "MAT_MIRROR": (.96, .98, 1),
    "MAT_SOLAR": (.025, .07, .22),
    "MAT_FURNACE": (.95, .42, .12),
}


def validate_materials(materials):
    if not isinstance(materials, dict):
        raise ValueError("materials must be an object")
    for name, opts in materials.items():
        if name not in COLORS or not isinstance(opts, dict):
            raise ValueError(f"materials.{name}")
        if opts.keys() - {"color", "shader", "doubleSided"}:
            raise ValueError(f"Unknown option for {name}")
        if "color" in opts:
            rgba = opts["color"]
            if (not isinstance(rgba, (list, tuple)) or len(rgba) != 4 or
                    any(type(c) not in (int, float) or not 0 <= c <= 1 for c in rgba)):
                raise ValueError(f"{name}.color requires RGBA in [0, 1]")
        if opts.get("shader", "unlit") not in ("unlit", "lit"):
            raise ValueError(f"{name}.shader must be unlit or lit")
        if type(opts.get("doubleSided", False)) is not bool:
            raise ValueError(f"{name}.doubleSided must be boolean")
        if name == "MAT_HULL" and opts.get("doubleSided"):
            raise ValueError("Interior MAT_HULL must remain single-sided")


@dataclass(frozen=True)
class Params:
    outerRadius: float
    seed: int
    density: float
    minHeight: float
    maxHeight: float
    structures: bool = True
    terrain: bool = False
    terrainMaxHeight: float = 8
    barrierHeight: float = 4
    barrierDensity: float = 1
    materials: dict = field(default_factory=dict, hash=False)

    def __post_init__(self):
        for key, value in vars(self).items():
            if key == "materials":
                validate_materials(value)
                continue
            if key in ("structures", "terrain"):
                if type(value) is not bool:
                    raise ValueError(key)
                continue
            if type(value) not in (float, int) or not isfinite(value):
                raise ValueError(key)
        if type(self.seed) is not int or not 400 <= self.outerRadius <= 900:
            raise ValueError("seed or outerRadius")
        if not 0 <= self.density <= 1 or not 0 < self.minHeight <= self.maxHeight <= self.tube * .75:
            raise ValueError("density or building height")

        if not 0 <= self.barrierDensity <= 1 or min(self.terrainMaxHeight, self.barrierHeight) <= 0:
            raise ValueError("terrain or barrier parameters")
        if self.terrainMaxHeight + self.barrierHeight > self.tube * .75:
            raise ValueError("terrain and barrier exceed deck clearance")

    @property
    def tube(self):
        return self.outerRadius * .073


@dataclass
class Part:
    name: str
    position: tuple
    material: str = ""
    vertices: list = field(default_factory=list)
    faces: list = field(default_factory=list)

    def quad(self, *points):
        start = len(self.vertices)
        self.vertices.extend(points)
        self.faces.append(tuple(range(start, start + 4)))

    @property
    def triangles(self):
        return sum(len(f) - 2 for f in self.faces)


@dataclass
class Plan:
    parts: list = field(default_factory=list)
    boxes: list = field(default_factory=list)
    colors: dict = field(default_factory=dict)
    overrides: dict = field(default_factory=dict)


def offset(center, angle, x, y, z):
    """Local tangent, inward and axial coordinates in Unity metres."""
    c, s = cos(angle), sin(angle)
    return (center[0] + x*c - y*s, center[1] + x*s + y*c, center[2] + z)


def box(part, center, size, angle=0):
    w, h, d = (s / 2 for s in size)
    base = len(part.vertices)
    for dy in (-h, h):
        for u, v in ((-w, -d), (w, -d), (w, d), (-w, d)):
            part.vertices.append(offset(center, angle, u, dy, v))
    for face in [(0,1,2,3), (7,6,5,4), (0,4,5,1), (1,5,6,2),
                 (2,6,7,3), (3,7,4,0)]:
        part.faces.append(tuple(base + i for i in face))


SECTORS = 4
STEPS = 32
WALK_SECTORS = 12
SECTOR_ANGLE = 2*pi / WALK_SECTORS
FLAT = radians(5)
SLOPE_STEPS = 20
OPENING_HALF_WIDTH = 2


def street_block(angle, radius, size):
    # Test the widest angular extent (roof corners), not just the pivot.
    relative = angle - round(angle / SECTOR_ANGLE) * SECTOR_ANGLE
    return abs(relative) + atan2(size[0]/2, radius-size[1]) <= FLAT


def strip(part, left, right, t):
    part.quad((*left, -t), (*left, t), (*right, t), (*right, -t))


def deck_point(radius, angle, height=0):
    return ((radius-height)*sin(angle), radius-(radius-height)*cos(angle))


def flat_street(deck, center, radius, step, t):
    # Retain the original tangent planes inside the street. Add a tangent
    # at either lip so every ramp starts at exactly the same radius.
    first = floor((center-FLAT)/step) + 1
    stop = ceil((center+FLAT)/step)
    angles = [i*step for i in range(first, stop)]
    angles = [center-FLAT, *angles, center+FLAT]
    left = deck_point(radius, angles[0])
    for a, b in zip(angles, angles[1:]):
        right = deck_point(radius, (a+b)/2, radius-radius/cos((b-a)/2))
        strip(deck, left, right, t)
        left = right
    strip(deck, left, deck_point(radius, angles[-1]), t)


def add_terrain(plan, p):
    r, t = p.outerRadius-p.tube, p.tube
    # One additional render slot even with exterior structures enabled.
    terrain = Part("MOD_TERRAIN_RING", (0, r, 0), "MAT_DECK")
    plan.parts.append(terrain)
    crests = [(i+.5)*SECTOR_ANGLE for i in range(WALK_SECTORS)]
    for i, crest in enumerate(crests):
        center = i * SECTOR_ANGLE
        slope = Part(f"COL_TERRAIN_SLOPE_{i:02}", (*deck_point(r, center), 0))
        plan.parts.append(slope)
        # Share exact endpoints, including the wrap from sector 11 to 0.
        for side, end in ((-1, crests[i-1]), (1, crest)):
            left = deck_point(r, center + side*FLAT)
            for j in range(1, SLOPE_STEPS+1):
                u = j / SLOPE_STEPS
                height = p.terrainMaxHeight * u*u*(3-2*u)
                angle = center + side*(FLAT + u*(SECTOR_ANGLE/2-FLAT))
                right = deck_point(r, end if j == SLOPE_STEPS else angle, height)
                a, b = (left, right) if side == 1 else (right, left)
                strip(slope, a, b, t)
                strip(terrain, a, b, t)
                left = right

        # One pair per shared crest. Density controls coverage from each edge.
        if p.barrierDensity:
            width = (t-OPENING_HALF_WIDTH) * p.barrierDensity
            size = (1, p.barrierHeight, width)
            for k, sign in enumerate((-1, 1)):
                point = deck_point(r, crest, p.terrainMaxHeight+p.barrierHeight/2)
                pos = (*point, sign*(t-width/2))
                box(terrain, pos, size, crest)
                plan.boxes.append(dict(id=f"COL_TERRAIN_WALL_{i:02}_{k}", type="box",
                                       center=pos, size=size,
                                       rotation=(0, 0, sin(crest/2), cos(crest/2))))


def colony(p):
    rng = Random(p.seed)
    t = p.tube
    radius = p.outerRadius - t
    step = 2*pi / (SECTORS * STEPS)
    colors = COLORS.copy() if p.structures else {k: COLORS[k] for k in ("MAT_DECK", "MAT_HULL", "MAT_BLOCK")}
    plan = Plan(colors=colors, overrides=p.materials)
    for name, opts in p.materials.items():
        if name in colors and "color" in opts:
            plan.colors[name] = tuple(opts["color"][:3])
    ring_center = (0, radius, 0)
    half = radius * tan(step/2)
    edge_radius = radius / cos(step/2)

    def profile(angle, r):
        # Keep 260 degrees around the outward direction. At facet seams
        # shorten the outer half to meet the deck without exceeding outerRadius.
        points = []
        for degrees in range(-130, 131, 10):
            phi = radians(degrees)
            depth = p.outerRadius - r if cos(phi) > 0 else t
            points.append(offset(ring_center, angle, 0, -r-depth*cos(phi), t*sin(phi)))
        return points

    for i in range(SECTORS):
        tag = f"{i:02}"
        mid = (i * STEPS + STEPS//2) * step
        pivot = offset(ring_center, mid, 0, -radius, 0)
        deck = Part("MOD_DECK_" + tag, pivot, "MAT_DECK")
        hull = Part("INT_HULL_" + tag, pivot, "MAT_HULL")
        blocks = Part("MOD_BLOCK_" + tag, pivot, "MAT_BLOCK")
        plan.parts.extend([Part("ZONE_" + tag, pivot), deck, hull])

        for j in range(STEPS):
            angle = (i * STEPS + j) * step
            floor = offset(ring_center, angle, 0, -radius, 0)
            rotation = (0, 0, sin(angle/2), cos(angle/2))
            if not p.terrain:
                deck.quad(*(offset(floor, angle, x, 0, z) for x, z in
                            ((-half,-t), (-half,t), (half,t), (half,-t))))

            left = profile(angle - step/2, edge_radius)
            middle = profile(angle, radius)
            right = profile(angle + step/2, edge_radius)
            for start, end in ((left, middle), (middle, right)):
                for k in range(len(start)-1):
                    hull.quad(start[k], start[k+1], end[k+1], end[k])

            for side in (-1, 1):
                plan.boxes.append(dict(id=f"COL_WALL_{tag}_{j:02}_{int(side>0)}", type="box",
                                       center=offset(floor, angle, 0, t/4, side*t),
                                       size=(2*half, t/2, t*.08), rotation=rotation))
            if rng.random() < p.density:
                height = rng.uniform(p.minHeight, p.maxHeight)
                center = offset(floor, angle, 0, height/2, rng.choice((-1,1)) * t*.45)
                size = (radius*step*.55, height, t*.25)
                if p.terrain and not street_block(angle, radius, size):
                    continue
                box(blocks, center, size, angle)
                plan.boxes.append(dict(id=f"COL_BLOCK_{tag}_{j:02}", type="box",
                                       center=center, size=size, rotation=rotation))
        if p.terrain:
            group = WALK_SECTORS // SECTORS
            for sector in range(group*i, group*(i+1)):
                flat_street(deck, sector*SECTOR_ANGLE, radius, step, t)
        plan.parts.append(Part("COL_FLOOR_" + tag, pivot, "", deck.vertices, deck.faces))
        if blocks.faces:
            plan.parts.append(blocks)
    for index, x in enumerate((-half/2, half/2)):
        plan.parts.append(Part(f"SPAWN_{index:02}", (x, .1, 0)))
    if p.structures:
        # Keep one slot per ring material within the 16-slot budget.
        # Floor proxies share deck arrays, so always copy into fresh meshes.
        merged = {}
        for part in plan.parts:
            if part.material:
                name = part.name.rsplit("_", 1)[0] + "_RING"
                target = merged.setdefault(name, Part(name, ring_center, part.material))
                base = len(target.vertices)
                target.vertices.extend(part.vertices)
                target.faces.extend(tuple(base+i for i in face) for face in part.faces)
        plan.parts = [part for part in plan.parts if not part.material]
        plan.parts.extend(merged.values())
        add_structures(plan, p)
    if p.terrain:
        add_terrain(plan, p)
    return plan


def golden():
    plan = Plan()
    for name, center, size, color in [
        ("CUBE", (0,.5,0), (1,1,1), (1,1,1)),
        ("FIN", (0,.5,.75), (.1,.4,.5), (1,1,0)),
        ("X", (2,0,0), (.1,)*3, (1,0,0)),
        ("Y", (0,3,0), (.1,)*3, (0,1,0)),
        ("Z", (0,0,4), (.1,)*3, (0,0,1)),
    ]:
        part = Part("MOD_" + name, (0,0,0), "MAT_" + name)
        plan.colors[part.material] = color
        box(part, center, size)
        plan.parts.extend([part, Part("MARK_" + name, center)])
    return plan


def occlusion(part):
    """Approximate contact AO at wall/floor and building/floor junctions."""
    if part.name.startswith("INT_HULL_"):
        max_z = max(abs(v[2]) for v in part.vertices)
    for i, (_, _, z) in enumerate(part.vertices):
        if part.name.startswith("MOD_BLOCK_"):
            # box() emits four base vertices followed by their roof counterparts.
            base = part.vertices[i if i % 8 < 4 else i-4]
            yield .65 + .35 * min(dist(part.vertices[i], base)/2, 1)
        elif part.name.startswith("INT_HULL_"):
            yield .65 if abs(z) == max_z else 1.
        else:
            yield 1.


def revolve(part, profile, point, steps=32):
    """Sweep (axial distance, radius) samples. A zero radius is a single pole."""
    previous = None
    for distance, radius in profile:
        start = len(part.vertices)
        count = steps if radius else 1
        for i in range(count):
            a = 2*pi*i/steps
            part.vertices.append(point(distance, radius*cos(a), radius*sin(a)))
        ring = [start + i % count for i in range(steps)]
        if previous is not None:
            for i in range(steps):
                face = (previous[i-1], previous[i], ring[i], ring[i-1])
                # Collapse duplicate indices at a cap centre or cone tip.
                part.faces.append(tuple(dict.fromkeys(face)))
        previous = ring


def add_structures(plan, p):
    outer, t = p.outerRadius, p.tube
    r = outer - t
    center = (0, r, 0)
    hub_radius = .06*outer
    tip = .03*outer
    def module(name, position, material="MAT_HULL"):
        part = Part("MOD_" + name, position, material)
        plan.parts.append(part)
        return part

    def axial(z, x, y):
        return x, r+y, z

    hub = module("HUB", center)
    revolve(hub, [(-2*t, 0), (-2*t, tip), (-1.5*t, hub_radius),
                  (1.5*t, hub_radius), (2*t, tip), (2*t, 0)], axial, 48)

    inner = r
    for i in range(6):
        angle = radians(30 + 60*i)

        def radial(distance, tangent, z):
            return offset(center, angle, tangent, -distance, z)

        spoke = module(f"SPOKE_{i:02}", radial((hub_radius+inner)/2, 0, 0))
        width = .015*outer
        revolve(spoke, [(hub_radius, 0), (hub_radius, width),
                        (inner, width), (inner, 0)], radial)

    # Apex to rim winds toward -Z on the illuminated face.
    mirror = module("REFLECTOR", axial(.45*outer, 0, 0), "MAT_MIRROR")
    revolve(mirror, [(.50*outer, 0), (.45*outer, .35*outer)], axial, 96)
    furnace = module("SOLAR_FURNACE", axial(.2*outer, 0, 0), "MAT_FURNACE")
    revolve(furnace, [(.16*outer, 0), (.24*outer, .04*outer),
                      (.24*outer, 0)], axial)

    support = module("SUPPORT", center)
    mast = .006*outer
    revolve(support, [(2*t, mast), (.50*outer, mast), (.50*outer, 0)], axial)
    # The crossbar meets both inner edges halfway along the panels.
    panel_z = -2*t - .1*outer
    arm = .012*outer
    box(support, (0, r, panel_z+.05*outer), (arm, arm, .1*outer))
    box(support, (0, r, panel_z), (.12*outer, arm, arm))
    for side, sign in (("L", -1), ("R", 1)):
        panel = module("SOLAR_PANEL_" + side, (sign*.31*outer, r, panel_z), "MAT_SOLAR")
        box(panel, panel.position, (.5*outer, .005*outer, .2*outer))
