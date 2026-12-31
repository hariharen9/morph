"""
engine.py — plans and runs conversions for every frontend.

The CLI, batch mode, TUI and GUI all call `plan_conversion()` and
`execute_plan()`, so they share the same guarantees:

  • routes prefer converters whose tools are installed on this machine
  • when a converter fails or writes nothing useful, the next-best route is
    tried automatically and the user is told what happened
  • results are built in a staging folder and moved into place only when
    complete, so a failure never leaves a broken or half-written file
  • a file that gets overwritten is backed up first, so undo can restore it
"""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import threading
import time
import urllib.parse
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Optional

from . import config as cfg_mod
from . import history as hist_mod
from . import deps
from .context import InputProblem, hop_context
from .formats import COMPOUND_EXTENSIONS, detect_format, kind_of, normalize, output_suffix
from .registry import ConversionResult, ConverterSpec, OptionSpec, registry

_MAX_ATTEMPTS = 4
_MAX_FAN_OUT = 1000


@dataclass
class EngineEvent:
    kind: str
    message: str = ""
    hop_index: int = 0
    hop_total: int = 0
    spec: Optional[ConverterSpec] = None
    progress: Optional[float] = None
    status: str = ""
    data: dict = field(default_factory=dict)


EventCallback = Callable[[EngineEvent], None]


@dataclass
class ConversionPlan:
    input_ref: str
    input_path: Path | str
    output_path: Path
    src_fmt: str
    dst_fmt: str
    path: list[ConverterSpec]
    alternatives: list[list[ConverterSpec]] = field(default_factory=list)
    required_binaries: list[str] = field(default_factory=list)
    combined_options: list[OptionSpec] = field(default_factory=list)
    default_options: dict[str, Any] = field(default_factory=dict)
    caveats: list[str] = field(default_factory=list)
    lossiness: str = "lossless"
    domain_hint: str = ""
    is_url_scrape: bool = False
    is_remote_file: bool = False
    missing: list[str] = field(default_factory=list)       # what must be installed before this can run
    better_with: list[str] = field(default_factory=list)   # tools that would give a better result
    allow_fallback: bool = True

    @property
    def hop_str(self) -> str:
        if not self.path:
            return f"{self.src_fmt} → {self.dst_fmt}"
        return " → ".join([self.src_fmt] + [s.dst for s in self.path])

    @property
    def is_lossy(self) -> bool:
        return any(s.lossy for s in self.path)

    @property
    def backends(self) -> list[str]:
        return list(dict.fromkeys(s.backend for s in self.path))

    def to_dict(self) -> dict[str, Any]:
        return {
            "input": str(self.input_ref),
            "output": str(self.output_path),
            "src_fmt": self.src_fmt,
            "dst_fmt": self.dst_fmt,
            "route": self.hop_str,
            "hops": [
                {
                    "src": s.src,
                    "dst": s.dst,
                    "backend": s.backend,
                    "intent": s.intent,
                    "family": s.family,
                    "lossiness": s.lossiness,
                    "requires_binary": s.requires_binary,
                    "multi_output": s.multi_output,
                    "caveats": list(s.caveats),
                }
                for s in self.path
            ],
            "alternatives": [
                {
                    "route": " → ".join([self.src_fmt] + [s.dst for s in alt]),
                    "backends": [s.backend for s in alt],
                    "intents": [s.intent for s in alt],
                    "lossiness": _worst_lossiness(alt),
                }
                for alt in self.alternatives
            ],
            "required_binaries": self.required_binaries,
            "lossiness": self.lossiness,
            "is_lossy": self.is_lossy,
            "domain_hint": self.domain_hint,
            "caveats": self.caveats,
            "missing": self.missing,
            "better_with": self.better_with,
        }


@dataclass
class ExecutionReport:
    plan: ConversionPlan
    success: bool
    outputs: list[Path] = field(default_factory=list)
    elapsed_s: float = 0.0
    input_size: int = 0
    output_size: int = 0
    rows: Optional[int] = None
    pages: Optional[int] = None
    duration: Optional[float] = None
    sha256: Optional[str] = None
    commands: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: Optional[str] = None
    failed_step: Optional[str] = None
    cancelled: bool = False
    skipped: bool = False
    dry_run: bool = False

    @property
    def output(self) -> Optional[Path]:
        return self.outputs[0] if self.outputs else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "skipped": self.skipped,
            "cancelled": self.cancelled,
            "dry_run": self.dry_run,
            "plan": self.plan.to_dict(),
            "outputs": [str(p) for p in self.outputs],
            "elapsed_s": round(self.elapsed_s, 3),
            "input_size": self.input_size,
            "output_size": self.output_size,
            "rows": self.rows,
            "pages": self.pages,
            "duration": self.duration,
            "sha256": self.sha256,
            "commands": self.commands,
            "warnings": self.warnings,
            "error": self.error,
            "failed_step": self.failed_step,
        }


_LOSS_ORDER = ["lossless", "metadata_loss", "visual_loss", "structural_loss"]


def _worst_lossiness(path: list[ConverterSpec]) -> str:
    if not path:
        return "lossless"
    return max((s.lossiness for s in path), key=lambda lv: _LOSS_ORDER.index(lv) if lv in _LOSS_ORDER else 3)


_WEB_PAGE_EXTS = {"html", "php", "url"}


def format_of(path_or_url: str | Path) -> str:
    s = str(path_or_url)
    low = s.lower()
    if low.startswith("http://") or low.startswith("https://"):
        parsed = urllib.parse.urlparse(low)
        ext = normalize(Path(parsed.path).suffix)
        if ext and ext not in _WEB_PAGE_EXTS and ext in registry.all_formats():
            return ext
        return "url"
    return detect_format(Path(path_or_url))


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


_INTENT_HINTS = {
    "ocr": "reads visible text with OCR",
    "transcribe": "turns speech into text",
    "speak": "reads the text aloud",
    "render": "draws the content as an image",
    "vectorize": "traces the image into shapes",
    "extract": "pulls out only the matching content",
    "qr": "works with QR codes and barcodes",
}


def _domain_hint_for(path: list[ConverterSpec]) -> str:
    hints = [_INTENT_HINTS[s.intent] for s in path if s.intent in _INTENT_HINTS]
    return ", then ".join(dict.fromkeys(hints))


def _resolve_unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix, parent = path.stem, path.suffix, path.parent
    # Handle compound suffixes like .tar.gz
    for ext in (".tar.gz", ".tar.bz2", ".tar.xz"):
        if path.name.lower().endswith(ext):
            stem = path.name[: -len(ext)]
            suffix = path.name[-len(ext) :]
            break
    n = 1
    while True:
        candidate = parent / f"{stem}_{n}{suffix}"
        if not candidate.exists():
            return candidate
        n += 1


def _looks_like_qr_request(input_ref: str | Path, src: str, dst: str) -> bool:
    """A text file holding just a link, converted to an image, means "make a QR code"."""
    if src != "txt" or kind_of(dst) != "image":
        return False
    try:
        p = Path(input_ref)
        if not p.is_file() or p.stat().st_size > 2048:
            return False
        lines = p.read_text(encoding="utf-8-sig").split()
    except (OSError, UnicodeDecodeError):
        return False
    return len(lines) == 1 and lines[0].lower().startswith(("http://", "https://", "wifi:", "mailto:", "tel:"))


def plan_conversion(
    input_ref: str | Path,
    output_path: Path,
    *,
    src_fmt: Optional[str] = None,
    dst_fmt: Optional[str] = None,
    backend: Optional[str] = None,
    intent: Optional[str] = None,
    allow_cross_domain: bool = True,
    raw_config: Optional[dict[str, Any]] = None,
    include_alternatives: bool = True,
    route: Optional[list[ConverterSpec]] = None,
    reprocess: bool = False,
) -> Optional[ConversionPlan]:
    """Build an inspectable ConversionPlan, or return None if no route exists.

    `route` forces an exact path (used by the route pickers). `reprocess` asks
    for a real pass even when source and target formats match, e.g. to shrink a
    JPEG with --quality.
    """
    src = normalize(src_fmt) if src_fmt else format_of(input_ref)
    dst = normalize(dst_fmt) if dst_fmt else format_of(output_path)
    is_url_scrape = src == "url"
    is_remote_file = str(input_ref).lower().startswith(("http://", "https://")) and not is_url_scrape

    better_with: list[str] = []
    if route is not None:
        path: Optional[list[ConverterSpec]] = list(route)
    elif src == dst:
        same = registry.direct(src, src) if reprocess else None
        path = [same] if same else []
    else:
        if not intent and not backend and _looks_like_qr_request(input_ref, src, dst):
            intent = "qr"
        find = dict(backend=backend, intent=intent, allow_cross_domain=allow_cross_domain)
        path = registry.find_path(src, dst, is_available=deps.edge_available, **find)
        if path:
            # Ignore what cannot simply be installed, such as Microsoft Office on Linux.
            ideal = registry.find_path(src, dst, is_available=lambda s: s.available is None or s.available(), **find)
            if ideal and [s.edge_id for s in ideal] != [s.edge_id for s in path]:
                better_with = deps.missing_requirements(ideal)
    if path is None:
        return None

    alternatives: list[list[ConverterSpec]] = []
    if include_alternatives and src != dst:
        chosen = tuple(s.edge_id for s in path)
        alternatives = [
            alt for alt in registry.find_alternatives(
                src, dst, allow_cross_domain=allow_cross_domain, is_available=deps.edge_available)
            if tuple(s.edge_id for s in alt) != chosen
        ]

    raw_cfg = raw_config if raw_config is not None else cfg_mod.load_raw_config()[0]
    return ConversionPlan(
        input_ref=str(input_ref),
        input_path=str(input_ref) if is_url_scrape else Path(input_ref),
        output_path=Path(output_path),
        src_fmt=src,
        dst_fmt=dst,
        path=path,
        alternatives=alternatives,
        required_binaries=registry.required_binaries(path),
        combined_options=registry.combined_options(path),
        default_options=cfg_mod.resolve_options_for_path(path, raw_cfg),
        caveats=list(dict.fromkeys(c for s in path for c in s.caveats)),
        lossiness=_worst_lossiness(path),
        domain_hint=_domain_hint_for(path),
        is_url_scrape=is_url_scrape,
        is_remote_file=is_remote_file,
        missing=deps.missing_requirements(path),
        better_with=better_with,
        allow_fallback=not (backend or intent or route is not None),
    )


def _same_file(a: Path | str, b: Path) -> bool:
    if isinstance(a, str) and a.lower().startswith(("http://", "https://")):
        return False
    try:
        return Path(a).resolve() == b.resolve()
    except OSError:
        return False


def _total_size(paths: list[Path]) -> int:
    total = 0
    for p in paths:
        try:
            total += p.stat().st_size
        except OSError:
            pass
    return total


def _split_name(name: str) -> tuple[str, str]:
    """('report', '.tar.gz') for 'report.tar.gz'."""
    for ext in COMPOUND_EXTENSIONS:
        if name.lower().endswith(ext):
            return name[: -len(ext)], name[-len(ext):]
    p = Path(name)
    return p.stem, p.suffix


_TEXT_OUTPUTS = {"txt", "md", "html", "csv", "tsv", "json", "jsonl", "yaml", "xml", "srt", "vtt", "ass", "rst", "adoc", "org", "latex"}


def _check_output(path: Path, fmt: str, spec: ConverterSpec) -> None:
    """Reject results that exist but are worthless, so a better route can be tried."""
    if not path.exists():
        raise RuntimeError(f"{spec.backend} reported success but wrote no output file.")
    if path.is_dir():
        return
    size = path.stat().st_size
    if size == 0:
        raise RuntimeError(f"{spec.backend} wrote an empty file.")
    if fmt in _TEXT_OUTPUTS and size < 4096 and not path.read_bytes().strip(b"\xef\xbb\xbf\x00 \t\r\n\x0c"):
        raise RuntimeError(f"{spec.backend} found no content to convert.")


def _hop_options(spec: ConverterSpec, supplied: dict[str, Any], raw_cfg: dict[str, Any]) -> dict[str, Any]:
    """Option precedence: supplied > scoped config > converter default."""
    configured = cfg_mod.resolve_options_for_spec(spec, raw_cfg)
    out: dict[str, Any] = {}
    for opt in spec.options:
        if supplied.get(opt.name) is not None:
            out[opt.name] = supplied[opt.name]
        else:
            out[opt.name] = configured.get(opt.name, opt.default)
    return out


class _HopFailed(Exception):
    def __init__(self, spec: ConverterSpec, index: int, cause: Exception):
        super().__init__(str(cause))
        self.spec, self.index, self.cause = spec, index, cause


@dataclass
class _Run:
    """Everything one execute_plan() call accumulates."""
    supplied: dict[str, Any]
    raw_cfg: dict[str, Any]
    emit: EventCallback
    cancel_event: Optional[threading.Event]
    commands: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def warn(self, message: str, **event: Any) -> None:
        if message and message not in self.warnings:
            self.warnings.append(message)
            self.emit(EngineEvent(kind="hop_warning", message=message, **event))

    def check_cancelled(self) -> None:
        if self.cancel_event is not None and self.cancel_event.is_set():
            raise InterruptedError("Conversion cancelled by user.")


def _run_route(run: _Run, route: list[ConverterSpec], source: Path | str, out_name: str,
               stage: Path, work: Path, existing: Path) -> tuple[list[Path], ConversionResult]:
    """Run every hop. Returns the finished files inside `stage` and the last result."""
    out_stem, out_suffix = _split_name(out_name)
    src_stem = out_stem if isinstance(source, str) else _split_name(Path(source).name)[0]
    # A temp download has a meaningless name; the output name describes it better.
    if src_stem.startswith("morph_dl_"):
        src_stem = out_stem
    inputs: list[Path | str] = [source]
    result: Optional[ConversionResult] = None
    source_empty = isinstance(source, Path) and source.is_file() and source.stat().st_size == 0

    for i, spec in enumerate(route):
        is_last = i == len(route) - 1
        where = {"hop_index": i, "hop_total": len(route), "spec": spec}
        if is_last:
            folder, stem, suffix = stage, out_stem, out_suffix
        else:
            folder, stem, suffix = work / f"hop{i}", src_stem, output_suffix(spec.dst)
            folder.mkdir()
        options = _hop_options(spec, run.supplied, run.raw_cfg)
        if spec.supports_progress:
            options["_progress"] = lambda frac, status="", _w=where: run.emit(EngineEvent(
                kind="hop_progress", progress=max(0.0, min(1.0, frac)), status=status, **_w))
        run.emit(EngineEvent(kind="hop_started", message=f"{spec.src} → {spec.dst} via {spec.backend}", **where))

        def on_command(cmd: str, _w=where) -> None:
            run.commands.append(cmd)
            run.emit(EngineEvent(kind="hop_command", message=cmd, **_w))

        produced: list[Path] = []
        rows = pages = None
        for j, item in enumerate(inputs[:_MAX_FAN_OUT]):
            run.check_cancelled()
            label = ""
            if len(inputs) > 1:  # an earlier hop made several files, e.g. one per page
                tail = Path(item).stem
                label = tail[len(src_stem):] if tail.startswith(src_stem) and tail != src_stem else f"_{j + 1:03d}"
            target = folder / f"{stem}{label}{suffix}"
            if is_last and options.get("append_to_existing") and existing.exists():
                shutil.copy2(existing, target)
            try:
                with hop_context(on_command=on_command, on_warning=lambda m, _w=where: run.warn(m, **_w),
                                 cancel_event=run.cancel_event):
                    result = spec.func(item, target, **options)
                for w in result.warnings:
                    run.warn(w, **where)
                for out in result.outputs:
                    if not source_empty:
                        _check_output(out, spec.dst, spec)
                    produced.append(out)
            except InterruptedError:
                raise
            except Exception as exc:
                raise _HopFailed(spec, i, exc) from exc
            rows = result.rows if rows is None else rows + (result.rows or 0)
            pages = result.pages if pages is None else pages + (result.pages or 0)
        if len(inputs) > _MAX_FAN_OUT:
            run.warn(f"Only the first {_MAX_FAN_OUT} of {len(inputs)} parts were converted.", **where)
        assert result is not None
        result.rows, result.pages = rows, pages
        inputs = list(produced)
        run.emit(EngineEvent(kind="hop_completed", message=f"{spec.src} → {spec.dst} complete", **where))

    assert result is not None
    return [Path(p) for p in inputs], result


def _publish(stage: Path, outputs: list[Path], target: Path, if_exists: str, backup: bool) -> tuple[list[Path], dict[str, str]]:
    """Move finished files from the staging folder to where the user wants them."""
    final: list[Path] = []
    backups: dict[str, str] = {}
    # Side files (extracted images, a model's .mtl) travel with the main result.
    known = set(outputs)
    extras = [p for p in sorted(stage.rglob("*")) if p.is_file() and p not in known and p.suffix.lower() != ".blend1"]
    for item in [*outputs, *extras]:
        dest = target.parent / item.relative_to(stage)
        if dest.exists():
            if if_exists == "skip":
                continue
            if if_exists == "rename" and item in known:
                dest = _resolve_unique_path(dest)
            elif backup and (kept := hist_mod.backup_file(dest)):
                backups[str(dest)] = str(kept)
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(item, dest)
        final.append(dest)
    return final, backups


def _same_kind_of_result(retry: list[ConverterSpec], original: list[ConverterSpec]) -> bool:
    """A fallback may differ in quality but not in nature.

    When a video cannot be re-encoded, a transcript read aloud is technically
    a route to mp4, but failing honestly is far better. Another direct
    converter for the same pair is always fine.
    """
    return len(retry) == 1 or {s.intent for s in retry} <= {s.intent for s in original} | {"convert"}


def _first_line(exc: BaseException) -> str:
    lines = [ln.strip() for ln in str(exc).splitlines() if ln.strip()]
    return lines[0] if lines else type(exc).__name__


def execute_plan(
    plan: ConversionPlan,
    options: Optional[dict[str, Any]] = None,
    *,
    on_event: Optional[EventCallback] = None,
    cancel_event: Optional[threading.Event] = None,
    if_exists: str = "overwrite",
    verify: bool = False,
    dry_run: bool = False,
    record_history: bool = True,
    mode: str = "single",
    batch_id: Optional[str] = None,
    raw_config: Optional[dict[str, Any]] = None,
    fallback: Optional[bool] = None,
) -> ExecutionReport:
    """Run a plan. Never raises for conversion problems; they are in the report.

    `fallback` controls whether other routes are tried after a failure. By
    default they are, unless the user forced a specific backend or route.
    """

    def emit(event: EngineEvent) -> None:
        if on_event is not None:
            on_event(event)

    emit(EngineEvent(kind="plan_created", message=plan.hop_str, data=plan.to_dict()))
    output_path = plan.output_path
    source = plan.input_path
    input_size = _total_size([Path(source)]) if not plan.is_url_scrape else 0

    def early(**kw: Any) -> ExecutionReport:
        return ExecutionReport(plan=plan, success=True, outputs=[output_path], input_size=input_size, **kw)

    if not plan.path and _same_file(source, output_path):
        return early(skipped=True, output_size=input_size,
                     warnings=["Source and destination are the same file; nothing to do."])
    if dry_run:
        return early(dry_run=True)
    if output_path.exists() and not _same_file(source, output_path):
        if if_exists == "skip":
            return early(skipped=True, warnings=[f"Skipped existing output: {output_path}"])
        if if_exists == "rename":
            output_path = _resolve_unique_path(output_path)
            emit(EngineEvent(kind="hop_warning", message=f"Output exists — renamed to {output_path.name}"))

    started = time.perf_counter()
    run = _Run(
        supplied=dict(options or {}),
        raw_cfg=raw_config if raw_config is not None else cfg_mod.load_raw_config()[0],
        emit=emit,
        cancel_event=cancel_event,
    )
    try_others = plan.allow_fallback if fallback is None else fallback
    route = plan.path
    failures: list[_HopFailed] = []
    outputs: list[Path] = []
    backups: dict[str, str] = {}
    result: Optional[ConversionResult] = None
    error: Optional[str] = None
    failed_step: Optional[str] = None
    cancelled = False
    stage: Optional[Path] = None

    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        while True:
            stage = Path(tempfile.mkdtemp(prefix=".morph_tmp_", dir=str(output_path.parent)))
            try:
                if not route:
                    staged = stage / output_path.name
                    shutil.copy2(str(source), str(staged))
                    done, result = [staged], ConversionResult(output=staged)
                    run.warn("Same format — copied file directly.")
                else:
                    with tempfile.TemporaryDirectory(prefix="morph_", ignore_cleanup_errors=True) as work:
                        done, result = _run_route(run, route, source, output_path.name, stage, Path(work), output_path)
                outputs, backups = _publish(stage, done, output_path, if_exists, record_history)
                break
            except _HopFailed as exc:
                failures.append(exc)
                retry = None
                if try_others and len(failures) < _MAX_ATTEMPTS and not isinstance(exc.cause, InputProblem):
                    blocked = {f.spec.edge_id for f in failures}
                    # Media tools fail on the file itself; other targets from it would fail too.
                    if exc.index == 0 and exc.spec.backend == "ffmpeg":
                        blocked |= {s.edge_id for s in registry.all_specs() if s.src == plan.src_fmt and s.backend == "ffmpeg"}
                    retry = registry.find_path(plan.src_fmt, plan.dst_fmt, exclude=blocked,
                                               is_available=deps.edge_available, require_available=True)
                    if retry and not _same_kind_of_result(retry, plan.path):
                        retry = None
                if not retry:
                    raise
                via = " → ".join([plan.src_fmt] + [s.dst for s in retry])
                run.warn(f"{exc.spec.backend} could not do {exc.spec.src} → {exc.spec.dst} ({_first_line(exc)[:140]}). "
                         f"Used {', '.join(dict.fromkeys(s.backend for s in retry))} instead ({via}).")
                route = retry
            finally:
                shutil.rmtree(stage, ignore_errors=True)
    except InterruptedError as exc:
        error, cancelled = str(exc) or "Conversion cancelled by user.", True
    except _HopFailed:
        # A problem with the file itself explains more than whichever tool gave up first.
        first = next((f for f in failures if isinstance(f.cause, InputProblem)), failures[0])
        error, failed_step = str(first.cause) or type(first.cause).__name__, f"{first.spec.src} → {first.spec.dst}"
        if len(failures) > 1 and not isinstance(first.cause, InputProblem):
            tried = ", ".join(dict.fromkeys(f.spec.backend for f in failures if f is not first))
            error += f"\nAlso tried: {tried}."
        run.warnings = [w for w in run.warnings if " instead (" not in w]
    except OSError as exc:
        error = f"Could not write to {output_path.parent}: {exc.strerror or exc}"

    elapsed = time.perf_counter() - started
    success = error is None
    if route is not plan.path:
        plan = replace(plan, path=route, lossiness=_worst_lossiness(route))
    out_size = _total_size(outputs) if success else 0
    sha_hex = None
    if success and verify and outputs and outputs[0].is_file():
        sha_hex = compute_sha256(outputs[0])

    if record_history:
        hist_mod.append_entry(hist_mod.make_entry(
            _absolute(plan.input_ref), plan.src_fmt,
            outputs[0] if outputs else output_path,
            plan.dst_fmt, plan.hop_str, ", ".join(plan.backends) or "copy",
            success, elapsed, mode=mode, batch_id=batch_id, error=error,
            outputs=[p.absolute() for p in outputs], warnings=run.warnings, commands=run.commands, sha256=sha_hex,
            extra={"backups": {str(Path(k).absolute()): v for k, v in backups.items()}} if backups else None,
        ))

    report = ExecutionReport(
        plan=plan, success=success, outputs=outputs if success else [], elapsed_s=elapsed,
        input_size=input_size, output_size=out_size,
        rows=result.rows if (result and success) else None,
        pages=result.pages if (result and success) else None,
        duration=result.duration if (result and success) else None,
        sha256=sha_hex, commands=run.commands, warnings=run.warnings,
        error=error, failed_step=failed_step, cancelled=cancelled,
        skipped=success and not outputs,
    )
    emit(EngineEvent(kind="finished", message="done" if success else (error or "failed"), data=report.to_dict()))
    return report


def _absolute(ref: str) -> str:
    return ref if ref.lower().startswith(("http://", "https://")) else str(Path(ref).absolute())


def convert(source: str | Path, target: str | Path, **options: Any) -> ExecutionReport:
    """Convert one file from Python: `morph.engine.convert("a.docx", "a.pdf")`."""
    from . import converters  # noqa: F401

    plan = plan_conversion(source, Path(target), include_alternatives=False)
    if plan is None:
        raise ValueError(f"No conversion route from {format_of(source)} to {format_of(target)}")
    return execute_plan(plan, options, record_history=False)
