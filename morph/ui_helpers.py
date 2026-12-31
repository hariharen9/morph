"""
ui_helpers.py — shared formatting, validation, and safe installer helpers
used by both morph.tui (Textual) and morph.gui (CustomTkinter).
"""

from __future__ import annotations

import platform
import subprocess
from datetime import datetime
from typing import Any, Callable, Optional

from . import deps
from .registry import ConverterSpec, OptionSpec


def fmt_size(n: int) -> str:
    if not n or n <= 0:
        return "—"
    val = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024:
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024
    return f"{val:.1f} TB"


def fmt_elapsed(s: float) -> str:
    if s < 1:
        return f"{s * 1000:.0f} ms"
    return f"{s:.1f}s"


def fmt_ago(ts: str) -> str:
    try:
        dt = datetime.fromisoformat(ts)
        d = max(0.0, (datetime.now() - dt).total_seconds())
        if d < 60:
            return f"{int(d)}s ago"
        if d < 3600:
            return f"{int(d // 60)}m ago"
        if d < 86400:
            return f"{int(d // 3600)}h ago"
        return dt.strftime("%b %d")
    except Exception:
        return ts[:10]


def lossiness_label(lossiness: str) -> str:
    return {
        "lossless": "lossless",
        "metadata_loss": "metadata loss",
        "visual_loss": "lossy (visual)",
        "structural_loss": "lossy (structural)",
    }.get(lossiness, lossiness)


_BACKEND_NAMES = {
    "msoffice": "Microsoft Office", "libreoffice": "LibreOffice", "pandoc": "Pandoc", "pandoc+weasyprint": "Pandoc and WeasyPrint",
    "weasyprint": "WeasyPrint", "latex": "LaTeX", "tex": "LaTeX", "browser": "Chrome or Edge", "ffmpeg": "FFmpeg", "tesseract": "Tesseract OCR",
    "whisper": "Whisper", "system-voice": "the system voice", "blender": "Blender", "calibre": "calibre", "native": "morph", "pillow": "Pillow",
    "pymupdf": "MuPDF", "pdf2docx": "pdf2docx", "excel": "morph", "excel-styled": "morph", "img2pdf": "morph", "cairosvg": "Cairo",
    "yt-dlp": "yt-dlp", "yt_dlp": "yt-dlp",
    "soffice": "LibreOffice", "ebook-convert": "calibre", "gtk3": "GTK (for WeasyPrint)", "jupyter": "Jupyter", "nbconvert": "nbconvert",
}


def tool_name(backend: str) -> str:
    """The name people know a converter or tool by."""
    return _BACKEND_NAMES.get(backend, backend)


def tools_used(path: list[ConverterSpec]) -> str:
    return ", ".join(dict.fromkeys(tool_name(s.backend) for s in path))


def quality_label(lossiness: str) -> str:
    """What a route keeps, in plain words."""
    return {
        "lossless": "nothing lost",
        "metadata_loss": "small details may be lost",
        "visual_loss": "may look different",
        "structural_loss": "keeps the main content only",
    }.get(lossiness, lossiness)


def route_label(src_fmt: str, path: list[ConverterSpec]) -> str:
    if not path:
        return f"{src_fmt}"
    hops = " → ".join([src_fmt] + [s.dst for s in path])
    backends = ", ".join(dict.fromkeys(s.backend for s in path))
    intents = [s.intent for s in path if s.intent != "convert"]
    intent_str = f" · {'/'.join(dict.fromkeys(intents))}" if intents else ""
    return f"{hops}  [{backends}{intent_str}]"


def parse_option_value(opt: OptionSpec, raw: Any) -> tuple[Any, Optional[str]]:
    """Validate and convert a raw UI input value for `opt`.

    Returns `(value, error_message)`. On empty text input, returns `(opt.default, None)`.
    """
    if opt.action in ("store_true", "store_false"):
        on = bool(raw)
        if opt.action == "store_true":
            return on, None
        return (False if on else True), None

    s = str(raw).strip() if raw is not None else ""
    if not s:
        return opt.default, None

    if opt.choices and s not in opt.choices:
        return opt.default, f"{opt.flags[-1]} must be one of: {', '.join(opt.choices)}"

    if opt.type is int:
        try:
            return int(s), None
        except ValueError:
            return opt.default, f"{opt.flags[-1]} expects an integer (got {s!r})"

    if opt.type is float:
        try:
            return float(s), None
        except ValueError:
            return opt.default, f"{opt.flags[-1]} expects a number (got {s!r})"

    return s, None


def ui_fonts() -> tuple[str, str]:
    """Return cross-platform (sans, mono) font family names."""
    system = platform.system()
    if system == "Windows":
        return ("Segoe UI", "Consolas")
    if system == "Darwin":
        return ("SF Pro Text", "Menlo")
    return ("DejaVu Sans", "DejaVu Sans Mono")


def run_install_argv(
    install_argv: list[str],
    binary: str,
    on_line: Callable[[str], None],
) -> bool:
    """Safely run an installer argv list (NO shell=True) and stream output lines."""
    try:
        proc = subprocess.Popen(
            install_argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
    except Exception as exc:
        on_line(f"✗ Could not start installer: {exc}")
        return False

    assert proc.stdout is not None
    for line in proc.stdout:
        on_line(line.rstrip())
    proc.wait()

    if not deps.is_installed(binary):
        deps._refresh_windows_path()

    ok = proc.returncode == 0 and deps.is_installed(binary)
    on_line("✓ Installed successfully" if ok else f"✗ Install exited with code {proc.returncode}")
    return ok


def delete_undo_targets(include_modified: bool = False) -> tuple[int, int, int]:
    """Undo the last operation. Returns (files removed or restored, changed files kept, history entries)."""
    from . import history as hist_mod

    result = hist_mod.undo_last(include_modified=include_modified)
    return (len(result.deleted) + len(result.restored), len(result.kept_modified), len(result.entries))
