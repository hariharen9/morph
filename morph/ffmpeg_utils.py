"""
ffmpeg_utils.py — running ffmpeg with progress, and asking ffprobe about files.
"""

from __future__ import annotations

import functools
import json
import os
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

from .context import InputProblem
from .proc import ToolError, error_tail, run_tool

ProgressCallback = Callable[[float, str], None]


def parse_duration_arg(val: Any) -> Optional[float]:
    """Parse ffmpeg duration/timestamp ('10', '10.5', 'MM:SS', 'HH:MM:SS') into seconds."""
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    try:
        seconds = 0.0
        for part in s.split(":"):
            seconds = seconds * 60 + float(part)
        return seconds if s.count(":") <= 2 else None
    except ValueError:
        return None


@functools.lru_cache(maxsize=64)
def _probe_cached(path: str, _mtime: float, _size: int) -> dict:
    result = run_tool(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
                      timeout=30, check=False, log=False)
    try:
        return json.loads(result.stdout or "{}")
    except json.JSONDecodeError:
        return {}


def probe(path: Path) -> dict:
    """ffprobe's description of a media file; {} when it cannot be read or ffprobe is missing."""
    try:
        st = os.stat(path)
        return _probe_cached(str(path), st.st_mtime, st.st_size)
    except (OSError, ToolError):
        return {}


def streams(path: Path, kind: str) -> list[dict]:
    """The file's 'video', 'audio' or 'subtitle' streams. Cover art does not count as video."""
    return [s for s in probe(path).get("streams", [])
            if s.get("codec_type") == kind and not (s.get("disposition") or {}).get("attached_pic")]


def probe_duration(path: Path) -> Optional[float]:
    """Total duration in seconds. None if unavailable."""
    try:
        return float(probe(path)["format"]["duration"])
    except (KeyError, TypeError, ValueError):
        return None


_BAD_INPUT = ("invalid data found when processing input", "moov atom not found", "could not find codec parameters",
              "error opening input")


def run_ffmpeg(
    cmd: Sequence[str],
    *,
    input_path: Optional[Path] = None,
    target_duration: Optional[float] = None,
    progress: Optional[ProgressCallback] = None,
) -> None:
    """Run an ffmpeg command. Cancelling the conversion stops ffmpeg immediately."""
    cmd = list(cmd)
    on_line = None
    if progress is not None:
        total = target_duration if (target_duration and target_duration > 0) else (probe_duration(input_path) if input_path else None)
        speed = ""

        def on_line(line: str) -> None:
            nonlocal speed
            key, _, value = line.strip().partition("=")
            if key == "speed":
                speed = value.strip()
            elif key == "out_time_us" and total and value.lstrip("-").isdigit():
                progress(max(0.0, min(int(value) / 1_000_000 / total, 1.0)), speed)
            elif key == "progress" and value == "end":
                progress(1.0, speed)

        cmd = [cmd[0], "-progress", "pipe:1", "-nostats", *cmd[1:]]

    result = run_tool(cmd, name="ffmpeg", timeout=24 * 3600, check=False, on_line=on_line)
    if result.returncode != 0:
        message = error_tail(result.stderr, 5)
        if any(b in message.lower() for b in _BAD_INPUT) and input_path is not None and not streams(input_path, "audio") \
                and not streams(input_path, "video"):
            raise InputProblem(f"This file is damaged or has no audio or video in it.\n{error_tail(result.stderr, 1)}")
        raise ToolError(f"ffmpeg failed:\n{message}")
