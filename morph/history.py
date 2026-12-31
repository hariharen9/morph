"""
history.py — thread-safe persistent conversion log & safe undo.

Every conversion (CLI single, batch, pack, TUI, GUI) appends one JSON line to
~/.morph_history.jsonl. Entries record source, all produced output files,
route, backends, warnings, commands, timing, output mtimes, and status.
"""

from __future__ import annotations

import json
import shutil
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from .config import home_dir

HISTORY_FILE = home_dir() / ".morph_history.jsonl"
_LOCK = threading.Lock()


@dataclass
class HistoryEntry:
    ts: str
    src_path: str
    src_fmt: str
    dst_path: str
    dst_fmt: str
    route: str
    backend: str
    success: bool
    elapsed_s: float
    mode: str = "single"          # "single" | "batch" | "pack" | "tui" | "gui" | "download"
    batch_id: Optional[str] = None
    error: Optional[str] = None
    extra: dict = field(default_factory=dict)
    outputs: list[str] = field(default_factory=list)
    output_mtimes: dict[str, float] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    commands: list[str] = field(default_factory=list)
    sha256: Optional[str] = None

    def all_outputs(self) -> list[str]:
        if self.outputs:
            return list(self.outputs)
        return [self.dst_path] if self.dst_path else []


def _parse_entry(d: dict) -> HistoryEntry:
    dst_path = d.get("dst_path", "")
    outputs = d.get("outputs") or ([dst_path] if dst_path else [])
    return HistoryEntry(
        ts=d.get("ts", ""),
        src_path=d.get("src_path", ""),
        src_fmt=d.get("src_fmt", ""),
        dst_path=dst_path,
        dst_fmt=d.get("dst_fmt", ""),
        route=d.get("route", ""),
        backend=d.get("backend", ""),
        success=d.get("success", True),
        elapsed_s=d.get("elapsed_s", 0.0),
        mode=d.get("mode", "single"),
        batch_id=d.get("batch_id"),
        error=d.get("error"),
        extra=d.get("extra", {}),
        outputs=list(outputs),
        output_mtimes=dict(d.get("output_mtimes") or {}),
        warnings=list(d.get("warnings") or []),
        commands=list(d.get("commands") or []),
        sha256=d.get("sha256"),
    )


def _read_all_unlocked() -> list[HistoryEntry]:
    if not HISTORY_FILE.exists():
        return []
    entries: list[HistoryEntry] = []
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    d = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(d, dict):
                    entries.append(_parse_entry(d))
    except OSError:
        return []
    return entries


def _write_all_unlocked(entries: list[HistoryEntry]) -> None:
    try:
        HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            for e in entries:
                f.write(json.dumps(asdict(e), ensure_ascii=False) + "\n")
    except OSError:
        pass


def append_entry(entry: HistoryEntry) -> None:
    """Thread-safely append one entry to the history JSONL file."""
    with _LOCK:
        try:
            HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(HISTORY_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(asdict(entry), ensure_ascii=False) + "\n")
        except OSError:
            pass  # never let history I/O break a conversion


def read_entries(
    *,
    limit: int = 20,
    failed_only: bool = False,
    fmt_filter: Optional[str] = None,
) -> list[HistoryEntry]:
    """Read the last `limit` entries, optionally filtered."""
    with _LOCK:
        entries = _read_all_unlocked()

    filtered: list[HistoryEntry] = []
    for entry in entries:
        if failed_only and entry.success:
            continue
        if fmt_filter:
            norm = fmt_filter.lower().lstrip(".")
            if norm not in (entry.src_fmt.lower(), entry.dst_fmt.lower()):
                continue
        filtered.append(entry)
    return filtered[-limit:] if limit > 0 else filtered


def _select_last_group(entries: list[HistoryEntry]) -> tuple[list[HistoryEntry], list[HistoryEntry]]:
    if not entries:
        return [], []
    last_entry = entries[-1]
    if last_entry.batch_id:
        popped = [e for e in entries if e.batch_id == last_entry.batch_id]
        remaining = [e for e in entries if e.batch_id != last_entry.batch_id]
        return popped, remaining
    return [last_entry], entries[:-1]


def peek_last_operation() -> list[HistoryEntry]:
    """Inspect the last operation (single or batch) without modifying history."""
    with _LOCK:
        entries = _read_all_unlocked()
    popped, _ = _select_last_group(entries)
    return popped


def pop_last_operation() -> list[HistoryEntry]:
    """Remove and return all entries belonging to the last operation."""
    with _LOCK:
        entries = _read_all_unlocked()
        popped, remaining = _select_last_group(entries)
        if popped:
            _write_all_unlocked(remaining)
    return popped


def plan_undo(entries: list[HistoryEntry]) -> dict[str, list[Path]]:
    """Classify output files from `entries` for safe undo.

    Never marks a file for deletion if it matches an input `src_path`.
    Flags files modified since conversion (`modified`).
    """
    src_paths: set[str] = set()
    for e in entries:
        if e.src_path and not e.src_path.startswith(("http://", "https://")):
            try:
                src_paths.add(str(Path(e.src_path).resolve()))
            except OSError:
                src_paths.add(e.src_path)

    deletable: list[Path] = []
    modified: list[Path] = []
    missing: list[Path] = []
    protected: list[Path] = []
    seen: set[str] = set()

    for e in entries:
        if not e.success:
            continue
        for out_str in e.all_outputs():
            p = Path(out_str)
            try:
                key = str(p.resolve())
            except OSError:
                key = str(p)
            if key in seen:
                continue
            seen.add(key)

            if key in src_paths:
                protected.append(p)
                continue
            if not p.exists():
                missing.append(p)
                continue

            recorded_mtime = e.output_mtimes.get(out_str)
            if recorded_mtime is not None:
                try:
                    actual_mtime = p.stat().st_mtime
                    if abs(actual_mtime - recorded_mtime) > 2.0:
                        modified.append(p)
                        continue
                except OSError:
                    pass
            deletable.append(p)

    return {
        "deletable": deletable,
        "modified": modified,
        "missing": missing,
        "protected": protected,
    }


_MAX_BACKUP_BYTES = 512 * 1024 * 1024
_MAX_BACKUPS = 500


def _backup_dir() -> Path:
    return HISTORY_FILE.parent / ".morph_backups"


def backup_file(path: Path) -> Optional[Path]:
    """Keep a copy of a file that is about to be overwritten, so undo can restore it."""
    try:
        if not path.is_file() or path.stat().st_size > _MAX_BACKUP_BYTES:
            return None
        root = _backup_dir()
        slot = root / f"{datetime.now():%Y%m%d%H%M%S%f}-{uuid.uuid4().hex[:4]}"
        slot.mkdir(parents=True)
        shutil.copy2(path, slot / path.name)
        for old in sorted(d for d in root.iterdir() if d.is_dir())[:-_MAX_BACKUPS]:
            shutil.rmtree(old, ignore_errors=True)
        return slot / path.name
    except OSError:
        return None


@dataclass
class UndoResult:
    entries: list[HistoryEntry] = field(default_factory=list)
    deleted: list[Path] = field(default_factory=list)
    restored: list[Path] = field(default_factory=list)
    kept_modified: list[Path] = field(default_factory=list)
    protected: list[Path] = field(default_factory=list)
    failed: list[Path] = field(default_factory=list)


def undo_last(*, include_modified: bool = False) -> UndoResult:
    """Undo the last operation: delete what it created and restore what it overwrote."""
    entries = peek_last_operation()
    result = UndoResult(entries=entries)
    if not entries:
        return result
    plan = plan_undo(entries)
    result.protected = plan["protected"]
    result.kept_modified = [] if include_modified else plan["modified"]
    backups: dict[str, str] = {}
    for e in entries:
        backups.update(e.extra.get("backups") or {})
    for p in plan["deletable"] + (plan["modified"] if include_modified else []):
        try:
            p.unlink(missing_ok=True)
            if p.parent.name.endswith("_media") and not any(p.parent.iterdir()):
                p.parent.rmdir()
            backup = Path(backups[str(p)]) if str(p) in backups else None
            if backup and backup.is_file():
                shutil.move(str(backup), str(p))
                result.restored.append(p)
            else:
                result.deleted.append(p)
        except OSError:
            result.failed.append(p)
    pop_last_operation()
    return result


def clear() -> bool:
    """Delete the history file. Returns True if it existed."""
    with _LOCK:
        shutil.rmtree(_backup_dir(), ignore_errors=True)
        if HISTORY_FILE.exists():
            HISTORY_FILE.unlink()
            return True
    return False


def make_entry(
    src_path: Path | str,
    src_fmt: str,
    dst_path: Path | str,
    dst_fmt: str,
    route: str,
    backend: str,
    success: bool,
    elapsed_s: float,
    *,
    mode: str = "single",
    batch_id: Optional[str] = None,
    error: Optional[str] = None,
    outputs: Optional[list[Path | str]] = None,
    warnings: Optional[list[str]] = None,
    commands: Optional[list[str]] = None,
    sha256: Optional[str] = None,
    extra: Optional[dict] = None,
) -> HistoryEntry:
    """Helper to build a HistoryEntry capturing output mtimes for safe undo."""
    out_list = [str(p) for p in (outputs if outputs else ([dst_path] if dst_path else []))]
    mtimes: dict[str, float] = {}
    if success:
        for out_str in out_list:
            try:
                p = Path(out_str)
                if p.exists():
                    mtimes[out_str] = p.stat().st_mtime
            except OSError:
                pass
    return HistoryEntry(
        ts=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        src_path=str(src_path),
        src_fmt=src_fmt,
        dst_path=str(out_list[0] if out_list else dst_path),
        dst_fmt=dst_fmt,
        route=route,
        backend=backend,
        success=success,
        elapsed_s=round(elapsed_s, 3),
        mode=mode,
        batch_id=batch_id,
        error=error,
        extra=dict(extra or {}),
        outputs=out_list,
        output_mtimes=mtimes,
        warnings=list(warnings or []),
        commands=list(commands or []),
        sha256=sha256,
    )


def generate_batch_id() -> str:
    """Collision-free unique id for grouping batch/multi-file entries."""
    return f"b-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
