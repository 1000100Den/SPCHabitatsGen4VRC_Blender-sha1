"""Run with a disposable BLENDER_USER_RESOURCES directory."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy

base = Path(__file__).resolve().parents[1]
archive = base / "out/spc_habitats-0.1.0.zip"
module = "bl_ext.user_default.spc_habitats"
repo = next(
    r for r in bpy.context.preferences.extensions.repos if r.module == "user_default")
assert Path(repo.directory).is_relative_to(os.environ["BLENDER_USER_RESOURCES"])
assert bpy.ops.extensions.package_install_files(
    filepath=str(archive), repo=repo.module, enable_on_install=True) == {'FINISHED'}
assert module in bpy.context.preferences.addons
assert bpy.ops.spc.colony.get_rna_type() and bpy.ops.spc.golden.get_rna_type()
assert hasattr(bpy.types, "SPC_PT_habitats")

scene = bpy.context.scene
sentinel = bpy.data.objects["Cube"]
sentinel.name = "COLONY_ROOT"
sentinel.location.x = 42
material = bpy.data.materials.new("MAT_DECK")
color = tuple(material.diffuse_color)
sentinel.data.materials.append(material)
original = sentinel.users_collection
original[0].name = "SPC Habitats • Generated"
scene.unit_settings.scale_length = 2


def preserved():
    assert bpy.context.scene == scene and scene.unit_settings.scale_length == 2
    assert scene.objects["COLONY_ROOT"] == sentinel and sentinel.location.x == 42
    assert sentinel.users_collection == original and sentinel.data.materials[-1] == material
    assert material.name == "MAT_DECK" and tuple(material.diffuse_color) == color
    assert original[0].name == "SPC Habitats • Generated"


def counts():
    return tuple(map(len, (bpy.data.collections, bpy.data.objects, bpy.data.meshes, bpy.data.materials)))


def check_files(folder, kind, report):
    data = json.loads((folder / (kind + ".colony.json")).read_text())
    assert hashlib.sha256((folder / (kind + ".fbx")).read_bytes()).hexdigest() == data["modelSha256"]
    assert json.loads((folder / report).read_text())["passed"]
    return data["expected"]["objects"]


with TemporaryDirectory() as tmp:
    folder = Path(tmp)
    settings = bpy.context.window_manager.spc_habitats
    settings.params = str(base / "examples/params-default.json")
    settings.output = tmp
    assert bpy.ops.spc.colony() == {'FINISHED'}
    preserved()
    generated, = [c for c in scene.collection.children if c.get("spc_habitats_preview")]
    assert len(generated.objects) == check_files(folder, "colony", "validation-a.json")
    extra = bpy.data.objects.new("User object", None)
    generated.objects.link(extra)
    custom = bpy.data.materials.new("User material")
    next(obj.data for obj in generated.objects if obj.type == 'MESH').materials.append(custom)
    config = json.loads(Path(settings.params).read_text())
    config["materials"] = {"MAT_SOLAR": {"shader": "lit", "doubleSided": True}}
    source = folder / "params.json"
    source.write_text(json.dumps(config))
    settings.params = str(source)
    settings.use_MAT_SOLAR = True
    settings.MAT_SOLAR = (1, .5, .25, .5)
    before = counts()
    assert bpy.ops.spc.colony() == {'FINISHED'}
    preserved()
    assert counts() == before, (before, counts())
    data = json.loads((folder / "colony.colony.json").read_text())
    solar = next(m for m in data["materials"] if m["id"] == "MAT_SOLAR")
    assert solar["overrides"] == dict(config["materials"]["MAT_SOLAR"], color=list(settings.MAT_SOLAR))
    mat = next(m for m in bpy.data.materials if m.name.startswith("MAT_SOLAR"))
    assert tuple(mat.diffuse_color) == tuple(settings.MAT_SOLAR)
    assert mat.use_nodes and not mat.use_backface_culling
    assert generated.objects[extra.name] == extra
    assert len(generated.objects) == check_files(folder, "colony", "validation-a.json") + 1
    assert bpy.data.materials["User material"] == custom
    assert bpy.ops.spc.colony() == {'FINISHED'}
    preserved()
    assert counts() == before
    previous = set(generated.objects)
    # Force a write failure after FBX export.
    failed = folder / "failed"
    (failed / "colony.colony.json").mkdir(parents=True)
    settings.output = str(failed)
    try:
        result = bpy.ops.spc.colony()
    except RuntimeError as error:
        assert "Generation failed" in str(error)
    else:
        assert result == {'CANCELLED'}
    assert (failed / "colony.fbx").is_file()
    assert previous == set(generated.objects) and counts() == before
    preserved()
    settings.output = tmp
    settings.params = ""
    assert bpy.ops.spc.golden() == {'FINISHED'}
    assert len(generated.objects) == check_files(folder, "golden", "validation-golden.json") + 1
    assert generated.objects[extra.name] == extra
    preserved()

assert bpy.ops.preferences.addon_disable(module=module) == {'FINISHED'}
assert not hasattr(bpy.types, "SPC_PT_habitats")
assert not hasattr(bpy.types.WindowManager, "spc_habitats")
assert not {"colony", "golden"}.intersection(dir(bpy.ops.spc))
print("PASS extension")
