import json
import sys
from math import isclose
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from build_in_blender import build
from layout_core import layout

params = json.loads((HERE / "fixtures/params/room-standard.json").read_text())
items = layout(params)
bpy.ops.wm.read_factory_settings(use_empty=True)
build(items)
objects = bpy.context.scene.objects
assert len(objects) == len(items) > 0
for item in items:
    obj = objects[item.name]
    assert obj.type == "MESH"
    for actual, expected in ((obj.dimensions, item.size), (obj.location, item.position),
                             (obj.rotation_euler, item.rotation)):
        assert all(isclose(a, b, abs_tol=1e-6, rel_tol=0)
                   for a, b in zip(actual, expected, strict=True)), (item.name, tuple(actual), expected)
print(f"PASS: {len(objects)} room props")
