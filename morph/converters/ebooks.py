"""
converters/ebooks.py — Kindle and other ebook formats, via calibre.

Only calibre can write mobi and azw3. Reading them also works without it
through pdf.py, so a Kindle book can become a PDF or text on any machine.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..proc import run_tool
from ..registry import ConversionResult, register

_READS = ("epub", "mobi", "azw3", "fb2")
_WRITES = {"epub": 24, "mobi": 24, "azw3": 24, "fb2": 9, "pdf": 14, "docx": 9, "txt": 9}


def _ebook_convert(input_path: Path, output_path: Path, **_options: Any) -> ConversionResult:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    run_tool(["ebook-convert", str(input_path.resolve()), str(output_path.resolve())], name="calibre", timeout=900)
    return ConversionResult(output=output_path)


for _src in (*_READS, "docx", "html"):
    for _dst, _priority in _WRITES.items():
        if _dst == _src or (_src not in _READS and _dst not in ("mobi", "azw3")):
            continue
        register(
            _src, _dst, backend="calibre", requires_binary="ebook-convert", family="ebook", description=f"{_src} → {_dst} (calibre)",
            lossiness="structural_loss" if _dst == "txt" else "metadata_loss" if _dst in ("pdf", "docx") else "lossless", priority=_priority,
        )(_ebook_convert)
