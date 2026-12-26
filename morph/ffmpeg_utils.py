"""
ffmpeg_utils.py — shared ffmpeg execution with live progress & command logging.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable, Optional

from .context import record_command

ProgressCallback = Callable[[float, str], None]


def parse_duration_arg(val: Optional[str]) -> Optional[float]:
    """Parse ffmpeg duration/timestamp ('10', '10.5', 'MM:SS', 'HH:MM:SS') into seconds."""
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    try:
        if ":" not in s:
            return float(s)
        parts = [float(p) for p in s.split(":")]
        if len(parts) == 2:
            return parts[0] * 60 + parts[1]
        if len(parts) == 3:
            return parts[0] * 3600 + parts[1] * 60 + parts[2]
    except ValueError:
        return None
    return None


def probe_duration(path: Path) -> Optional[float]:
    """Total duration in seconds, via ffprobe. None if unavailable."""
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=15, errors="replace",
        )
        return float(result.stdout.strip())
    except Exception:
        return None


def run_ffmpeg(
    cmd: list[str],
    *,
    input_path: Optional[Path] = None,
    target_duration: Optional[float] = None,
    progress: Optional[ProgressCallback] = None,
) -> None:
    """Run an ffmpeg command with transparent command logging and optional progress."""
    record_command(cmd)

    if progress is None:
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if result.returncode != 0:
            tail = "\n".join(result.stderr.strip().splitlines()[-8:])
            raise RuntimeError(f"ffmpeg failed:\n{tail}")
        return

    total = target_duration if (target_duration and target_duration > 0) else (
        probe_duration(input_path) if input_path else None
    )
    live_cmd = [cmd[0], "-progress", "pipe:1", "-nostats", *cmd[1:]]

    proc = subprocess.Popen(
        live_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
    )
    speed = ""
    assert proc.stdout is not None
    try:
        for line in proc.stdout:
            line = line.strip()
            if not line or "=" not in line:
                continue
            key, _, value = line.partition("=")
            if key == "speed":
                speed = value.strip()
            elif key == "out_time_ms" and total:
                try:
                    seconds = int(value) / 1_000_000
                    frac = max(0.0, min(seconds / total, 1.0))
                    progress(frac, speed)
                except ValueError:
                    pass
            elif key == "progress" and value == "end":
                progress(1.0, speed)
    finally:
        stderr_output = proc.stderr.read() if proc.stderr else ""
        proc.wait()

    if proc.returncode != 0:
        tail = "\n".join(stderr_output.strip().splitlines()[-8:])
        raise RuntimeError(f"ffmpeg failed:\n{tail}")
