"""
proc.py — one place that runs external programs.

Every converter that shells out uses `run_tool()`, so all of them get the same
behaviour: the command is logged for --verbose, a tool that is installed but
not on PATH is still found, Cancel kills the process instead of waiting for it,
and failures carry the useful tail of the tool's own error message.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, Optional, Sequence

from .context import is_cancelled, record_command

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
WORKER_FLAG = "__morph_worker__"


class ToolError(RuntimeError):
    """An external tool failed or timed out."""


class Cancelled(InterruptedError):
    """The user cancelled while a tool was running."""


def error_tail(text: str, lines: int = 6) -> str:
    kept = [ln.rstrip() for ln in (text or "").splitlines() if ln.strip()]
    return "\n".join(kept[-lines:])


def _kill(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        # Also stops children, e.g. the LaTeX engine pandoc started.
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, creationflags=_NO_WINDOW)
    else:
        proc.kill()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


def run_tool(
    cmd: Sequence[str],
    *,
    name: Optional[str] = None,
    timeout: float = 900,
    stdin: Optional[str] = None,
    cwd: Optional[Path] = None,
    env: Optional[dict[str, str]] = None,
    check: bool = True,
    log: bool = True,
    on_line: Optional[Callable[[str], None]] = None,
) -> subprocess.CompletedProcess:
    """Run a program to completion, streaming stdout lines to `on_line` if given."""
    from . import deps

    argv = [str(c) for c in cmd]
    label = name or Path(argv[0]).stem
    if log:
        record_command(argv)
    argv[0] = deps.find_binary(argv[0]) or argv[0]

    # Output goes to files, not pipes, so a chatty tool can never deadlock us.
    with tempfile.TemporaryFile() as out_f, tempfile.TemporaryFile() as err_f, tempfile.TemporaryFile() as in_f:
        if stdin is not None:
            in_f.write(stdin.encode("utf-8"))
            in_f.seek(0)
        try:
            proc = subprocess.Popen(
                argv,
                stdin=in_f if stdin is not None else subprocess.DEVNULL,
                stdout=subprocess.PIPE if on_line else out_f,
                stderr=err_f,
                cwd=str(cwd) if cwd else None,
                env=env,
                creationflags=_NO_WINDOW,
            )
        except FileNotFoundError as exc:
            raise ToolError(f"{label} is not installed or could not be found.") from exc

        deadline = time.monotonic() + timeout
        try:
            if on_line and proc.stdout is not None:
                for raw in proc.stdout:
                    on_line(raw.decode("utf-8", errors="replace").rstrip("\r\n"))
                    if is_cancelled():
                        raise Cancelled("Conversion cancelled.")
            while True:
                try:
                    proc.wait(timeout=0.1)
                    break
                except subprocess.TimeoutExpired:
                    if is_cancelled():
                        raise Cancelled("Conversion cancelled.")
                    if time.monotonic() > deadline:
                        raise ToolError(f"{label} did not finish within {int(timeout)}s.")
        except BaseException:
            _kill(proc)
            raise

        out_f.seek(0)
        err_f.seek(0)
        stdout = out_f.read().decode("utf-8", errors="replace")
        stderr = err_f.read().decode("utf-8", errors="replace")

    if check and proc.returncode != 0:
        raise ToolError(f"{label} failed: {error_tail(stderr) or error_tail(stdout) or f'exit code {proc.returncode}'}")
    return subprocess.CompletedProcess(argv, proc.returncode, stdout, stderr)


def run_worker(task: str, payload: dict, *, timeout: float = 900) -> dict:
    """Run a function from morph.workers in a separate process.

    Used for native libraries that can crash or print to the console. In the
    standalone binary `sys.executable` is morph itself rather than Python, so
    the worker is started through a hidden flag instead of `-m`.
    """
    base = [sys.executable, WORKER_FLAG] if getattr(sys, "frozen", False) else [sys.executable, "-m", "morph.workers"]
    shown = [str(v) for k, v in payload.items() if k in ("input", "output")]
    record_command([task, *shown])

    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    if not getattr(sys, "frozen", False):
        root = str(Path(__file__).resolve().parent.parent)
        env["PYTHONPATH"] = os.pathsep.join(p for p in (root, env.get("PYTHONPATH")) if p)
    with tempfile.TemporaryDirectory(prefix="morph_worker_") as tmp:
        result_file = Path(tmp) / "result.json"
        run_tool([*base, task, str(result_file)], name=task, timeout=timeout,
                 stdin=json.dumps(payload, default=str), cwd=Path(tmp), env=env, log=False)
        return json.loads(result_file.read_text(encoding="utf-8")) if result_file.exists() else {}
