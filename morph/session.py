"""
session.py — what the terminal app and the desktop app have in common.

A `Selection` is whatever the user picked: one file, a web address, a folder or
many files. It knows what it can become and which options that has. `run()`
converts it, whichever of the three ways applies: one file, each file on its
own, or all of them combined into one. No widgets in here.
"""

from __future__ import annotations

import glob
import re
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from . import converters  # noqa: F401
from . import batch as batch_mod
from . import combine as combine_mod
from . import deps, engine
from .cli_convert import _default_output, file_facts, is_url, named_by_title, suggested_targets
from .formats import describe, group_targets, output_suffix, recommended_targets
from .registry import ConverterSpec, OptionSpec, registry
from .ui_helpers import fmt_size, quality_label, tool_name, tools_used


@dataclass
class Target:
    fmt: str
    title: str
    files: int                      # how many of the selected files can become this
    missing: list[str]              # what has to be installed first


@dataclass
class Update:
    fraction: Optional[float]       # None: working, but the amount is unknown
    text: str


@dataclass
class Outcome:
    outputs: list[Path] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    commands: list[str] = field(default_factory=list)
    summary: str = ""
    elapsed: float = 0.0
    cancelled: bool = False

    @property
    def ok(self) -> bool:
        return bool(self.outputs) and not self.errors


def split_paths(text: str) -> list[str]:
    """Paths from a text box. Terminals and Explorer wrap dropped paths in quotes."""
    text = text.strip()
    if not text:
        return []
    quoted = re.findall(r'"([^"]+)"|\'([^\']+)\'', text)
    if quoted and re.fullmatch(r"""(\s*("[^"]+"|'[^']+')\s*[;,]?)+""", text):
        return [a or b for a, b in quoted]
    return [p.strip().strip("\"'") for p in re.split(r"[\n;]", text) if p.strip()]


class Selection:
    def __init__(self, names: list[str], *, recursive: bool = False) -> None:
        self.files: list[str] = []
        self.missing: list[str] = []
        for name in names:
            path = Path(name).expanduser()
            if is_url(name):
                self.files.append(name)
            elif path.is_file():
                self.files.append(str(path))
            elif path.is_dir():
                walk = path.rglob("*") if recursive else path.iterdir()
                self.files += [str(p) for p in sorted(walk) if p.is_file() and not p.name.startswith(".")]
            elif glob.has_magic(name) and (found := [f for f in sorted(glob.glob(str(path), recursive=True)) if Path(f).is_file()]):
                self.files += found
            else:
                self.missing.append(name)
        self.files = list(dict.fromkeys(self.files))
        self.formats = Counter(engine.format_of(f) for f in self.files)
        self._reach: Optional[dict[str, dict[str, list[ConverterSpec]]]] = None

    def __bool__(self) -> bool:
        return bool(self.files)

    @property
    def single(self) -> bool:
        return len(self.files) == 1

    @property
    def title(self) -> str:
        return (self.files[0] if is_url(self.files[0]) else Path(self.files[0]).name) if self.single else f"{len(self.files)} files"

    @property
    def subtitle(self) -> str:
        size = sum(Path(f).stat().st_size for f in self.files if not is_url(f) and Path(f).exists())
        if self.single:
            kind = describe(self.src)
            return kind if is_url(self.files[0]) else f"{kind}, {fmt_size(size)}"
        parts = [f"{n} {fmt or 'unknown'}" for fmt, n in self.formats.most_common(4)]
        return f"{', '.join(parts)}{', …' if len(self.formats) > 4 else ''} · {fmt_size(size)}"

    @property
    def src(self) -> str:
        return self.formats.most_common(1)[0][0]

    def details(self) -> str:
        """Dimensions, pages or length. Can take a moment, so call it off the UI thread."""
        if not self.single or is_url(self.files[0]):
            return ""
        facts = file_facts(Path(self.files[0]))
        return " · ".join(str(v) if k in ("dimensions", "length", "video", "problem") else f"{k}: {v}"
                          for k, v in facts.items() if k not in ("format", "type", "size", "title"))

    # ── what it can become ──

    def _reachable(self) -> dict[str, dict[str, list[ConverterSpec]]]:
        if self._reach is None:
            self._reach = {f: registry.reachable_targets(f, is_available=deps.edge_available) for f in self.formats}
        return self._reach

    def targets(self) -> list[tuple[str, list[Target]]]:
        """Groups of targets, the suggested ones first. Formats only few of the files can reach are left out."""
        found: dict[str, Target] = {}
        for src, paths in self._reachable().items():
            for fmt, path in paths.items():
                t = found.setdefault(fmt, Target(fmt, describe(fmt), 0, deps.missing_requirements(path)))
                t.files += self.formats[src]
        for fmt, n in self.formats.items():  # files already in the target format count as done
            if fmt in found:
                found[fmt].files += n
            elif not self.single and combine_mod.can_combine([Path(f) for f in self.files if not is_url(f)], fmt):
                found[fmt] = Target(fmt, describe(fmt), n, [])
        if self.single and registry.direct(self.src, self.src):
            found[self.src] = Target(self.src, f"{describe(self.src)} (compress or edit)", 1, [])
        useful = {f: t for f, t in found.items() if t.files * 2 >= len(self.files)}
        ready = {f for f, t in useful.items() if not t.missing}
        best = suggested_targets(self.files[0], self.src, ready) if self.single else recommended_targets(self.src, ready)
        groups = [("Suggested", [useful[f] for f in best])] if best else []
        for _kind, title, formats in group_targets(useful):
            groups.append((title, [useful[f] for f in sorted(formats, key=lambda f: bool(useful[f].missing))]))
        return groups

    def can_combine(self, fmt: str) -> bool:
        return len(self.files) > 1 and not any(map(is_url, self.files)) and combine_mod.can_combine([Path(f) for f in self.files], fmt)

    def routes(self, fmt: str) -> list[tuple[str, list[ConverterSpec]]]:
        """(label, route) for a single file, the automatic choice first."""
        if not self.single:
            return []
        plan = engine.plan_conversion(self.files[0], Path(f"x{output_suffix(fmt)}"), dst_fmt=fmt, reprocess=True)
        if plan is None:
            return []
        out = []
        for i, path in enumerate([plan.path, *plan.alternatives]):
            if not path:
                continue
            via = " → ".join([plan.src_fmt] + [s.dst for s in path]) if len(path) > 1 else ""
            special = next((s.intent for s in path if s.intent in ("ocr", "qr", "transcribe", "vectorize")), "")
            label = tools_used(path) + (f" ({special})" if special else "") + (f", {via}" if via else "")
            missing = deps.missing_requirements(path)
            out.append((("Automatic: " if i == 0 else "") + label + (f"  needs {', '.join(map(tool_name, missing))}" if missing else ""), path))
        return out

    def options(self, fmt: str, route: Optional[list[ConverterSpec]] = None) -> list[OptionSpec]:
        if route is not None:
            return registry.combined_options(route)
        specs: dict[str, OptionSpec] = {}
        for src, paths in self._reachable().items():
            path = paths.get(fmt) or ([registry.direct(src, src)] if src == fmt and registry.direct(src, src) else [])
            for opt in registry.combined_options([p for p in path if p]):
                specs.setdefault(opt.name, opt)
        return list(specs.values())

    def about(self, fmt: str, route: Optional[list[ConverterSpec]] = None) -> tuple[str, list[str]]:
        """(quality in words, things to know) for a target."""
        path = route or next((p[fmt] for p in self._reachable().values() if fmt in p), [])
        if not path:
            direct = registry.direct(self.src, fmt)
            path = [direct] if direct else []
        return quality_label(engine._worst_lossiness(path)), list(dict.fromkeys(c for s in path for c in s.caveats))

    def default_output(self, fmt: str, *, combine: bool = False) -> Path:
        """Suggested result: a file, or the folder when every file is converted on its own."""
        first = self.files[0]
        if self.single:
            return _default_output(first, fmt, Path.cwd() if is_url(first) else None).absolute()
        folder = Path(first).absolute().parent
        return folder / f"{folder.name or 'combined'}{output_suffix(fmt)}" if combine else folder


def run(sel: Selection, fmt: str, output: Path, *, route: Optional[list[ConverterSpec]] = None, options: Optional[dict[str, Any]] = None,
        combine: bool = False, if_exists: str = "overwrite", on_update: Callable[[Update], None] = lambda _u: None,
        cancel: Optional[threading.Event] = None) -> Outcome:
    """Convert a selection. Blocks, so call it from a worker thread. Errors end up in the outcome."""
    cancel = cancel or threading.Event()
    options = {k: v for k, v in (options or {}).items() if v is not None}
    started = time.perf_counter()
    try:
        if combine:
            outcome = _run_combine(sel, output, options, if_exists, on_update, cancel)
        elif sel.single:
            outcome = _run_single(sel.files[0], fmt, output, route, options, if_exists, on_update, cancel)
        else:
            outcome = _run_batch(sel, fmt, output, options, if_exists, on_update, cancel)
    except InterruptedError:
        outcome = Outcome(cancelled=True)
    except Exception as exc:
        outcome = Outcome(errors=[(sel.title, str(exc) or type(exc).__name__)])
    outcome.elapsed = time.perf_counter() - started
    outcome.cancelled = outcome.cancelled or cancel.is_set()
    return outcome


def _run_single(source: str, fmt: str, output: Path, route: Optional[list[ConverterSpec]], options: dict, if_exists: str,
                on_update: Callable[[Update], None], cancel: threading.Event) -> Outcome:
    plan = engine.plan_conversion(source, output, dst_fmt=fmt, route=route, reprocess=True, include_alternatives=False)
    if plan is None:
        raise ValueError(f"There is no useful way to turn this into {fmt}.")
    if plan.missing:
        raise ValueError(f"Install {', '.join(map(tool_name, plan.missing))} first (see the Tools tab).")

    if is_url(source) and output == _default_output(source, fmt, Path.cwd()).absolute():
        on_update(Update(None, "Looking at the link"))
        plan.output_path = output = named_by_title(source, output, plan.path)

    def on_event(ev: engine.EngineEvent) -> None:
        if ev.spec is None:
            return
        step = f"Step {ev.hop_index + 1} of {ev.hop_total}: " if ev.hop_total > 1 else ""
        if ev.kind == "hop_started":
            on_update(Update(None if not ev.spec.supports_progress else 0.0, f"{step}{ev.spec.src} → {ev.spec.dst} with {tool_name(ev.spec.backend)}"))
        elif ev.kind == "hop_progress":
            on_update(Update(ev.progress, f"{step}{ev.spec.src} → {ev.spec.dst}" + (f" at {ev.status}" if ev.status else "")))

    download: Optional[Path] = None
    try:
        if plan.is_remote_file:
            import tempfile
            import urllib.request

            on_update(Update(None, "Downloading"))
            with tempfile.NamedTemporaryFile(prefix="morph_dl_", suffix=f".{plan.src_fmt}", delete=False) as f:
                download = Path(f.name)
            urllib.request.urlretrieve(source, str(download))
            plan.input_path = download
        report = engine.execute_plan(plan, options, on_event=on_event, cancel_event=cancel, if_exists=if_exists, mode="ui")
    finally:
        if download:
            download.unlink(missing_ok=True)
    if not report.success:
        return Outcome(errors=[(Path(source).name, report.error or "Unknown error")], commands=report.commands, cancelled=report.cancelled)
    facts = [fmt_size(report.output_size)]
    if report.pages:
        facts.append(f"{report.pages} page{'s' * (report.pages != 1)}")
    if report.rows:
        facts.append(f"{report.rows:,} row{'s' * (report.rows != 1)}")
    if len(report.outputs) > 1:
        facts.append(f"{len(report.outputs)} files")
    return Outcome(outputs=report.outputs, warnings=report.warnings, commands=report.commands, summary=" · ".join(facts))


def _run_batch(sel: Selection, fmt: str, folder: Path, options: dict, if_exists: str, on_update: Callable[[Update], None],
               cancel: threading.Event) -> Outcome:
    from rich.console import Console

    # Files keep their place next to the source unless another folder was chosen.
    out_dir = None if folder == sel.default_output(fmt) and len({Path(f).parent for f in sel.files}) > 1 else folder
    jobs = batch_mod.collect_inputs(sel.files, fmt, out_dir=out_dir, reprocess=bool(options))
    done = threading.Event()

    def watch() -> None:
        while not done.wait(0.15):
            finished = sum(j.state not in (batch_mod.JobState.WAITING, batch_mod.JobState.RUNNING) for j in jobs)
            now = next((j.input_path.name for j in jobs if j.state == batch_mod.JobState.RUNNING), "")
            on_update(Update(finished / max(1, len(jobs)), f"{finished} of {len(jobs)}  {now}"))

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        result = batch_mod.run_batch(jobs, fmt, options, Console(quiet=True), quiet=True, if_exists=if_exists, mode="batch", cancel_event=cancel)
    finally:
        done.set()
        watcher.join(1)
    skipped = f", {result.skipped} skipped" if result.skipped else ""
    return Outcome(
        outputs=[p for j in jobs for p in j.outputs], errors=result.errors, warnings=list(dict.fromkeys(w for _, w in result.warnings)),
        summary=f"{result.converted} converted{skipped} · {fmt_size(sum(j.output_size for j in jobs))}")


def _run_combine(sel: Selection, output: Path, options: dict, if_exists: str, on_update: Callable[[Update], None],
                 cancel: threading.Event) -> Outcome:
    report = combine_mod.combine([Path(f) for f in sel.files], output, seconds=options.get("seconds"), if_exists=if_exists, cancel_event=cancel,
                                 on_progress=lambda i, n, name: on_update(Update(i / n, f"{i + 1} of {n}  {name}")))
    return Outcome(outputs=[report.output], warnings=report.warnings, summary=f"{report.count} files · {fmt_size(report.size)}")
