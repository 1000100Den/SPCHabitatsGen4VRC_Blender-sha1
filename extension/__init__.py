import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
from bpy.props import PointerProperty, StringProperty

OWNER = "spc_habitats_preview"
MEMBERS = "spc_habitats_members"


def dependencies(objects):
    meshes = {obj.data for obj in objects if obj.type == 'MESH'}
    materials = {mat for mesh in meshes for mat in mesh.materials if mat}
    return [*meshes, *materials]


def discard(objects, assets):
    """Only release IDs recorded at import, never user-assigned replacements."""
    for obj in sorted(objects, key=lambda obj: obj.parent is None):
        if not obj.users:
            bpy.data.objects.remove(obj, do_unlink=False)
    for asset in assets:  # Meshes precede materials.
        if not asset.users:
            pool = bpy.data.meshes if isinstance(asset, bpy.types.Mesh) else bpy.data.materials
            pool.remove(asset, do_unlink=False)


def replace_preview(scene, path):
    children = scene.collection.children
    collection = next((c for c in children if c.get(OWNER) and not c.library
                       and c.users == 1), None)
    with bpy.data.libraries.load(str(path), link=False) as (source, target):
        target.objects = source.objects
    objects = [obj for obj in target.objects if obj]
    assets = dependencies(objects)
    fresh = collection is None
    linked = []
    try:
        if not objects or len(objects) != len(target.objects):
            raise RuntimeError("Incomplete preview")
        if fresh:
            collection = bpy.data.collections.new("SPC Habitats • Generated")
            collection[OWNER] = True
        # Store actual ID references: names can collide and users can add objects.
        previous = [item for item in collection.get(MEMBERS, {}).values() if item]
        retired = [item for item in previous if isinstance(item, bpy.types.Object)
                   and collection.objects.get(item.name) == item]
        old_assets = [item for item in previous if isinstance(item, (bpy.types.Mesh, bpy.types.Material))]
        for obj in objects:
            collection.objects.link(obj)
            linked.append(obj)
        if fresh:
            children.link(collection)
        collection[MEMBERS] = {str(i): obj for i, obj in enumerate(objects + assets)}
    except Exception:
        for obj in linked:
            collection.objects.unlink(obj)
        if fresh and collection is not None:
            bpy.data.collections.remove(collection)
        discard(objects, assets)
        raise

    for obj in retired:
        collection.objects.unlink(obj)
    discard(retired, old_assets)


class SPCSettings(bpy.types.PropertyGroup):
    params: StringProperty(name="Parameters JSON", subtype='FILE_PATH')
    output: StringProperty(name="Output folder", subtype='DIR_PATH')


def run(operator, context, golden):
    settings = context.window_manager.spc_habitats
    try:
        if bpy.app.version != (4, 3, 2):
            raise RuntimeError("FBX export requires Blender 4.3.2")
        if not settings.output or (not golden and not settings.params):
            raise ValueError("Choose an output folder and a JSON file for colony generation")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "preview.blend"
            command = [bpy.app.binary_path, "--background", "--factory-startup",
                       "--python-exit-code", "1", "--python", str(Path(__file__).with_name("worker.py")),
                       "--", str(path), bpy.path.abspath(settings.output)]
            if not golden:
                command.append(bpy.path.abspath(settings.params))
            result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, errors="replace")
            if result.returncode or not path.is_file():
                raise RuntimeError("Generation failed: " + result.stdout[-600:])
            replace_preview(context.scene, path)
    except Exception as error:
        operator.report({'ERROR'}, str(error))
        return {'CANCELLED'}
    return {'FINISHED'}


class SPC_OT_colony(bpy.types.Operator):
    bl_idname = "spc.colony"
    bl_label = "Generate Colony"
    bl_options = {'UNDO'}

    def execute(self, context):
        return run(self, context, False)


class SPC_OT_golden(bpy.types.Operator):
    bl_idname = "spc.golden"
    bl_label = "Generate Golden"
    bl_options = {'UNDO'}

    def execute(self, context):
        return run(self, context, True)


class SPC_PT_habitats(bpy.types.Panel):
    bl_label = "SPC Habitats"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "SPC Habitats"

    def draw(self, context):
        settings = context.window_manager.spc_habitats
        self.layout.prop(settings, "params")
        self.layout.prop(settings, "output")
        self.layout.operator("spc.colony")
        self.layout.operator("spc.golden")


classes = (SPCSettings, SPC_OT_colony, SPC_OT_golden, SPC_PT_habitats)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.spc_habitats = PointerProperty(type=SPCSettings)


def unregister():
    del bpy.types.WindowManager.spc_habitats
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
