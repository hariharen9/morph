"""
3D Model conversions using the native blender python module (`bpy`).
Provides format conversions (obj, stl, fbx, gltf, glb, blend) and headless
rendering (png) with automatic bounding-box camera framing.
"""

from __future__ import annotations

import base64
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote

from ..context import record_command
from ..registry import ConversionResult, register

_BPY_RUNNER = r"""
import json, math, sys
import bpy
from mathutils import Vector

def import_model(path, ext):
    if ext == 'blend':
        bpy.ops.wm.open_mainfile(filepath=path)
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if ext == 'obj':
        bpy.ops.wm.obj_import(filepath=path)
    elif ext == 'stl':
        bpy.ops.wm.stl_import(filepath=path)
    elif ext == 'fbx':
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext in ('gltf', 'glb'):
        bpy.ops.import_scene.gltf(filepath=path)
    else:
        raise ValueError(f"Unsupported 3D import format: {ext}")

def export_model(path, ext):
    if ext == 'blend':
        bpy.ops.wm.save_as_mainfile(filepath=path)
    elif ext == 'obj':
        bpy.ops.wm.obj_export(filepath=path)
    elif ext == 'stl':
        bpy.ops.wm.stl_export(filepath=path)
    elif ext == 'fbx':
        bpy.ops.export_scene.fbx(filepath=path)
    elif ext == 'gltf':
        bpy.ops.export_scene.gltf(filepath=path, export_format='GLTF_SEPARATE')
    elif ext == 'glb':
        bpy.ops.export_scene.gltf(filepath=path, export_format='GLB')
    else:
        raise ValueError(f"Unsupported 3D export format: {ext}")

def frame_scene():
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    if meshes:
        pts = [o.matrix_world @ Vector(corner) for o in meshes for corner in o.bound_box]
        min_v = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        max_v = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        center = (min_v + max_v) * 0.5
        radius = max((max_v - min_v).length * 0.5, 0.5)
    else:
        center = Vector((0.0, 0.0, 0.0))
        radius = 3.0

    dist = radius * 3.2
    if not any(o.type == 'CAMERA' for o in bpy.context.scene.objects):
        cam_loc = center + Vector((dist * 0.85, -dist * 0.85, dist * 0.65))
        bpy.ops.object.camera_add(location=cam_loc)
        cam = bpy.context.active_object
        direction = center - cam.location
        cam.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
        bpy.context.scene.camera = cam

    if not any(o.type == 'LIGHT' for o in bpy.context.scene.objects):
        bpy.ops.object.light_add(type='SUN', location=center + Vector((radius * 2, -radius, radius * 3)))
        bpy.context.active_object.data.energy = 3.0

def main():
    p = json.load(sys.stdin)
    import_model(p['input_path'], p['src_ext'])
    if p['mode'] == 'render':
        frame_scene()
        bpy.context.scene.render.engine = 'CYCLES'
        bpy.context.scene.render.filepath = p['output_path']
        bpy.context.scene.render.resolution_x = 1024
        bpy.context.scene.render.resolution_y = 1024
        bpy.ops.render.render(write_still=True)
    else:
        export_model(p['output_path'], p['dst_ext'])

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
"""


def _run_bpy(payload: dict) -> None:
    if importlib.util.find_spec("bpy") is None:
        raise RuntimeError(
            f"3D conversion requires the 'bpy' package (not available on Python "
            f"{sys.version_info.major}.{sys.version_info.minor}). Install with: pip install morphconv[3d]"
        )
    record_command(["bpy", payload["mode"], payload["input_path"], payload["output_path"]])
    result = subprocess.run(
        [sys.executable, "-c", _BPY_RUNNER],
        input=json.dumps(payload),
        capture_output=True, text=True, timeout=300, errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"3D conversion failed.\nStdout: {result.stdout.strip()}\nStderr: {result.stderr.strip()}"
        )


def _embed_gltf_resources(gltf_path: Path, output_path: Path) -> None:
    """Write `gltf_path` to `output_path` with its side files inlined as data URIs.

    Blender writes .gltf buffers and textures as separate files. Inlining them
    gives one self-contained file that can be moved, renamed or undone safely.
    """
    data = json.loads(gltf_path.read_text(encoding="utf-8"))
    for key, default_mime in (("buffers", "application/octet-stream"), ("images", "image/png")):
        for item in data.get(key, []):
            uri = item.get("uri")
            if not uri or uri.startswith("data:"):
                continue
            raw = (gltf_path.parent / unquote(uri)).read_bytes()
            mime = item.get("mimeType", default_mime)
            item["uri"] = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
    output_path.write_text(json.dumps(data), encoding="utf-8")


def _export_model(input_path: Path, output_path: Path) -> None:
    _run_bpy({
        "mode": "convert",
        "input_path": str(input_path.resolve()),
        "output_path": str(output_path.resolve()),
        "src_ext": input_path.suffix.lower().lstrip("."),
        "dst_ext": output_path.suffix.lower().lstrip("."),
    })


def _3d_to_3d(input_path: Path, output_path: Path, **kwargs) -> ConversionResult:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.suffix.lower() == ".gltf":
        with tempfile.TemporaryDirectory(prefix="morph_gltf_") as tmp:
            exported = Path(tmp) / "scene.gltf"
            _export_model(input_path, exported)
            _embed_gltf_resources(exported, output_path)
    else:
        _export_model(input_path, output_path)
    return ConversionResult(output=output_path)


def _3d_to_image(input_path: Path, output_path: Path, **kwargs) -> ConversionResult:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    _run_bpy({
        "mode": "render",
        "input_path": str(input_path.resolve()),
        "output_path": str(output_path.resolve()),
        "src_ext": input_path.suffix.lower().lstrip("."),
        "dst_ext": "png",
    })
    return ConversionResult(output=output_path)


formats_3d = ["obj", "stl", "fbx", "gltf", "glb", "blend"]
for in_ext in formats_3d:
    for out_ext in formats_3d:
        if in_ext != out_ext:
            register(
                in_ext, out_ext,
                backend="bpy",
                family="3d_model",
                description=f"{in_ext} → {out_ext} (blender/bpy)",
            )(_3d_to_3d)

for in_ext in formats_3d:
    register(
        in_ext, "png",
        backend="bpy",
        family="3d_model",
        description=f"{in_ext} → png (blender/bpy headless render)",
        intent="render",
        lossiness="visual_loss",
        caveats=("renders a 1024x1024 Cycles image with auto-framed camera",),
    )(_3d_to_image)
