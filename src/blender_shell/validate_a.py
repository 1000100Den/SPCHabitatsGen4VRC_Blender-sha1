import json

import bpy
from mathutils import Quaternion, Vector

if "." in __package__:
    from ..colony_core.model import Params
    from ..colony_core.sidecar import ROOT, LIMITS, bounds
else:
    from colony_core.model import Params
    from colony_core.sidecar import ROOT, LIMITS, bounds


def unity(v):
    return [v.x, v.z, v.y]


def blocks_headroom(origin, box):
    """Intersect the 2 m Unity-up segment with a box in its local frame."""
    x, y, z, w = box["rotation"]
    inverse = Quaternion((w, x, y, z)).inverted()
    start = inverse @ (Vector(unity(origin)) - Vector(box["center"]))
    direction = inverse @ Vector((0, 1, 0))
    low, high = 0, 2
    for p, d, size in zip(start, direction, box["size"]):
        if abs(d) < 1e-8:
            if abs(p) > size/2:
                return False
            continue
        near, far = sorted(((-size/2-p)/d, (size/2-p)/d))
        low, high = max(low, near), min(high, far)
    return low <= high


def check_spawn(obj, proxies, boxes):
    origin = obj.matrix_world.translation
    hits = []
    for floor in proxies:
        point = floor.matrix_world.inverted() @ origin
        hit, location, _, _ = floor.ray_cast(point, (0,0,-1), distance=.5)
        if hit:
            hits.append((point-location).length)
    deps = bpy.context.evaluated_depsgraph_get()
    blocked = bpy.context.scene.ray_cast(deps, origin, (0,0,1), distance=2)[0]
    blocked |= any(blocks_headroom(origin, box) for box in boxes)
    return min(hits, default=None), not blocked


def inspect_scene(data, report):
    checks = {}

    def check(key, expected, actual, ok=None):
        checks[key] = dict(expected=expected, actual=actual,
                           passed=expected == actual if ok is None else ok)

    objects = bpy.context.scene.objects
    meshes = [o for o in objects if o.type == "MESH"]
    proxies = [o for o in meshes if o.name.startswith("COL_")]
    render = [o for o in meshes if o not in proxies]
    boxes = [v for v in data["colliders"] if v["type"] == "box"]
    entries = [v for key in ("modules","colliders","zones","markers","spawns")
               for v in data[key] if "position" in v]
    check("names", sorted([ROOT]+[v["id"] for v in entries]), sorted(o.name for o in objects))
    check("unitScale", [], [o.name for o in objects if tuple(o.scale) != (1,1,1)])
    check("parent", [], [o.name for o in objects if o.name != ROOT and o.parent != objects.get(ROOT)])
    check("rootIdentity", True, ROOT in objects and objects[ROOT].matrix_world.is_identity)
    for entry in entries:
        obj = objects.get(entry["id"])
        if obj is None:
            continue
        actual = unity(obj.matrix_world.translation)
        check(obj.name+".position", entry["position"], actual,
              (Vector(actual)-Vector(entry["position"])).length <= .01)
        if "material" in entry:
            check(obj.name+".material", [entry["material"]], [m.name for m in obj.material_slots])
        if "triangles" in entry and obj.type == "MESH":
            check(obj.name+".triangles", entry["triangles"], len(obj.data.loop_triangles))
        else:
            check(obj.name+".type", "EMPTY", obj.type)
    sizes = [len(o.data.loop_triangles) for o in proxies]
    stats = dict(objects=len(objects), renderers=len(render),
                 triangles=sum(len(o.data.loop_triangles) for o in render),
                 slots=sum(len(o.material_slots) for o in meshes),
                 materials=len({m.name for o in meshes for m in o.material_slots}),
                 colliderTriangles=sum(sizes), largestProxy=max(sizes, default=0))
    for key, value in stats.items():
        check(key, data["expected"][key], value)
        if key in LIMITS:
            check(key+".limit", LIMITS[key], value, value <= LIMITS[key])
    actual = bounds(unity(o.matrix_world @ v.co) for o in meshes for v in o.data.vertices)
    check("bounds", data["bounds"], actual, all(
        abs(a-b) <= .01 for k in actual for a,b in zip(actual[k], data["bounds"][k])))
    check("UV0", [], [o.name for o in meshes if "UV0" not in o.data.uv_layers])
    check("AO", [], [o.name for o in render if "AO" not in o.data.color_attributes])
    check("degenerate", 0, sum(t.area <= 0 for o in meshes for t in o.data.loop_triangles))
    if data["modelFile"] == "colony.fbx":
        params = Params(**data["generation"]["parameters"])
        radius = params.radius if params.shape == "kalpana" else params.outerRadius - params.tube
        # Blender XZ is the Unity XY ring plane.
        axis = Vector((0, 0, radius))
        for label, surfaces in (
            ("floorWinding", proxies),
            ("deckWinding", [o for o in render if o.name.startswith(("MOD_DECK_", "MOD_GROUND_", "MOD_WATER_"))]),
            ("inwardNormals", [o for o in render if o.name.startswith(("INT_HULL_", "INT_CAP_"))]),
        ):
            bad = 0
            for o in surfaces:
                for face in o.data.polygons:
                    point = o.matrix_world @ face.center
                    target = axis
                    if params.shape == "kalpana" and label != "inwardNormals":
                        target = Vector((0, point.y, radius))
                    elif params.shape == "torus" and label == "inwardNormals":
                        radial = point - axis
                        radial.y = 0
                        target = axis + radius * radial.normalized()
                    bad += (o.matrix_world.to_3x3() @ face.normal).dot(target-point) <= 0
            check(label, 0, bad)
    for spawn in data["spawns"]:
        obj = objects.get(spawn["id"])
        if obj:
            distance, clear = check_spawn(obj, proxies, boxes)
            check(obj.name+".floorDistance", "<=0.5 m", distance, distance is not None and distance <= .5)
            check(obj.name+".clearance2m", True, clear)
    failures = [k for k, v in checks.items() if not v["passed"]]
    report.write_text(json.dumps(dict(passed=not failures, checks=checks), indent=2))
    if failures:
        raise ValueError(f"Validation failed: {failures}, see {report}")
