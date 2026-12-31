"""
converters/vtracer_converter.py — raster-to-SVG vectorization wrapper, powered by vtracer.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from ..registry import ConversionResult, OptionSpec, register

OPTIONS = [
    OptionSpec("mode", ("--mode",), "Curve fitting mode ('spline' for smooth curves, 'polygon' for sharp shapes).", default="spline"),
    OptionSpec("colormode", ("--colormode",), "Color mode ('color' or 'binary').", default="color"),
    OptionSpec("hierarchical", ("--hierarchical",), "Shape layout style ('stacked' for layered shapes, 'cutout' for no overlaps).", default="stacked"),
    OptionSpec("filter_speckle", ("--filter-speckle",), "Filter speckle noise (pixels, e.g. 4).", default=4, type=int),
    OptionSpec("color_precision", ("--color-precision",), "Color precision (number of significant bits, 1-8).", default=6, type=int),
    OptionSpec("layer_difference", ("--layer-difference",), "Color difference threshold for layering (1-255).", default=16, type=int),
    OptionSpec("corner_threshold", ("--corner-threshold",), "Corner threshold (degrees, 0-180).", default=60, type=int),
    OptionSpec("length_threshold", ("--length-threshold",), "Length threshold for splines.", default=4.0, type=float),
    OptionSpec("max_iterations", ("--max-iterations",), "Max iterations for spline fitting.", default=10, type=int),
    OptionSpec("splice_threshold", ("--splice-threshold",), "Splice threshold (degrees, 0-180).", default=45, type=int),
    OptionSpec("path_precision", ("--path-precision",), "Path decimal precision (number of decimal places).", default=2, type=int),
]


def _image_to_svg(
    input_path: Path,
    output_path: Path,
    *,
    mode: str = "spline",
    colormode: str = "color",
    hierarchical: str = "stacked",
    filter_speckle: int = 4,
    color_precision: int = 6,
    layer_difference: int = 16,
    corner_threshold: int = 60,
    length_threshold: float = 4.0,
    max_iterations: int = 10,
    splice_threshold: int = 45,
    path_precision: int = 2,
    **_options,
) -> ConversionResult:
    from ..proc import run_worker
    from .images import open_image

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        # vtracer only reads a few formats and traces huge photos very slowly.
        source = Path(tmp) / "in.png"
        with open_image(input_path) as img:
            img = img.convert("RGBA")
            img.thumbnail((2400, 2400))
            img.save(source)
        run_worker("vtracer", {
            "input": str(source), "output": str(output_path.resolve()), "colormode": colormode, "hierarchical": hierarchical,
            "mode": mode, "filter_speckle": filter_speckle, "color_precision": color_precision, "layer_difference": layer_difference,
            "corner_threshold": corner_threshold, "length_threshold": length_threshold, "max_iterations": max_iterations,
            "splice_threshold": splice_threshold, "path_precision": path_precision,
        }, timeout=300)
    return ConversionResult(output=output_path)


# Register all common raster formats to SVG
for src in ("png", "jpg", "webp", "bmp", "tiff", "gif", "heic", "avif", "ico", "psd", "tga"):
    register(
        src,
        "svg",
        backend="vtracer",
        family="image",
        description=f"{src} → svg (vectorize via vtracer)",
        lossy=True,
        options=OPTIONS,
        intent="vectorize",
        terminal=True,
        lossiness="visual_loss",
        caveats=("raster-to-vector tracing approximates shapes/colors",),
    )(_image_to_svg)
