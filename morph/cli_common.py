"""cli_common.py — console, messages and argument parsing shared by the CLI commands."""

from __future__ import annotations

import argparse
import difflib
import functools
import json
import sys
from typing import Any, NoReturn, Optional

import typer
from rich.console import Console
from rich.theme import Theme

from .registry import OptionSpec, registry

THEME = Theme({
    "info": "cyan", "success": "bold green", "warning": "yellow", "error": "bold red", "muted": "dim", "accent": "bold cyan",
})
console = Console(theme=THEME, highlight=False)
err_console = Console(stderr=True, theme=THEME, highlight=False)


def emit_json(data: Any) -> None:
    """Write raw, unwrapped JSON to stdout without Rich markup or line wrapping."""
    typer.echo(json.dumps(data, indent=2, ensure_ascii=False))


def fail(message: str, *, hint: str = "", json_out: bool = False, code: int = 1) -> NoReturn:
    if json_out:
        emit_json({"success": False, "error": message})
    else:
        from rich.markup import escape

        err_console.print(f"[error]✗[/error] {escape(message)}")
        if hint:
            err_console.print(f"  [muted]{hint}[/muted]")
    raise typer.Exit(code)


def interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def fmt_bytes(n: int) -> str:
    val = float(max(0, n))
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024:
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024
    return f"{val:.1f} TB"


# ── converter options ────────────────────────────────────────────────────────

class OptionError(ValueError):
    pass


@functools.lru_cache(maxsize=None)
def _flag_table() -> dict[str, bool]:
    """Every converter flag -> whether it takes a value."""
    return {flag: opt.action is None for spec in registry.all_specs() for opt in spec.options for flag in opt.flags}


def split_tokens(tokens: list[str]) -> tuple[list[str], list[str]]:
    """Separate files from converter options, in whatever order they were typed.

    `a.mp4 --crf 28 b.webm` -> (['a.mp4', 'b.webm'], ['--crf', '28']).
    """
    flags = _flag_table()
    names: list[str] = []
    options: list[str] = []
    it = iter(tokens)
    for token in it:
        if token == "--":
            names += list(it)
        elif not token.startswith("-") or token == "-":
            names.append(token)
        else:
            flag, eq, _ = token.partition("=")
            if flag in ("--help", "-h"):
                options.append("--help")
                continue
            if flag not in flags:
                close = difflib.get_close_matches(flag, [f for f in flags if f.startswith("--")], n=1, cutoff=0.6)
                raise OptionError(f"Unknown option {flag}." + (f" Did you mean {close[0]}?" if close else ""))
            options.append(token)
            if flags[flag] and not eq:
                value = next(it, None)
                if value is None:
                    raise OptionError(f"{flag} needs a value.")
                options.append(value)
    return names, options


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise OptionError(message[:1].upper() + message[1:])


def parse_options(tokens: list[str], specs: list[OptionSpec]) -> tuple[dict[str, Any], list[str]]:
    """Read option tokens against a route's options. Returns (values, flags the route does not know)."""
    parser = _Parser(add_help=False, allow_abbrev=False)
    seen: set[str] = set()
    for opt in specs:
        flags = [f for f in opt.flags if f not in seen]
        if not flags:
            continue
        seen.update(flags)
        kwargs: dict[str, Any] = {"dest": opt.name, "default": argparse.SUPPRESS}
        if opt.action:
            kwargs["action"] = opt.action
        else:
            kwargs["type"] = opt.type
            if opt.choices:
                kwargs["choices"] = list(opt.choices)
        parser.add_argument(*flags, **kwargs)

    mine: list[str] = []
    other: list[str] = []
    it = iter(t for t in tokens if t != "--help")
    for token in it:
        flag, eq, value = token.partition("=")
        takes_value = _flag_table().get(flag, False)
        if takes_value and not eq:
            value = next(it)
        if flag in seen:
            # '--shift=-2' keeps argparse from reading -2 as another option.
            mine += [f"{flag}={value}"] if takes_value and flag.startswith("--") else [flag + value] if takes_value else [flag]
        else:
            other.append(flag)
    return dict(vars(parser.parse_args(mine))), other


def flags_of(tokens: list[str]) -> set[str]:
    """Just the flags in an option token list, without their values."""
    out: set[str] = set()
    it = iter(tokens)
    for token in it:
        flag, eq, _ = token.partition("=")
        out.add(flag)
        if _flag_table().get(flag) and not eq:
            next(it, None)
    out.discard("--help")
    return out


def first(*values: Optional[Any]) -> Any:
    return next((v for v in values if v is not None), None)
