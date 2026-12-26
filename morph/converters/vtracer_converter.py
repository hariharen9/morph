"""
converters/vtracer_converter.py — raster-to-SVG vectorization wrapper, powered by vtracer.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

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
    import json
    import subprocess
    import sys
    from ..context import record_command

    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "input_path": str(input_path),
        "output_path": str(output_path),
        "colormode": colormode,
        "hierarchical": hierarchical,
        "mode": mode,
        "filter_speckle": filter_speckle,
        "color_precision": color_precision,
        "layer_difference": layer_difference,
        "corner_threshold": corner_threshold,
        "length_threshold": length_threshold,
        "max_iterations": max_iterations,
        "splice_threshold": splice_threshold,
        "path_precision": path_precision,
    }
    runner = (
        "import json, sys, vtracer\n"
        "p = json.load(sys.stdin)\n"
        "vtracer.convert_image_to_svg_py("
        "p['input_path'], p['output_path'], p['colormode'], p['hierarchical'], "
        "p['mode'], p['filter_speckle'], p['color_precision'], p['layer_difference'], "
        "p['corner_threshold'], p['length_threshold'], p['max_iterations'], "
        "p['splice_threshold'], p['path_precision'])\n"
    )
    record_command(["vtracer", str(input_path), str(output_path), f"--mode={mode}", f"--colormode={colormode}"])
    result = subprocess.run(
        [sys.executable, "-c", runner],
        input=json.dumps(payload),
        capture_output=True, text=True, timeout=180,
    )
    if result.returncode != 0:
        raise RuntimeError(f"vtracer tracing failed:\n{result.stderr.strip()}")

    return ConversionResult(output=output_path)


# Register all common raster formats to SVG
for src in ("png", "jpg", "jpeg", "webp", "bmp", "tiff", "gif"):
    register(
        src,
        "svg",
        backend="vtracer",
        family="image",
        description=f"{src} → svg (vectorize via vtracer)",
        lossy=True,
        options=OPTIONS,
        intent="vectorize",
        lossiness="visual_loss",
        caveats=("raster-to-vector tracing approximates shapes/colors",),
    )(_image_to_svg)
