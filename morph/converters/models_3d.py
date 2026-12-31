"""
converters/models_3d.py — 3D models.

Blender (the `bpy` package) is used when installed: it keeps materials, scenes
and animation, and is the only way to read fbx and blend. Without it, trimesh
converts the mesh formats and a small built-in renderer draws the preview.
"""

from __future__ import annotations

import base64
import json
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from ..context import InputProblem, record_warning
from ..proc import run_worker
from ..registry import ConversionResult, OptionSpec, register

_BLENDER = ("glb", "gltf", "obj", "stl", "ply", "fbx", "blend", "usdz")
_MESH = ("glb", "gltf", "obj", "stl", "ply", "3mf", "off")


def _embed_gltf_resources(gltf_path: Path, output_path: Path) -> None:
    """Inline a .gltf's side files as data URIs, giving one file that can be moved or renamed."""
    data = json.loads(gltf_path.read_text(encoding="utf-8"))
    for key, default_mime in (("buffers", "application/octet-stream"), ("images", "image/png")):
        for item in data.get(key, []):
            uri = item.get("uri")
            if not uri or uri.startswith("data:"):
                continue
            raw = (gltf_path.parent / unquote(uri)).read_bytes()
            item["uri"] = f"data:{item.get('mimeType', default_mime)};base64,{base64.b64encode(raw).decode('ascii')}"
    output_path.write_text(json.dumps(data), encoding="utf-8")


def _blender(input_path: Path, output_path: Path, *, src: str, dst: str, mode: str = "convert", size: int = 1024) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    run_worker("blender", {"mode": mode, "input": str(input_path.resolve()), "output": str(output_path.resolve()),
                           "src": src, "dst": dst, "size": size}, timeout=900)


def _with_blender(input_path: Path, output_path: Path, *, src: str, dst: str, **_: Any) -> ConversionResult:
    if dst == "gltf":
        with tempfile.TemporaryDirectory(prefix="morph_gltf_") as tmp:
            exported = Path(tmp) / "scene.gltf"
            _blender(input_path, exported, src=src, dst=dst)
            _embed_gltf_resources(exported, output_path)
    else:
        _blender(input_path, output_path, src=src, dst=dst)
    return ConversionResult(output=output_path)


def _load(input_path: Path, src: str) -> Any:
    import trimesh

    try:
        scene = trimesh.load_scene(str(input_path), file_type=src)
    except Exception as exc:
        raise RuntimeError(f"the {src} model could not be read ({exc})") from exc
    if not scene.geometry:
        raise InputProblem("There is no 3D geometry in this file.")
    return scene


def _with_trimesh(input_path: Path, output_path: Path, *, src: str, dst: str, **_: Any) -> ConversionResult:
    scene = _load(input_path, src)
    if dst == "gltf":
        with tempfile.TemporaryDirectory(prefix="morph_gltf_") as tmp:
            for name, data in scene.export(file_type="gltf").items():
                (Path(tmp) / name).write_bytes(data)
            _embed_gltf_resources(Path(tmp) / "model.gltf", output_path)
        return ConversionResult(output=output_path)
    if dst in ("glb", "3mf"):
        data = scene.export(file_type=dst)
    else:
        data = scene.to_mesh().export(file_type=dst)
        if dst in ("stl", "off"):
            record_warning(f"{dst} stores only the shape, so colours and materials were left out.")
    output_path.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
    return ConversionResult(output=output_path)


_SIZE = OptionSpec("size", ("--size",), "Picture size in pixels. Default: 1024.", type=int, default=1024)


def _simple_render(input_path: Path, output_path: Path, *, src: str, size: int = 1024, **_: Any) -> ConversionResult:
    """Flat-shaded picture, drawn far to near. No GPU or Blender needed."""
    import numpy as np
    from PIL import Image, ImageDraw

    mesh = _load(input_path, src).to_mesh()
    points = np.asarray(mesh.vertices, dtype=float)
    if src in ("glb", "gltf"):  # glTF has Y up
        points = points[:, [0, 2, 1]] * [1, -1, 1]
    faces = np.asarray(mesh.faces)
    if len(faces) > 200_000:
        record_warning("The model is very detailed, so the preview skips some faces.")
        faces = faces[:: len(faces) // 200_000 + 1]
    points = points - (points.min(0) + points.max(0)) / 2
    points /= np.linalg.norm(points, axis=1).max() or 1

    eye = np.array([0.62, -0.62, 0.48])
    eye /= np.linalg.norm(eye)
    right = np.cross([0, 0, 1], eye)
    right /= np.linalg.norm(right)
    up = np.cross(eye, right)
    canvas = size * 2  # drawn at twice the size, then shrunk for smooth edges
    flat = np.stack([points @ right, -(points @ up)], 1) * canvas * 0.45 + canvas / 2
    depth = points @ eye

    corners = points[faces]
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    lengths = np.linalg.norm(normals, axis=1)
    keep = lengths > 0
    faces, normals = faces[keep], normals[keep] / lengths[keep, None]
    normals[normals @ eye < 0] *= -1
    light = np.array([0.5, -0.35, 0.8])
    shade = 0.35 + 0.65 * np.clip(normals @ (light / np.linalg.norm(light)), 0, 1)
    colours = (shade[:, None] * np.array([150, 180, 220])).astype(int)

    img = Image.new("RGB", (canvas, canvas), "white")
    draw = ImageDraw.Draw(img)
    for i in np.argsort(depth[faces].mean(1)):
        draw.polygon([tuple(p) for p in flat[faces[i]]], fill=tuple(colours[i]))
    img.resize((size, size), Image.Resampling.LANCZOS).save(output_path)
    return ConversionResult(output=output_path)


_SHAPE_ONLY = {"stl", "ply", "off", "3mf"}
for _src in _BLENDER:
    for _dst in _BLENDER:
        if _src != _dst:
            register(_src, _dst, backend="blender", family="3d_model", description=f"{_src} → {_dst} (Blender)", requires_module="bpy",
                     lossiness="visual_loss" if _dst in _SHAPE_ONLY else "metadata_loss" if _dst == "obj" else "lossless", priority=20)(
                lambda i, o, _s=_src, _d=_dst, **opts: _with_blender(i, o, src=_s, dst=_d, **opts))
for _src in _MESH:
    for _dst in _MESH:
        if _src != _dst:
            register(_src, _dst, backend="trimesh", family="3d_model", description=f"{_src} → {_dst} (built in)", requires_module="trimesh",
                     lossiness="visual_loss" if _dst in _SHAPE_ONLY else "metadata_loss", priority=10)(
                lambda i, o, _s=_src, _d=_dst, **opts: _with_trimesh(i, o, src=_s, dst=_d, **opts))

_PICTURE: dict[str, Any] = {"family": "3d_model", "intent": "render", "lossiness": "structural_loss", "options": [_SIZE],
                            "caveats": ("draws a picture of the model from a fixed angle",)}
for _src in _BLENDER:
    def _render(i: Path, o: Path, _s: str = _src, size: int = 1024, **_: Any) -> ConversionResult:
        _blender(i, o, src=_s, dst="png", mode="render", size=size)
        return ConversionResult(output=o)

    register(_src, "png", backend="blender", description=f"{_src} → png (Blender render)", requires_module="bpy", priority=20, **_PICTURE)(_render)
for _src in _MESH:
    register(_src, "png", backend="trimesh", description=f"{_src} → png (simple preview)", requires_module="trimesh", priority=9, **_PICTURE)(
        lambda i, o, _s=_src, **opts: _simple_render(i, o, src=_s, **opts))
