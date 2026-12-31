"""
converters/notebooks.py — Jupyter notebooks, via nbconvert.

nbconvert keeps cell outputs and plots, so it is preferred over pandoc for the
formats it supports. PDF goes through its HTML, which needs no LaTeX.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Optional

from ..proc import run_worker
from ..registry import ConversionResult, OptionSpec, register

# nbconvert --to token -> (morph dst format, output file extension, lossy)
_EXPORTERS: dict[str, tuple[str, str, bool]] = {
    "html":      ("html",     "html",  False),
    "script":    ("py",       "py",    True),   # strips markdown/output cells
    "markdown":  ("md",       "md",    True),
    "rst":       ("rst",      "rst",   True),
    "latex":     ("latex",    "tex",   False),
    "slides":    ("slides",   "html",  False),
    "asciidoc":  ("asciidoc", "adoc",  True),
}

_EXECUTE_OPT = OptionSpec(
    "execute", ("--execute",),
    "Re-execute all cells before exporting (requires the notebook's kernel).",
    default=False, action="store_true",
)
_TIMEOUT_OPT = OptionSpec(
    "timeout", ("--timeout",),
    "Cell execution timeout in seconds (used with --execute). Default: 120.",
    default=120, type=int,
)
_KERNEL_OPT = OptionSpec(
    "kernel", ("--kernel",),
    "Kernel name to use when --execute is set (e.g. 'python3'). Default: notebook default.",
)
_TEMPLATE_OPT = OptionSpec(
    "template", ("--template",),
    "nbconvert template name or path (e.g. 'lab', 'classic', 'reveal').",
)

_OPTIONS = [_EXECUTE_OPT, _TIMEOUT_OPT, _KERNEL_OPT, _TEMPLATE_OPT]


def _nbconvert(
    input_path: Path,
    output_path: Path,
    *,
    nbconvert_to: str,
    out_ext: str,
    execute: bool = False,
    timeout: int = 120,
    kernel: Optional[str] = None,
    template: Optional[str] = None,
    **_options,
) -> ConversionResult:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        # nbconvert insists on the .ipynb suffix and names its output after the input.
        source = Path(tmpdir) / f"{output_path.stem}.ipynb"
        notebook = json.loads(input_path.read_text(encoding="utf-8"))
        # Without a language nbconvert cannot tell how to write comments.
        notebook.setdefault("metadata", {}).setdefault("language_info", {"name": "python", "file_extension": ".py"})
        source.write_text(json.dumps(notebook), encoding="utf-8")
        argv = ["--to", nbconvert_to, "--output-dir", tmpdir, "--log-level", "ERROR"]
        if nbconvert_to == "html":
            argv.append("--HTMLExporter.embed_images=True")
        if execute:
            argv += ["--execute", f"--ExecutePreprocessor.timeout={timeout}"]
            if kernel:
                argv.append(f"--ExecutePreprocessor.kernel_name={kernel}")
        if template:
            argv += ["--template", template]
        run_worker("nbconvert", {"input": str(input_path), "output": str(output_path), "argv": [*argv, str(source)]},
                   timeout=max(timeout + 60, 180))
        # Notebooks that do not name their language come out as .txt
        produced = sorted((p for p in Path(tmpdir).iterdir() if p.is_file() and p != source), key=lambda p: p.suffix != f".{out_ext}")
        if not produced:
            raise RuntimeError(f"nbconvert produced no .{out_ext} file")
        shutil.copy2(produced[0], output_path)
        for side in Path(tmpdir).glob("*_files"):
            shutil.copytree(side, output_path.parent / side.name, dirs_exist_ok=True)
    return ConversionResult(output=output_path)


def _make_converter(nbconvert_to: str, out_ext: str):
    def _convert(input_path: Path, output_path: Path, **opts) -> ConversionResult:
        return _nbconvert(
            input_path, output_path,
            nbconvert_to=nbconvert_to, out_ext=out_ext,
            **opts,
        )
    _convert.__name__ = f"ipynb_to_{nbconvert_to}"
    return _convert


# ── registration ──────────────────────────────────────────────────────────

for _nbfmt, (_morph_dst, _ext, _lossy) in _EXPORTERS.items():
    register(
        "ipynb", _morph_dst,
        backend="nbconvert",
        requires_binary="jupyter",
        family="document",
        description=f"ipynb -> {_morph_dst} (nbconvert, with cell outputs)",
        lossy=_lossy,
        options=_OPTIONS,
        priority=25,
        lossiness="metadata_loss" if _lossy else "lossless",
        terminal=_morph_dst == "slides",
    )(_make_converter(_nbfmt, _ext))
