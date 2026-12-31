"""
converters/subtitles.py — subtitle files, via pysubs2.

Timing and styling survive wherever the target can hold them. Subtitles can
also become a plain transcript or a table of lines with their times.
MicroDVD (.sub) counts frames instead of time, so it needs the video's --fps.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from ..context import InputProblem, record_warning
from ..registry import ConversionResult, OptionSpec, register

# format id -> pysubs2 format name
FORMATS: dict[str, str] = {"srt": "srt", "vtt": "vtt", "ass": "ass", "ssa": "ssa", "sub": "microdvd", "sami": "sami"}

_ENCODING = OptionSpec("encoding", ("--encoding",), "Text encoding of the input. Detected automatically if omitted.")
_SHIFT = OptionSpec("shift", ("--shift",), "Move every line by this many seconds, e.g. 1.5 or -2.", type=float)
_FPS = OptionSpec("fps", ("--fps",), "Frame rate of the video, for .sub files. Default: 23.976.", type=float)
OPTIONS = [_FPS, _ENCODING, _SHIFT]


def _load(path: Path, src: str, encoding: Optional[str], fps: Optional[float]) -> Any:
    import pysubs2

    from .tabular import read_text

    text = read_text(path, encoding)
    try:
        try:
            subs = pysubs2.SSAFile.from_string(text, fps=fps)
        except pysubs2.exceptions.UnknownFPSError:
            record_warning("The .sub file does not say its frame rate; 23.976 was assumed. Set it with --fps.")
            subs = pysubs2.SSAFile.from_string(text, format_="microdvd", fps=23.976)
        except pysubs2.exceptions.Pysubs2Error:
            subs = pysubs2.SSAFile.from_string(text, format_=FORMATS[src], fps=fps or 23.976)
    except Exception as exc:
        raise InputProblem(f"These subtitles could not be read: {exc}") from exc
    if not len(subs):
        raise InputProblem("There are no subtitle lines in this file.")
    return subs


def _sub_convert(input_path: Path, output_path: Path, *, src: str, dst: str, fps: Optional[float] = None,
                 encoding: Optional[str] = None, shift: Optional[float] = None, **_: Any) -> ConversionResult:
    subs = _load(input_path, src, encoding, fps)
    if shift:
        subs.shift(s=shift)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    kw = {"fps": fps or subs.fps or 23.976} if dst == "sub" else {}
    subs.save(str(output_path), format_=FORMATS[dst], encoding="utf-8", **kw)
    return ConversionResult(output=output_path, extra={"events": len(subs)})


def _sub_to_txt(input_path: Path, output_path: Path, *, src: str, encoding: Optional[str] = None, **_: Any) -> ConversionResult:
    """A readable transcript: sentences are rejoined, and a pause starts a new paragraph."""
    subs = _load(input_path, src, encoding, None)
    text, last_end, last_line = "", 0, ""
    for e in subs:
        line = " ".join(e.plaintext.split())
        if not line or line == last_line:
            continue
        if text:
            text += "\n\n" if e.start - last_end > 2500 else "\n" if line.startswith(("-", "–")) else " "
        text += line
        last_end, last_line = e.end, line
    output_path.write_text(text + "\n", encoding="utf-8")
    return ConversionResult(output=output_path)


def _sub_to_table(input_path: Path, output_path: Path, *, src: str, dst: str, encoding: Optional[str] = None, **_: Any) -> ConversionResult:
    import pandas as pd

    from .tabular import WRITERS, Dataset

    subs = _load(input_path, src, encoding, None)
    df = pd.DataFrame([{"start": round(e.start / 1000, 3), "end": round(e.end / 1000, 3), "text": e.plaintext} for e in subs])
    outputs = WRITERS[dst](Dataset({input_path.stem: df}), output_path, {})
    return ConversionResult(output=outputs[0], outputs=outputs, rows=len(df))


for _src in FORMATS:
    for _dst in FORMATS:
        register(
            _src, _dst, backend="pysubs2", family="subtitle", options=OPTIONS,
            description=f"{_src} → {_dst}" + (" (shift timing, fix encoding)" if _src == _dst else ""),
            lossiness="metadata_loss" if _dst in ("srt", "sub", "vtt") else "lossless",
        )(lambda i, o, _s=_src, _d=_dst, **opts: _sub_convert(i, o, src=_s, dst=_d, **opts))
    register(_src, "txt", backend="pysubs2", family="subtitle", description=f"{_src} → txt (transcript without times)",
             lossiness="structural_loss", options=[_ENCODING])(lambda i, o, _s=_src, **opts: _sub_to_txt(i, o, src=_s, **opts))
    for _dst in ("csv", "json", "xlsx", "tsv"):
        register(_src, _dst, backend="pysubs2", family="subtitle", description=f"{_src} → {_dst} (one row per line)",
                 lossiness="metadata_loss", options=[_ENCODING], terminal=True)(
            lambda i, o, _s=_src, _d=_dst, **opts: _sub_to_table(i, o, src=_s, dst=_d, **opts))
