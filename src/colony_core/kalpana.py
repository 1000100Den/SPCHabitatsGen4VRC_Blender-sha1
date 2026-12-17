"""Kalpana One in Unity coordinates, with Z along the spin axis."""
from math import cos, sin, pi, radians
from random import Random

from .landscape import lake_cells
from .model import (COLORS, DEFAULT_SECTOR_WIDTH, KALPANA_MAX_SLOTS, STREET_HALF_WIDTH,
                    KALPANA_RADIUS as RADIUS, KALPANA_LENGTH,
                    OPENING_HALF_WIDTH, Part, Plan, box, building, deck_point, offset, revolve,
                    slope_cell, street_block)

END = KALPANA_LENGTH / 2
CITY = 80
HALF_STREET_CELLS = 5  # lake_cells uses ten columns, independent of angular width.
ORIGIN = (0, RADIUS, 0)
# Road edges, city lots, park strips and end promenades, mirrored about Z=0.
HALF_GRID = (OPENING_HALF_WIDTH, 16, 32, 48, 64, CITY, 88, 104, 120, 136, 152, END)
GRID = tuple(-z for z in reversed(HALF_GRID)) + HALF_GRID


def surface(z, flat):
    if abs(z) < OPENING_HALF_WIDTH or CITY <= abs(z) < 88 or abs(z) >= 152:
        return "ROAD"
    if abs(z) < CITY:
        return "CITY"
    if flat and 104 <= abs(z) < 136:
        return "WATER"
    return "PARK"


# Bisect the outer park strips without changing city lots or the lake RNG.
DENSE_GRID = tuple(sorted((*GRID, -144, -96, 96, 144)))


def section(p, sector, grid=GRID):
    """Keep ten street cells for the lake grid, scaling the slopes separately."""
    phase = Random(f"relief:{p.seed}:{sector}").uniform(0, 2*pi)
    half = p.sectorWidthDegrees / 2
    # Scale perturbations quadratically with run to limit curvature on short slopes.
    run = half - p.flat_degrees
    default_run = DEFAULT_SECTOR_WIDTH/2 - STREET_HALF_WIDTH
    amplitude_scale = min(1, run/default_run)**2
    steps = max(1, min(int(default_run), int(half)-HALF_STREET_CELLS))
    edge = HALF_STREET_CELLS + steps
    for column in range(-edge, edge+1):
        u = max(0, (abs(column)-HALF_STREET_CELLS)/steps)
        degree = column*p.flat_degrees/HALF_STREET_CELLS
        if u:
            distance = half if u == 1 else p.flat_degrees + u*run
            degree = distance if column > 0 else -distance
        angle = radians((sector*p.sectorWidthDegrees + degree) % 360)
        base = p.terrainMaxHeight*u*u*(3-2*u)
        points = []
        for z in grid:
            amplitude = min(p.terrainAmplitude, 3) * amplitude_scale * (.2 if abs(z) <= CITY else 1)
            wave = sin(phase + degree*.6 + z*(1+2*p.terrainRoughness)/32)
            delta = amplitude*16*u*u*(1-u)**2*wave if abs(z) > OPENING_HALF_WIDTH else 0
            height = max(0, min(p.terrainMaxHeight, base+delta))
            points.append((*deck_point(RADIUS, angle, height), z))
        yield column, degree, angle, points


def add_box(plan, name, center, size, angle):
    plan.boxes.append(dict(id=name, type="box", center=center, size=size,
                           rotation=(0, 0, sin(angle/2), cos(angle/2))))


def lots(plan, blocks, windows, p, sector, rng):
    # Narrow streets cannot fit seven full-size lots. Keep the original minimum pitch.
    slots = min(p.buildingSlots, max(1, int(KALPANA_MAX_SLOTS*p.flat_degrees/STREET_HALF_WIDTH)))
    pitch = 2*p.flat/slots
    for slot in range(slots):
        angle = sector*p.sector_angle - p.flat + (slot+.5)*pitch
        for row, (a, b) in enumerate(zip(GRID, GRID[1:])):
            if surface((a+b)/2, True) != "CITY" or rng.random() >= p.density:
                continue
            h = rng.uniform(p.minHeight, p.maxHeight)
            size = (.72*pitch*(RADIUS-h), h, .75*(b-a))
            if not street_block(p, angle, RADIUS, size):
                continue
            center = offset(ORIGIN, angle, 0, h/2-RADIUS, (a+b)/2)
            name = f"COL_BLOCK_{sector:02}_{slot}_{row:02}"
            building(blocks, center, size, angle, p, name, windows)
            add_box(plan, name, center, size, angle)


def shell(plan, hull):
    def point(z, x, y):
        return x, RADIUS+y, z

    revolve(hull, [(-END, RADIUS+1), (END, RADIUS+1)], point, 360)
    plan.parts.append(hull)
    shaft = Part("MOD_AXIS_LIGHT", ORIGIN, "MAT_LIGHT")
    revolve(shaft, [(-END, 3), (END, 3)], point)
    docks = Part("MOD_AXIS_DOCK", ORIGIN, "MAT_HULL")
    plan.parts.extend([shaft, docks])
    for sign, tag in ((-1, "A"), (1, "B")):
        # A box spanning the disk at the spring line keeps the dome inaccessible.
        add_box(plan, "COL_CAP_"+tag, (0, RADIUS, sign*(END+.5)),
                (2*RADIUS, 2*RADIUS, 1), 0)
        profile = [(sign*(END+65*sin(i*pi/32)), (RADIUS+1)*cos(i*pi/32))
                   for i in range(16)] + [(sign*(END+65), 0)]
        for kind, samples in (("WALL", profile[:6]), ("DOME", profile[5:])):
            material = "MAT_GLASS" if kind == "DOME" else "MAT_HULL"
            cap = Part(f"INT_CAP_{kind}_{tag}", ORIGIN, material)
            # Interior winding, including the single pole.
            revolve(cap, samples[::-1] if sign > 0 else samples, point, 360)
            plan.parts.append(cap)
        # Continue the 7 m neck through the flange to the dome pole.
        pole = abs(profile[-1][0])
        collar = [(END-14, 3), (END-14, 10), (END-10, 10), (END-10, 7),
                  (END-3, 7), (END-3, 12), (END+3, 12), (END+3, 7),
                  (pole, 7), (pole, 0)]
        revolve(docks, [(sign*z, r) for z, r in
                        (collar if sign > 0 else reversed(collar))], point)


def generate(p):
    colors = dict(COLORS, MAT_PARK=(.21, .46, .24), MAT_WATER=(.08, .38, .58),
                  MAT_ROAD=(.27, .3, .32), MAT_LIGHT=(1, .96, .78))
    if not p.buildingWindows:
        del colors["MAT_WINDOW"]
    glass = p.materials.get("MAT_GLASS", {})
    rgba = glass.get("color", (.68, .80, .88, .25))
    alpha = glass.get("alpha", rgba[3])
    overrides = dict(p.materials, MAT_GLASS=dict(glass, color=[*rgba[:3], alpha], alpha=alpha))
    for name, opts in overrides.items():
        if "color" in opts:
            colors[name] = tuple(opts["color"][:3])
    plan = Plan(colors=colors, overrides=overrides)
    surfaces = {}
    for key in ("CITY", "ROAD", "PARK", "WATER"):
        name = "MOD_WATER_LAKE" if key == "WATER" else "MOD_GROUND_"+key
        material = "MAT_DECK" if key == "CITY" else "MAT_"+key
        surfaces[key] = Part(name, ORIGIN, material,
                             smooth_angle=radians(45) if p.terrainSmooth else 0)
    blocks = Part("MOD_BLOCK_CITY", ORIGIN, "MAT_BLOCK")
    windows = Part("MOD_BLOCK_WINDOW_CITY", ORIGIN, "MAT_WINDOW") if p.buildingWindows else None
    walls = Part("MOD_BARRIER_CREST", ORIGIN, "MAT_HULL")
    hull = Part("EXT_HULL_CYLINDER", ORIGIN, "MAT_HULL")
    # With trees all 16 slots are used. Keep the opaque end cuts on the hull.
    rim = hull
    if not p.trees:
        rim = Part("INT_CAP_RIM", ORIGIN, "MAT_HULL")
        plan.parts.append(rim)
    shared = {key: {} if p.terrainSmooth else None for key in surfaces}
    grid = DENSE_GRID if p.terrainDense else GRID
    rng = Random(p.seed)
    for i in range(p.sector_count):
        pivot = (*deck_point(RADIUS, i*p.sector_angle), 0)
        floor = Part(f"COL_FLOOR_{i:02}", pivot)
        plan.parts.extend([Part(f"ZONE_{i:02}", pivot), floor])
        lakes = {side: lake_cells(p.seed, i, side) for side in (-1, 1)} if p.landscape else {}
        columns = list(section(p, i, grid))
        for (_, start, _, left), (column, stop, angle, right) in zip(columns, columns[1:]):
            # Close the variable-height end cuts against the circular shell.
            previous = angle - radians(stop-start)
            for end in (-END, END):
                index = 0 if end < 0 else -1
                edge = (left[index], right[index],
                        (*deck_point(RADIUS, angle, -1), end),
                        (*deck_point(RADIUS, previous, -1), end))
                rim.quad(*(edge if end > 0 else reversed(edge)))
            for k, (a, b) in enumerate(zip(grid, grid[1:])):
                key = surface((a+b)/2, -HALF_STREET_CELLS < column <= HALF_STREET_CELLS)
                if lakes and key in ("PARK", "WATER"):
                    side = 1 if a >= 0 else -1
                    cell_id = column, 88 + 16*((min(abs(a), abs(b))-88)//16)
                    key = "WATER" if cell_id in lakes[side] else "PARK"
                cell = left[k], left[k+1], right[k+1], right[k]
                slope_cell(floor, cell, triangles=True)
                slope_cell(surfaces[key], cell, shared[key], a < 0 < b, triangles=True)
        lots(plan, blocks, windows, p, i, rng)
        crest = (i+.5)*p.sector_angle
        width = (END-OPENING_HALF_WIDTH)*p.barrierDensity
        if width:
            for j, sign in enumerate((-1, 1)):
                size = (1, p.barrierHeight+.3, width)
                center = (*deck_point(RADIUS, crest, p.terrainMaxHeight+p.barrierHeight/2-.15),
                          sign*(END-width/2))
                box(walls, center, size, crest)
                add_box(plan, f"COL_TERRAIN_WALL_{i:02}_{j}", center, size, crest)
    plan.parts.extend(part for part in (*surfaces.values(), blocks, walls) if part.faces)
    for i, x in enumerate((-1, 1)):
        plan.parts.append(Part(f"SPAWN_{i:02}", (x, .1, 0)))
    if windows and windows.faces:
        plan.parts.append(windows)
    shell(plan, hull)
    return plan
