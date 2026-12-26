"""
batch.py — parallel batch conversion powered by morph.engine.

Features:
  • deterministic route planning per file (`--backend`, `--intent`, `--allow-cross-domain`)
  • pre-flight output collision detection (e.g. a.png + a.jpg -> a.webp)
  • per-route option parsing (not just the first file's route)
  • atomic writes, multi-output tracking, SHA-256 verification, safe history
  • Ctrl+C graceful cancellation & grouped error reporting
"""

from __future__ import annotations

import glob
import threading
import time
from collections import Counter
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from rich import box
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.table import Table as RichTable

from . import config as cfg_mod
from . import deps
from . import engine
from .history import generate_batch_id
from .registry import ConverterSpec, detect_format, registry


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
) -> list[Job]:
    """Resolve input patterns/directories into planned Job objects."""
    raw_files: list[Path] = []
    for pattern in patterns:
        p = Path(pattern)
        if p.is_dir():
            raw_files.extend(f for f in (p.rglob("*") if recursive else p.iterdir()) if f.is_file())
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

    target_fmt = target_fmt.lower().lstrip(".")
    raw_cfg = raw_config if raw_config is not None else cfg_mod.load_raw_config()[0]
    jobs: list[Job] = []

    for file in files:
        src_fmt = detect_format(file)
        if src_fmt == target_fmt:
            jobs.append(Job(
                input_path=file, output_path=file,
                src_fmt=src_fmt, dst_fmt=target_fmt, conv_path=[],
                state=JobState.SKIPPED, error="same format",
            ))
            continue

        output_path = _compute_output(
            file, target_fmt,
            out_dir=out_dir, mirror=mirror,
            rename_template=rename_template,
            base_dir=base_dir,
        )

        plan = engine.plan_conversion(
            file, output_path,
            src_fmt=src_fmt, dst_fmt=target_fmt,
            backend=backend, intent=intent,
            allow_cross_domain=allow_cross_domain,
            raw_config=raw_cfg,
            include_alternatives=False,
        )
        if plan is None:
            jobs.append(Job(
                input_path=file, output_path=file,
                src_fmt=src_fmt, dst_fmt=target_fmt, conv_path=[],
                state=JobState.SKIPPED, error=f"no route from .{src_fmt}",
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


def _compute_output(
    input_path: Path,
    target_fmt: str,
    *,
    out_dir: Optional[Path] = None,
    mirror: bool = False,
    rename_template: Optional[str] = None,
    base_dir: Optional[Path] = None,
) -> Path:
    stem = input_path.stem
    src_fmt = detect_format(input_path)

    if rename_template:
        try:
            name = rename_template.format(stem=stem, fmt=target_fmt, src_fmt=src_fmt) + f".{target_fmt}"
        except KeyError as exc:
            raise ValueError(
                f"Invalid --rename variable {exc}. Allowed: {{stem}}, {{fmt}}, {{src_fmt}}."
            ) from exc
    else:
        name = f"{stem}.{target_fmt}"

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

_STATUS_STYLE = {
    JobState.WAITING: "dim",
    JobState.RUNNING: "cyan",
    JobState.DONE:    "green",
    JobState.FAILED:  "red",
    JobState.SKIPPED: "yellow",
}


def _build_display(jobs: list[Job], target_fmt: str, elapsed: float) -> RichTable:
    done_count = sum(1 for j in jobs if j.state == JobState.DONE)
    fail_count = sum(1 for j in jobs if j.state == JobState.FAILED)
    skip_count = sum(1 for j in jobs if j.state == JobState.SKIPPED)
    total = len(jobs)

    tbl = RichTable(
        box=box.ROUNDED, border_style="cyan",
        title=f"morph batch — {total} files → {target_fmt}",
        title_style="bold cyan",
        caption=(
            f"[green]✓ {done_count}[/green]  "
            f"[red]✗ {fail_count}[/red]  "
            f"[yellow]⊘ {skip_count}[/yellow]  "
            f"[dim]⏱ {elapsed:.1f}s[/dim]"
        ),
        show_edge=True,
        pad_edge=True,
    )
    tbl.add_column("", width=2, no_wrap=True)
    tbl.add_column("File", style="white", ratio=3, no_wrap=True)
    tbl.add_column("Status", ratio=2, no_wrap=True)
    tbl.add_column("Time", justify="right", width=8, no_wrap=True)
    tbl.add_column("Size", justify="right", width=18, no_wrap=True)

    shown = jobs[:40]
    for j in shown:
        sym = _SYMBOLS[j.state]
        style = _STATUS_STYLE[j.state]

        name = j.input_path.name
        if len(name) > 35:
            name = name[:32] + "..."

        if j.state == JobState.DONE:
            status = "done" + (" ⚠" if j.warnings else "")
            time_str = f"{j.elapsed:.1f}s"
            in_s = _fmt_size(j.input_size)
            out_s = _fmt_size(j.output_size)
            size_str = f"{in_s} → {out_s}" if in_s else out_s
        elif j.state == JobState.RUNNING:
            status = "converting…"
            time_str = ""
            size_str = _fmt_size(j.input_size)
        elif j.state == JobState.FAILED:
            status = (j.error or "error").splitlines()[0]
            if len(status) > 30:
                status = status[:27] + "..."
            time_str = f"{j.elapsed:.1f}s"
            size_str = ""
        elif j.state == JobState.SKIPPED:
            status = j.error or "skipped"
            time_str = ""
            size_str = ""
        else:
            status = "waiting"
            time_str = ""
            size_str = ""

        tbl.add_row(sym, name, f"[{style}]{status}[/{style}]", time_str, size_str)

    if len(jobs) > len(shown):
        tbl.add_row("…", f"[dim]+{len(jobs) - len(shown)} more file(s)[/dim]", "", "", "")
    return tbl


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
    if collisions and if_exists == "overwrite" and not quiet:
        console.print(
            f"[warning]⚠ {len(collisions)} output filename collision(s) detected "
            f"(e.g. {next(iter(collisions)).name}). Use --rename or --if-exists rename to avoid overwrites.[/warning]"
        )

    convertible = [j for j in jobs if j.state == JobState.WAITING]
    result = BatchResult(
        total=len(jobs),
        skipped=sum(1 for j in jobs if j.state == JobState.SKIPPED),
        collisions=len(collisions),
        jobs=jobs,
    )

    if not convertible:
        if not quiet:
            console.print("[warning]No files to convert.[/warning]")
        return result

    needed: set[str] = set()
    for j in convertible:
        needed.update(registry.required_binaries(j.conv_path))
    if needed and not deps.ensure_all(sorted(needed), console, assume_yes=assume_yes):
        if not quiet:
            console.print("[error]✗ Required dependency not available — aborting batch.[/error]")
        for j in convertible:
            j.state = JobState.FAILED
            j.error = "missing required dependency"
        result.failed = len(convertible)
        result.errors = [(j.input_path.name, j.error or "") for j in convertible]
        return result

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

    if quiet:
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
        console.print()
        parts = [
            f"[green]✓ {result.converted} converted[/green]",
            f"[red]✗ {result.failed} failed[/red]",
        ]
        if result.skipped:
            parts.append(f"[yellow]⊘ {result.skipped} skipped[/yellow]")
        if result.warnings:
            parts.append(f"[yellow]⚠ {len(result.warnings)} warning(s)[/yellow]")
        parts.append(f"[dim]⏱ {result.elapsed:.1f}s[/dim]")
        console.print(Panel.fit("  ".join(parts), title="morph batch — complete", border_style="cyan"))

        if result.errors:
            grouped = Counter(err.splitlines()[0][:80] for _, err in result.errors)
            console.print()
            for msg, cnt in grouped.most_common(10):
                prefix = f"({cnt}×) " if cnt > 1 else ""
                console.print(f"  [red]✗[/red] {prefix}{msg}")

    return result
