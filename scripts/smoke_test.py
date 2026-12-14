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
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.fbx(filepath=str(path)) == {"FINISHED"}
    inspect_scene(data, directory / "roundtrip.json")
    bpy.data.objects[data["modules"][0]["id"]].scale.x = -1
    try:
        inspect_scene(data, directory / "negative.json")
    except ValueError:
        checks = json.loads((directory / "negative.json").read_text())["checks"]
        assert not checks["unitScale"]["passed"]
    else:
        raise AssertionError("negative scale accepted")


with TemporaryDirectory() as tmp:
    default = Params(**json.loads((BASE / "examples/params-default.json").read_text()))
    terrain = Params(**json.loads((BASE / "examples/params-terrain.json").read_text()))
    for case in (default, replace(default, structures=False),
                 terrain,
                 Params(900, 1, 1, 4, 12, structures=False, terrain=True),
                 Params(900, 1, 1, 4, 12), Params(400, 1, 0, 4, 12), None):
        smoke(Path(tmp), case)
        print("PASS", case or "golden")
