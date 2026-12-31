"""converters/_blender.py — the Blender side of models_3d.py. Runs only inside a worker process."""

from __future__ import annotations


def _import(path: str, ext: str) -> None:
    import bpy

    if ext == "blend":
        bpy.ops.wm.open_mainfile(filepath=path)
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    {
        "obj": bpy.ops.wm.obj_import, "stl": bpy.ops.wm.stl_import, "ply": bpy.ops.wm.ply_import, "usdz": bpy.ops.wm.usd_import,
        "fbx": bpy.ops.import_scene.fbx, "gltf": bpy.ops.import_scene.gltf, "glb": bpy.ops.import_scene.gltf,
    }[ext](filepath=path)
    if not any(o.type in ("MESH", "CURVE", "SURFACE", "META", "FONT") for o in bpy.data.objects):
        raise ValueError("there is no 3D geometry in this file")


def _export(path: str, ext: str) -> None:
    import bpy

    if ext == "gltf":
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLTF_SEPARATE")
    elif ext == "glb":
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB")
    elif ext == "fbx":
        bpy.ops.export_scene.fbx(filepath=path, path_mode="COPY", embed_textures=True)
    elif ext == "obj":
        bpy.ops.wm.obj_export(filepath=path, path_mode="COPY")
    else:
        {"blend": bpy.ops.wm.save_as_mainfile, "stl": bpy.ops.wm.stl_export, "ply": bpy.ops.wm.ply_export,
         "usdz": bpy.ops.wm.usd_export}[ext](filepath=path)


def _render(path: str, size: int) -> None:
    import bpy
    from mathutils import Vector

    scene = bpy.context.scene
    meshes = [o for o in scene.objects if o.type == "MESH"]
    corners = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box] or [Vector((-1, -1, -1)), Vector((1, 1, 1))]
    low = Vector(tuple(min(p[i] for p in corners) for i in range(3)))
    high = Vector(tuple(max(p[i] for p in corners) for i in range(3)))
    center, radius = (low + high) / 2, max((high - low).length / 2, 1e-4)

    if scene.camera is None:
        # Distances follow the model's size, so a millimetre part and a building both fill the frame.
        bpy.ops.object.camera_add(location=center + Vector((0.62, -0.62, 0.48)).normalized() * radius * 3.1)
        cam = bpy.context.active_object
        cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam.data.clip_start, cam.data.clip_end = radius / 100, radius * 100
        scene.camera = cam
    if not any(o.type == "LIGHT" for o in scene.objects):
        for spot, energy in (((2, -1, 3), 3.0), ((-3, -1, 1), 1.2)):
            bpy.ops.object.light_add(type="SUN", location=center + Vector(spot) * radius)
            lamp = bpy.context.active_object
            lamp.rotation_euler = (center - lamp.location).to_track_quat("-Z", "Y").to_euler()
            lamp.data.energy = energy
    if scene.world is None:
        world = scene.world = bpy.data.worlds.new("World")
        world.use_nodes = True
        world.node_tree.nodes["Background"].inputs[0].default_value = (0.9, 0.92, 0.95, 1)
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "Standard"
    scene.render.filepath = path
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    bpy.ops.render.render(write_still=True)


def run(p: dict) -> None:
    _import(p["input"], p["src"])
    if p["mode"] == "render":
        _render(p["output"], p["size"])
    else:
        _export(p["output"], p["dst"])
