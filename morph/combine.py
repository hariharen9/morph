"""
combine.py — many files into one.

`morph scan1.jpg notes.docx data.xlsx all.pdf` converts each file as needed and
joins the results. What "joined" means depends on the target: pages for a PDF,
sheets for a workbook, tables for a database, frames for an animation.
"""

from __future__ import annotations

import os
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from . import engine
from . import history as hist
from .context import InputProblem, hop_context
from .converters.archives import RW_FORMATS, _pack
from .formats import detect_format, kind_of, normalize

_TABLES = {"xlsx", "ods", "sqlite", "sql"}
_FRAMES = {"gif", "webp", "mp4", "webm", "mov", "mkv", "pptx"}
TARGETS = {"pdf", "cbz", *_TABLES, *_FRAMES, *RW_FORMATS}

Progress = Callable[[int, int, str], None]


@dataclass
class CombineReport:
    output: Path
    count: int
    elapsed_s: float
    size: int
    warnings: list[str] = field(default_factory=list)


def can_combine(inputs: list[Path], target_fmt: str) -> bool:
    fmt = normalize(target_fmt)
    if fmt in _FRAMES:
        return all(kind_of(detect_format(p)) in ("image", "raw") for p in inputs)
    return fmt in TARGETS


def _as(path: Path, fmt: str, folder: Path, index: int, warnings: list[str], cancel: Optional[threading.Event]) -> list[Path]:
    """`path` converted to `fmt` through the engine; the file itself when it already is."""
    if detect_format(path) == fmt:
        return [path]
    out = folder / f"{index:04d}" / f"{path.stem}.{fmt}"
    plan = engine.plan_conversion(path, out, dst_fmt=fmt, include_alternatives=False)
    if plan is None:
        raise InputProblem(f"{path.name} cannot be turned into {fmt}, so it cannot be combined.")
    report = engine.execute_plan(plan, record_history=False, cancel_event=cancel)
    if report.cancelled:
        raise InterruptedError("Cancelled.")
    if not report.success:
        raise RuntimeError(f"{path.name}: {report.error}")
    warnings += [f"{path.name}: {w}" for w in report.warnings]
    return report.outputs


def _pictures(files: list[Path]) -> Any:
    from PIL import ImageOps

    from .converters.images import open_image

    for f in files:
        with open_image(f) as img:
            yield ImageOps.exif_transpose(img).convert("RGBA")


def _join(inputs: list[Path], out: Path, fmt: str, tmp: Path, seconds: float, warnings: list[str], step: Progress,
          cancel: Optional[threading.Event]) -> None:
    total = len(inputs)
    if fmt in RW_FORMATS:
        names: dict[str, int] = {}
        entries = []
        for p in inputs:
            n = names[p.name.lower()] = names.get(p.name.lower(), 0) + 1
            entries.append((p, p.name if n == 1 else f"{p.stem}_{n}{p.suffix}"))
        _pack(entries, out, fmt)
    elif fmt == "pdf":
        from .doc_tools import merge_pdfs

        parts: list[Path] = []
        for i, p in enumerate(inputs):
            step(i, total, p.name)
            parts += _as(p, "pdf", tmp, i, warnings, cancel)
        merge_pdfs(parts, out)
    elif fmt in _TABLES:
        from .converters.tabular import READERS, WRITERS, Dataset

        tables: dict[str, Any] = {}
        for i, p in enumerate(inputs):
            step(i, total, p.name)
            src = detect_format(p)
            sources = [(p, src)] if src in READERS else [(f, "xlsx") for f in _as(p, "xlsx", tmp, i, warnings, cancel)]
            for f, kind in sources:
                found = READERS[kind](f, p.stem, {}).tables
                for name, df in found.items():
                    base = label = p.stem if len(found) == 1 else f"{p.stem} {name}"
                    n = 1
                    while label in tables:
                        n += 1
                        label = f"{base} {n}"
                    tables[label] = df
        WRITERS[fmt](Dataset(tables), out, {})
    elif fmt == "cbz":
        import zipfile

        with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as zf:
            n = 0
            for i, p in enumerate(inputs):
                step(i, total, p.name)
                for page in _as(p, "jpg", tmp, i, warnings, cancel) if p.suffix.lower() not in (".png", ".webp") else [p]:
                    n += 1
                    zf.write(page, f"{n:04d}{page.suffix.lower()}")
    else:
        pictures: list[Path] = []
        for i, p in enumerate(inputs):
            step(i, total, p.name)
            pictures += _as(p, "png", tmp, i, warnings, cancel) if kind_of(detect_format(p)) == "raw" else [p]
        if fmt == "pptx":
            from .converters.images import images_to_pptx

            images_to_pptx(_pictures(pictures), out)
        elif fmt in ("gif", "webp"):
            from PIL import ImageOps

            from .converters.images import save_image

            frames = list(_pictures(pictures))
            box = tuple(min(d, 1600) for d in frames[0].size)
            frames = [ImageOps.pad(f, box, color=(255, 255, 255, 0)) for f in frames]
            for f in frames:
                f.info["duration"] = round(seconds * 1000)
            save_image(frames[0], out, fmt, frames=frames[1:])
        else:
            from .converters.video import _slideshow

            _slideshow(_pictures(pictures), out, seconds)


def combine(inputs: list[Path], output: Path, *, seconds: Optional[float] = None, if_exists: str = "overwrite",
            on_progress: Optional[Progress] = None, cancel_event: Optional[threading.Event] = None) -> CombineReport:
    """Join `inputs` into `output`. Raises on failure; nothing is written unless everything worked."""
    fmt = engine.format_of(output)
    if not can_combine(inputs, fmt):
        only = " Only pictures can be combined into it." if fmt in _FRAMES else ""
        raise InputProblem(f"Several files cannot be combined into one {fmt}.{only}")
    if output.exists() and if_exists == "skip":
        return CombineReport(output, 0, 0.0, output.stat().st_size, ["The output already exists, so nothing was done."])
    if output.exists() and if_exists == "rename":
        output = engine._resolve_unique_path(output)
    if any(output.resolve() == p.resolve() for p in inputs):
        raise InputProblem("The output is also one of the inputs. Choose another name.")
    step = on_progress or (lambda *_: None)
    started = time.perf_counter()
    warnings: list[str] = []
    output.parent.mkdir(parents=True, exist_ok=True)
    default_seconds = 0.8 if fmt in ("gif", "webp") else 3.0
    with tempfile.TemporaryDirectory(prefix=".morph_tmp_", dir=output.parent, ignore_cleanup_errors=True) as tmp:
        staged = Path(tmp) / output.name
        with hop_context(on_warning=warnings.append, cancel_event=cancel_event):
            _join(inputs, staged, fmt, Path(tmp), seconds if seconds else default_seconds, warnings, step, cancel_event)
        kept = hist.backup_file(output) if output.exists() else None
        os.replace(staged, output)
    elapsed = time.perf_counter() - started
    hist.append_entry(hist.make_entry(
        f"{len(inputs)} files", "files", output, fmt, f"combine → {fmt}", "morph", True, elapsed, mode="combine",
        outputs=[output.absolute()], extra={"backups": {str(output.absolute()): str(kept)}} if kept else None))
    return CombineReport(output, len(inputs), elapsed, output.stat().st_size, list(dict.fromkeys(warnings)))
