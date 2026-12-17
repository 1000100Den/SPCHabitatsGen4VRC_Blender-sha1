"""Check the source scene and the serialized FBX independently."""
from dataclasses import replace
import hashlib
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))
from blender_shell.build_in_blender import generate
from blender_shell.validate_a import inspect_scene
from colony_core.model import Params


def smoke(directory, params):
    data = generate(directory, params)
    report = directory / ("validation-a.json" if params else "validation-golden.json")
    assert json.loads(report.read_text())["passed"]
    path = directory / data["modelFile"]
    assert data == json.loads(path.with_suffix(".colony.json").read_text())
    assert hashlib.sha256(path.read_bytes()).hexdigest() == data["modelSha256"]
    if params and params.shape == "kalpana":
        glass = bpy.data.materials["MAT_GLASS"]
        alpha = params.materials.get("MAT_GLASS", {}).get("alpha", .25)
        assert abs(glass.diffuse_color[3] - alpha) < 1e-6
        bsdf = glass.node_tree.nodes["Principled BSDF"]
        assert abs(bsdf.inputs["Alpha"].default_value - alpha) < 1e-6
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.fbx(filepath=str(path)) == {"FINISHED"}
    inspect_scene(data, directory / "roundtrip.json")
    if params and params.trees:
        for key in ("TRUNK", "LEAF"):
            obj = bpy.data.objects["MOD_TREE_"+key]
            assert obj.active_material.name == "MAT_"+key
            assert len(obj.data.polygons) == 24*sum(
                c["id"].startswith("COL_TREE_") for c in data["colliders"])
    if params and params.buildingWindows and params.density:
        window, = [o for o in bpy.data.objects if o.name.startswith("MOD_BLOCK_WINDOW_")]
        assert window.active_material.name == "MAT_WINDOW"
        colors = window.data.color_attributes["AO"].data
        assert len({tuple(round(c, 2) for c in v.color[:3]) for v in colors}) == 2
    if params and params.landscape and params.shape == "torus":
        decks = [o.data for o in bpy.data.objects if o.name.startswith("MOD_DECK_")]
        assert decks
        for deck in decks:
            colors = deck.color_attributes["AO"].data
            assert len({tuple(round(c, 2) for c in v.color[:3]) for v in colors}) == 3
    bpy.data.objects[data["modules"][0]["id"]].scale.x = -1
    try:
        inspect_scene(data, directory / "negative.json")
    except ValueError:
        checks = json.loads((directory / "negative.json").read_text())["checks"]
        assert not checks["unitScale"]["passed"]
    else:
        raise AssertionError("negative scale accepted")


def fbx_geometry(path):
    """Read stored normals directly, without the importer's normal calculation."""
    from io_scene_fbx import parse_fbx

    def child(node, key):
        return next(e for e in node.elems if e.id == key)

    root, _ = parse_fbx.parse(str(path))
    collision = {}
    for mesh in child(root, b"Objects").elems:
        if mesh.id != b"Geometry":
            continue
        name = mesh.props[1].split(b"\0")[0]
        vertices = child(mesh, b"Vertices").props[0]
        indices = child(mesh, b"PolygonVertexIndex").props[0]
        if name.startswith(b"COL_"):
            collision[name] = (vertices, indices)
        if name.startswith(b"MOD_TERRAIN_RING"):
            layer = child(mesh, b"LayerElementNormal")
            assert child(layer, b"MappingInformationType").props[0] == b"ByPolygonVertex"
            normals = child(layer, b"Normals").props[0]
            refs = child(layer, b"NormalsIndex").props[0]
            corners = []
            for index, ref in zip(indices, refs, strict=True):
                i = index if index >= 0 else ~index
                corners.append((tuple(vertices[3*i:3*i+3]), tuple(normals[3*ref:3*ref+3])))
    assert collision
    return collision, corners


def check_terrain(directory, params):
    from collections import defaultdict
    from math import dist
    from colony_core.model import AXIAL_STEPS, OPENING_HALF_WIDTH

    def snapshot(enabled):
        data = generate(directory, replace(params, terrainSmooth=enabled))
        collision, corners = fbx_geometry(directory / data["modelFile"])
        return (data["colliders"], collision), corners

    old, flat = snapshot(False)
    new, smooth = snapshot(True)
    assert old == new
    assert [p for p, n in flat] == [p for p, n in smooth]
    # FBX triangulation can move some wall triangles to the end. Identify
    # wall positions from the original quads before splitting into sectors.
    mesh = bpy.data.objects["MOD_TERRAIN_RING"].data
    wall_points = {tuple(mesh.vertices[i].co) for f in mesh.polygons
                   if len(f.vertices) == 4 for i in f.vertices}
    walls = [(p, n) for p, n in smooth if p in wall_points]
    flat = [(p, n) for p, n in flat if p not in wall_points]
    smooth = [(p, n) for p, n in smooth if p not in wall_points]
    steps = AXIAL_STEPS + int(params.terrainDense)
    count = 2*params.slope_steps*(2*steps+1)*6
    assert len(flat) == params.sector_count*count
    for i in range(0, len(flat), 3):
        assert len({n for p, n in flat[i:i+3]}) == 1

    def groups(corners):
        result = defaultdict(set)
        for p, n in corners:
            result[p].add(n)
        return result

    def spread(group):
        return max(dist(a, b) for a in group for b in group)

    def jumps(corners):
        values = []
        for i in range(0, len(corners), count):
            for p, normals in groups(corners[i:i+count]).items():
                if abs(p[1]) != OPENING_HALF_WIDTH:
                    values.append(spread(normals))
        return sum(values)/len(values)

    before, after = jumps(flat), jumps(smooth)
    print("FBX mean normal spread", before, after)
    assert after < before * .1
    first = groups(smooth[:count])
    last = groups(smooth[-count:])
    seam = first.keys() & last.keys()
    assert len(seam) == 2*steps+2
    for point in seam:
        # At the passage lips both split normals must match across the seam.
        assert first[point] == last[point]
    assert any(spread(ns) > 1e-4 for p, ns in first.items() if abs(p[1]) == OPENING_HALF_WIDTH)
    walls = groups(walls)
    assert len(walls) == 16*params.sector_count and all(spread(ns) > 1.4 for ns in walls.values())


with TemporaryDirectory() as tmp:
    default = Params(**json.loads((BASE / "examples/params-default.json").read_text()))
    terrain = Params(**json.loads((BASE / "examples/params-terrain.json").read_text()))
    kalpana = Params(**json.loads((BASE / "examples/params-kalpana.json").read_text()))
    check_terrain(Path(tmp), terrain)
    for case in (default, replace(default, structures=False),
                 terrain, kalpana,
                 replace(kalpana, materials={"MAT_GLASS": {"alpha": .4, "shader": "lit"}}),
                 *(replace(p, sectorWidthDegrees=w) for w in (20, 45) for p in (default, kalpana)),
                 Params(900, 1, 1, 4, 12, structures=False, terrain=True),
                 Params(900, 1, 1, 4, 12), Params(400, 1, 0, 4, 12), None):
        smoke(Path(tmp), case)
        print("PASS", case or "golden")
