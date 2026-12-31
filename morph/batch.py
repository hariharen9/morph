"""
batch.py — parallel batch conversion powered by morph.engine.

Features:
  • one planned route per file, so mixed folders work
  • outputs that would overwrite each other, or a source file, get distinct names
  • per-route option parsing (not just the first file's route)
  • atomic writes, multi-output tracking, SHA-256 verification, safe history
  • Ctrl+C graceful cancellation & grouped error reporting
"""

from __future__ import annotations

import glob
import json
import os
import threading
import time
from collections import Counter
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from rich import box
from rich.console import Console, Group
from rich.live import Live
from rich.progress_bar import ProgressBar
from rich.table import Table as RichTable
from rich.text import Text

from . import config as cfg_mod
from . import deps
from . import engine
from .formats import detect_format, normalize, output_suffix
from .history import generate_batch_id
from .registry import ConverterSpec, registry


class JobState(Enum):
    WAITING = "waiting"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class Job:
    input_path: Path
    output_path: Path
    src_fmt: str
    dst_fmt: str
    conv_path: list[ConverterSpec]
    plan: Optional[engine.ConversionPlan] = None
    state: JobState = JobState.WAITING
    elapsed: float = 0.0
    error: Optional[str] = None
    warnings: list[str] = field(default_factory=list)
    outputs: list[Path] = field(default_factory=list)
    input_size: int = 0
    output_size: int = 0
    sha256: Optional[str] = None


@dataclass
class BatchResult:
    total: int = 0
    converted: int = 0
    failed: int = 0
    skipped: int = 0
    collisions: int = 0
    elapsed: float = 0.0
    errors: list[tuple[str, str]] = field(default_factory=list)
    warnings: list[tuple[str, str]] = field(default_factory=list)
    jobs: list[Job] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "converted": self.converted,
            "failed": self.failed,
            "skipped": self.skipped,
            "collisions": self.collisions,
            "elapsed_s": round(self.elapsed, 3),
            "errors": [{"file": f, "error": e} for f, e in self.errors],
            "warnings": [{"file": f, "warning": w} for f, w in self.warnings],
            "jobs": [
                {
                    "input": str(j.input_path),
                    "outputs": [str(p) for p in (j.outputs or ([j.output_path] if j.state == JobState.DONE else []))],
                    "src_fmt": j.src_fmt,
                    "dst_fmt": j.dst_fmt,
                    "state": j.state.value,
                    "elapsed_s": round(j.elapsed, 3),
                    "input_size": j.input_size,
                    "output_size": j.output_size,
                    "sha256": j.sha256,
                    "warnings": j.warnings,
                    "error": j.error,
                }
                for j in self.jobs
            ],
        }


def collect_inputs(
    patterns: list[str],
    target_fmt: str,
    *,
    recursive: bool = False,
    out_dir: Optional[Path] = None,
    mirror: bool = False,
    rename_template: Optional[str] = None,
    skip_existing: bool = False,
    newer_only: bool = False,
    base_dir: Optional[Path] = None,
    backend: Optional[str] = None,
    intent: Optional[str] = None,
    allow_cross_domain: bool = True,
    raw_config: Optional[dict[str, Any]] = None,
    reprocess: bool = False,
) -> list[Job]:
    """Resolve input patterns/directories into planned Job objects.

    `reprocess` also converts files already in the target format, e.g. to
    shrink a folder of JPEGs with --quality.
    """
    raw_files: list[Path] = []
    for pattern in patterns:
        p = Path(pattern)
        if p.is_dir():
            raw_files.extend(sorted(f for f in (p.rglob("*") if recursive else p.iterdir()) if f.is_file() and not f.name.startswith(".")))
        elif p.is_file():  # before globbing: names like 'photo [1].png' look like patterns
            raw_files.append(p)
        else:
            expanded = glob.glob(pattern, recursive=recursive)
            raw_files.extend(Path(f) for f in expanded if Path(f).is_file())

    seen: set[Path] = set()
    files: list[Path] = []
    for f in raw_files:
        resolved = f.resolve()
        if resolved not in seen:
            seen.add(resolved)
            files.append(f)

    target_fmt = normalize(target_fmt)
    raw_cfg = raw_config if raw_config is not None else cfg_mod.load_raw_config()[0]
    jobs: list[Job] = []

    for file in files:
        src_fmt = detect_format(file)
        if src_fmt == target_fmt and not (reprocess and registry.direct(src_fmt, src_fmt)):
            jobs.append(Job(
                input_path=file, output_path=file,
                src_fmt=src_fmt, dst_fmt=target_fmt, conv_path=[],
                state=JobState.SKIPPED, error=f"already {target_fmt}",
            ))
            continue

        output_path = _compute_output(
            file, target_fmt,
            out_dir=out_dir, mirror=mirror,
            rename_template=rename_template,
            base_dir=base_dir,
        )
        if output_path.absolute() == file.absolute():
            output_path = output_path.with_name(f"{output_path.stem}_new{output_path.suffix}")

        plan = engine.plan_conversion(
            file, output_path,
            src_fmt=src_fmt, dst_fmt=target_fmt,
            backend=backend, intent=intent,
            allow_cross_domain=allow_cross_domain,
            raw_config=raw_cfg,
            include_alternatives=False,
            reprocess=reprocess,
        )
        if plan is None:
            jobs.append(Job(
                input_path=file, output_path=file,
                src_fmt=src_fmt, dst_fmt=target_fmt, conv_path=[],
                state=JobState.SKIPPED, error=f"{src_fmt or 'this file'} cannot become {target_fmt}",
            ))
            continue

        if skip_existing and output_path.exists():
            jobs.append(Job(
                input_path=file, output_path=output_path,
                src_fmt=src_fmt, dst_fmt=target_fmt, conv_path=plan.path, plan=plan,
                state=JobState.SKIPPED, error="output exists",
            ))
            continue

        if newer_only and output_path.exists():
            if output_path.stat().st_mtime >= file.stat().st_mtime:
                jobs.append(Job(
                    input_path=file, output_path=output_path,
                    src_fmt=src_fmt, dst_fmt=target_fmt, conv_path=plan.path, plan=plan,
                    state=JobState.SKIPPED, error="output is newer",
                ))
                continue

        jobs.append(Job(
            input_path=file, output_path=output_path,
            src_fmt=src_fmt, dst_fmt=target_fmt, conv_path=plan.path, plan=plan,
            input_size=file.stat().st_size if file.exists() else 0,
        ))

    return jobs


def detect_collisions(jobs: list[Job]) -> dict[Path, list[Job]]:
    """Return output paths claimed by more than one WAITING job."""
    buckets: dict[str, list[Job]] = {}
    for j in jobs:
        if j.state != JobState.WAITING:
            continue
        try:
            key = str(j.output_path.resolve()).lower()
        except OSError:
            key = str(j.output_path).lower()
        buckets.setdefault(key, []).append(j)
    return {group[0].output_path: group for group in buckets.values() if len(group) > 1}


def separate_outputs(jobs: list[Job]) -> int:
    """Give outputs that would overwrite each other, or one of the sources, their own names.

    photo.png and photo.jpg both become photo.webp, so they turn into
    photo_png.webp and photo_jpg.webp. Returns how many were renamed.
    """
    def key(p: Path) -> str:
        return os.path.normcase(os.path.abspath(p))

    sources = {key(j.input_path) for j in jobs}
    claimed = {key(p) for p, group in detect_collisions(jobs).items()}
    taken = {key(j.output_path) for j in jobs if j.state == JobState.WAITING}
    renamed = 0
    for j in jobs:
        if j.state != JobState.WAITING or not (key(j.output_path) in claimed or key(j.output_path) in sources):
            continue
        stem, suffix = engine._split_name(j.output_path.name)
        candidate, n = j.output_path.with_name(f"{stem}_{j.src_fmt}{suffix}"), 1
        while key(candidate) in taken | sources:
            n += 1
            candidate = j.output_path.with_name(f"{stem}_{j.src_fmt}_{n}{suffix}")
        taken.add(key(candidate))
        j.output_path = candidate
        if j.plan:
            j.plan.output_path = candidate
        renamed += 1
    return renamed


def print_dry_run(jobs: list[Job], target_fmt: str, *, json_out: bool = False, console: Optional[Console] = None) -> None:
    if json_out:
        print(json.dumps({
            "dry_run": True, "target": target_fmt, "collisions": len(detect_collisions(jobs)),
            "jobs": [{"input": str(j.input_path), "output": str(j.output_path), "state": j.state.value, "error": j.error} for j in jobs],
        }, indent=2, ensure_ascii=False))
        return
    from rich.markup import escape

    from .cli_common import console as default

    console = console or default
    table = RichTable(box=box.SIMPLE, pad_edge=False)
    for name in ("File", "Becomes", "Route"):
        table.add_column(name)
    for j in jobs:
        if j.state == JobState.WAITING:
            table.add_row(escape(str(j.input_path)), escape(str(j.output_path.name)), " → ".join([j.src_fmt] + [s.dst for s in j.conv_path]))
        else:
            table.add_row(f"[dim]{escape(str(j.input_path))}[/dim]", "[dim]skipped[/dim]", f"[dim]{j.error}[/dim]")
    console.print(table)
    console.print(f"[dim]{sum(j.state == JobState.WAITING for j in jobs)} of {len(jobs)} files would be converted. Nothing was written.[/dim]")


def _compute_output(
    input_path: Path,
    target_fmt: str,
    *,
    out_dir: Optional[Path] = None,
    mirror: bool = False,
    rename_template: Optional[str] = None,
    base_dir: Optional[Path] = None,
) -> Path:
    stem = engine._split_name(input_path.name)[0]
    src_fmt = detect_format(input_path)
    suffix = output_suffix(target_fmt)

    if rename_template:
        try:
            name = rename_template.format(stem=stem, fmt=target_fmt, src_fmt=src_fmt) + suffix
        except KeyError as exc:
            raise ValueError(
                f"Invalid --rename variable {exc}. Allowed: {{stem}}, {{fmt}}, {{src_fmt}}."
            ) from exc
    else:
        name = stem + suffix

    if out_dir:
        if mirror and base_dir:
            try:
                rel = input_path.parent.resolve().relative_to(base_dir.resolve())
            except ValueError:
                rel = Path()
            dest = out_dir / rel / name
        else:
            dest = out_dir / name
        return dest

    return input_path.parent / name


def _convert_one(
    job: Job,
    options_dict: dict[str, Any],
    lock: threading.Lock,
    *,
    batch_id: Optional[str] = None,
    if_exists: str = "overwrite",
    verify: bool = False,
    record_history: bool = True,
    mode: str = "batch",
    cancel_event: Optional[threading.Event] = None,
    raw_config: Optional[dict[str, Any]] = None,
) -> Job:
    with lock:
        job.state = JobState.RUNNING

    plan = job.plan or engine.plan_conversion(
        job.input_path, job.output_path,
        src_fmt=job.src_fmt, dst_fmt=job.dst_fmt,
        raw_config=raw_config, include_alternatives=False,
    )
    if plan is None:
        with lock:
            job.state = JobState.FAILED
            job.error = f"no route from .{job.src_fmt}"
        return job

    # Filter options relevant to this job's route so unrelated route flags don't interfere
    route_names = {opt.name for opt in plan.combined_options}
    job_opts = {k: v for k, v in options_dict.items() if k in route_names and v is not None}

    report = engine.execute_plan(
        plan,
        job_opts,
        cancel_event=cancel_event,
        if_exists=if_exists,
        verify=verify,
        record_history=record_history,
        mode=mode,
        batch_id=batch_id,
        raw_config=raw_config,
    )

    with lock:
        job.elapsed = report.elapsed_s
        job.warnings = report.warnings
        job.sha256 = report.sha256
        if report.skipped:
            job.state = JobState.SKIPPED
            job.error = report.warnings[0] if report.warnings else "skipped"
        elif report.success:
            job.state = JobState.DONE
            job.outputs = report.outputs
            job.output_size = report.output_size
        else:
            job.state = JobState.FAILED
            job.error = report.error or "conversion failed"

    return job


def _fmt_size(n: int) -> str:
    if n <= 0:
        return ""
    val = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024:
            return f"{val:.1f}{unit}" if unit != "B" else f"{int(val)}{unit}"
        val /= 1024
    return f"{val:.1f}TB"


_SYMBOLS = {
    JobState.WAITING: "[dim]·[/dim]",
    JobState.RUNNING: "[cyan]▶[/cyan]",
    JobState.DONE:    "[green]✓[/green]",
    JobState.FAILED:  "[red]✗[/red]",
    JobState.SKIPPED: "[yellow]⊘[/yellow]",
}

def _build_display(jobs: list[Job], target_fmt: str, elapsed: float) -> Group:
    """A progress bar plus the files that matter now: running, failed, then the latest finished."""
    count = Counter(j.state for j in jobs)
    finished = count[JobState.DONE] + count[JobState.FAILED] + count[JobState.SKIPPED]
    table = RichTable(box=None, show_header=False, pad_edge=False, padding=(0, 2, 0, 0))
    table.add_column(width=1, no_wrap=True)
    table.add_column(ratio=3, no_wrap=True, overflow="ellipsis")
    table.add_column(ratio=3, no_wrap=True, overflow="ellipsis", style="dim")
    running = [j for j in jobs if j.state == JobState.RUNNING]
    failed = [j for j in jobs if j.state == JobState.FAILED]
    done = [j for j in jobs if j.state == JobState.DONE]
    for j in [*done[-6:], *failed[-6:], *running[:12]]:
        note = ("converting…" if j.state == JobState.RUNNING else (j.error or "failed").splitlines()[0] if j.state == JobState.FAILED
                else f"{_fmt_size(j.input_size)} → {_fmt_size(j.output_size)}, {j.elapsed:.1f}s")
        table.add_row(_SYMBOLS[j.state], Text(j.input_path.name), Text(note))
    bar = RichTable.grid(padding=(0, 2, 0, 0))
    failures = f"  [red]{count[JobState.FAILED]} failed[/red]" if count[JobState.FAILED] else ""
    bar.add_row(ProgressBar(total=len(jobs), completed=finished, width=32), f"{finished} of {len(jobs)} → {target_fmt}  [dim]{elapsed:.0f}s[/dim]{failures}")
    return Group(table, bar)


def run_batch(
    jobs: list[Job],
    target_fmt: str,
    options_dict: dict[str, Any],
    console: Console,
    *,
    workers: int = 4,
    fail_fast: bool = False,
    error_log: Optional[Path] = None,
    quiet: bool = False,
    assume_yes: bool = False,
    verify: bool = False,
    if_exists: str = "overwrite",
    mode: str = "batch",
    cancel_event: Optional[threading.Event] = None,
) -> BatchResult:
    """Execute all WAITING jobs in parallel via morph.engine."""
    batch_id = generate_batch_id()
    lock = threading.Lock()
    start_time = time.perf_counter()
    raw_cfg = cfg_mod.load_raw_config()[0]

    collisions = detect_collisions(jobs)
    separate_outputs(jobs)

    convertible = [j for j in jobs if j.state == JobState.WAITING]
    result = BatchResult(
        total=len(jobs),
        skipped=sum(1 for j in jobs if j.state == JobState.SKIPPED),
        collisions=len(collisions),
        jobs=jobs,
    )

    if not convertible:
        if not quiet:
            reasons = Counter(j.error for j in jobs)
            console.print("[yellow]Nothing to convert.[/yellow]" + (f" {reasons.most_common(1)[0][0]}." if reasons else ""))
        return result

    # Files whose tool is missing fail on their own; the others still run.
    lacking = {need for j in convertible for need in deps.missing_requirements(j.conv_path)}
    if not quiet or assume_yes:
        lacking = {n for n in lacking if n.startswith("pip ") or not deps.ensure(n, console, assume_yes=assume_yes)}
    for j in convertible:
        blocked = [n for n in deps.missing_requirements(j.conv_path) if n in lacking]
        if blocked:
            j.state, j.error = JobState.FAILED, f"needs {', '.join(blocked)}"
    convertible = [j for j in convertible if j.state == JobState.WAITING]

    err_fh = None
    if error_log:
        try:
            error_log.parent.mkdir(parents=True, exist_ok=True)
            err_fh = open(error_log, "a", encoding="utf-8")
        except OSError:
            if not quiet:
                console.print(f"[warning]Could not open error log: {error_log}[/warning]")

    stop_flag = cancel_event or threading.Event()

    def _submit_and_track(executor: ThreadPoolExecutor) -> None:
        futures: dict[Future, Job] = {}
        try:
            for j in convertible:
                if stop_flag.is_set():
                    break
                f = executor.submit(
                    _convert_one, j, options_dict, lock,
                    batch_id=batch_id,
                    if_exists=if_exists,
                    verify=verify,
                    mode=mode,
                    cancel_event=stop_flag,
                    raw_config=raw_cfg,
                )
                futures[f] = j

            for future in as_completed(futures):
                j = futures[future]
                try:
                    future.result()
                except Exception as exc:
                    with lock:
                        j.state = JobState.FAILED
                        j.error = str(exc)

                if j.state == JobState.FAILED:
                    if err_fh:
                        try:
                            err_fh.write(f"{j.input_path}: {j.error}\n")
                            err_fh.flush()
                        except OSError:
                            pass
                    if fail_fast:
                        stop_flag.set()
        except KeyboardInterrupt:
            stop_flag.set()
            if not quiet:
                console.print("\n[warning]Cancelling remaining batch jobs…[/warning]")

    if quiet or not console.is_terminal:
        with ThreadPoolExecutor(max_workers=workers) as executor:
            _submit_and_track(executor)
    else:
        _done = threading.Event()
        with Live(
            _build_display(jobs, target_fmt, 0),
            console=console, refresh_per_second=5, transient=False,
        ) as live:
            def _refresh_loop() -> None:
                while not _done.is_set():
                    live.update(_build_display(jobs, target_fmt, time.perf_counter() - start_time))
                    _done.wait(0.2)
                live.update(_build_display(jobs, target_fmt, time.perf_counter() - start_time))

            refresh_thread = threading.Thread(target=_refresh_loop, daemon=True)
            refresh_thread.start()
            with ThreadPoolExecutor(max_workers=workers) as executor:
                _submit_and_track(executor)
            _done.set()
            refresh_thread.join(timeout=2)

    if err_fh:
        err_fh.close()

    result.converted = sum(1 for j in jobs if j.state == JobState.DONE)
    result.failed = sum(1 for j in jobs if j.state == JobState.FAILED)
    result.skipped = sum(1 for j in jobs if j.state == JobState.SKIPPED)
    result.elapsed = time.perf_counter() - start_time
    result.errors = [(j.input_path.name, j.error or "unknown") for j in jobs if j.state == JobState.FAILED]
    result.warnings = [
        (j.input_path.name, w)
        for j in jobs
        for w in j.warnings
    ]

    if not quiet:
        from rich.markup import escape

        before = sum(j.input_size for j in jobs if j.state == JobState.DONE)
        after = sum(j.output_size for j in jobs if j.state == JobState.DONE)
        parts = [f"[green]✓ {result.converted} converted[/green]"]
        if result.failed:
            parts.append(f"[red]{result.failed} failed[/red]")
        if result.skipped:
            parts.append(f"[yellow]{result.skipped} skipped[/yellow]")
        console.print("  ".join(parts) + f"  [dim]{_fmt_size(before)} → {_fmt_size(after)} · {result.elapsed:.1f}s[/dim]")
        skipped = Counter(j.error or "" for j in jobs if j.state == JobState.SKIPPED)
        for reason, cnt in skipped.most_common(3):
            console.print(f"  [yellow]–[/yellow] {cnt} skipped: {escape(reason)}")
        for name, err in result.errors[:10]:
            console.print(f"  [red]✗[/red] {escape(name)}: {escape(err.splitlines()[0][:160])}")
        if len(result.errors) > 10:
            console.print(f"  [dim]and {len(result.errors) - 10} more; use --error-log to save them all[/dim]")
        for warning, cnt in Counter(w for _, w in result.warnings).most_common(3):
            console.print(f"  [yellow]![/yellow] {escape(warning)}" + (f" [dim]({cnt} files)[/dim]" if cnt > 1 else ""))

    return result
