"""Run only in a disposable background Blender scene."""
import argparse
import hashlib
import json
import sys
from datetime import datetime
from functools import partial
from pathlib import Path
from unittest.mock import patch

import bpy
from mathutils import Vector

BASE = Path(__file__).resolve().parents[2]
if __package__ and "." in __package__:
    from ..colony_core import model, sidecar
    from .validate_a import inspect_scene
else:  # Standalone --python and existing blender_shell imports.
    sys.path.insert(0, str(BASE / "src"))
    from colony_core import model, sidecar
    from blender_shell.validate_a import inspect_scene


def xyz(point):
    x, y, z = point
    return x, z, y


def scene_for(plan):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1
    root = bpy.data.objects.new(sidecar.ROOT, None)
    scene.collection.objects.link(root)
    for part in plan.parts:
        mesh = None
        if part.faces:
            mesh = bpy.data.meshes.new(part.name)
            pivot = Vector(xyz(part.position))
            vertices = [Vector(xyz(v)) - pivot for v in part.vertices]
            mesh.from_pydata(vertices, [], [f[::-1] for f in part.faces])
            mesh.update()
            if part.smooth_angle:
                mesh.shade_smooth()
                mesh.set_sharp_from_angle(angle=part.smooth_angle)
            uv = mesh.uv_layers.new(name="UV0")
            for loop in mesh.loops:
                uv.data[loop.index].uv = ((0,0),(1,0),(1,1),(0,1))[loop.index % 4]
            if part.material:
                material = bpy.data.materials.get(part.material)
                if material is None:
                    material = bpy.data.materials.new(part.material)
                    opts = plan.overrides.get(part.material, {})
                    rgba = opts.get("color", (*plan.colors[part.material], 1))
                    material.diffuse_color = rgba
                    material.use_backface_culling = not opts.get("doubleSided", False)
                    if "shader" in opts or "lit" in opts or rgba[3] < 1:
                        material.use_nodes = True
                        bsdf = material.node_tree.nodes.get("Principled BSDF")
                        bsdf.inputs["Alpha"].default_value = rgba[3]
                        if opts.get("shader", "lit" if opts.get("lit") else "unlit") == "unlit":
                            bsdf.inputs["Base Color"].default_value = (0, 0, 0, 1)
                            bsdf.inputs["Specular IOR Level"].default_value = 0
                            bsdf.inputs["Emission Color"].default_value = rgba
                            bsdf.inputs["Emission Strength"].default_value = 1
                        else:
                            bsdf.inputs["Base Color"].default_value = rgba
                mesh.materials.append(material)
                ao = mesh.color_attributes.new(name="AO", type="FLOAT_COLOR", domain="POINT")
                for i, value in enumerate(model.occlusion(part)):
                    tint = part.tints[i] if part.tints else (1, 1, 1)
                    ao.data[i].color = (*(value*c for c in tint), 1)
        obj = bpy.data.objects.new(part.name, mesh)
        scene.collection.objects.link(obj)
        obj.parent = root
        obj.location = xyz(part.position)
    bpy.context.view_layer.update()


def export(path):
    from io_scene_fbx import export_fbx_bin, fbx_utils

    kwargs = sidecar.export_options(path)
    # Blender 4.3.2 otherwise inserts wall time and process-randomized Python hashes.
    header = partial(export_fbx_bin.fbx_header_elements, time=datetime(1970, 1, 1))
    original = fbx_utils._key_to_uuid

    def stable_id(used, key):
        digest = hashlib.sha256(str(key).encode()).digest()
        return original(used, int.from_bytes(digest[:7], "big"))

    with patch.object(export_fbx_bin, "fbx_header_elements", header), \
            patch.object(fbx_utils, "_key_to_uuid", stable_id):
        if bpy.ops.export_scene.fbx(**kwargs) != {"FINISHED"}:
            raise RuntimeError("FBX export failed")
    return kwargs


def generate(directory, params):
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    kind = "colony" if params else "golden"
    plan = model.colony(params) if params else model.golden()
    scene_for(plan)
    path = directory / (kind + ".fbx")
    kwargs = export(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    data = sidecar.build(plan, params, bpy.app.version_string, kwargs, digest)
    (directory / (kind + ".colony.json")).write_text(json.dumps(data, indent=2))
    report = directory / ("validation-a.json" if params else "validation-golden.json")
    inspect_scene(data, report)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--params", type=Path, default=BASE / "examples/params-default.json")
    parser.add_argument("--golden", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    generate(args.out, None if args.golden else model.Params(**json.loads(args.params.read_text())))
