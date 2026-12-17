import json
from pathlib import Path

from jsonschema import Draft7Validator

from .model import Params

ROOT = "COLONY_ROOT"
GRAVITY_MODE = "unity-down"
SCHEMA = Path(__file__).resolve().parents[2] / "schema/colony.schema.json"
LIMITS = dict(triangles=150000, renderers=64, slots=16, materials=12,
              colliderTriangles=20000, largestProxy=2000)


def export_options(path):
    return dict(filepath=str(path), check_existing=False, axis_forward="Y", axis_up="Z",
                  global_scale=1.0, apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS",
                  use_space_transform=True, bake_space_transform=False, bake_anim=False,
                  mesh_smooth_type="OFF", use_triangles=True, colors_type="LINEAR",
                  path_mode="RELATIVE", embed_textures=False)


def bounds(points):
    axes = list(zip(*points))
    return {"min": list(map(min, axes)), "max": list(map(max, axes))}


def counts(plan):
    meshes = [p for p in plan.parts if p.material]
    proxies = [p.triangles for p in plan.parts if p.name.startswith("COL_")]
    return dict(objects=len(plan.parts)+1, triangles=sum(p.triangles for p in meshes),
                renderers=len(meshes), slots=len(meshes),
                materials=len({p.material for p in meshes}),
                colliderTriangles=sum(proxies), largestProxy=max(proxies, default=0))


def habitat(params):
    """Deck radius and rotation axis in Unity root coordinates (metres)."""
    radius = params.outerRadius - params.tube if params.shape == "torus" else params.radius
    result = dict(shape=params.shape, radius=radius,
                  sectorWidthDegrees=params.sectorWidthDegrees,
                  gravity=dict(mode=GRAVITY_MODE, center=[0, radius, 0], axis=[0, 0, 1]))
    if params.shape == "kalpana":
        result["length"] = params.length
    return result


def build(plan, params, version, kwargs, digest):
    modules, spawns, zones, markers = [], [], [], []
    colliders = list(plan.boxes)
    for part in plan.parts:
        entry = dict(id=part.name, position=part.position)
        if part.material:
            modules.append(dict(**entry, material=part.material, triangles=part.triangles))
        elif part.faces:
            colliders.append(dict(**entry, type="mesh", walkable=True, triangles=part.triangles))
        elif part.name.startswith("SPAWN_"):
            spawns.append(dict(**entry, rotation=[0,0,0,1]))
        elif part.name.startswith("ZONE_"):
            zones.append(entry)
        else:
            markers.append(entry)
    kind = "colony" if params else "golden"
    parameters = vars(params).copy() if params else {}
    # Grid, rows, landscape, windows and trees are input-only switches.
    parameters.pop("trees", None)
    parameters.pop("terrainDense", None)
    parameters.pop("buildingRows", None)
    parameters.pop("landscape", None)
    parameters.pop("buildingWindows", None)
    if params and not (params.terrain and params.terrainSmooth):
        del parameters["terrainSmooth"]
    if params and params.shape == "torus":
        if params.sectorWidthDegrees == Params.sectorWidthDegrees:
            del parameters["sectorWidthDegrees"]
        for key in ("shape", "radius", "length"):
            del parameters[key]
    if params and params.buildingSlots == 1:
        del parameters["buildingSlots"]
    if params and not params.buildingDetail:
        del parameters["buildingDetail"]
    if not parameters.get("materials"):
        parameters.pop("materials", None)
    if params and (not params.terrain or not params.terrainAmplitude):
        del parameters["terrainAmplitude"], parameters["terrainRoughness"]
    if params and not params.terrain:
        for key in ("terrain", "terrainMaxHeight", "barrierHeight", "barrierDensity"):
            del parameters[key]
    if params and not params.structures and not params.terrain:
        # Preserve the legacy ring-only parameters.
        del parameters["structures"]
    data = dict(schema="space-colony-boundary", schemaVersion="0.3.0",
                root=ROOT, gravityMode=GRAVITY_MODE, modelFile=kind+".fbx", modelSha256=digest,
                generation=dict(generator="SPCHabitatsGen4VRC_Blender", version="0.2.0",
                                blenderVersion=version, seed=params.seed if params else 0,
                                parameters=parameters, exporter=kwargs),
                modules=modules, colliders=colliders, zones=zones, spawns=spawns, markers=markers,
                materials=[dict(id=name, color=color, shader="unlit", vertexColor="AO",
                                doubleSided=False) for name, color in plan.colors.items()
                           if any(m["material"] == name for m in modules)],
                textures=[], expected=counts(plan),
                bounds=bounds(v for part in plan.parts for v in part.vertices))
    if params:
        data["habitat"] = habitat(params)
    # v0.2 fixes color to RGB, shader to unlit and doubleSided to false.
    for material in data["materials"]:
        options = plan.overrides.get(material["id"])
        if options:
            material["overrides"] = options
    result = json.loads(json.dumps(data, allow_nan=False))
    validate(result)
    return result


def validate(data):
    Draft7Validator(json.loads(SCHEMA.read_text())).validate(data)
    if data["modelFile"] == "colony.fbx":
        generation = data["generation"]
        params = generation["parameters"]
        inputs = Params(**{key: params[key] for key in Params.__annotations__ if key in params})
        expected = habitat(inputs)
        actual = data["habitat"]
        if any(actual.get(key) != value for key, value in expected.items() if key != "gravity"):
            raise ValueError("inconsistent habitat")
        if actual["gravity"]["center"] != expected["gravity"]["center"]:
            raise ValueError("inconsistent gravity center")
        if generation["seed"] != params["seed"]:
            raise ValueError("inconsistent seed")
    ids = [v["id"] for key in ("modules","colliders","zones","spawns","markers","materials")
           for v in data[key]]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate ID")
    if {m["id"] for m in data["materials"]} != {m["material"] for m in data["modules"]}:
        raise ValueError("material references")
