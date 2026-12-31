"""
context.py — thread- and async-safe execution context for active hops.

Converters can call `record_command(argv)` or `record_warning(msg)` without
changing their `(input_path, output_path, **options)` signature or needing
CLI/UI references. The engine captures everything recorded during each hop
and surfaces it transparently to users (CLI --verbose/--json, TUI, GUI, logs).
"""

from __future__ import annotations

import contextlib
import contextvars
import shlex
import threading
from dataclasses import dataclass, field
from typing import Callable, Iterator, Optional, Sequence


class InputProblem(ValueError):
    """The input or an option is the problem, so trying another converter cannot help."""


@dataclass
class HopContext:
    commands: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    on_command: Optional[Callable[[str], None]] = None
    on_warning: Optional[Callable[[str], None]] = None
    cancel_event: Optional[threading.Event] = None


_current_ctx: contextvars.ContextVar[Optional[HopContext]] = contextvars.ContextVar(
    "morph_hop_context", default=None
)


def format_command(cmd: Sequence[str] | str) -> str:
    """Format an argv list cleanly for display/logging."""
    if isinstance(cmd, str):
        return cmd
    parts: list[str] = []
    for p in cmd:
        s = str(p)
        if not s or any(ch.isspace() for ch in s) or any(ch in s for ch in ('"', "'")):
            try:
                parts.append(shlex.quote(s))
            except Exception:
                parts.append(f'"{s}"')
        else:
            parts.append(s)
    return " ".join(parts)


@contextlib.contextmanager
def hop_context(
    *,
    on_command: Optional[Callable[[str], None]] = None,
    on_warning: Optional[Callable[[str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> Iterator[HopContext]:
    """Activate a fresh HopContext for the duration of a converter call."""
    ctx = HopContext(on_command=on_command, on_warning=on_warning, cancel_event=cancel_event)
    token = _current_ctx.set(ctx)
    try:
        yield ctx
    finally:
        _current_ctx.reset(token)


def get_context() -> Optional[HopContext]:
    return _current_ctx.get()


def is_cancelled() -> bool:
    """True when the user asked to stop the running conversion."""
    ctx = _current_ctx.get()
    return bool(ctx and ctx.cancel_event and ctx.cancel_event.is_set())


def record_command(cmd: Sequence[str] | str) -> None:
    """Record an external command executed by the current converter."""
    ctx = _current_ctx.get()
    if ctx is None:
        return
    formatted = format_command(cmd)
    ctx.commands.append(formatted)
    if ctx.on_command is not None:
        ctx.on_command(formatted)


def record_warning(message: str) -> None:
    """Record a non-fatal transparency warning during the current hop."""
    ctx = _current_ctx.get()
    if ctx is None:
        return
    msg = str(message).strip()
    if not msg:
        return
    if msg not in ctx.warnings:
        ctx.warnings.append(msg)
    if ctx.on_warning is not None:
        ctx.on_warning(msg)
