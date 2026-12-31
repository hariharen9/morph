#!/usr/bin/env python3
"""
cli.py — the `morph` command and its subcommands.

Converting files lives in cli_convert.py; this module holds the rest: batch,
pack, history, tools, PDF utilities and configuration.
"""

from __future__ import annotations

import glob as _glob
import json
import os
import sys
import tarfile
import time
import zipfile
from pathlib import Path
from typing import Any, List, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import typer
from rich import box
from rich.panel import Panel
from rich.progress import BarColumn, Progress, TaskProgressColumn, TextColumn, TimeRemainingColumn
from rich.table import Table as RichTable
from typer.core import TyperGroup

from . import config as cfg_mod
from . import converters  # noqa: F401
from . import deps
from . import engine
from . import history as hist
from .cli_common import OptionError, console, err_console, fail, fmt_bytes as _fmt_bytes, parse_options, split_tokens
from .cli_common import emit_json as _emit_json
from .formats import KINDS, detect_format, group_targets, normalize, suggest
from .converters.audio import FORMATS as AUDIO_FORMATS
from .registry import registry
from .ui_helpers import quality_label

_FAMILY_ORDER = ["document", "ebook", "data", "image", "ocr", "audio", "video", "subtitle", "3d_model", "font", "archive", "web"]
_MEDIA_EXTS = {"mp4", "mkv", "mov", "webm", "avi", "flv", "wmv", "mpeg", "mp3", "wav", "flac", "ogg", "aac", "m4a", "opus", "wma"}
_VIDEO_SITE_HINTS = ("youtube.com/", "youtu.be/", "vimeo.com/", "twitter.com/", "x.com/", "tiktok.com/", "soundcloud.com/", "twitch.tv/")


def _get_version() -> str:
    from . import __version__

    return __version__


def _loss_badge(lossiness: str) -> str:
    colour = "green" if lossiness == "lossless" else "yellow"
    return f"[{colour}]{quality_label(lossiness)}[/{colour}]"


class MorphGroup(TyperGroup):
    """Lets `morph <file> <target>` work without a `convert` subcommand: a first
    word that is not a command goes to the hidden `run` command."""

    def resolve_command(self, ctx, args):
        # A file that happens to be called "split" or "info" still wins when a target follows it.
        if args and (args[0] not in self.commands or (len(args) > 1 and args[0] != "run" and os.path.isfile(args[0]) and "." in args[0])):
            args = ["run", *args]
        return super().resolve_command(ctx, args)

    def parse_args(self, ctx, args):
        if args and args[0] in ("--version", "-v", "-V"):
            console.print(f"morph {_get_version()}")
            raise typer.Exit(0)
        downloading = "-d" in args or "--download" in args
        if args and args[0].startswith("-") and args[0] not in _ROOT_FLAGS and not downloading:
            args = ["run", *args]  # options may come before the file
        return super().parse_args(ctx, args)


_ROOT_FLAGS = {"-h", "--help", "--install-completion", "--show-completion"}

app = typer.Typer(
    name="morph",
    cls=MorphGroup,
    help="""Convert files from one format to another.

[bold]Convert[/bold]
  morph report.docx pdf              [dim]one file; the name follows the input[/dim]
  morph report.docx out/final.pdf    [dim]or say exactly where it goes[/dim]
  morph *.heic jpg                   [dim]many files at once[/dim]
  morph scan.jpg notes.docx all.pdf  [dim]several files combined into one[/dim]
  morph video.mp4                    [dim]see what a file can become, then choose[/dim]
  morph https://example.com md       [dim]a web page[/dim]

[bold]Options[/bold]
  --explain        [dim]show how it would be done, and the alternatives[/dim]
  --help           [dim]after a conversion: the options it has, e.g. morph a.mp4 gif --help[/dim]
  -o, --out        [dim]folder or file to write to[/dim]
  --if-exists      [dim]overwrite (default, undoable), rename or skip[/dim]
  --open           [dim]open the result[/dim]

Run [bold]morph[/bold] alone for the full-screen app, or [bold]morph gui[/bold] for the window.""",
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
    # A direct link to a media file is simply downloaded; anything else needs yt-dlp.
    return bool(dst_fmt in _MEDIA_EXTS and engine.format_of(url) == "url")


# ── config ────────────────────────────────────────────────────────────────────

@app.command("config", help="Generate, inspect, or locate ~/.morphrc scoped configuration.")
def config_cmd(
    show: bool = typer.Option(False, "--show", help="Show the currently loaded configuration."),
    path_only: bool = typer.Option(False, "--path", help="Print the config file path."),
    force: bool = typer.Option(False, "--force", help="Overwrite an existing ~/.morphrc."),
) -> None:
    cfg_path = cfg_mod.get_config_path()
    if path_only:
        typer.echo(str(cfg_path))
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
    tokens: List[str] = typer.Argument(None, help="Files, then the target file or format."),
    out: Optional[Path] = typer.Option(None, "-o", "--out", "--out-dir", "--output", help="Folder or file to write to."),
    to: Optional[str] = typer.Option(None, "--to", help="Target format or file, instead of giving it last."),
    js: bool = typer.Option(False, "--js", help="Render JavaScript on web pages."),
    audio: bool = typer.Option(False, "--audio", help="For media links, download only the sound."),
    quality_dl: str = typer.Option("best", "--dl-quality", help="For media links, video resolution ('1080', '720', 'best')."),
    backend: Optional[str] = typer.Option(None, "--backend", help="Use this converter."),
    intent: Optional[str] = typer.Option(None, "--intent", help="convert, extract, ocr, transcribe, qr, render, speak or vectorize."),
    no_cross_domain: bool = typer.Option(False, "--no-cross-domain", help="Do not chain converters of unrelated kinds."),
    if_exists: Optional[str] = typer.Option(None, "--if-exists", help="overwrite, skip or rename."),
    workers: int = typer.Option(4, "-w", "--workers", min=1, max=32, help="Files converted at the same time."),
    recursive: bool = typer.Option(False, "-r", "--recursive", help="Include subfolders."),
    yes: bool = typer.Option(False, "-y", "--yes", help="Install missing tools without asking."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Same as --explain."),
    explain: bool = typer.Option(False, "--explain", help="Show how it would be done without doing it."),
    verbose: bool = typer.Option(False, "--verbose", help="Show the commands being run."),
    verify: bool = typer.Option(False, "--verify", help="Show the SHA-256 checksum of the result."),
    json_out: bool = typer.Option(False, "--json", help="Machine-readable output."),
    debug: bool = typer.Option(False, "--debug", help="Show the commands when something fails."),
    quiet: bool = typer.Option(False, "-q", "--quiet", help="Only print errors."),
    open_after: bool = typer.Option(False, "--open", help="Open the result."),
) -> None:
    from . import cli_convert

    global_cfg = cfg_mod.resolve_global_config()
    if_exists = if_exists or str(global_cfg.get("if_exists") or "overwrite")
    if if_exists not in ("overwrite", "skip", "rename"):
        fail(f"--if-exists must be overwrite, skip or rename, not {if_exists!r}", json_out=json_out)
    tokens = list(tokens or [])

    links = [t for t in tokens if cli_convert.is_url(t)]
    if links and (audio or _is_media_url(links[0], _fmt_of(tokens[-1]) if len(tokens) > 1 else None)):
        rest = [t for t in tokens if t != links[0] and not t.startswith("-")]
        wanted = to or (rest[-1] if rest else None)
        target = Path(wanted) if wanted and Path(wanted).suffix else (out if out and out.suffix else None)
        only_sound = audio or (wanted is not None and normalize(wanted) in AUDIO_FORMATS)
        if dry_run or explain:
            plan = {"mode": "yt-dlp", "input": links[0], "output": str(target) if target else "auto", "audio": only_sound}
            _emit_json(plan) if json_out else console.print(f"Would download {links[0]} with yt-dlp.")
            return
        try:
            final = _download_with_ytdlp(links[0], output_path=target, audio=only_sound, quality=quality_dl, quiet=quiet, json_out=json_out)
        except Exception as exc:
            fail(f"Download failed: {exc}", json_out=json_out)
        if json_out:
            _emit_json({"success": True, "outputs": [str(final)]})
        elif not quiet:
            console.print(f"[success]✓[/success] [bold]{final}[/bold]")
        return

    cli_convert.run([*tokens, *(["--js"] if js else [])], cli_convert.Settings(
        out=out, to=to, backend=backend, intent=intent, cross_domain=not no_cross_domain, if_exists=if_exists,
        yes=yes or bool(global_cfg.get("yes")), explain=explain or dry_run, verbose=verbose, verify=verify or bool(global_cfg.get("verify")),
        json=json_out, debug=debug, quiet=quiet, open=open_after, workers=workers, recursive=recursive))


@app.command("info", help="Show what a file is and everything it can become.")
def info_cmd(
    file: Path = typer.Argument(..., help="Any file."),
    json_out: bool = typer.Option(False, "--json", help="Machine-readable output."),
) -> None:
    from .cli_convert import info

    info(file, json_out)


# ── batch ─────────────────────────────────────────────────────────────────────

@app.command(
    "batch",
    help="Convert multiple files in parallel. Last argument is the target format.",
    context_settings={"ignore_unknown_options": True, "allow_extra_args": True},
)
def batch_cmd(
    inputs: List[str] = typer.Argument(..., help="Glob patterns or directories. Last entry is the target format."),
    out_dir: Optional[Path] = typer.Option(None, "--out-dir", "-o", help="Output directory (default: alongside input)."),
    mirror: bool = typer.Option(False, "--mirror", help="Mirror input directory structure inside --out-dir."),
    rename: Optional[str] = typer.Option(None, "--rename", help="Filename template, e.g. '{stem}_audio'."),
    workers: int = typer.Option(4, "-w", "--workers", help="Parallel worker threads.", min=1, max=32),
    recursive: bool = typer.Option(False, "-r", "--recursive", help="Walk subdirectories."),
    skip_existing: bool = typer.Option(False, "--skip-existing", help="Skip files whose output already exists."),
    newer_only: bool = typer.Option(False, "--newer-only", help="Skip files whose output is newer than input."),
    if_exists: Optional[str] = typer.Option(None, "--if-exists", help="overwrite, skip or rename."),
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
    from .batch import collect_inputs, print_dry_run, run_batch, separate_outputs

    global_cfg = cfg_mod.resolve_global_config()
    policy = if_exists or str(global_cfg.get("if_exists") or "overwrite")
    try:
        names, option_tokens = split_tokens(list(inputs))
    except OptionError as exc:
        fail(str(exc), json_out=json_out)
    if len(names) < 2:
        fail("Give at least one input and a target format.", hint="Example: morph batch *.mp4 mp3", json_out=json_out)
    *patterns, target = names
    target_fmt = normalize(target)
    if target_fmt not in registry.all_formats():
        close = suggest(target, registry.all_formats())
        fail(f"Unknown target format: {target}", hint=f"Did you mean {close[0]}?" if close else "See: morph formats", json_out=json_out)

    base_dir = Path(patterns[0]).resolve() if mirror and out_dir and Path(patterns[0]).is_dir() else None
    try:
        jobs = collect_inputs(
            patterns, target_fmt, recursive=recursive, out_dir=out_dir, mirror=mirror, rename_template=rename, skip_existing=skip_existing,
            newer_only=newer_only, base_dir=base_dir, backend=backend, intent=intent, allow_cross_domain=not no_cross_domain,
            reprocess=bool(option_tokens),
        )
    except ValueError as exc:
        fail(str(exc), json_out=json_out)
    if not jobs:
        if json_out:
            _emit_json({"total": 0, "converted": 0, "failed": 0, "skipped": 0, "jobs": []})
        else:
            console.print("[warning]No matching files found.[/warning]")
        raise typer.Exit(0)

    specs = [opt for route in {tuple(j.conv_path) for j in jobs} for opt in registry.combined_options(list(route))]
    try:
        options, useless = parse_options(option_tokens, specs)
    except OptionError as exc:
        fail(str(exc), json_out=json_out)
    if useless and not json_out:
        err_console.print(f"[warning]![/warning] {', '.join(useless)} has no effect on these files.")
    if dry_run:
        separate_outputs(jobs)
        print_dry_run(jobs, target_fmt, json_out=json_out)
        raise typer.Exit(0)

    result = run_batch(
        jobs, target_fmt, options, console, workers=workers, fail_fast=fail_fast, error_log=error_log, quiet=quiet or json_out,
        assume_yes=yes or bool(global_cfg.get("yes")), verify=verify or bool(global_cfg.get("verify")), if_exists=policy,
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
        console.print(f"[success]✓[/success] [bold]{output_path}[/bold]  [muted]{len(entries)} files · {_fmt_bytes(output_path.stat().st_size)} · {elapsed:.1f}s[/muted]")


# ── formats ───────────────────────────────────────────────────────────────────

@app.command("formats", help="List formats morph can convert, optionally filtered by source format.")
def formats_cmd(
    source: Optional[str] = typer.Argument(None, help="A format (docx) or a file, to see what it can become."),
    all_routes: bool = typer.Option(False, "--all-routes", help="Show the steps and quality of every route."),
    json_out: bool = typer.Option(False, "--json", help="Machine-readable output."),
) -> None:
    by_family = registry.formats_by_family()
    if source:
        src = engine.format_of(source) if os.path.isfile(source) else normalize(source)
        targets = registry.reachable_targets(src, is_available=deps.edge_available)
        if json_out:
            _emit_json({
                dst: {
                    "route": " → ".join([src] + [s.dst for s in path]), "hops": len(path), "backends": [s.backend for s in path],
                    "intents": [s.intent for s in path], "lossiness": engine._worst_lossiness(path), "missing": deps.missing_requirements(path),
                }
                for dst, path in sorted(targets.items())
            })
            return
        if src not in registry.all_formats():
            close = suggest(source, registry.all_formats())
            fail(f"morph does not know the format {source}.", hint=f"Did you mean {close[0]}?" if close else "")
        if not all_routes:
            from .cli_convert import print_targets

            print_targets(source if os.path.isfile(source) else f".{src}", src)
            console.print(f"\n[muted]Steps and quality of each:[/muted] morph formats {src} --all-routes")
            return
        table = RichTable(box=box.SIMPLE, pad_edge=False)
        for name in ("Target", "Route", "Done by", "Quality"):
            table.add_column(name)
        for _kind, title, formats in group_targets(targets):
            table.add_row(f"[bold]{title}[/bold]", "", "", "")
            for dst in formats:
                path = targets[dst]
                missing = deps.missing_requirements(path)
                table.add_row(f"  {dst}", " → ".join([src] + [s.dst for s in path]), ", ".join(dict.fromkeys(s.backend for s in path)),
                              f"[warning]needs {', '.join(missing)}[/warning]" if missing else _loss_badge(engine._worst_lossiness(path)))
        console.print(table)
        return

    if json_out:
        backends, by_edges = registry.family_backends(), registry.edges_by_family(include_alternates=all_routes)
        _emit_json({
            "total_formats": len(registry.all_formats()),
            "total_primary_routes": len(registry._edges),
            "total_specs": len(registry.all_specs()),
            "families": {
                fam: {"formats": sorted(fmts), "backends": sorted(backends.get(fam, set())), "direct_routes": len(by_edges.get(fam, []))}
                for fam, fmts in sorted(by_family.items())
            },
        })
        return
    readable = {s.src for s in registry.all_specs()}
    writable = {s.dst for s in registry.all_specs()}
    console.print(f"\nmorph handles [bold]{len(registry.all_formats())}[/bold] formats.\n")
    grid = RichTable(box=None, show_header=False, pad_edge=False, padding=(0, 2, 1, 0))
    grid.add_column(style="bold", no_wrap=True)
    grid.add_column()
    for _kind, title, members in KINDS:
        known = [f for f in members if f in readable or f in writable]
        grid.add_row(title, " ".join(f if f in writable else f"[muted]{f}[/muted]" for f in known))
    console.print(grid)
    console.print("[muted]Dimmed formats can only be read. For one format: morph formats docx[/muted]")
    if all_routes:
        for family in sorted(by_family):
            console.print(f"  [muted]{family}: {', '.join(sorted(registry.family_backends().get(family, ())))}[/muted]")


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

    result = hist.undo_last(include_modified=include_modified)
    if not quiet:
        done = []
        if result.deleted:
            done.append(f"{len(result.deleted)} file(s) deleted")
        if result.restored:
            done.append(f"{len(result.restored)} overwritten file(s) restored")
        console.print(f"[success]✓[/success] Undid the last {entries[-1].mode} operation: {', '.join(done) or 'nothing left to remove'}")
        if result.kept_modified:
            console.print(f"  [warning]![/warning] Kept {len(result.kept_modified)} file(s) you changed since. Use --include-modified to remove them too.")
        for p in result.failed:
            console.print(f"  [error]✗[/error] Could not remove {p}; is it open in another program?")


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
    missing = [b["binary"] for b in report["binaries"] if not b["installed"] and b["binary"] in deps.UNLOCKS]
    if missing:
        console.print("[bold]Worth installing[/bold]")
        for name in missing:
            console.print(f"  morph deps install {name:<14} [muted]{deps.UNLOCKS[name]}[/muted]")
    else:
        console.print("[success]✓[/success] Every optional tool is installed.")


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
        console.print(f"[success]✓[/success] Created {len(outs)} PDF file(s) ({res['pages']} page(s))  → [accent]{outs[0].parent if len(outs) > 1 else outs[0]}[/accent]")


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
        console.print(f"[success]✓[/success] Clean copy written ({note})  → [accent]{output_file}[/accent]")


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

@app.command("gui", help="Open the desktop window, optionally with files already chosen.")
def gui_cmd(files: List[str] = typer.Argument(None, help="Files or folders to load.")) -> None:
    try:
        from .gui import run_gui
    except ImportError as exc:
        fail(f"The desktop window is not available: {exc}", hint="On Linux, install python3-tk.")
    run_gui([str(Path(f).absolute()) if not f.lower().startswith("http") else f for f in files or []])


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
            err_console.print(f"[error]✗[/error] Download failed: {exc}")
            raise typer.Exit(1)
        console.print(f"[success]✓[/success] [bold]{final}[/bold]")
        raise typer.Exit(0)

    if ctx.invoked_subcommand is None:
        from .tui import run_tui
        run_tui()


def entry() -> None:
    """Console script. The standalone binary re-runs itself as a worker through a hidden flag."""
    from .proc import WORKER_FLAG

    if len(sys.argv) > 1 and sys.argv[1] == WORKER_FLAG:
        from .workers import main as worker_main

        sys.exit(worker_main(sys.argv[2:]))
    app()


if __name__ == "__main__":
    entry()
