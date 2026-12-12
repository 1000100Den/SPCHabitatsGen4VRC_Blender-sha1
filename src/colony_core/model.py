"""Geometry is in Unity metres. Faces use mathematical cross products."""
from dataclasses import dataclass, field
from math import cos, sin, isfinite, pi, tan, radians, dist
from random import Random


@dataclass(frozen=True)
class Params:
    outerRadius: float
    seed: int
    density: float
    minHeight: float
    maxHeight: float

    def __post_init__(self):
        for key, value in vars(self).items():
            if type(value) not in (float, int) or not isfinite(value):
                raise ValueError(key)
        if type(self.seed) is not int or not 400 <= self.outerRadius <= 900:
            raise ValueError("seed or outerRadius")
        if not 0 <= self.density <= 1 or not 0 < self.minHeight <= self.maxHeight <= self.tube * .75:
            raise ValueError("density or building height")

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


def colony(p):
    rng = Random(p.seed)
    t = p.tube
    radius = p.outerRadius - t
    step = 2*pi / (SECTORS * STEPS)
    plan = Plan(colors={"MAT_DECK": (.45,.5,.55), "MAT_HULL": (.72,.78,.8),
                        "MAT_BLOCK": (.52,.64,.73)})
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
                box(blocks, center, size, angle)
                plan.boxes.append(dict(id=f"COL_BLOCK_{tag}_{j:02}", type="box",
                                       center=center, size=size, rotation=rotation))
        plan.parts.append(Part("COL_FLOOR_" + tag, pivot, "", deck.vertices, deck.faces))
        if blocks.faces:
            plan.parts.append(blocks)
    for index, x in enumerate((-half/2, half/2)):
        plan.parts.append(Part(f"SPAWN_{index:02}", (x, .1, 0)))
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
