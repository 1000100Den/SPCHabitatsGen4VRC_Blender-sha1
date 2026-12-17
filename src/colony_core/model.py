"""Geometry is in Unity metres. Faces use mathematical cross products."""
from dataclasses import dataclass, field
from math import cos, sin, isfinite, pi, tan, radians, dist, atan2, floor, ceil
from random import Random


COLORS = {
    "MAT_DECK": (.45, .5, .55),
    "MAT_HULL": (.72, .78, .8),
    "MAT_WINDOW": (1, .85, .55),
    "MAT_BLOCK": (.52, .64, .73),
    "MAT_MIRROR": (.96, .98, 1),
    "MAT_SOLAR": (.025, .07, .22),
    "MAT_FURNACE": (.95, .42, .12),
    "MAT_PARK": (.21, .46, .24),
    "MAT_WATER": (.08, .38, .58),
    "MAT_ROAD": (.27, .3, .32),
    "MAT_LIGHT": (1, .96, .78),
}


TREE_COLORS = {"MAT_TRUNK": (.32, .15, .065), "MAT_LEAF": (.095, .39, .14)}


def validate_materials(materials, shape):
    if not isinstance(materials, dict):
        raise ValueError("materials must be an object")
    for name, opts in materials.items():
        glass = shape == "kalpana" and name == "MAT_GLASS"
        if (not glass and name not in COLORS and name not in TREE_COLORS) or not isinstance(opts, dict):
            raise ValueError(f"materials.{name}")
        allowed = {"color", "shader", "doubleSided"}
        if glass:
            allowed.update(("alpha", "lit"))
            alpha = opts.get("alpha", 1)
            if type(alpha) not in (int, float) or not 0 <= alpha <= 1:
                raise ValueError(f"{name}.alpha must be in [0, 1]")
            if type(opts.get("lit", False)) is not bool:
                raise ValueError(f"{name}.lit must be boolean")
        if opts.keys() - allowed:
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


KALPANA_RADIUS = 250
KALPANA_LENGTH = 325
DEFAULT_SECTOR_WIDTH = 30
STREET_HALF_WIDTH = 5
KALPANA_MAX_SLOTS = 7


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

    terrainAmplitude: float = 0
    terrainRoughness: float = .5
    buildingSlots: int = 1
    buildingDetail: float = 0
    terrainSmooth: bool = False
    shape: str = "torus"
    radius: float = KALPANA_RADIUS
    length: float = KALPANA_LENGTH
    sectorWidthDegrees: float = DEFAULT_SECTOR_WIDTH
    landscape: bool = False
    buildingWindows: bool = False
    terrainDense: bool = False
    buildingRows: int = 1
    trees: bool = False

    def __post_init__(self):
        if self.shape not in ("torus", "kalpana"):
            raise ValueError("shape")
        if (self.radius, self.length) != (KALPANA_RADIUS, KALPANA_LENGTH):
            raise ValueError("Unsupported Kalpana dimensions")
        if self.shape == "kalpana":
            # The envelope is intrinsic to this habitat, even for legacy inputs.
            object.__setattr__(self, "terrain", True)
        for key, value in vars(self).items():
            if key == "shape":
                continue
            if key == "materials":
                validate_materials(value, self.shape)
                continue
            if key in ("structures", "terrain", "terrainSmooth", "landscape",
                       "buildingWindows", "terrainDense", "trees"):
                if type(value) is not bool:
                    raise ValueError(key)
                continue
            if type(value) not in (float, int) or not isfinite(value):
                raise ValueError(key)
        width = self.sectorWidthDegrees
        if (not 0 < width <= 180 or 360 % width or 360 / width > 2**31 - 1
                or self.sector_count % 2):
            raise ValueError("sectorWidthDegrees must divide 360 into an even number of sectors")
        if type(self.buildingRows) is not int or self.buildingRows not in (1, 4):
            raise ValueError("buildingRows")
        if self.buildingRows == 4 and (self.shape != "torus" or not self.terrain):
            raise ValueError("four rows require torus terrain")
        max_slots = KALPANA_MAX_SLOTS if self.shape == "kalpana" else 6 if self.terrain else 3
        if type(self.buildingSlots) is not int or not 1 <= self.buildingSlots <= max_slots:
            raise ValueError("buildingSlots")
        if not 0 <= self.buildingDetail <= 1:
            raise ValueError("buildingDetail")
        if type(self.seed) is not int or not 400 <= self.outerRadius <= 900:
            raise ValueError("seed or outerRadius")
        if not 0 <= self.density <= 1 or not 0 < self.minHeight <= self.maxHeight <= self.tube * .75:
            raise ValueError("density or building height")

        if self.terrainAmplitude < 0 or not 0 <= self.terrainRoughness <= 1:
            raise ValueError("terrain amplitude or roughness")
        if not 0 <= self.barrierDensity <= 1 or min(self.terrainMaxHeight, self.barrierHeight) <= 0:
            raise ValueError("terrain or barrier parameters")
        if self.terrainMaxHeight + self.barrierHeight > self.tube * .75:
            raise ValueError("terrain and barrier exceed deck clearance")

    @property
    def sector_count(self):
        return int(360 / self.sectorWidthDegrees)

    @property
    def sector_angle(self):
        return radians(self.sectorWidthDegrees)

    @property
    def flat_degrees(self):
        # Preserve the street width where possible, leaving room for both slopes.
        return STREET_HALF_WIDTH * min(1, self.sectorWidthDegrees / DEFAULT_SECTOR_WIDTH)

    @property
    def flat(self):
        return radians(self.flat_degrees)

    @property
    def slope_steps(self):
        # Keep the full ring within the original relief triangle budget.
        return max(1, min(20, int(20 * self.sectorWidthDegrees / DEFAULT_SECTOR_WIDTH)))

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
    smooth_angle: float = 0
    tints: list = field(default_factory=list)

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
OPENING_HALF_WIDTH = 2


def street_block(p, angle, radius, size, x=0):
    relative = angle - round(angle / p.sector_angle) * p.sector_angle
    # An off-centre slot can be closest to the lip at either floor or roof.
    return all(abs(relative + atan2(edge, r)) <= p.flat
               for edge in (x-size[0]/2, x+size[0]/2)
               for r in (radius, radius-size[1]))


def windowed_box(part, windows, center, size, angle, rng):
    """Split the four walls into sill, glazing and lintel without overlapping faces."""
    w, h, d = (s / 2 for s in size)
    base = len(part.vertices)
    for y in (-h, -.2*h, .4*h, h):
        for x, z in ((-w, -d), (w, -d), (w, d), (-w, d)):
            part.vertices.append(offset(center, angle, x, y, z))
    part.faces.extend([(base, base+1, base+2, base+3),
                       (base+15, base+14, base+13, base+12)])
    for i in range(4):
        j = (i+1) % 4
        for start in (base, base+8):
            part.faces.append((start+i, start+i+4, start+j+4, start+j))
        windows.quad(*(part.vertices[base+k] for k in (4+i, 8+i, 8+j, 4+j)))
        tint = (1, 1, 1) if rng.random() < .5 else (.09, .16, .28)
        windows.tints.extend([tint]*4)


def building(part, center, size, angle, p, identifier, windows=None):
    """Compose up to six boxes, splitting the main walls if given a window mesh."""
    def body(pos, dimensions):
        if windows is None:
            return box(part, pos, dimensions, angle)
        lighting = Random(f"windows:{p.seed}:{identifier}")
        windowed_box(part, windows, pos, dimensions, angle, lighting)

    if not p.buildingDetail:
        return body(center, size)
    rng = Random(f"building:{p.seed}:{identifier}")
    if rng.random() >= p.buildingDetail:
        return body(center, size)

    w, h, d = size

    def piece(x, y, z, width, height, depth, *, main=False):
        pos = offset(center, angle, x*w, (y-.5)*h, z*d)
        dimensions = (width*w, height*h, depth*d)
        if main:
            body(pos, dimensions)
        else:
            box(part, pos, dimensions, angle)

    style = rng.choice(("setback", "roof", "facade"))
    if style == "setback":
        piece(0, .3, 0, 1, .6, 1, main=True)
        piece(0, .8, 0, .72, .4, .7)
    elif style == "roof":
        piece(0, .425, 0, 1, .85, 1, main=True)
        for side in (-1, 1):
            piece(.46*side, .89, 0, .08, .08, 1)
            piece(0, .89, .46*side, .84, .08, .08)
        piece(.1, .925, 0, .45, .15, .36)
    else:
        piece(0, .5, 0, 1, 1, .8, main=True)
        for side in (-1, 1):
            for x in (-.28, .28):
                piece(x, .5, .45*side, .22, 1, .1)


def strip(part, left, right, t):
    part.quad((*left, -t), (*left, t), (*right, t), (*right, -t))


def deck_point(radius, angle, height=0):
    return ((radius-height)*sin(angle), radius-(radius-height)*cos(angle))


def flat_street(p, deck, center, radius, step, t):
    # Retain the original tangent planes inside the street. Add a tangent
    # at either lip so every ramp starts at exactly the same radius.
    first = floor((center-p.flat)/step) + 1
    stop = ceil((center+p.flat)/step)
    angles = [i*step for i in range(first, stop)]
    angles = [center-p.flat, *angles, center+p.flat]
    left = deck_point(radius, angles[0])
    for a, b in zip(angles, angles[1:]):
        right = deck_point(radius, (a+b)/2, radius-radius/cos((b-a)/2))
        strip(deck, left, right, t)
        left = right
    strip(deck, left, deck_point(radius, angles[-1]), t)


AXIAL_STEPS = 8  # per side of the central opening
MAX_GRADE = .6


def relief_grid(p, sector, side):
    """Bound the radial and axial components together on every triangle."""
    sector %= p.sector_count
    rng = Random(f"terrain:{p.seed}:{sector}:{side}")
    phases = [rng.uniform(0, 2*pi) for _ in range(4)]
    freq = 1 + 3*p.terrainRoughness
    steps = AXIAL_STEPS + int(p.terrainDense)
    dz = (p.tube-OPENING_HALF_WIDTH)/steps
    axis = [OPENING_HALF_WIDTH+k*dz for k in range(steps)] + [p.tube]
    axis = [-z for z in reversed(axis)] + axis
    peak = p.terrainMaxHeight
    base, noise = [], []
    for j in range(p.slope_steps+1):
        u = j/p.slope_steps
        h = peak*u*u*(3-2*u)
        base.append(h)
        row = []
        for z in axis:
            v = z/p.tube
            fade = min(1, (abs(z)-OPENING_HALF_WIDTH)/(2*dz))
            wave = sum(sin(pi*freq*(u+a*v)+phase)
                       for a, phase in zip((1, -.7, .4, -1.3), phases))/4
            # Keep the last strip under the wall independent of the seed.
            envelope = 16*u*u*(1-u)**2 if j < p.slope_steps-1 else 0
            delta = min(p.terrainAmplitude, peak)*envelope*fade**2*wave
            row.append(max(-h, min(peak-h, delta)))
        noise.append(row)

    # Shortest circumferential run at peak radius. Reserve the base
    # grade first, then scale the entire perturbation by the worst cell.
    step = (p.sector_angle/2-p.flat)/p.slope_steps
    run = (p.outerRadius-p.tube-peak)*sin(step)
    scale = 1
    for j, (a, b) in enumerate(zip(noise, noise[1:])):
        budget = MAX_GRADE - tan(step/2) - (base[j+1]-base[j])/run
        for k in range(len(axis)-1):
            angular = max(abs(b[l]-a[l]) for l in (k, k+1))/run
            axial = max(abs(row[k+1]-row[k]) for row in (a, b))/(axis[k+1]-axis[k])
            grade = (angular**2+axial**2)**.5
            if grade > budget:
                scale = min(scale, max(0, budget)/grade)
    return axis, [[h+scale*d for d in row] for h, row in zip(base, noise)]


def slope_cell(part, points, shared=None, lane=False, triangles=False):
    # Exact keys also join the common crest of the last and first sectors. Keep
    # the central passage independent even where the grade is shallow.
    indices = []
    for point in points:
        index = len(part.vertices)
        if shared is not None:
            index = shared.setdefault((lane, point), index)
        if index == len(part.vertices):
            part.vertices.append(point)
        indices.append(index)
    if triangles:
        a, b, c, d = indices
        part.faces.extend(((a, b, c), (a, c, d)))
    else:
        part.faces.append(tuple(indices))


def relief_slope(p, sector, side, end, slope, terrain, shared):
    axis, heights = relief_grid(p, sector, side)
    r = p.outerRadius-p.tube
    for j, row in enumerate(heights):
        angle = sector*p.sector_angle + side*(p.flat+j/p.slope_steps*(p.sector_angle/2-p.flat))
        if j == p.slope_steps:
            angle = end
        points = [(*deck_point(r, angle, h), z) for z, h in zip(axis, row)]
        if j:
            a, b = (previous, points) if side == 1 else (points, previous)
            for k in range(len(axis)-1):
                # Fix the diagonal before FBX export, including for nonplanar cells.
                cell = (a[k], a[k+1], b[k+1], b[k])
                slope_cell(slope, cell, triangles=True)
                slope_cell(terrain, cell, shared, lane=k == len(axis)//2-1, triangles=True)
        previous = points


def add_terrain(plan, p):
    r, t = p.outerRadius-p.tube, p.tube
    # One additional render slot even with exterior structures enabled.
    terrain = Part("MOD_TERRAIN_RING", (0, r, 0), "MAT_DECK")
    shared = {} if p.terrainSmooth else None
    if p.terrainSmooth:
        terrain.smooth_angle = radians(45)
    plan.parts.append(terrain)
    crests = [(i+.5)*p.sector_angle for i in range(p.sector_count)]
    for i, crest in enumerate(crests):
        center = i * p.sector_angle
        slope = Part(f"COL_TERRAIN_SLOPE_{i:02}", (*deck_point(r, center), 0))
        plan.parts.append(slope)
        # Share exact endpoints, including the wrap from the last sector to the first.
        for side, end in ((-1, crests[i-1]), (1, crest)):
            if p.terrainAmplitude:
                relief_slope(p, i, side, end, slope, terrain, shared)
                continue
            left = deck_point(r, center + side*p.flat)
            for j in range(1, p.slope_steps+1):
                u = j / p.slope_steps
                height = p.terrainMaxHeight * u*u*(3-2*u)
                angle = center + side*(p.flat + u*(p.sector_angle/2-p.flat))
                right = deck_point(r, end if j == p.slope_steps else angle, height)
                a, b = (left, right) if side == 1 else (right, left)
                strip(slope, a, b, t)
                slope_cell(terrain, ((*a, -t), (*a, t), (*b, t), (*b, -t)), shared)
                left = right

        # One pair per shared crest. Density controls coverage from each edge.
        if p.barrierDensity:
            width = (t-OPENING_HALF_WIDTH) * p.barrierDensity
            # Extend only the foot below the crest across the half-thickness.
            embed = min(p.terrainMaxHeight, MAX_GRADE/2) if p.terrainAmplitude else 0
            size = (1, p.barrierHeight+embed, width)
            for k, sign in enumerate((-1, 1)):
                point = deck_point(r, crest, p.terrainMaxHeight+(p.barrierHeight-embed)/2)
                pos = (*point, sign*(t-width/2))
                box(terrain, pos, size, crest)
                plan.boxes.append(dict(id=f"COL_TERRAIN_WALL_{i:02}_{k}", type="box",
                                       center=pos, size=size,
                                       rotation=(0, 0, sin(crest/2), cos(crest/2))))


def colony(p):
    if p.shape == "kalpana":
        from .kalpana import generate
        plan = generate(p)
    else:
        plan = torus(p)
    if p.trees:
        from .trees import plant
        plant(plan, p)
    return plan


def torus(p):
    rng = Random(p.seed)
    t = p.tube
    radius = p.outerRadius - t
    step = 2*pi / (SECTORS * STEPS)
    materials = ["MAT_DECK", "MAT_HULL", "MAT_BLOCK"]
    if p.buildingWindows:
        materials.append("MAT_WINDOW")
    if p.structures:
        materials.extend(("MAT_MIRROR", "MAT_SOLAR", "MAT_FURNACE"))
    colors = {k: COLORS[k] for k in materials}
    plan = Plan(colors=colors, overrides=p.materials)
    for name, opts in p.materials.items():
        if name in colors and "color" in opts:
            plan.colors[name] = tuple(opts["color"][:3])
    ring_center = (0, radius, 0)
    windows = Part("MOD_BLOCK_WINDOW_RING", ring_center, "MAT_WINDOW") if p.buildingWindows else None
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
            slots = p.buildingSlots
            pitch = radius*step / slots
            for lot in range(slots*p.buildingRows):
                row, slot = divmod(lot, slots)
                if rng.random() >= p.density:
                    continue
                height = rng.uniform(p.minHeight, p.maxHeight)
                # Keep the outer roof corners within the facet even at max height.
                x = (slot - (slots-1)/2) * pitch
                if p.buildingRows == 1:
                    z, depth = rng.choice((-1, 1))*t*.45, t*.25
                else:
                    # Two rows per bank, inside the street (|z| < .58t).
                    z, depth = (-.45, -.2, .2, .45)[row]*t, .2*t
                center = offset(floor, angle, x, height/2, z)
                width = .55 if slots == 1 else .7 if slots <= 3 else .6
                size = (pitch*width, height, depth)
                if p.terrain and not street_block(p, angle, radius, size, x):
                    continue
                identifier = f"COL_BLOCK_{tag}_{j:02}"
                if slots > 1:
                    identifier += f"_{slot}"
                if p.buildingRows > 1:
                    identifier += f"_{row:02}"
                building(blocks, center, size, angle, p, identifier, windows)
                plan.boxes.append(dict(id=identifier, type="box",
                                       center=center, size=size, rotation=rotation))
        if p.terrain:
            # A quarter ring need not contain an integral number of streets.
            for sector in range(i*p.sector_count//SECTORS, (i+1)*p.sector_count//SECTORS):
                flat_street(p, deck, sector*p.sector_angle, radius, step, t)
        if not deck.faces:
            # Two 180° streets leave two of the four hull quarters without a floor.
            plan.parts.remove(deck)
        else:
            if p.landscape:
                from .landscape import plant_deck
                plant_deck(deck, p, radius)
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
                target.tints.extend(part.tints)
                target.faces.extend(tuple(base+i for i in face) for face in part.faces)
        plan.parts = [part for part in plan.parts if not part.material]
        plan.parts.extend(merged.values())
        add_structures(plan, p, combine_panels=bool(p.terrain and windows and windows.faces))
    if windows and windows.faces:
        plan.parts.append(windows)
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
        if part.name.startswith("MOD_BLOCK_") and part.material != "MAT_WINDOW":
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


def add_structures(plan, p, combine_panels=False):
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
    if p.trees:
        spoke = module("SPOKE_RING", center)
    for i in range(6):
        angle = radians(30 + 60*i)

        def radial(distance, tangent, z):
            return offset(center, angle, tangent, -distance, z)

        if not p.trees:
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
    # Terrain and windows together need one of the two panel slots.
    if combine_panels:
        panel = module("SOLAR_PANEL_L_R", (0, r, panel_z), "MAT_SOLAR")
    for side, sign in (("L", -1), ("R", 1)):
        position = (sign*.31*outer, r, panel_z)
        if not combine_panels:
            panel = module("SOLAR_PANEL_" + side, position, "MAT_SOLAR")
        box(panel, position, (.5*outer, .005*outer, .2*outer))
