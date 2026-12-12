"""Materialize an already computed layout in the active scene."""
import bpy


def build(items):
    for item in items:
        bpy.ops.mesh.primitive_cube_add(size=1, location=item.position, rotation=item.rotation)
        obj = bpy.context.object
        obj.name = item.name
        obj.dimensions = item.size
    bpy.context.view_layer.update()


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from layout_core import layout

    source, target = sys.argv[sys.argv.index("--") + 1:]
    placements = layout(json.loads(Path(source).read_text(encoding="utf-8")))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    build(placements)
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(target).resolve()))
