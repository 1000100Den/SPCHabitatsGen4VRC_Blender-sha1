"""Geometry is in Unity metres. Faces use mathematical cross products."""
from dataclasses import dataclass, field
from math import cos, sin, isfinite, pi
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


def radial(r, a, y=0):
    return (r * cos(a), y, r * sin(a))


def box(part, center, size, angle=0):
    """Rotate local X toward +Z, i.e. negative Unity yaw."""
    x, y, z = center
    w, h, d = (s / 2 for s in size)
    base = len(part.vertices)
    for dy in (-h, h):
        for u, v in ((-w, -d), (w, -d), (w, d), (-w, d)):
            part.vertices.append((x + u*cos(angle) - v*sin(angle), y + dy,
                                  z + u*sin(angle) + v*cos(angle)))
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
    for i in range(SECTORS):
        tag = f"{i:02}"
        mid = (i + .5) * STEPS * step
        pivot = radial(radius, mid)
        deck = Part("MOD_DECK_" + tag, pivot, "MAT_DECK")
        hull = Part("INT_HULL_" + tag, pivot, "MAT_HULL")
        blocks = Part("MOD_BLOCK_" + tag, pivot, "MAT_BLOCK")
        plan.parts.extend([Part("ZONE_" + tag, pivot), deck, hull])
        if i % 2 == 0:
            plan.parts.append(Part("SPAWN_" + tag, radial(radius, mid, .1)))

        def surface(a, k):
            phi = k * pi / 16
            return radial(radius + t*cos(phi), a, t*sin(phi))

        for j in range(STEPS):
            a = (i * STEPS + j) * step
            b = a + step
            deck.quad(radial(radius-t,a), radial(radius-t,b),
                      radial(radius+t,b), radial(radius+t,a))
            # Omit the crown for an open skylight. d/da cross d/dphi points inward.
            for k in range(-16, 16):
                if 6 <= k < 10:
                    continue
                hull.quad(surface(a,k), surface(b,k), surface(b,k+1), surface(a,k+1))
            # Tangent boxes along the two deck edges keep the skylight open.
            angle = (a+b)/2
            for side in (-1, 1):
                edge = radius + side*t
                plan.boxes.append(dict(id=f"COL_WALL_{tag}_{j:02}_{int(side>0)}", type="box",
                                       center=radial(edge*cos(step/2), angle, t/4),
                                       size=(t*.08, t/2, 2*edge*sin(step/2)),
                                       rotation=(0,-sin(angle/2),0,cos(angle/2))))
            if rng.random() < p.density:
                height = rng.uniform(p.minHeight, p.maxHeight)
                center = radial(radius + rng.choice((-1,1)) * t*.45, angle, height/2)
                size = (t*.25, height, radius*step*.55)
                box(blocks, center, size, angle)
                plan.boxes.append(dict(id=f"COL_BLOCK_{tag}_{j:02}", type="box",
                                       center=center, size=size,
                                       rotation=(0,-sin(angle/2),0,cos(angle/2))))
        plan.parts.append(Part("COL_FLOOR_" + tag, pivot, "", deck.vertices, deck.faces))
        if blocks.faces:
            plan.parts.append(blocks)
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
    for _, y, _ in part.vertices:
        if part.name.startswith(("MOD_BLOCK_", "INT_HULL_")):
            yield .65 + .35 * min(abs(y)/2, 1)
        else:
            yield 1.
