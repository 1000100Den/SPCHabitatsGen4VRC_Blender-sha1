"""Run only in the disposable Blender child process."""
import json
import sys
from pathlib import Path

import bpy

if not bpy.app.background or bpy.app.version != (4, 3, 2):
    raise RuntimeError("Use Blender 4.3.2 in background mode")

base = Path(__file__).resolve().parent
sys.path[:0] = [str(base / "vendor"), str(base)]
import jsonschema
if not Path(jsonschema.__file__).is_relative_to(base / "vendor"):
    raise ImportError("Expected the bundled jsonschema")

from src.blender_shell.build_in_blender import generate
from src.colony_core.model import Params

preview, output, *inputs = sys.argv[sys.argv.index("--") + 1:]
params = Params(**json.loads(Path(inputs[0]).read_text(encoding="utf-8"))) if inputs else None
if len(inputs) > 1:
    from dataclasses import replace
    materials = dict(params.materials)
    for key, color in json.loads(inputs[1]).items():
        materials[key] = dict(materials.get(key, {}), color=color)
    params = replace(params, materials=materials)
generate(output, params)
bpy.data.libraries.write(preview, set(bpy.context.scene.objects))
