"""
engine.py — single shared planning & execution engine for morph.

CLI, Batch, TUI, and GUI all go through `plan_conversion()` and
`execute_plan()` so every frontend gets identical:
  • deterministic multi-edge route selection (with alternatives)
  • scoped ~/.morphrc option resolution
  • atomic writes for single-file outputs (temp file + os.replace)
  • accurate multi-output tracking (e.g. multi-sheet CSV, multi-page PDF zip)
  • transparent event stream (hop start/command/progress/warning/done)
  • SHA-256 verification, size deltas, cancellation, and history logging
"""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import threading
import time
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from . import config as cfg_mod
from . import history as hist_mod
from .context import hop_context
from .registry import ConversionResult, ConverterSpec, OptionSpec, detect_format, registry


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


def format_of(path_or_url: str | Path) -> str:
    s = str(path_or_url)
    low = s.lower()
    if low.startswith("http://") or low.startswith("https://"):
        parsed = urllib.parse.urlparse(low)
        ext = Path(parsed.path).suffix.lstrip(".")
        if ext and ext in registry.all_formats():
            return ext
        return "url"
    return detect_format(Path(path_or_url))


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _domain_hint_for(path: list[ConverterSpec]) -> str:
    if not path:
        return ""
    start_fam = path[0].family
    end_fam = path[-1].family
    if start_fam == end_fam:
        return ""
    if start_fam in ("document", "web") and end_fam == "data":
        return "extracts tabular data only"
    if start_fam == "data" and end_fam == "document":
        return "renders data as a document"
    if start_fam == "video" and end_fam == "audio":
        return "extracts audio track only"
    if start_fam == "video" and end_fam == "subtitle":
        return "extracts subtitle track only"
    if start_fam == "document" and end_fam == "image":
        return "renders document pages to image"
    if start_fam == "3d_model" and end_fam == "image":
        return "renders 3D scene headlessly"
    if end_fam == "ocr":
        return "extracts text via OCR"
    return f"cross-domain: {start_fam} → {end_fam}"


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
) -> Optional[ConversionPlan]:
    """Build a complete, inspectable ConversionPlan or return None if no route exists."""
    src = src_fmt or format_of(input_ref)
    dst = dst_fmt or format_of(output_path)
    is_url_scrape = src == "url"
    is_remote_file = str(input_ref).lower().startswith(("http://", "https://")) and not is_url_scrape

    path = registry.find_path(
        src, dst,
        backend=backend,
        intent=intent,
        allow_cross_domain=allow_cross_domain,
    )
    if path is None:
        return None

    alternatives: list[list[ConverterSpec]] = []
    if include_alternatives:
        all_alts = registry.find_alternatives(src, dst, allow_cross_domain=allow_cross_domain)
        primary_sig = tuple(s.edge_id for s in path)
        alternatives = [alt for alt in all_alts if tuple(s.edge_id for s in alt) != primary_sig]

    raw_cfg = raw_config if raw_config is not None else cfg_mod.load_raw_config()[0]
    default_options = cfg_mod.resolve_options_for_path(path, raw_cfg)
    combined = registry.combined_options(path)
    caveats: list[str] = []
    for s in path:
        for c in s.caveats:
            if c not in caveats:
                caveats.append(c)

    return ConversionPlan(
        input_ref=str(input_ref),
        input_path=str(input_ref) if is_url_scrape else Path(input_ref),
        output_path=Path(output_path),
        src_fmt=src,
        dst_fmt=dst,
        path=path,
        alternatives=alternatives,
        required_binaries=registry.required_binaries(path),
        combined_options=combined,
        default_options=default_options,
        caveats=caveats,
        lossiness=_worst_lossiness(path),
        domain_hint=_domain_hint_for(path),
        is_url_scrape=is_url_scrape,
        is_remote_file=is_remote_file,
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
            if p.exists():
                total += p.stat().st_size
        except OSError:
            pass
    return total


def _atomic_suffix(path: Path) -> str:
    low = path.name.lower()
    for ext in (".tar.gz", ".tar.bz2", ".tar.xz"):
        if low.endswith(ext):
            return path.name[-len(ext) :]
    return path.suffix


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
) -> ExecutionReport:
    """Execute a ConversionPlan atomically with structured transparency events."""

    def emit(event: EngineEvent) -> None:
        if on_event is not None:
            on_event(event)

    emit(EngineEvent(kind="plan_created", message=plan.hop_str, data=plan.to_dict()))

    output_path = plan.output_path
    input_size = 0
    if not plan.is_url_scrape and not plan.is_remote_file:
        try:
            p = Path(plan.input_path)
            if p.exists():
                input_size = p.stat().st_size
        except OSError:
            pass

    # Handle same-format no-op (e.g. morph a.png b.png)
    if not plan.path:
        if _same_file(plan.input_path, output_path):
            return ExecutionReport(
                plan=plan, success=True, skipped=True, outputs=[output_path],
                input_size=input_size, output_size=input_size,
                warnings=["Source and destination are the same file; nothing to do."],
            )
        if dry_run:
            return ExecutionReport(plan=plan, success=True, dry_run=True, outputs=[output_path], input_size=input_size)
        if output_path.exists() and if_exists == "skip":
            return ExecutionReport(plan=plan, success=True, skipped=True, outputs=[output_path], input_size=input_size)
        if output_path.exists() and if_exists == "rename":
            output_path = _resolve_unique_path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(plan.input_path), str(output_path))
        return ExecutionReport(
            plan=plan, success=True, outputs=[output_path],
            input_size=input_size, output_size=_total_size([output_path]),
            warnings=["Same format — copied file directly."],
        )

    if dry_run:
        return ExecutionReport(plan=plan, success=True, dry_run=True, outputs=[output_path], input_size=input_size)

    # Output collision handling
    if output_path.exists() and not _same_file(plan.input_path, output_path):
        if if_exists == "skip":
            return ExecutionReport(
                plan=plan, success=True, skipped=True, outputs=[output_path],
                input_size=input_size,
                warnings=[f"Skipped existing output: {output_path}"],
            )
        if if_exists == "rename":
            output_path = _resolve_unique_path(output_path)
            emit(EngineEvent(kind="hop_warning", message=f"Output exists — renamed to {output_path.name}"))

    t_start = time.perf_counter()
    all_commands: list[str] = []
    all_warnings: list[str] = []
    raw_cfg = raw_config if raw_config is not None else cfg_mod.load_raw_config()[0]
    supplied = dict(options or {})

    current_input: Path | str = plan.input_path
    final_result: Optional[ConversionResult] = None
    produced_outputs: list[Path] = []
    failed_step: Optional[str] = None
    error_msg: Optional[str] = None
    cancelled = False
    sha_hex: Optional[str] = None

    try:
        with tempfile.TemporaryDirectory(prefix="morph_") as tmpdir:
            tmp_root = Path(tmpdir)
            total_hops = len(plan.path)

            for i, spec in enumerate(plan.path):
                if cancel_event is not None and cancel_event.is_set():
                    cancelled = True
                    raise InterruptedError("Conversion cancelled by user.")

                is_last = i == total_hops - 1
                step_label = f"{spec.src} → {spec.dst}"

                # For single-output final hops, write to a sibling temp file and
                # atomically os.replace() onto output_path on success.
                atomic_tmp: Optional[Path] = None
                if is_last:
                    output_path.parent.mkdir(parents=True, exist_ok=True)
                    if spec.multi_output:
                        hop_out = output_path
                    else:
                        fd, tmp_name = tempfile.mkstemp(
                            prefix=".morph_tmp_",
                            suffix=_atomic_suffix(output_path),
                            dir=str(output_path.parent),
                        )
                        os.close(fd)
                        atomic_tmp = Path(tmp_name)
                        atomic_tmp.unlink(missing_ok=True)
                        hop_out = atomic_tmp
                else:
                    hop_out = tmp_root / f"hop_{i}.{spec.dst}"

                # Option precedence: supplied > scoped config > spec default
                hop_cfg = cfg_mod.resolve_options_for_spec(spec, raw_cfg)
                hop_options: dict[str, Any] = {}
                for opt in spec.options:
                    if opt.name in supplied and supplied[opt.name] is not None:
                        hop_options[opt.name] = supplied[opt.name]
                    elif opt.name in hop_cfg:
                        hop_options[opt.name] = hop_cfg[opt.name]
                    elif opt.name in supplied:
                        hop_options[opt.name] = supplied[opt.name]
                    else:
                        hop_options[opt.name] = opt.default

                if spec.supports_progress:
                    def _on_progress(frac: float, status: str, _i=i, _t=total_hops, _s=spec) -> None:
                        emit(EngineEvent(
                            kind="hop_progress",
                            hop_index=_i,
                            hop_total=_t,
                            spec=_s,
                            progress=max(0.0, min(1.0, frac)),
                            status=status,
                        ))
                    hop_options["_progress"] = _on_progress

                emit(EngineEvent(
                    kind="hop_started",
                    message=f"{step_label} via {spec.backend}",
                    hop_index=i,
                    hop_total=total_hops,
                    spec=spec,
                ))

                def _on_cmd(cmd_str: str, _i=i, _t=total_hops, _s=spec) -> None:
                    all_commands.append(cmd_str)
                    emit(EngineEvent(
                        kind="hop_command",
                        message=cmd_str,
                        hop_index=_i,
                        hop_total=_t,
                        spec=_s,
                    ))

                def _on_warn(warn_str: str, _i=i, _t=total_hops, _s=spec) -> None:
                    if warn_str not in all_warnings:
                        all_warnings.append(warn_str)
                    emit(EngineEvent(
                        kind="hop_warning",
                        message=warn_str,
                        hop_index=_i,
                        hop_total=_t,
                        spec=_s,
                    ))

                try:
                    with hop_context(on_command=_on_cmd, on_warning=_on_warn) as hctx:
                        res = spec.func(current_input, hop_out, **hop_options)
                except Exception:
                    if atomic_tmp is not None:
                        atomic_tmp.unlink(missing_ok=True)
                    failed_step = step_label
                    raise

                for w in res.warnings:
                    if w not in all_warnings:
                        all_warnings.append(w)
                        emit(EngineEvent(kind="hop_warning", message=w, hop_index=i, hop_total=total_hops, spec=spec))
                for c in res.commands:
                    if c not in all_commands:
                        all_commands.append(c)

                if is_last:
                    if atomic_tmp is not None:
                        # Check whether converter wrote to atomic_tmp or redirected (e.g. .zip)
                        if res.output == atomic_tmp and atomic_tmp.exists():
                            os.replace(str(atomic_tmp), str(output_path))
                            final_outputs = [output_path]
                        elif res.output != atomic_tmp and res.output.exists():
                            # Converter intentionally changed extension (e.g. multi-page PDF -> .zip)
                            if atomic_tmp.exists():
                                atomic_tmp.unlink(missing_ok=True)
                            redirected_target = output_path.with_suffix(res.output.suffix)
                            if res.output != redirected_target:
                                os.replace(str(res.output), str(redirected_target))
                                final_outputs = [redirected_target]
                            else:
                                final_outputs = [res.output]
                            msg = f"Output written as {final_outputs[0].name} (converter redirected extension)."
                            if msg not in all_warnings:
                                all_warnings.append(msg)
                                emit(EngineEvent(kind="hop_warning", message=msg, hop_index=i, hop_total=total_hops, spec=spec))
                        elif atomic_tmp.exists():
                            os.replace(str(atomic_tmp), str(output_path))
                            final_outputs = [output_path]
                        else:
                            failed_step = step_label
                            raise RuntimeError(f"{spec.backend} reported success but wrote no output file.")
                    else:
                        final_outputs = list(res.outputs) if res.outputs else [res.output]
                    produced_outputs = final_outputs
                    res.output = final_outputs[0]
                    res.outputs = final_outputs
                else:
                    current_input = res.output

                final_result = res
                emit(EngineEvent(
                    kind="hop_completed",
                    message=f"{step_label} complete",
                    hop_index=i,
                    hop_total=total_hops,
                    spec=spec,
                ))

    except InterruptedError as exc:
        error_msg = str(exc)
        cancelled = True
    except Exception as exc:
        error_msg = str(exc)

    elapsed = time.perf_counter() - t_start
    success = error_msg is None and not cancelled
    out_size = _total_size(produced_outputs) if success else 0

    if success and verify and produced_outputs and produced_outputs[0].exists():
        try:
            sha_hex = compute_sha256(produced_outputs[0])
        except OSError:
            pass

    if record_history and not dry_run:
        entry = hist_mod.make_entry(
            plan.input_ref,
            plan.src_fmt,
            produced_outputs[0] if produced_outputs else output_path,
            format_of(produced_outputs[0]) if produced_outputs else plan.dst_fmt,
            plan.hop_str,
            ", ".join(plan.backends),
            success,
            elapsed,
            mode=mode,
            batch_id=batch_id,
            error=error_msg,
            outputs=produced_outputs if success else [],
            warnings=all_warnings,
            commands=all_commands,
            sha256=sha_hex,
        )
        hist_mod.append_entry(entry)

    report = ExecutionReport(
        plan=plan,
        success=success,
        outputs=produced_outputs if success else [],
        elapsed_s=elapsed,
        input_size=input_size,
        output_size=out_size,
        rows=final_result.rows if (final_result and success) else None,
        pages=final_result.pages if (final_result and success) else None,
        duration=final_result.duration if (final_result and success) else None,
        sha256=sha_hex,
        commands=all_commands,
        warnings=all_warnings,
        error=error_msg,
        failed_step=failed_step,
        cancelled=cancelled,
    )
    emit(EngineEvent(kind="finished", message="done" if success else (error_msg or "failed"), data=report.to_dict()))
    return report
