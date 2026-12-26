#!/usr/bin/env python3
"""
morph — convert anything to anything, from the CLI.

  morph report.docx report.pdf
  morph photo.png text.txt --intent ocr
  morph qr.png decoded.txt --intent qr
  morph data.csv data.xlsx --explain
  morph data.csv data.xlsx --verbose --verify
  morph batch '*.mp4' mp3 --workers 4 -y
  morph pack '*.png' photos/ report.docx archive.zip --strip-top-level
  morph formats docx
  morph history
  morph undo --dry-run
  morph deps
  morph deps install ffmpeg
  morph doctor
  morph config --show
  morph                                 (no args -> launches the interactive TUI)
"""

from __future__ import annotations

import argparse
import glob as _glob
import importlib.metadata
import json
import os
import sys
import tarfile
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, List, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import typer
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn, TimeElapsedColumn, TimeRemainingColumn
from rich.table import Table as RichTable
from rich.theme import Theme
from rich.tree import Tree
from typer.core import TyperGroup

from . import config as cfg_mod
from . import converters  # noqa: F401
from . import deps
from . import engine
from . import history as hist
from .registry import detect_format, registry

THEME = Theme({
    "info": "bold cyan", "success": "bold green", "warning": "bold yellow",
    "error": "bold red", "muted": "dim white", "accent": "bold blue",
})
console = Console(theme=THEME)
err_console = Console(stderr=True, theme=THEME)

_FAMILY_ORDER = ["document", "audio", "video", "image", "ocr", "data", "archive", "font", "ebook", "subtitle", "3d_model", "web"]
_MEDIA_EXTS = {"mp4", "mkv", "mov", "webm", "avi", "flv", "wmv", "mpeg", "mp3", "wav", "flac", "ogg", "aac", "m4a", "opus", "wma"}
_VIDEO_SITE_HINTS = ("youtube.com/", "youtu.be/", "vimeo.com/", "twitter.com/", "x.com/", "tiktok.com/", "soundcloud.com/", "twitch.tv/")


def _emit_json(data: Any) -> None:
    """Write raw, unwrapped JSON to stdout without Rich markup or line wrapping."""
    typer.echo(json.dumps(data, indent=2, ensure_ascii=False))


def _get_version() -> str:
    for pkg in ("morphconv", "morphcli"):
        try:
            return importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            continue
    return "1.1.1"


def _fmt_bytes(n: int) -> str:
    if n <= 0:
        return "0 B"
    val = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024:
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024
    return f"{val:.1f} TB"


def _loss_badge(lossiness: str) -> str:
    if lossiness == "lossless":
        return "[green]lossless[/green]"
    if lossiness == "metadata_loss":
        return "[yellow]metadata loss[/yellow]"
    if lossiness == "visual_loss":
        return "[yellow]lossy (visual)[/yellow]"
    return "[yellow]lossy (structural)[/yellow]"


class MorphGroup(TyperGroup):
    """Makes `morph <file> <file> [flags]` work without a literal 'convert'
    subcommand: unrecognized positional tokens are routed to hidden `run`."""

    def resolve_command(self, ctx, args):
        known_commands = set(self.commands.keys()) | {
            "config", "pack", "doctor", "deps", "undo", "history", "formats",
            "batch", "gui", "merge", "split", "redact", "strip-meta",
            "context-menu", "completion",
        }
        if args and args[0] not in known_commands and not args[0].startswith("-"):
            args = ["run", *args]
        return super().resolve_command(ctx, args)

    def parse_args(self, ctx, args):
        if "--version" in args or "-v" in args:
            console.print(f"[bold cyan]morph[/bold cyan] version [green]{_get_version()}[/green]")
            raise typer.Exit(0)
        return super().parse_args(ctx, args)


app = typer.Typer(
    name="morph",
    cls=MorphGroup,
    help="[bold cyan]morph[/bold cyan] — convert anything to anything, from the CLI.\n\n[bold]Global Options:[/bold]\n  [cyan]-v, --version[/cyan]        Show version and exit.",
    rich_markup_mode="rich",
    invoke_without_command=True,
    context_settings={"help_option_names": ["-h", "--help"]},
    pretty_exceptions_show_locals=False,
)

deps_app = typer.Typer(help="Inspect and install external tools morph relies on.", invoke_without_command=True)
app.add_typer(deps_app, name="deps")


# Backward-compatible helpers imported by older tests/scripts
def get_config_path() -> Path:
    return cfg_mod.get_config_path()


def load_config() -> dict[str, Any]:
    raw, err = cfg_mod.load_raw_config()
    if err:
        err_console.print(f"[warning]⚠ {err}[/warning]")
    out: dict[str, Any] = {}
    if isinstance(raw.get("global"), dict):
        out.update(raw["global"])
    for sec in ("family", "backend", "route"):
        if isinstance(raw.get(sec), dict):
            for sub in raw[sec].values():
                if isinstance(sub, dict):
                    out.update(sub)
    for k, v in raw.items():
        if k not in ("global", "family", "backend", "route"):
            if isinstance(v, dict):
                out.update(v)
            else:
                out[k] = v
    return out


def _fmt_of(path: str | Path) -> str:
    return engine.format_of(path)


def _build_parser(options) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(add_help=False)
    for opt in options:
        kwargs: dict[str, Any] = {"dest": opt.name, "default": argparse.SUPPRESS, "help": opt.help}
        if opt.action:
            kwargs["action"] = opt.action
        else:
            kwargs["type"] = opt.type
            if opt.choices:
                kwargs["choices"] = list(opt.choices)
        parser.add_argument(*opt.flags, **kwargs)
    return parser


def _print_plan_panel(plan: engine.ConversionPlan, *, explain: bool = False) -> None:
    loss_str = _loss_badge(plan.lossiness)
    lines = [
        f"[bold]{Path(plan.input_ref).name if not plan.is_url_scrape and not plan.is_remote_file else plan.input_ref}[/bold] → [bold]{plan.output_path.name}[/bold]",
        f"[muted]route:[/muted] {plan.hop_str}   [muted]quality:[/muted] {loss_str}",
    ]
    if plan.backends:
        lines.append(f"[muted]backend:[/muted] {', '.join(plan.backends)}")
    if plan.domain_hint:
        lines.append(f"[muted]note:[/muted] {plan.domain_hint}")
    for c in plan.caveats:
        lines.append(f"[warning]⚠ {c}[/warning]")
    console.print(Panel.fit("\n".join(lines), title="morph", border_style="cyan"))

    if explain:
        tbl = RichTable(title="Conversion Steps", box=box.SIMPLE_HEAVY, border_style="cyan")
        tbl.add_column("#", style="dim", width=3)
        tbl.add_column("Step", style="bold white")
        tbl.add_column("Backend", style="cyan")
        tbl.add_column("Intent", style="dim")
        tbl.add_column("Quality")
        tbl.add_column("Requires", style="muted")
        for i, s in enumerate(plan.path, 1):
            tbl.add_row(str(i), f"{s.src} → {s.dst}", s.backend, s.intent, _loss_badge(s.lossiness), s.requires_binary or "built-in")
        console.print(tbl)

        if plan.alternatives:
            alt_tbl = RichTable(title="Alternate Routes (--backend / --intent)", box=box.SIMPLE, border_style="dim")
            alt_tbl.add_column("Route", style="white")
            alt_tbl.add_column("Backend(s)", style="cyan")
            alt_tbl.add_column("Intent(s)", style="dim")
            alt_tbl.add_column("Quality")
            for alt in plan.alternatives:
                route_s = " → ".join([plan.src_fmt] + [s.dst for s in alt])
                alt_tbl.add_row(
                    route_s,
                    ", ".join(s.backend for s in alt),
                    ", ".join(s.intent for s in alt),
                    _loss_badge(engine._worst_lossiness(alt)),
                )
            console.print(alt_tbl)


def _print_route_help(plan: engine.ConversionPlan) -> None:
    _print_plan_panel(plan, explain=True)
    console.print(f"\n[bold]Usage:[/bold] morph {plan.input_ref} {plan.output_path} [OPTIONS]\n")
    console.print("[bold]Execution options:[/bold]")
    console.print("  --explain              Show chosen route, alternates, and steps without running")
    console.print("  --verbose              Print exact commands executed by backends")
    console.print("  --json                 Emit machine-readable JSON output")
    console.print("  --backend NAME         Force a specific backend (e.g. pandoc, weasyprint, tesseract)")
    console.print("  --intent NAME          Force an intent (convert, extract, ocr, qr, render, vectorize)")
    console.print("  --if-exists MODE       overwrite | skip | rename")
    console.print("  --allow-cross-domain   Allow multi-family bridging routes")
    console.print("  --verify               Print SHA-256 checksum of output file")
    console.print("  -y, --yes              Auto-confirm dependency installs")
    console.print("  --dry-run              Show the plan without running it")
    console.print("  -q, --quiet            Suppress banners and tables")

    if plan.combined_options:
        console.print(f"\n[bold]Options for {plan.hop_str}:[/bold]")
        tbl = RichTable(box=box.SIMPLE, show_header=False, pad_edge=False)
        tbl.add_column(style="accent", no_wrap=True)
        tbl.add_column(style="white")
        for opt in plan.combined_options:
            flag_str = ", ".join(opt.flags)
            eff = plan.default_options.get(opt.name, opt.default)
            src_tag = " [cyan](from ~/.morphrc)[/cyan]" if opt.name in plan.default_options else ""
            default_str = f"  [muted](default: {eff})[/muted]{src_tag}" if eff not in (None, False) else ""
            tbl.add_row(flag_str, f"{opt.help}{default_str}")
        console.print(tbl)
    else:
        console.print(f"\n[muted]No extra options for {plan.hop_str} — just run it.[/muted]")


def _download_with_ytdlp(
    url: str,
    *,
    output_path: Optional[Path] = None,
    audio: bool = False,
    quality: str = "best",
    metadata: bool = True,
    quiet: bool = False,
    json_out: bool = False,
) -> Path:
    import yt_dlp

    out_dir = output_path.parent if output_path else Path.cwd()
    out_dir.mkdir(parents=True, exist_ok=True)
    outtmpl = str(output_path.with_suffix(".%(ext)s")) if output_path else "%(title)s.%(ext)s"
    captured: list[Path] = []
    t_start = time.perf_counter()

    def _run_dl(progress=None, task_id=None):
        def my_hook(d):
            if d.get("status") == "downloading" and progress is not None and task_id is not None:
                total_bytes = d.get("total_bytes") or d.get("total_bytes_estimate")
                downloaded_bytes = d.get("downloaded_bytes", 0)
                if total_bytes and progress.tasks[task_id].total is None:
                    progress.update(task_id, total=total_bytes)
                if total_bytes:
                    progress.update(task_id, completed=downloaded_bytes)
                if "filename" in d:
                    name = Path(d["filename"]).name
                    if len(name) > 32:
                        name = name[:29] + "..."
                    progress.update(task_id, description=f"Downloading [bold]{name}[/bold]")
            elif d.get("status") == "finished":
                if d.get("filename"):
                    captured.append(Path(d["filename"]))
                if progress is not None and task_id is not None:
                    progress.update(task_id, description="[green]Post-processing…[/green]", total=100, completed=100)

        ydl_opts: dict[str, Any] = {
            "outtmpl": outtmpl,
            "progress_hooks": [my_hook],
            "quiet": True,
            "no_warnings": True,
            "postprocessors": [],
        }
        if audio:
            ydl_opts["format"] = "bestaudio/best"
            preferred = output_path.suffix.lstrip(".").lower() if output_path and output_path.suffix else "mp3"
            ydl_opts["postprocessors"].append({"key": "FFmpegExtractAudio", "preferredcodec": preferred})
        elif quality != "best":
            ydl_opts["format"] = f"bestvideo[height<={quality}]+bestaudio/best"
        else:
            ydl_opts["format"] = "bestvideo+bestaudio/best"

        if metadata:
            ydl_opts["postprocessors"].append({"key": "FFmpegMetadata", "add_metadata": True})

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if output_path and output_path.exists():
                return output_path
            if info and info.get("_filename"):
                p = Path(info["_filename"])
                if audio and output_path:
                    alt = p.with_suffix(output_path.suffix)
                    if alt.exists():
                        return alt
                return p
            return captured[-1] if captured else (output_path or Path("download"))

    if quiet or json_out:
        final = _run_dl()
    else:
        console.print("\n[bold cyan]⚡ MORPH[/bold cyan] [dim]— Downloading Media via yt-dlp[/dim]\n")
        with Progress(
            TextColumn("[cyan]{task.description}"),
            BarColumn(complete_style="green", finished_style="green"),
            TaskProgressColumn(),
            TimeRemainingColumn(),
            console=console,
        ) as progress:
            task_id = progress.add_task("Fetching metadata…", total=None)
            final = _run_dl(progress, task_id)

    elapsed = time.perf_counter() - t_start
    entry = hist.make_entry(
        url, "url", final, detect_format(final), "url → media", "yt-dlp",
        final.exists(), elapsed, mode="download", outputs=[final] if final.exists() else [],
    )
    hist.append_entry(entry)
    return final


def _is_media_url(url: str, dst_fmt: Optional[str] = None, audio: bool = False) -> bool:
    low = url.lower()
    if not low.startswith(("http://", "https://")):
        return False
    if audio or any(hint in low for hint in _VIDEO_SITE_HINTS):
        return True
    if dst_fmt and dst_fmt in _MEDIA_EXTS:
        return True
    return False


# ── config ────────────────────────────────────────────────────────────────────

@app.command("config", help="Generate, inspect, or locate ~/.morphrc scoped configuration.")
def config_cmd(
    show: bool = typer.Option(False, "--show", help="Show the currently loaded configuration."),
    path_only: bool = typer.Option(False, "--path", help="Print the config file path."),
    force: bool = typer.Option(False, "--force", help="Overwrite an existing ~/.morphrc."),
) -> None:
    cfg_path = cfg_mod.get_config_path()
    if path_only:
        console.print(str(cfg_path))
        return
    if show:
        if not cfg_path.exists():
            console.print(f"[muted]No config file at {cfg_path}. Run [bold]morph config[/bold] to generate one.[/muted]")
            return
        raw, err = cfg_mod.load_raw_config(cfg_path)
        if err:
            err_console.print(f"[error]✗ {err}[/error]")
            raise typer.Exit(1)
        console.print(Panel(cfg_path.read_text(encoding="utf-8"), title=str(cfg_path), border_style="cyan"))
        return

    if cfg_path.exists() and not force:
        console.print(f"[warning]⚠ {cfg_path} already exists. Overwriting is not supported (pass --force to replace).[/warning]")
        raise typer.Exit(1)

    cfg_path.write_text(cfg_mod.render_default_config(registry), encoding="utf-8")
    console.print(f"[success]✓ Generated full configuration file at {cfg_path}[/success]")


# ── run (hidden, handles direct file/url conversion) ─────────────────────────

@app.command("run", hidden=True, context_settings={"ignore_unknown_options": True, "allow_extra_args": True, "help_option_names": []})
def run_cmd(
    ctx: typer.Context,
    input_file: str = typer.Argument(..., help="Source file or URL (http/https)."),
    output_file: Optional[Path] = typer.Argument(None, help="Destination file (extension picks target format)."),
    js: bool = typer.Option(False, "--js", help="Use headless browser to render JavaScript on URLs."),
    audio: bool = typer.Option(False, "--audio", help="For media URLs, extract audio only via yt-dlp."),
    quality_dl: str = typer.Option("best", "--dl-quality", help="For media URLs, video resolution ('1080', '720', 'best')."),
    backend: Optional[str] = typer.Option(None, "--backend", help="Force a specific backend."),
    intent: Optional[str] = typer.Option(None, "--intent", help="Force an intent (convert, extract, ocr, qr, render, vectorize)."),
    no_cross_domain: bool = typer.Option(False, "--no-cross-domain", help="Block unexpected cross-family multi-hop chains."),
    if_exists: str = typer.Option("overwrite", "--if-exists", help="Collision policy: overwrite | skip | rename."),
    yes: bool = typer.Option(False, "-y", "--yes", help="Auto-confirm dependency installs."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show the conversion plan without running it."),
    explain: bool = typer.Option(False, "--explain", help="Show chosen route, alternates, lossiness, and caveats without running."),
    verbose: bool = typer.Option(False, "--verbose", help="Stream exact backend commands and warnings live."),
    verify: bool = typer.Option(False, "--verify", help="Calculate and display SHA-256 checksum of output file(s)."),
    json_out: bool = typer.Option(False, "--json", help="Emit machine-readable JSON output."),
    debug: bool = typer.Option(False, "--debug", help="Show full tracebacks on failure."),
    quiet: bool = typer.Option(False, "-q", "--quiet", help="Suppress banners and tables."),
) -> None:
    if if_exists not in ("overwrite", "skip", "rename"):
        err_console.print(f"[error]✗ Invalid --if-exists value:[/error] {if_exists!r} (choose overwrite, skip, or rename)")
        raise typer.Exit(1)

    if not quiet and not json_out:
        console.print("\n[bold cyan]⚡ MORPH[/bold cyan] [dim]— Convert anything to anything.[/dim]\n")

    raw_cfg, cfg_err = cfg_mod.load_raw_config()
    if cfg_err and not json_out:
        err_console.print(f"[warning]⚠ {cfg_err}[/warning]")
    global_cfg = cfg_mod.resolve_global_config(raw_cfg)
    yes = yes or bool(global_cfg.get("yes", False))
    verify = verify or bool(global_cfg.get("verify", False))

    # Media URL shortcut via yt-dlp (matches README promise!)
    dst_hint = _fmt_of(output_file) if output_file is not None else None
    if _is_media_url(input_file, dst_hint, audio=audio):
        if dry_run or explain:
            info = {"mode": "yt-dlp", "input": input_file, "output": str(output_file) if output_file else "auto", "audio": audio}
            if json_out:
                _emit_json(info)
            else:
                console.print(Panel.fit(f"[bold]{input_file}[/bold]\nbackend: yt-dlp (audio={audio})", title="morph", border_style="cyan"))
            return
        try:
            final = _download_with_ytdlp(input_file, output_path=output_file, audio=audio, quality=quality_dl, quiet=quiet, json_out=json_out)
        except Exception as exc:
            if json_out:
                _emit_json({"success": False, "error": str(exc)})
            else:
                err_console.print(f"[error]✗ Download failed:[/error] {exc}")
            raise typer.Exit(1)
        if json_out:
            _emit_json({"success": True, "outputs": [str(final)]})
        elif not quiet:
            console.print(f"[success]✓ Done![/success]  → [accent]{final}[/accent]")
        return

    src = _fmt_of(input_file)

    if output_file is None:
        targets = registry.reachable_targets(src, allow_cross_domain=not no_cross_domain)
        if not targets:
            err_console.print(f"[error]✗ No known conversions from .{src}[/error]")
            raise typer.Exit(1)
        import rich.prompt
        options_list = sorted(targets.keys())
        console.print(f"\n[bold]Select target format for {src}:[/bold]")
        for i, t in enumerate(options_list, 1):
            hop_p = targets[t]
            tag = "direct" if len(hop_p) == 1 else f"{len(hop_p)} hops"
            console.print(f"  [cyan]{i:2}.[/cyan] {t:<10} [dim]{hop_p[-1].backend} ({tag})[/dim]")
        choice = rich.prompt.IntPrompt.ask(
            "\nEnter number",
            choices=[str(i) for i in range(1, len(options_list) + 1)],
            show_choices=False,
        )
        chosen_fmt = options_list[choice - 1]
        if input_file.startswith(("http://", "https://")):
            output_file = Path(f"output.{chosen_fmt}")
        else:
            output_file = Path(input_file).with_suffix(f".{chosen_fmt}")
        console.print(f"[dim]Saving to {output_file}[/dim]\n")

    plan = engine.plan_conversion(
        input_file, output_file,
        src_fmt=src,
        dst_fmt=_fmt_of(output_file),
        backend=backend,
        intent=intent,
        allow_cross_domain=not no_cross_domain,
        raw_config=raw_cfg,
    )
    if plan is None:
        msg = f"No conversion path found from .{src} to .{_fmt_of(output_file)}"
        if backend or intent:
            msg += f" (constraints: backend={backend or 'any'}, intent={intent or 'any'})"
        if json_out:
            _emit_json({"success": False, "error": msg})
        else:
            err_console.print(f"[error]✗ {msg}[/error]")
            reachable = sorted(registry.reachable_targets(src, allow_cross_domain=not no_cross_domain).keys())
            if reachable:
                err_console.print(f"[muted]From .{src} morph can reach:[/muted] {', '.join(reachable)}")
        raise typer.Exit(1)

    if "--help" in ctx.args or "-h" in ctx.args:
        _print_route_help(plan)
        raise typer.Exit(0)

    parser = _build_parser(plan.combined_options)
    parsed, unknown = parser.parse_known_args(ctx.args)
    if unknown and not json_out:
        err_console.print(f"[warning]⚠ Ignoring unrecognized option(s):[/warning] {' '.join(unknown)}")
    supplied_opts = dict(vars(parsed))
    if js:
        supplied_opts["js"] = True

    if explain or dry_run:
        if json_out:
            _emit_json({"dry_run": True, "plan": plan.to_dict()})
        else:
            _print_plan_panel(plan, explain=True)
        raise typer.Exit(0)

    # Download remote file when URL has a direct file extension (e.g. .csv, .png)
    temp_download = None
    if plan.is_remote_file:
        if not quiet and not json_out:
            err_console.print("[info]↓ Downloading remote file…[/info]")
        temp_download = tempfile.NamedTemporaryFile(suffix="." + src, delete=False)
        local_path = Path(temp_download.name)
        temp_download.close()
        try:
            if quiet or json_out:
                urllib.request.urlretrieve(input_file, str(local_path))
            else:
                with Progress(console=err_console, transient=True) as progress:
                    task = progress.add_task("[cyan]Downloading…", total=None)
                    def _reporthook(blocknum, blocksize, totalsize):
                        if totalsize > 0 and progress.tasks[task].total is None:
                            progress.update(task, total=totalsize)
                        progress.update(task, advance=blocksize)
                    urllib.request.urlretrieve(input_file, str(local_path), reporthook=_reporthook)
            plan.input_path = local_path
        except Exception as exc:
            local_path.unlink(missing_ok=True)
            if json_out:
                _emit_json({"success": False, "error": f"Download failed: {exc}"})
            else:
                err_console.print(f"[error]✗ Download failed:[/error] {exc}")
            raise typer.Exit(1)

    if not plan.is_url_scrape and not plan.is_remote_file and not Path(plan.input_path).exists():
        msg = f"File not found: {input_file}"
        if json_out:
            _emit_json({"success": False, "error": msg})
        else:
            err_console.print(f"[error]✗ {msg}[/error]")
        raise typer.Exit(1)

    if not quiet and not json_out:
        _print_plan_panel(plan, explain=False)

    if plan.required_binaries and not deps.ensure_all(plan.required_binaries, err_console if json_out else console, assume_yes=yes):
        msg = f"Required dependency not available: {', '.join(plan.required_binaries)}"
        if json_out:
            _emit_json({"success": False, "error": msg})
        else:
            err_console.print(f"[error]✗ {msg}[/error]")
        if temp_download is not None:
            Path(temp_download.name).unlink(missing_ok=True)
        raise typer.Exit(1)

    # Execute through the shared engine with live Rich progress
    report_box: dict[str, engine.ExecutionReport] = {}
    cancel_ev = threading.Event()

    def _run_silent() -> None:
        def _ev(ev: engine.EngineEvent) -> None:
            if verbose and not json_out:
                if ev.kind == "hop_command":
                    err_console.print(f"  [dim]$ {ev.message}[/dim]")
                elif ev.kind == "hop_warning":
                    err_console.print(f"  [warning]⚠ {ev.message}[/warning]")
        report_box["report"] = engine.execute_plan(
            plan, supplied_opts,
            on_event=_ev,
            cancel_event=cancel_ev,
            if_exists=if_exists,
            verify=verify,
            record_history=True,
            mode="single",
            raw_config=raw_cfg,
        )

    try:
        if quiet or json_out or verbose:
            _run_silent()
        else:
            has_prog = any(s.supports_progress for s in plan.path)
            columns = [
                SpinnerColumn(style="cyan"),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(bar_width=28),
                TextColumn("[muted]{task.fields[status]}[/muted]"),
                TimeElapsedColumn(),
            ]
            with Progress(*columns, console=console, transient=True) as progress:
                task_id = progress.add_task(f"{plan.hop_str}", total=100 if has_prog else None, status="")
                def _on_ev(ev: engine.EngineEvent) -> None:
                    if ev.kind == "hop_started":
                        progress.update(task_id, description=ev.message, status="")
                    elif ev.kind == "hop_progress" and ev.progress is not None:
                        progress.update(task_id, total=100, completed=ev.progress * 100, status=ev.status)
                    elif ev.kind == "hop_completed":
                        progress.update(task_id, completed=100 if has_prog else 0, status="done")

                def _worker() -> None:
                    report_box["report"] = engine.execute_plan(
                        plan, supplied_opts,
                        on_event=_on_ev,
                        cancel_event=cancel_ev,
                        if_exists=if_exists,
                        verify=verify,
                        record_history=True,
                        mode="single",
                        raw_config=raw_cfg,
                    )

                t = threading.Thread(target=_worker, daemon=True)
                t.start()
                while t.is_alive():
                    t.join(timeout=0.1)
    except KeyboardInterrupt:
        cancel_ev.set()
        err_console.print("\n[warning]Cancelled.[/warning]")
        raise typer.Exit(130)
    finally:
        if temp_download is not None:
            Path(temp_download.name).unlink(missing_ok=True)

    report = report_box["report"]
    if json_out:
        _emit_json(report.to_dict())
        raise typer.Exit(0 if report.success else 1)

    if not report.success:
        step = f" at step '{report.failed_step}'" if report.failed_step else ""
        err_console.print(f"\n[error]✗ Conversion failed{step}:[/error] {report.error}")
        if debug:
            err_console.print(f"[dim]commands: {report.commands}[/dim]")
        raise typer.Exit(1)

    if not quiet:
        for w in report.warnings:
            console.print(f"[warning]⚠ {w}[/warning]")
        extras: list[str] = []
        if report.input_size and report.output_size:
            pct = ((report.output_size - report.input_size) / report.input_size) * 100
            extras.append(f"{_fmt_bytes(report.input_size)} → {_fmt_bytes(report.output_size)} ({pct:+.0f}%)")
        elif report.output_size:
            extras.append(_fmt_bytes(report.output_size))
        if report.rows is not None:
            extras.append(f"{report.rows:,} rows")
        if report.pages is not None:
            extras.append(f"{report.pages} pages")
        extras.append(f"{report.elapsed_s:.2f}s")
        if report.sha256:
            extras.append(f"sha256: {report.sha256[:12]}")
        out_disp = ", ".join(str(p) for p in report.outputs) if report.outputs else str(output_file)
        console.print(f"[success]✓ Done![/success]  → [accent]{out_disp}[/accent]  [muted]({', '.join(extras)})[/muted]\n")


# ── batch ─────────────────────────────────────────────────────────────────────

@app.command(
    "batch",
    help="Convert multiple files in parallel. Last argument is the target format.",
    context_settings={"ignore_unknown_options": True, "allow_extra_args": True},
)
def batch_cmd(
    ctx: typer.Context,
    inputs: List[str] = typer.Argument(..., help="Glob patterns or directories. Last entry is the target format."),
    out_dir: Optional[Path] = typer.Option(None, "--out-dir", "-o", help="Output directory (default: alongside input)."),
    mirror: bool = typer.Option(False, "--mirror", help="Mirror input directory structure inside --out-dir."),
    rename: Optional[str] = typer.Option(None, "--rename", help="Filename template, e.g. '{stem}_audio'."),
    workers: int = typer.Option(4, "-w", "--workers", help="Parallel worker threads.", min=1, max=32),
    recursive: bool = typer.Option(False, "-r", "--recursive", help="Walk subdirectories."),
    skip_existing: bool = typer.Option(False, "--skip-existing", help="Skip files whose output already exists."),
    newer_only: bool = typer.Option(False, "--newer-only", help="Skip files whose output is newer than input."),
    if_exists: str = typer.Option("overwrite", "--if-exists", help="Collision policy: overwrite | skip | rename."),
    backend: Optional[str] = typer.Option(None, "--backend", help="Force a specific backend."),
    intent: Optional[str] = typer.Option(None, "--intent", help="Force an intent."),
    no_cross_domain: bool = typer.Option(False, "--no-cross-domain", help="Block cross-family bridging routes."),
    fail_fast: bool = typer.Option(False, "--fail-fast", help="Abort on first failure."),
    error_log: Optional[Path] = typer.Option(None, "--error-log", help="Write failed paths to this file."),
    verify: bool = typer.Option(False, "--verify", help="Compute SHA-256 checksums for outputs."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what would be converted without running."),
    json_out: bool = typer.Option(False, "--json", help="Emit machine-readable JSON output."),
    yes: bool = typer.Option(False, "-y", "--yes", help="Auto-confirm dependency installs."),
    quiet: bool = typer.Option(False, "-q", "--quiet", help="No live display — print summary only."),
) -> None:
    from .batch import JobState, _SYMBOLS, collect_inputs, detect_collisions, run_batch

    if not quiet and not json_out:
        console.print("\n[bold cyan]⚡ MORPH[/bold cyan] [dim]— Batch Converter[/dim]\n")

    if len(inputs) < 2:
        err_console.print("[error]✗ Provide at least one input pattern and a target format.[/error]")
        err_console.print("  [muted]Example: morph batch '*.mp4' mp3[/muted]")
        raise typer.Exit(1)

    *patterns, target_fmt = inputs
    target_fmt = target_fmt.lower().lstrip(".")
    if target_fmt not in registry.all_formats():
        err_console.print(f"[error]✗ Unknown target format:[/error] [bold]{target_fmt}[/bold]")
        raise typer.Exit(1)

    base_dir: Optional[Path] = None
    if mirror and out_dir:
        candidate = Path(patterns[0])
        if candidate.is_dir():
            base_dir = candidate.resolve()

    jobs = collect_inputs(
        patterns, target_fmt,
        recursive=recursive, out_dir=out_dir, mirror=mirror,
        rename_template=rename, skip_existing=skip_existing,
        newer_only=newer_only, base_dir=base_dir,
        backend=backend, intent=intent,
        allow_cross_domain=not no_cross_domain,
    )
    if not jobs:
        if json_out:
            _emit_json({"total": 0, "converted": 0, "failed": 0, "skipped": 0, "jobs": []})
        else:
            console.print("[warning]No matching files found.[/warning]")
        raise typer.Exit(0)

    # Gather options across ALL unique routes (not just job #0)
    options_dict: dict[str, Any] = {}
    if ctx.args:
        all_opts = []
        seen_names: set[str] = set()
        seen_flags: dict[str, str] = {}
        for j in jobs:
            if j.state != JobState.WAITING or not j.conv_path:
                continue
            for opt in registry.combined_options(j.conv_path):
                if opt.name in seen_names:
                    continue
                if any(fl in seen_flags and seen_flags[fl] != opt.name for fl in opt.flags):
                    continue
                for fl in opt.flags:
                    seen_flags[fl] = opt.name
                seen_names.add(opt.name)
                all_opts.append(opt)
        if all_opts:
            parser = _build_parser(all_opts)
            parsed, _ = parser.parse_known_args(ctx.args)
            options_dict = dict(vars(parsed))

    if dry_run:
        collisions = detect_collisions(jobs)
        if json_out:
            _emit_json({
                "dry_run": True,
                "target": target_fmt,
                "collisions": len(collisions),
                "jobs": [
                    {"input": str(j.input_path), "output": str(j.output_path), "state": j.state.value, "error": j.error}
                    for j in jobs
                ],
            })
            raise typer.Exit(0)
        console.print(Panel.fit(f"[bold]morph batch — dry run[/bold]\nTarget: [cyan]{target_fmt}[/cyan]  Workers: {workers}", border_style="cyan"))
        for j in jobs:
            sym = _SYMBOLS.get(j.state, "·")
            if j.state == JobState.WAITING:
                route = " → ".join([j.src_fmt] + [s.dst for s in j.conv_path])
                console.print(f"  {sym} [white]{j.input_path}[/white]  [dim]→ {j.output_path.name}  ({route})[/dim]")
            else:
                console.print(f"  {sym} [dim]{j.input_path}  ({j.error})[/dim]")
        if collisions:
            console.print(f"\n[warning]⚠ {len(collisions)} output collision(s) detected.[/warning]")
        raise typer.Exit(0)

    result = run_batch(
        jobs, target_fmt, options_dict, console,
        workers=workers, fail_fast=fail_fast,
        error_log=error_log, quiet=quiet or json_out,
        assume_yes=yes, verify=verify, if_exists=if_exists,
    )
    if json_out:
        _emit_json(result.to_dict())
    raise typer.Exit(0 if result.failed == 0 else 1)


# ── pack ──────────────────────────────────────────────────────────────────────

@app.command(
    "pack",
    help="Pack any files or globs into a single archive (zip, 7z, tar, tar.gz, tar.bz2, tar.xz).",
)
def pack_cmd(
    inputs: List[str] = typer.Argument(..., help="Files, globs, or directories to pack. Last argument is the output archive path."),
    recursive: bool = typer.Option(False, "-r", "--recursive", help="Recurse into directories."),
    strip_top_level: bool = typer.Option(False, "--strip-top-level", help="Drop a single shared top-level directory from paths inside the archive."),
    dry_run: bool = typer.Option(False, "--dry-run", help="List files that would be packed without creating the archive."),
    quiet: bool = typer.Option(False, "-q", "--quiet", help="Suppress output."),
) -> None:
    if not quiet:
        console.print("\n[bold cyan]⚡ MORPH[/bold cyan] [dim]— Pack anything.[/dim]\n")

    if len(inputs) < 2:
        err_console.print("[error]✗ Provide at least one input and an output archive path.[/error]")
        raise typer.Exit(1)

    *patterns, output_str = inputs
    output_path = Path(output_str)
    name_lower = output_path.name.lower()
    if name_lower.endswith((".tar.gz", ".tgz")):
        fmt = "tar.gz"
    elif name_lower.endswith((".tar.bz2", ".tbz2")):
        fmt = "tar.bz2"
    elif name_lower.endswith((".tar.xz", ".txz")):
        fmt = "tar.xz"
    elif name_lower.endswith(".tar"):
        fmt = "tar"
    elif name_lower.endswith(".7z"):
        fmt = "7z"
    elif name_lower.endswith(".zip"):
        fmt = "zip"
    else:
        err_console.print(
            f"[error]✗ Cannot determine archive format from:[/error] [bold]{output_path.name}[/bold]\n"
            "  [muted]Supported: .zip  .7z  .tar  .tar.gz  .tar.bz2  .tar.xz[/muted]"
        )
        raise typer.Exit(1)

    collected: list[Path] = []
    seen: set[Path] = set()
    for pattern in patterns:
        p = Path(pattern)
        if p.is_dir():
            matches = [f for f in (p.rglob("*") if recursive else p.glob("*")) if f.is_file()]
        else:
            expanded = [Path(m) for m in _glob.glob(pattern, recursive=recursive)]
            if not expanded:
                err_console.print(f"[warning]⚠ No files matched:[/warning] {pattern}")
                continue
            matches = []
            for m in expanded:
                if m.is_dir():
                    if recursive:
                        matches.extend(f for f in m.rglob("*") if f.is_file())
                    else:
                        err_console.print(f"[warning]⚠ Skipping directory (use --recursive):[/warning] {m}")
                else:
                    matches.append(m)
        for f in matches:
            resolved = f.resolve()
            if resolved not in seen and resolved != output_path.resolve():
                seen.add(resolved)
                collected.append(resolved)

    if not collected:
        err_console.print("[error]✗ No files matched the given patterns.[/error]")
        raise typer.Exit(1)

    # Compute common path safely across drives on Windows
    if len(collected) == 1:
        common: Optional[Path] = collected[0].parent
    else:
        try:
            common = Path(os.path.commonpath([str(p.parent) for p in collected]))
        except ValueError:
            common = None  # cross-drive on Windows

    def _arcname(f: Path) -> Path:
        if common is not None:
            try:
                return f.relative_to(common)
            except ValueError:
                pass
        return Path(f.name)

    entries: list[tuple[Path, Path]] = [(f, _arcname(f)) for f in collected]

    if strip_top_level and entries:
        top_parts = {arc.parts[0] for _, arc in entries if len(arc.parts) > 1}
        all_nested = all(len(arc.parts) > 1 for _, arc in entries)
        if all_nested and len(top_parts) == 1:
            entries = [(f, Path(*arc.parts[1:])) for f, arc in entries]

    if dry_run:
        for _, arc in entries:
            console.print(f"  {arc.as_posix()}")
        return

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not quiet:
        console.print(Panel.fit(f"Packing [bold]{len(entries)}[/bold] file(s) into [bold]{output_path.name}[/bold]  [muted]({fmt})[/muted]", title="morph pack", border_style="cyan"))

    t_start = time.perf_counter()
    try:
        if fmt == "zip":
            with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for f, arc in entries:
                    zf.write(f, arc.as_posix())
        elif fmt in ("tar", "tar.gz", "tar.bz2", "tar.xz"):
            _modes = {"tar": "w:", "tar.gz": "w:gz", "tar.bz2": "w:bz2", "tar.xz": "w:xz"}
            with tarfile.open(output_path, _modes[fmt]) as tf:
                for f, arc in entries:
                    tf.add(f, arcname=arc.as_posix())
        elif fmt == "7z":
            import py7zr
            with py7zr.SevenZipFile(output_path, mode="w") as sz:
                for f, arc in entries:
                    sz.write(f, arc.as_posix())
    except Exception as exc:
        err_console.print(f"[error]✗ Pack failed:[/error] {exc}")
        raise typer.Exit(1)

    elapsed = time.perf_counter() - t_start
    hist.append_entry(hist.make_entry(
        f"{len(entries)} files", "files", output_path, fmt,
        f"pack → {fmt}", "native", True, elapsed, mode="pack", outputs=[output_path],
    ))
    if not quiet:
        console.print(f"[success]✓ Done![/success]  → [accent]{output_path}[/accent]  ({len(entries)} files, {_fmt_bytes(output_path.stat().st_size)}, {elapsed:.2f}s)\n")


# ── formats ───────────────────────────────────────────────────────────────────

@app.command("formats", help="List formats morph can convert, optionally filtered by source format.")
def formats_cmd(
    source: Optional[str] = typer.Argument(None, help="e.g. 'docx' or 'png' to see reachable targets."),
    all_routes: bool = typer.Option(False, "--all-routes", help="Include alternate backends/intents for direct edges."),
    json_out: bool = typer.Option(False, "--json", help="Emit machine-readable JSON output."),
) -> None:
    if source:
        targets = registry.reachable_targets(source)
        if json_out:
            data = {
                dst: {
                    "route": " → ".join([source] + [s.dst for s in hop_path]),
                    "hops": len(hop_path),
                    "backends": [s.backend for s in hop_path],
                    "intents": [s.intent for s in hop_path],
                    "lossiness": engine._worst_lossiness(hop_path),
                }
                for dst, hop_path in sorted(targets.items())
            }
            _emit_json(data)
            return
        if not targets:
            console.print(f"[warning]No known conversions from .{source}[/warning]")
            raise typer.Exit(0)
        tbl = RichTable(box=box.ROUNDED, border_style="cyan")
        tbl.add_column("Target", style="bold white")
        tbl.add_column("Route", style="muted")
        tbl.add_column("Backend / Intent", style="cyan")
        tbl.add_column("Quality")
        tbl.add_column("Hops", justify="right", style="green")
        for dst, hop_path in sorted(targets.items()):
            hop_str = " → ".join([source] + [s.dst for s in hop_path])
            bi = ", ".join(f"{s.backend}:{s.intent}" if s.intent != "convert" else s.backend for s in hop_path)
            tbl.add_row(dst, hop_str, bi, _loss_badge(engine._worst_lossiness(hop_path)), str(len(hop_path)))
        console.print(tbl)
        return

    by_family = registry.formats_by_family()
    by_edges = registry.edges_by_family(include_alternates=all_routes)
    backends = registry.family_backends()

    if json_out:
        _emit_json({
            "total_formats": len(registry.all_formats()),
            "total_primary_routes": len(registry._edges),
            "total_specs": len(registry.all_specs()),
            "families": {
                fam: {
                    "formats": sorted(fmts),
                    "backends": sorted(backends.get(fam, set())),
                    "direct_routes": len(by_edges.get(fam, [])),
                }
                for fam, fmts in sorted(by_family.items())
            },
        })
        return

    console.print()
    console.print(
        f"  [bold cyan]morph[/bold cyan] — [bold]{len(registry.all_formats())}[/bold] formats, "
        f"[bold]{len(registry._edges)}[/bold] primary routes ([dim]{len(registry.all_specs())} total edges[/dim]) "
        f"across [bold]{len(by_family)}[/bold] families\n"
    )
    order = [f for f in _FAMILY_ORDER if f in by_family]
    extras = [f for f in sorted(by_family) if f not in order]
    for family in order + extras:
        fmts = sorted(by_family[family])
        edges = by_edges.get(family, [])
        be = sorted(backends.get(family, set()))
        tree = Tree(
            f"[cyan]*[/cyan]  [bold]{family}[/bold]  [dim]({len(fmts)} formats, via {', '.join(be)}, {len(edges)} direct edges)[/dim]",
            guide_style="dim cyan",
        )
        src_targets: dict[str, list[str]] = {}
        for spec in edges:
            tag = f"{spec.dst}[{spec.intent}]" if (all_routes and spec.intent != "convert") else spec.dst
            src_targets.setdefault(spec.src, []).append(tag)
        for fmt in fmts:
            t_list = sorted(set(src_targets.get(fmt, [])))
            t_str = "  [dim]→ " + " ".join(t_list) + "[/dim]" if t_list else ""
            tree.add(f"[bold white]{fmt}[/bold white]{t_str}")
        console.print(tree)
    console.print("\n  [muted]Run [bold]morph formats <format>[/bold] for reachable targets, or [bold]morph <in> <out> --explain[/bold] for alternates.[/muted]\n")


# ── undo ──────────────────────────────────────────────────────────────────────

@app.command("undo", help="Safely undo the last conversion operation (single, batch, or pack).")
def undo_cmd(
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what would be deleted without deleting."),
    yes: bool = typer.Option(False, "-y", "--yes", help="Skip confirmation for large batches or modified files."),
    include_modified: bool = typer.Option(False, "--include-modified", help="Also delete outputs modified since conversion."),
    quiet: bool = typer.Option(False, "-q", "--quiet", help="Suppress output."),
) -> None:
    entries = hist.peek_last_operation()
    if not entries:
        if not quiet:
            err_console.print("[warning]No history found to undo.[/warning]")
        raise typer.Exit(0)

    plan = hist.plan_undo(entries)
    targets = list(plan["deletable"]) + (list(plan["modified"]) if include_modified else [])

    if dry_run:
        console.print(Panel.fit(f"[bold]Undo preview[/bold] ({len(entries)} history entry/entries)", border_style="cyan"))
        for p in plan["deletable"]:
            console.print(f"  [red]delete[/red]    {p}")
        for p in plan["modified"]:
            console.print(f"  [warning]modified[/warning]  {p}  [dim](kept unless --include-modified)[/dim]")
        for p in plan["protected"]:
            console.print(f"  [green]protected[/green] {p}  [dim](source file — never deleted)[/dim]")
        for p in plan["missing"]:
            console.print(f"  [dim]missing[/dim]   {p}")
        return

    if not yes and (len(targets) > 10 or (plan["modified"] and include_modified)):
        if not typer.confirm(f"Delete {len(targets)} file(s)?"):
            console.print("[muted]Undo cancelled.[/muted]")
            return

    deleted_count = 0
    for p in targets:
        try:
            if p.exists():
                p.unlink()
                deleted_count += 1
        except OSError:
            pass

    hist.pop_last_operation()
    if not quiet:
        skipped_mod = len(plan["modified"]) if not include_modified else 0
        extra = f", {skipped_mod} modified kept" if skipped_mod else ""
        if plan["protected"]:
            extra += f", {len(plan['protected'])} source protected"
        console.print(f"[success]✓ Undid last {entries[-1].mode} operation[/success] ({deleted_count} file(s) deleted, {len(entries)} history entry/entries removed{extra}).")


# ── history ───────────────────────────────────────────────────────────────────

@app.command("history", help="Show recent conversion history.")
def history_cmd(
    n: int = typer.Option(20, "-n", help="Number of entries to show."),
    failed: bool = typer.Option(False, "--failed", help="Show only failed conversions."),
    fmt: Optional[str] = typer.Option(None, "--fmt", help="Filter by source or target format."),
    clear: bool = typer.Option(False, "--clear", help="Delete the history file."),
    json_out: bool = typer.Option(False, "--json", help="Print raw JSON Lines."),
) -> None:
    if clear:
        if typer.confirm("Delete all conversion history?"):
            existed = hist.clear()
            console.print("[success]✓ History cleared.[/success]" if existed else "[muted]History was already empty.[/muted]")
        return

    entries = hist.read_entries(limit=n, failed_only=failed, fmt_filter=fmt)
    if not entries:
        if json_out:
            return
        console.print("[muted]No history entries found.[/muted]")
        return

    if json_out:
        from dataclasses import asdict
        for e in entries:
            typer.echo(json.dumps(asdict(e), ensure_ascii=False))
        return

    from datetime import datetime
    def _fmt_time(ts: str) -> str:
        try:
            dt = datetime.fromisoformat(ts)
            diff = (datetime.now() - dt).total_seconds()
            if diff < 60:
                return f"{int(max(0, diff))}s ago"
            if diff < 3600:
                return f"{int(diff // 60)}m ago"
            if diff < 86400:
                return f"{int(diff // 3600)}h ago"
            if diff < 172800:
                return "yesterday"
            return dt.strftime("%b %d")
        except Exception:
            return ts[:16]

    tbl = RichTable(box=box.ROUNDED, border_style="cyan", show_header=True)
    tbl.add_column("When", style="dim", width=10, no_wrap=True)
    tbl.add_column("From", style="bold white", width=7, no_wrap=True)
    tbl.add_column("To", style="bold cyan", width=7, no_wrap=True)
    tbl.add_column("File", style="white", ratio=1, no_wrap=True)
    tbl.add_column("Mode", style="dim", width=8, no_wrap=True)
    tbl.add_column("Status", width=16, no_wrap=True)

    for e in reversed(entries):
        name = Path(e.src_path).name if not e.src_path.startswith(("http://", "https://")) else e.src_path
        if len(name) > 40:
            name = name[:37] + "..."
        warn_mark = " ⚠" if e.warnings else ""
        status = f"[green]✓ {e.elapsed_s:.1f}s{warn_mark}[/green]" if e.success else f"[red]✗ {(e.error or 'error')[:18]}[/red]"
        tbl.add_row(_fmt_time(e.ts), e.src_fmt, e.dst_fmt, name, e.mode, status)

    console.print()
    console.print(tbl)
    ok = sum(1 for e in entries if e.success)
    console.print(f"  [dim]{len(entries)} shown  [green]{ok} ok[/green]  {len(entries) - ok} failed  ({hist.HISTORY_FILE})[/dim]\n")


# ── deps & doctor ─────────────────────────────────────────────────────────────

@deps_app.callback(invoke_without_command=True)
def deps_default(
    ctx: typer.Context,
    json_out: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    if ctx.invoked_subcommand is not None:
        return
    binaries = sorted(registry.known_binaries())
    statuses = [deps.check(b, probe_version=True) for b in binaries]
    if json_out:
        _emit_json([
            {
                "tool": s.binary, "installed": s.installed, "path": s.path,
                "version": s.version, "install_cmd": s.install_cmd,
                "health_note": s.health_note,
            }
            for s in statuses
        ])
        return
    tbl = RichTable(box=box.ROUNDED, border_style="cyan")
    tbl.add_column("Tool", style="bold white")
    tbl.add_column("Status")
    tbl.add_column("Version / Note", style="dim")
    tbl.add_column("Install command", style="muted")
    for s in statuses:
        state = "[success]✓ installed[/success]" if s.installed else "[error]✗ missing[/error]"
        info = s.version or s.health_note or s.path or ""
        tbl.add_row(s.binary, state, info[:42], s.install_cmd or "[muted]—[/muted]")
    console.print(tbl)


@deps_app.command("install", help="Install a missing external dependency using your OS package manager.")
def deps_install(
    tool: str = typer.Argument(..., help="Tool name (e.g. ffmpeg, pandoc, soffice, tesseract, gtk3)."),
    yes: bool = typer.Option(False, "-y", "--yes", help="Skip confirmation prompt."),
) -> None:
    ok = deps.ensure(tool, console, assume_yes=yes)
    raise typer.Exit(0 if ok else 1)


@app.command("doctor", help="Run a full runtime health diagnostic across tools, libraries, and the routing graph.")
def doctor_cmd(
    json_out: bool = typer.Option(False, "--json", help="Emit machine-readable JSON output."),
) -> None:
    report = deps.doctor_report()
    if json_out:
        _emit_json(report)
        return
    console.print(Panel.fit(
        f"[bold cyan]morph doctor[/bold cyan]  v{_get_version()}\n"
        f"[muted]OS:[/muted] {report['platform']}\n"
        f"[muted]Python:[/muted] {report['python']}   [muted]Package mgr:[/muted] {report['package_manager'] or 'none'}\n"
        f"[muted]Graph:[/muted] {report['total_formats']} formats, {report['total_primary_routes']} primary routes, {report['total_specs']} total edges",
        border_style="cyan",
    ))
    if report["registry_issues"]:
        for issue in report["registry_issues"]:
            console.print(f"  [error]✗ registry:[/error] {issue}")
    else:
        console.print("  [success]✓ Registry invariants OK[/success]")

    btbl = RichTable(title="External Tools", box=box.SIMPLE_HEAVY, border_style="cyan")
    btbl.add_column("Tool", style="bold white")
    btbl.add_column("Status")
    btbl.add_column("Version / Note", style="dim")
    for b in report["binaries"]:
        st = "[green]✓ ok[/green]" if b["installed"] else "[red]✗ missing[/red]"
        btbl.add_row(b["binary"], st, (b["version"] or b["health_note"] or b["install_cmd"] or "")[:60])
    console.print(btbl)

    ptbl = RichTable(title="Python Capabilities", box=box.SIMPLE, border_style="dim")
    ptbl.add_column("Package", style="white")
    ptbl.add_column("Status")
    ptbl.add_column("Note", style="dim")
    for cap in report["python_capabilities"]:
        st = "[green]✓[/green]" if cap["ok"] else "[yellow]○[/yellow]"
        ptbl.add_row(cap["name"], st, cap["note"])
    console.print(ptbl)


# ── PDF & document utilities ──────────────────────────────────────────────────

@app.command("merge", help="Merge multiple PDF files into one: morph merge a.pdf b.pdf out.pdf")
def merge_cmd(
    paths: List[Path] = typer.Argument(..., help="Input PDFs followed by output PDF path."),
    json_out: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    from . import doc_tools

    if len(paths) < 3:
        err_console.print("[error]✗ Provide at least two input PDFs and an output PDF path.[/error]")
        raise typer.Exit(1)
    *inputs, output_path = paths
    t_start = time.perf_counter()
    try:
        res = doc_tools.merge_pdfs(inputs, output_path)
    except Exception as exc:
        if json_out:
            _emit_json({"success": False, "error": str(exc)})
        else:
            err_console.print(f"[error]✗ Merge failed:[/error] {exc}")
        raise typer.Exit(1)
    elapsed = time.perf_counter() - t_start
    hist.append_entry(hist.make_entry(
        f"{res['inputs']} PDFs", "pdf", output_path, "pdf",
        "merge → pdf", "pymupdf", True, elapsed, mode="merge", outputs=[output_path],
    ))
    if json_out:
        _emit_json({"success": True, "output": str(output_path), "inputs": res["inputs"], "pages": res["pages"], "elapsed_s": round(elapsed, 3)})
    else:
        console.print(f"[success]✓ Merged {res['inputs']} PDFs ({res['pages']} pages)[/success]  → [accent]{output_path}[/accent]  [muted]({elapsed:.2f}s)[/muted]")


@app.command("split", help="Split or extract pages from a PDF: morph split book.pdf --pages 1-5")
def split_cmd(
    input_pdf: Path = typer.Argument(..., help="Input PDF file."),
    pages: Optional[str] = typer.Option(None, "--pages", "-p", help="Page ranges, e.g. '1-3,5,8-10'."),
    every: Optional[int] = typer.Option(None, "--every", help="Split into chunks of N pages each."),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Output file (used with --pages)."),
    out_dir: Optional[Path] = typer.Option(None, "--out-dir", help="Output directory for multi-file splits."),
    json_out: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    from . import doc_tools

    t_start = time.perf_counter()
    try:
        res = doc_tools.split_pdf(input_pdf, pages=pages, every=every, output_path=output, out_dir=out_dir)
    except Exception as exc:
        if json_out:
            _emit_json({"success": False, "error": str(exc)})
        else:
            err_console.print(f"[error]✗ Split failed:[/error] {exc}")
        raise typer.Exit(1)
    elapsed = time.perf_counter() - t_start
    outs: list[Path] = res["outputs"]
    hist.append_entry(hist.make_entry(
        input_pdf, "pdf", outs[0], "pdf",
        "split → pdf", "pymupdf", True, elapsed, mode="split", outputs=outs,
    ))
    if json_out:
        _emit_json({"success": True, "outputs": [str(p) for p in outs], "pages": res["pages"], "elapsed_s": round(elapsed, 3)})
    else:
        console.print(f"[success]✓ Created {len(outs)} PDF file(s)[/success] ({res['pages']} page(s))  → [accent]{outs[0].parent if len(outs) > 1 else outs[0]}[/accent]")


@app.command("redact", help="Permanently redact matching text terms from a PDF.")
def redact_cmd(
    input_pdf: Path = typer.Argument(..., help="Input PDF file."),
    output_pdf: Path = typer.Argument(..., help="Output redacted PDF file."),
    text: List[str] = typer.Option(..., "--text", "-t", help="Text term to permanently redact (repeatable)."),
    case_sensitive: bool = typer.Option(False, "--case-sensitive", help="Match exact casing."),
    json_out: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    from . import doc_tools

    t_start = time.perf_counter()
    try:
        res = doc_tools.redact_pdf(input_pdf, output_pdf, terms=text, case_sensitive=case_sensitive)
    except Exception as exc:
        if json_out:
            _emit_json({"success": False, "error": str(exc)})
        else:
            err_console.print(f"[error]✗ Redact failed:[/error] {exc}")
        raise typer.Exit(1)
    elapsed = time.perf_counter() - t_start
    hist.append_entry(hist.make_entry(
        input_pdf, "pdf", output_pdf, "pdf",
        "redact → pdf", "pymupdf", True, elapsed, mode="redact", outputs=[output_pdf],
    ))
    if json_out:
        _emit_json({"success": True, "output": str(output_pdf), "redactions": res["redactions"], "elapsed_s": round(elapsed, 3)})
    else:
        console.print(f"[success]✓ Redacted {res['redactions']} occurrence(s)[/success]  → [accent]{output_pdf}[/accent]")


@app.command("strip-meta", help="Strip EXIF/GPS/XMP metadata from an image or PDF.")
def strip_meta_cmd(
    input_file: Path = typer.Argument(..., help="Input image or PDF file."),
    output_file: Path = typer.Argument(..., help="Output cleaned file."),
    json_out: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    from . import doc_tools

    t_start = time.perf_counter()
    try:
        res = doc_tools.strip_metadata(input_file, output_file)
    except Exception as exc:
        if json_out:
            _emit_json({"success": False, "error": str(exc)})
        else:
            err_console.print(f"[error]✗ Metadata strip failed:[/error] {exc}")
        raise typer.Exit(1)
    elapsed = time.perf_counter() - t_start
    fmt = detect_format(output_file)
    hist.append_entry(hist.make_entry(
        input_file, detect_format(input_file), output_file, fmt,
        "strip-meta", "native", True, elapsed, mode="strip-meta", outputs=[output_file],
    ))
    if json_out:
        _emit_json({"success": True, "output": str(output_file), "kind": res["kind"], "had_metadata": res["had_metadata"]})
    else:
        note = "metadata removed" if res["had_metadata"] else "no metadata found — saved clean copy"
        console.print(f"[success]✓ Clean copy written ({note})[/success]  → [accent]{output_file}[/accent]")


# ── OS integration: Windows context menu & shell completion ───────────────────

ctx_menu_app = typer.Typer(help="Manage Windows Explorer 'Convert with morph' right-click menu.", invoke_without_command=True)
app.add_typer(ctx_menu_app, name="context-menu")


@ctx_menu_app.callback(invoke_without_command=True)
def context_menu_status_cmd(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is not None:
        return
    from . import os_integration
    st = os_integration.context_menu_status()
    if not st["supported"]:
        console.print(f"[warning]Windows context menu is not supported on this OS ({st['reason']}).[/warning]")
        return
    if st["installed"]:
        console.print(f"[success]✓ Installed[/success] at {st['key']}\n  command: [dim]{st['command']}[/dim]")
    else:
        console.print(f"[muted]Not installed. Run [bold]morph context-menu install[/bold] to add it (no admin required).[/muted]")


@ctx_menu_app.command("install", help="Add 'Convert with morph' to Windows Explorer right-click menu (HKCU).")
def context_menu_install_cmd() -> None:
    from . import os_integration
    try:
        res = os_integration.install_context_menu()
    except Exception as exc:
        err_console.print(f"[error]✗ Failed:[/error] {exc}")
        raise typer.Exit(1)
    console.print(f"[success]✓ Added 'Convert with morph' context menu[/success]\n  key: [dim]{res['key']}[/dim]\n  cmd: [dim]{res['command']}[/dim]")


@ctx_menu_app.command("uninstall", help="Remove 'Convert with morph' from Windows Explorer right-click menu.")
def context_menu_uninstall_cmd() -> None:
    from . import os_integration
    try:
        res = os_integration.uninstall_context_menu()
    except Exception as exc:
        err_console.print(f"[error]✗ Failed:[/error] {exc}")
        raise typer.Exit(1)
    msg = "Removed 'Convert with morph' context menu." if res["removed"] else "Context menu was not installed."
    console.print(f"[success]✓ {msg}[/success]")


@app.command("completion", help="Show shell completion setup commands (bash, zsh, fish, powershell).")
def completion_cmd(
    shell: str = typer.Argument("powershell", help="Target shell: bash | zsh | fish | powershell."),
) -> None:
    from . import os_integration
    try:
        typer.echo(os_integration.completion_instructions(shell))
    except ValueError as exc:
        err_console.print(f"[error]✗ {exc}[/error]")
        raise typer.Exit(1)


# ── gui ───────────────────────────────────────────────────────────────────────

@app.command("gui", help="Launch the graphical user interface (GUI).")
def gui_cmd() -> None:
    try:
        from .gui import run_gui
        run_gui()
    except ImportError as exc:
        err_console.print(f"[error]✗ Could not launch GUI:[/error] {exc}")
        raise typer.Exit(1)


# ── entry point ───────────────────────────────────────────────────────────────

@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    download: Optional[str] = typer.Option(None, "-d", "--download", help="Download media from URL using yt-dlp."),
    audio: bool = typer.Option(False, "--audio", help="Download audio only."),
    quality: str = typer.Option("best", "--quality", help="Video resolution (e.g., '1080', '720') or 'best'."),
    metadata: bool = typer.Option(True, "--metadata/--no-metadata", help="Embed metadata (tags, cover)."),
) -> None:
    if download:
        try:
            final = _download_with_ytdlp(download, audio=audio, quality=quality, metadata=metadata)
        except Exception as exc:
            err_console.print(f"\n[error]✗ Download failed:[/error] {exc}")
            raise typer.Exit(1)
        console.print(f"\n[success]✓ Done![/success]  → [accent]{final}[/accent]")
        raise typer.Exit(0)

    if ctx.invoked_subcommand is None:
        from .tui import run_tui
        run_tui()


if __name__ == "__main__":
    app()
