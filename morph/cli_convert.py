"""
cli_convert.py — `morph <files> <target>`.

One entry point covers the common cases, so there is nothing to memorise:

  morph report.docx report.pdf       a named result
  morph report.docx pdf              just the format; the name follows the input
  morph *.heic jpg                   many files, converted in parallel
  morph a.pdf b.docx c.png all.pdf   many files combined into one
  morph report.docx                  shows what it can become and asks
"""

from __future__ import annotations

import glob
import os
import re
import sys
import tempfile
import threading
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import typer
from rich import box
from rich.markup import escape
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table

from . import config as cfg_mod
from . import deps, engine
from .cli_common import (OptionError, console, emit_json, err_console, fail, flags_of, fmt_bytes, interactive, parse_options, split_tokens)
from .formats import MEDIA_LINK_TARGETS, describe, group_targets, normalize, recommended_targets, suggest, with_format
from .context import InputProblem
from .registry import ConverterSpec, registry
from .ui_helpers import quality_label, tool_name, tools_used


@dataclass
class Settings:
    """The flags that belong to morph itself rather than to one converter."""
    out: Optional[Path] = None
    to: Optional[str] = None
    backend: Optional[str] = None
    intent: Optional[str] = None
    cross_domain: bool = True
    if_exists: str = "overwrite"
    yes: bool = False
    explain: bool = False
    verbose: bool = False
    verify: bool = False
    json: bool = False
    debug: bool = False
    quiet: bool = False
    open: bool = False
    workers: int = 4
    recursive: bool = False

    @property
    def silent(self) -> bool:
        return self.quiet or self.json


def is_url(text: str) -> bool:
    return text.lower().startswith(("http://", "https://"))


def _is_format(token: str) -> bool:
    """`pdf` or `.pdf` names a format; `out.pdf` or `docs/pdf` is a path."""
    bare = token[1:] if token.startswith(".") else token
    if any(c in token for c in "/\\") or Path(token).exists():
        return False
    fmt = normalize(bare)
    return ("." not in bare or fmt.startswith("tar.")) and fmt in registry.all_formats()


def _expand(names: list[str], recursive: bool, json_out: bool) -> list[str]:
    """Globs and folders -> files. Windows shells pass `*.png` through unexpanded."""
    files: list[str] = []
    for name in names:
        path = Path(name).expanduser()
        if is_url(name) or path.is_file():
            files.append(name if is_url(name) else str(path))
        elif path.is_dir():
            found = sorted(p for p in (path.rglob("*") if recursive else path.iterdir()) if p.is_file() and not p.name.startswith("."))
            if not found:
                fail(f"The folder {name} has no files in it.", hint="Add -r to include subfolders.", json_out=json_out)
            files += map(str, found)
        elif glob.has_magic(name):
            found_names = sorted(f for f in glob.glob(str(path), recursive=True) if os.path.isfile(f))
            if not found_names:
                fail(f"No files match {name}", json_out=json_out)
            files += found_names
        else:
            fail(f"File not found: {name}", hint=_not_found_hint(path), json_out=json_out)
    return list(dict.fromkeys(files))


def _not_found_hint(path: Path) -> str:
    import difflib

    from .cli import app

    commands = [c.name for c in (*app.registered_commands, *app.registered_groups) if c.name and c.name != "run"]
    if not path.suffix and (close := difflib.get_close_matches(str(path), commands, n=1)):
        return f"Did you mean the command [bold]morph {close[0]}[/bold]?"
    try:
        nearby = difflib.get_close_matches(path.name, os.listdir(path.parent), n=1, cutoff=0.6)
    except OSError:
        return f"The folder {path.parent} does not exist."
    return f"Did you mean {path.with_name(nearby[0])}?" if nearby else ""


def _name_for_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    last = Path(urllib.parse.unquote(parsed.path)).stem or parsed.netloc.removeprefix("www.")
    return re.sub(r"[^\w.\- ]+", "_", last).strip("_. ")[:80] or "page"


def suggested_targets(source: str, src: str, reachable: Any) -> list[str]:
    """The best few targets. A link to a video site is about the video, not the page."""
    from .converters.media_links import is_media_site

    if src == "url" and is_media_site(source):
        return [f for f in MEDIA_LINK_TARGETS if f in set(reachable)]
    return recommended_targets(src, reachable)


def named_by_title(source: str, output: Path, route: list[ConverterSpec]) -> Path:
    """`watch.mp4` says nothing, so a downloaded video gets its title as file name."""
    from .converters.media_links import title_for

    if not is_url(source) or not route or route[0].backend != "yt-dlp":
        return output
    ending = output.name[len(with_format(Path(_name_for_url(source)), "x").stem):] if output.name.startswith(_name_for_url(source)) else output.suffix
    return output.with_name(title_for(source) + ending)


def _default_output(source: str, fmt: str, out: Optional[Path]) -> Path:
    base = with_format(Path(_name_for_url(source) if is_url(source) else source), fmt)
    if out is not None and (out.is_dir() or not out.suffix):
        base = out / base.name
    elif out is not None:
        return out
    if not is_url(source) and base.absolute() == Path(source).absolute():
        base = base.with_name(f"{base.stem}_new{base.suffix}")  # jpg → jpg: never replace the original unasked
    return base


# ── showing things ───────────────────────────────────────────────────────────

def print_targets(source: str, src: str) -> dict[str, list[ConverterSpec]]:
    """What a file can become, most useful first. Returns the runnable targets in the order numbered."""
    reach = registry.reachable_targets(src, is_available=deps.edge_available)
    ready = {t: p for t, p in reach.items() if not deps.missing_requirements(p)}
    best = suggested_targets(source, src, ready)
    size = "" if is_url(source) or not Path(source).exists() else f", {fmt_bytes(Path(source).stat().st_size)}"
    console.print(f"\n[bold]{escape(Path(source).name if not is_url(source) else source)}[/bold]  [muted]{describe(src)}{size}[/muted]\n")
    grid = Table(box=None, show_header=False, pad_edge=False, padding=(0, 2, 0, 0))
    grid.add_column(style="muted", no_wrap=True)
    grid.add_column()
    if best:
        grid.add_row("Suggested", "   ".join(f"[accent]{i}[/accent] {t}" for i, t in enumerate(best, 1)))
        grid.add_row("", "")
    for _kind, title, formats in group_targets(ready):
        grid.add_row(title, " ".join(formats))
    console.print(grid)
    locked: dict[str, list[str]] = {}
    for t, p in reach.items():
        for need in deps.missing_requirements(p):
            locked.setdefault(need, []).append(t)
    for need, formats in locked.items():
        how = need if need.startswith("pip ") else f"morph deps install {need}"
        console.print(f"\n[muted]Also {', '.join(sorted(formats)[:8])} after:[/muted] {how}")
    return {t: ready[t] for t in [*best, *(t for t in ready if t not in best)]}


def _ask_target(source: str, src: str, settings: Settings) -> str:
    if settings.json or not interactive():
        if settings.json:
            reach = registry.reachable_targets(src, is_available=deps.edge_available)
            emit_json({"input": source, "format": src, "targets": sorted(reach)})
        elif print_targets(source, src):
            console.print("\n[muted]Add one of these after the file name, e.g.[/muted] morph "
                          f"{escape(source if is_url(source) else Path(source).name)} {next(iter(suggested_targets(source, src, registry.reachable_targets(src))), 'pdf')}")
        raise typer.Exit(0)
    targets = list(print_targets(source, src))
    if not targets:
        fail(f"morph cannot convert .{src} files.")
    console.print()
    while True:
        answer = typer.prompt("Convert to (name or number)", default=targets[0]).strip().lower()
        if answer.isdigit() and 1 <= int(answer) <= len(suggested_targets(source, src, targets)):
            return targets[int(answer) - 1]
        if normalize(answer) in targets:
            return normalize(answer)
        close = suggest(answer, targets)
        console.print(f"[warning]{escape(answer)} is not one of the choices.[/warning]" + (f" Did you mean {close[0]}?" if close else ""))


def print_plan(plan: engine.ConversionPlan) -> None:
    """--explain: the steps, what they cost, and the other ways to do it."""
    console.print(f"\n[bold]{plan.hop_str}[/bold]  [muted]{quality_label(plan.lossiness)}[/muted]\n")
    steps = Table(box=box.SIMPLE, pad_edge=False)
    for name in ("Step", "Done by", "Quality", "Needs"):
        steps.add_column(name)
    for s in plan.path:
        needs = s.requires_binary or (f"Python package {s.requires_module}" if s.requires_module else "nothing extra")
        steps.add_row(f"{s.src} → {s.dst}", s.backend + (f" ({s.intent})" if s.intent != "convert" else ""), quality_label(s.lossiness), needs)
    console.print(steps)
    for c in plan.caveats:
        console.print(f"[warning]![/warning] {c}")
    if plan.missing:
        console.print(f"[warning]Not ready: install {', '.join(plan.missing)} first.[/warning]")
    if plan.alternatives:
        console.print("\n[bold]Other ways[/bold]")
        others = Table(box=box.SIMPLE, pad_edge=False)
        for name in ("Route", "Quality", "Choose it with"):
            others.add_column(name)
        for alt in plan.alternatives:
            special = next((s for s in alt if s.intent not in ("convert", "extract")), None)
            pick = f"--intent {special.intent}" if special and special.intent not in {s.intent for s in plan.path} else f"--backend {alt[-1].backend}"
            ready = "" if not deps.missing_requirements(alt) else "  [muted](not installed)[/muted]"
            others.add_row(" → ".join([plan.src_fmt] + [s.dst for s in alt]) + ready, quality_label(engine._worst_lossiness(alt)), pick)
        console.print(others)


def print_route_help(plan: engine.ConversionPlan) -> None:
    print_plan(plan)
    if plan.combined_options:
        console.print(f"\n[bold]Options for {plan.src_fmt} → {plan.dst_fmt}[/bold]")
        table = Table(box=None, show_header=False, pad_edge=False, padding=(0, 2, 0, 0))
        table.add_column(style="cyan", no_wrap=True)
        table.add_column()
        for opt in plan.combined_options:
            set_in_config = opt.name in plan.default_options
            note = f" [muted]({plan.default_options[opt.name]} from ~/.morphrc)[/muted]" if set_in_config else ""
            table.add_row(", ".join(opt.flags), escape(opt.help) + note)
        console.print(table)
    else:
        console.print(f"\n[muted]{plan.src_fmt} → {plan.dst_fmt} has no options of its own.[/muted]")
    console.print("\n[muted]Options that work everywhere:[/muted] morph --help")


# ── running ──────────────────────────────────────────────────────────────────

def _route_for_flags(plan: engine.ConversionPlan, wanted: set[str]) -> Optional[list[ConverterSpec]]:
    """Asking for --toc should pick a converter that has --toc."""
    def supported(path: list[ConverterSpec]) -> set[str]:
        return {f for opt in registry.combined_options(path) for f in opt.flags}

    if wanted <= supported(plan.path):
        return None
    for alt in plan.alternatives:
        auto = all(s.auto for s in alt) and {s.intent for s in alt} <= {s.intent for s in plan.path} | {"convert"}
        if auto and wanted <= supported(alt) and not deps.missing_requirements(alt):
            return alt
    return None


def _ensure_ready(plan: engine.ConversionPlan, settings: Settings) -> None:
    if not plan.missing:
        return
    packages = [m for m in plan.missing if m.startswith("pip ")]
    if packages:
        fail(f"{plan.src_fmt} → {plan.dst_fmt} needs an extra Python package.", hint=f"Install it with: {packages[0]}", json_out=settings.json)
    if settings.json and not settings.yes:
        fail(f"Required tool not installed: {', '.join(plan.missing)}", json_out=True)
    if not deps.ensure_all(plan.missing, err_console, assume_yes=settings.yes):
        fail(f"{plan.src_fmt} → {plan.dst_fmt} needs {', '.join(plan.missing)}.", json_out=settings.json)


def _download(url: str, src: str, settings: Settings) -> Path:
    # delete=False: Windows cannot reopen a NamedTemporaryFile that is still open.
    with tempfile.NamedTemporaryFile(prefix="morph_dl_", suffix="." + src, delete=False) as f:
        local = Path(f.name)
    try:
        if settings.silent:
            urllib.request.urlretrieve(url, str(local))
        else:
            with err_console.status("Downloading…"):
                urllib.request.urlretrieve(url, str(local))
    except Exception as exc:
        local.unlink(missing_ok=True)
        fail(f"Download failed: {exc}", json_out=settings.json)
    return local


def _execute(plan: engine.ConversionPlan, options: dict[str, Any], settings: Settings, raw_cfg: dict) -> engine.ExecutionReport:
    """Run on a worker thread so Ctrl+C stops the running tool at once."""
    cancel = threading.Event()
    done: dict[str, Any] = {}
    progress: Optional[Progress] = None
    task: Any = None
    if not settings.silent and not settings.verbose and err_console.is_terminal:
        progress = Progress(SpinnerColumn(style="cyan"), TextColumn("{task.description}"), BarColumn(bar_width=26),
                            TextColumn("[muted]{task.fields[status]}[/muted]"), TimeElapsedColumn(), console=err_console, transient=True)
        task = progress.add_task(plan.hop_str, total=None, status="")

    def on_event(ev: engine.EngineEvent) -> None:
        if settings.verbose and not settings.json:
            if ev.kind == "hop_command":
                err_console.print(f"[muted]$ {escape(ev.message)}[/muted]")
            elif ev.kind == "hop_warning":
                err_console.print(f"[warning]! {escape(ev.message)}[/warning]")
        if progress is None:
            return
        if ev.kind == "hop_started" and ev.spec is not None:
            step = f"  [muted]step {ev.hop_index + 1} of {ev.hop_total}[/muted]" if ev.hop_total > 1 else ""
            progress.update(task, description=f"{ev.spec.src} → {ev.spec.dst}{step}", total=None, completed=0, status=tool_name(ev.spec.backend))
        elif ev.kind == "hop_progress" and ev.progress is not None:
            progress.update(task, total=100, completed=ev.progress * 100, status=ev.status)

    def work() -> None:
        try:
            done["report"] = engine.execute_plan(plan, options, on_event=on_event, cancel_event=cancel, if_exists=settings.if_exists,
                                                 verify=settings.verify, raw_config=raw_cfg)
        except BaseException as exc:  # noqa: BLE001 — re-raised on the main thread
            done["error"] = exc

    thread = threading.Thread(target=work, daemon=True)
    try:
        if progress:
            progress.start()
        thread.start()
        while thread.is_alive():
            thread.join(0.1)
    except KeyboardInterrupt:
        cancel.set()
        thread.join(10)
        if progress:
            progress.stop()
        fail("Cancelled. Nothing was written.", json_out=settings.json, code=130)
    finally:
        if progress:
            progress.stop()
    if "error" in done:
        raise done["error"]
    return done["report"]


def _print_result(report: engine.ExecutionReport, settings: Settings, replaced: bool) -> None:
    plan = report.plan
    if report.skipped:
        console.print(f"[warning]–[/warning] {escape(report.warnings[0] if report.warnings else 'Nothing to do.')}")
        return
    facts = [fmt_bytes(report.output_size)]
    if report.input_size and plan.src_fmt == plan.dst_fmt:
        facts = [f"{fmt_bytes(report.input_size)} → {fmt_bytes(report.output_size)}"]
    if report.pages:
        facts.append(f"{report.pages} page{'s' * (report.pages != 1)}")
    if report.rows:
        facts.append(f"{report.rows:,} row{'s' * (report.rows != 1)}")
    facts.append(f"{report.elapsed_s:.1f}s")
    if plan.path:
        facts.append(f"via {tools_used(plan.path)}")
    outputs = report.outputs
    console.print(f"[success]✓[/success] [bold]{escape(str(outputs[0]))}[/bold]" + (f" and {len(outputs) - 1} more" if len(outputs) > 1 else "")
                  + f"  [muted]{' · '.join(facts)}[/muted]")
    if report.sha256:
        console.print(f"  [muted]sha256 {report.sha256}[/muted]")
    for w in report.warnings:
        console.print(f"  [warning]![/warning] {escape(w)}")
    if replaced:
        console.print("  [muted]Replaced the existing file. [/muted]morph undo[muted] brings it back.[/muted]")
    tips = [b for b in plan.better_with if b in deps.UNLOCKS]
    if tips:
        console.print(f"  [muted]Installing {tool_name(tips[0])} would give a better result:[/muted] morph deps install {tips[0]}")


def open_path(path: Path) -> None:
    """Open a file or folder with the system's default app."""
    import subprocess

    if os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def convert_one(source: str, output: Path, fmt: str, option_tokens: list[str], settings: Settings, raw_cfg: dict, *, auto_name: bool = False) -> None:
    src = engine.format_of(source)
    constraints = {"backend": settings.backend, "intent": settings.intent, "allow_cross_domain": settings.cross_domain, "raw_config": raw_cfg}
    wanted = flags_of(option_tokens)
    plan = engine.plan_conversion(source, output, src_fmt=src, dst_fmt=fmt, reprocess=bool(wanted), **constraints)
    if plan is None:
        reach = registry.reachable_targets(src)
        if settings.backend or settings.intent:
            asked = " and ".join(f"--{k} {v}" for k, v in (("backend", settings.backend), ("intent", settings.intent)) if v)
            message, hint = f"No route from {src} to {fmt} with {asked}.", "Add --explain without it to see the available routes."
        elif not reach:
            message, hint = f"morph does not know the format .{src or '(none)'}", "Supported formats: morph formats"
        elif fmt not in registry.all_formats():
            close = suggest(fmt, reach)
            message, hint = f"Unknown target format: {fmt}", f"Did you mean {close[0]}?" if close else "See: morph formats"
        else:
            best = ", ".join(recommended_targets(src, reach)) or ", ".join(sorted(reach)[:8])
            message, hint = f"{describe(src)} cannot be converted to {fmt} in a useful way.", f"It can become: {best}. Full list: morph formats {src}"
        fail(message, hint=hint, json_out=settings.json)

    if wanted and not (settings.backend or settings.intent) and (route := _route_for_flags(plan, wanted)):
        plan = engine.plan_conversion(source, output, src_fmt=src, dst_fmt=fmt, route=route, raw_config=raw_cfg)
        assert plan is not None
    if "--help" in option_tokens:
        print_route_help(plan)
        raise typer.Exit(0)
    try:
        options, useless = parse_options(option_tokens, plan.combined_options)
    except OptionError as exc:
        fail(str(exc), hint=f"See: morph {escape(source)} {fmt} --help", json_out=settings.json)
    if useless and not settings.json:
        err_console.print(f"[warning]![/warning] {', '.join(useless)} has no effect on {src} → {fmt}.")

    if settings.explain:
        emit_json({"dry_run": True, "plan": plan.to_dict()}) if settings.json else print_plan(plan)
        return
    if not is_url(source) and not Path(source).exists():
        fail(f"File not found: {source}", json_out=settings.json)
    _ensure_ready(plan, settings)

    if auto_name and is_url(source):
        try:
            if settings.silent:
                output = named_by_title(source, output, plan.path)
            else:
                with err_console.status("Looking at the link…"):
                    output = named_by_title(source, output, plan.path)
        except InputProblem as exc:
            fail(str(exc), json_out=settings.json)
        plan.output_path = output
    replaced = output.exists()
    download: Optional[Path] = None
    if plan.is_remote_file:
        download = _download(source, src, settings)
        plan.input_path = download
    try:
        report = _execute(plan, options, settings, raw_cfg)
    finally:
        if download:
            download.unlink(missing_ok=True)

    if settings.json:
        emit_json(report.to_dict())
        raise typer.Exit(0 if report.success else 1)
    if not report.success:
        step = f" ({report.failed_step})" if report.failed_step and len(plan.path) > 1 else ""
        err_console.print(f"[error]✗[/error] Could not convert {escape(source if is_url(source) else Path(source).name)} to {fmt}{step}.")
        err_console.print(f"  {escape(report.error or 'Unknown error')}")
        if settings.debug:
            for c in report.commands:
                err_console.print(f"  [muted]$ {escape(c)}[/muted]")
        raise typer.Exit(1)
    if not settings.quiet:
        _print_result(report, settings, replaced and report.output == output and report.output != Path(source))
    if settings.open and report.output:
        open_path(report.output)


def combine_files(files: list[str], output: Path, option_tokens: list[str], settings: Settings) -> None:
    from .combine import combine
    from .converters.video import _SECONDS

    options, _ = parse_options(option_tokens, [_SECONDS])
    fmt = engine.format_of(output)
    if settings.explain:
        if settings.json:
            emit_json({"dry_run": True, "combine": files, "output": str(output)})
        else:
            console.print(f"Would combine {len(files)} files into [bold]{escape(str(output))}[/bold]:")
            for f in files:
                console.print(f"  {escape(f)}")
        return
    cancel = threading.Event()
    try:
        with err_console.status(f"Combining {len(files)} files into {output.name}…") as status:
            report = combine([Path(f) for f in files], output, seconds=options.get("seconds"), if_exists=settings.if_exists, cancel_event=cancel,
                             on_progress=lambda i, n, name: status.update(f"{i + 1} of {n}  [muted]{escape(name)}[/muted]"))
    except KeyboardInterrupt:
        cancel.set()
        fail("Cancelled. Nothing was written.", json_out=settings.json, code=130)
    except Exception as exc:
        if settings.debug:
            raise
        fail(f"Could not combine into {fmt}: {exc}", json_out=settings.json)
    if settings.json:
        emit_json({"success": True, "outputs": [str(report.output)], "inputs": report.count, "elapsed_s": round(report.elapsed_s, 3),
                   "output_size": report.size, "warnings": report.warnings})
    elif not settings.quiet:
        console.print(f"[success]✓[/success] [bold]{escape(str(report.output))}[/bold]  "
                      f"[muted]{report.count} files · {fmt_bytes(report.size)} · {report.elapsed_s:.1f}s[/muted]")
        for w in report.warnings:
            console.print(f"  [warning]![/warning] {escape(w)}")
    if settings.open:
        open_path(report.output)


def convert_many(files: list[str], fmt: str, option_tokens: list[str], settings: Settings, raw_cfg: dict, **collect: Any) -> None:
    from .batch import collect_inputs, print_dry_run, run_batch, separate_outputs

    jobs = collect_inputs([f for f in files if not is_url(f)], fmt, out_dir=settings.out, backend=settings.backend, intent=settings.intent,
                          allow_cross_domain=settings.cross_domain, raw_config=raw_cfg, reprocess=bool(flags_of(option_tokens)),
                          recursive=settings.recursive, **collect)
    separate_outputs(jobs)
    specs = [opt for route in {tuple(j.conv_path) for j in jobs} for opt in registry.combined_options(list(route))]
    try:
        options, useless = parse_options(option_tokens, specs)
    except OptionError as exc:
        fail(str(exc), json_out=settings.json)
    if useless and not settings.json:
        err_console.print(f"[warning]![/warning] {', '.join(useless)} has no effect on these files.")
    if settings.explain:
        print_dry_run(jobs, fmt, json_out=settings.json)
        return
    result = run_batch(jobs, fmt, options, console, workers=settings.workers, quiet=settings.silent, assume_yes=settings.yes,
                       verify=settings.verify, if_exists=settings.if_exists)
    if settings.json:
        emit_json(result.to_dict())
    if settings.open and settings.out:
        open_path(settings.out)
    raise typer.Exit(0 if result.failed == 0 else 1)


def run(tokens: list[str], settings: Settings) -> None:
    """Work out what was asked for and do it."""
    raw_cfg, cfg_err = cfg_mod.load_raw_config()
    if cfg_err and not settings.json:
        err_console.print(f"[warning]! {escape(cfg_err)}[/warning]")
    try:
        names, option_tokens = split_tokens(tokens)
    except OptionError as exc:
        fail(str(exc), json_out=settings.json)
    if not names:
        fail("Which file should be converted?", hint="Example: morph report.docx pdf", json_out=settings.json)

    # `morph talk.mov to mp4` reads naturally, so the word in between is allowed.
    if len(names) > 2 and names[-2].lower() in ("to", "into", "as") and not Path(names[-2]).exists():
        del names[-2]

    target = settings.to
    if target is None and settings.out is not None and len(names) >= 1 and settings.out.suffix and not settings.out.is_dir():
        if not (len(names) > 1 and _is_format(names[-1])):
            target, settings.out = str(settings.out), None  # morph a.docx -o b.pdf
    if target is None and len(names) > 1:
        *names, target = names

    if target is not None and Path(target).is_dir():
        fail(f"{target} is a folder. Which format do you want?", hint=f"Example: morph {names[0]} pdf -o {target}", json_out=settings.json)
    # A lone source is checked last, so that `--explain` works for files that do not exist yet.
    if len(names) == 1 and not glob.has_magic(names[0]) and not Path(names[0]).is_dir():
        files = names
        if not settings.explain and "--help" not in option_tokens and not is_url(names[0]) and not Path(names[0]).expanduser().exists():
            _expand(names, settings.recursive, settings.json)
    else:
        files = _expand(names, settings.recursive, settings.json)

    if target is None:
        if len(files) > 1:
            fail("Which format do you want?", hint=f"Example: morph {names[0]} pdf", json_out=settings.json)
        target = _ask_target(files[0], engine.format_of(files[0]), settings)

    if _is_format(target):
        fmt = normalize(target)
        if len(files) > 1 or Path(names[0]).is_dir():
            convert_many(files, fmt, option_tokens, settings, raw_cfg)
        else:
            convert_one(files[0], _default_output(files[0], fmt, settings.out), fmt, option_tokens, settings, raw_cfg,
                        auto_name=settings.out is None or settings.out.is_dir() or not settings.out.suffix)
        return

    output = Path(target).expanduser()
    if settings.out is not None:
        output = settings.out / output.name
    fmt = engine.format_of(output)
    if not output.suffix:
        close = suggest(target, registry.reachable_targets(engine.format_of(files[0])) or registry.all_formats())
        fail(f"{target} is not a format morph knows.", hint=f"Did you mean {close[0]}?" if close else "See: morph formats", json_out=settings.json)
    if len(files) > 1:
        from .combine import can_combine

        paths = [Path(f) for f in files if not is_url(f) and Path(f).absolute() != output.absolute()]
        if not can_combine(paths, fmt):
            fail(f"{len(files)} files cannot be combined into one {fmt}.",
                 hint=f"To convert each file on its own, give only the format: morph … {fmt}", json_out=settings.json)
        combine_files([str(p) for p in paths], output, option_tokens, settings)
        return
    convert_one(files[0], output, fmt, option_tokens, settings, raw_cfg)


# ── info ─────────────────────────────────────────────────────────────────────

def file_facts(path: Path) -> dict[str, Any]:
    """Quick facts about a file: dimensions, pages, length, tables."""
    fmt = engine.format_of(path)
    facts: dict[str, Any] = {"format": fmt, "type": describe(fmt), "size": path.stat().st_size}
    from .formats import kind_of

    kind = kind_of(fmt)
    try:
        if kind == "image" and fmt != "svg":
            from .converters.images import open_image

            with open_image(path) as img:
                facts["dimensions"] = f"{img.width} × {img.height}"
                if getattr(img, "n_frames", 1) > 1:
                    facts["frames"] = img.n_frames
                gps = img.getexif().get_ifd(0x8825) if img.getexif() else None
                if gps:
                    facts["location"] = "contains GPS coordinates (remove with morph strip-meta)"
        elif kind in ("audio", "video"):
            from .ffmpeg_utils import probe_duration, streams

            if seconds := probe_duration(path):
                facts["length"] = f"{int(seconds) // 3600:02d}:{int(seconds) // 60 % 60:02d}:{int(seconds) % 60:02d}"
            for s in streams(path, "video")[:1]:
                facts["video"] = f"{s.get('width')} × {s.get('height')}, {s.get('codec_name')}"
            for s in streams(path, "audio")[:1]:
                facts["audio"] = f"{s.get('codec_name')}, {s.get('channels')} channel(s)"
        elif fmt in ("pdf", "epub", "xps", "mobi", "fb2", "cbz"):
            from .converters.pdf import _open_fitz

            with _open_fitz(path) as doc:
                facts["pages"] = len(doc)
                if fmt == "pdf":
                    facts["text"] = "yes" if any(doc[i].get_text().strip() for i in range(min(5, len(doc)))) else "no (a scan; morph will use OCR)"
                if title := (doc.metadata or {}).get("title"):
                    facts["title"] = title
        elif kind == "data":
            from .converters.tabular import READERS

            if fmt in READERS and facts["size"] < 50_000_000:
                tables = READERS[fmt](path, path.stem, {}).tables
                facts["tables"] = ", ".join(f"{n} ({len(df):,} × {len(df.columns)})" for n, df in list(tables.items())[:6])
    except Exception as exc:
        facts["problem"] = str(exc).splitlines()[0]
    return facts


def info(path: Path, json_out: bool) -> None:
    if not path.is_file():
        fail(f"File not found: {path}", hint=_not_found_hint(path), json_out=json_out)
    facts = file_facts(path)
    if json_out:
        emit_json({"file": str(path), **facts, "targets": sorted(registry.reachable_targets(facts["format"], is_available=deps.edge_available))})
        return
    print_targets(str(path), facts["format"])
    grid = Table(box=None, show_header=False, pad_edge=False, padding=(0, 2, 0, 0))
    grid.add_column(style="muted", no_wrap=True)
    grid.add_column()
    for k, v in facts.items():
        if k not in ("format", "type", "size"):
            grid.add_row(k.capitalize(), escape(str(v)))
    if grid.row_count:
        console.print()
        console.print(grid)
