"""
converters/archives.py — archives and comic books, and packing any file.

Converting an archive unpacks it into a private folder and packs it again.
Entries that would land outside that folder, and links, are refused.
Creating RAR files needs WinRAR's own software, so rar is read-only.
"""

from __future__ import annotations

import tarfile
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from ..context import InputProblem
from ..registry import WILDCARD, ConversionResult, OptionSpec, register

# tarfile compression mode suffix (empty string = uncompressed tar)
_TAR_MODES = {"tar": "", "tar.gz": "gz", "tar.bz2": "bz2", "tar.xz": "xz"}
RW_FORMATS = ["zip", *_TAR_MODES, "7z"]
_PICTURES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}

OPTIONS = [
    OptionSpec("strip_top_level", ("--strip-top-level",), "Drop the folder that wraps everything, if there is one.",
               default=False, action="store_true"),
    OptionSpec("password", ("--password",), "Password of the source archive."),
]


def _validate_member_path(dst_dir: Path, member_name: str) -> None:
    """Reject archive members that attempt path traversal (zip-slip)."""
    root = dst_dir.resolve()
    if not (root / member_name).resolve().is_relative_to(root):
        raise RuntimeError(f"Blocked unsafe archive path traversal entry: {member_name!r}")


def _extract(input_path: Path, dst_dir: Path, fmt: str, password: str | None = None) -> None:
    if fmt in ("zip", "cbz"):
        with zipfile.ZipFile(input_path) as zf:
            for info in zf.infolist():
                _validate_member_path(dst_dir, info.filename)
                if ((info.external_attr >> 16) & 0o170000) == 0o120000:
                    raise RuntimeError(f"Blocked symlink entry in archive: {info.filename!r}")
            zf.extractall(dst_dir, pwd=password.encode() if password else None)
    elif fmt in _TAR_MODES:
        with tarfile.open(input_path, f"r:{_TAR_MODES[fmt]}") as tf:
            tf.extractall(dst_dir, filter="data")
    elif fmt == "7z":
        import py7zr

        with py7zr.SevenZipFile(input_path, mode="r", password=password) as sz:
            for name in sz.getnames():
                _validate_member_path(dst_dir, name)
            sz.extractall(path=dst_dir)
    elif fmt in ("rar", "cbr"):
        import rarfile

        with rarfile.RarFile(input_path) as rf:
            for info in rf.infolist():
                _validate_member_path(dst_dir, info.filename)
            rf.extractall(path=dst_dir, pwd=password)
    else:
        raise ValueError(f"Unsupported source archive format: {fmt!r}")


def _pack(files: list[tuple[Path, str]], output_path: Path, fmt: str) -> None:
    if fmt in ("zip", "cbz"):
        # Comic pages are already compressed.
        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED if fmt == "zip" else zipfile.ZIP_STORED, strict_timestamps=False) as zf:
            for path, name in files:
                zf.write(path, name)
    elif fmt in _TAR_MODES:
        with tarfile.open(output_path, f"w:{_TAR_MODES[fmt]}") as tf:
            for path, name in files:
                tf.add(path, name)
    elif fmt == "7z":
        import py7zr

        with py7zr.SevenZipFile(output_path, mode="w") as sz:
            for path, name in files:
                sz.write(path, name)


def _repack(input_path: Path, output_path: Path, *, src: str, dst: str, strip_top_level: bool = False,
            password: str | None = None, **_: Any) -> ConversionResult:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        try:
            _extract(input_path, root, src, password)
        except Exception as exc:
            text = str(exc).lower()
            if "password" in text or "encrypted" in text:
                raise InputProblem("Wrong password." if password else "This archive needs a password. Give it with --password.") from exc
            if isinstance(exc, (zipfile.BadZipFile, tarfile.ReadError)) or type(exc).__name__ in ("Bad7zFile", "NotRarFile", "BadRarFile"):
                raise InputProblem(f"This {src} archive is damaged or is not really a {src} file.") from exc
            raise
        entries = list(root.iterdir())
        if strip_top_level and len(entries) == 1 and entries[0].is_dir():
            root = entries[0]
        files = [(f, f.relative_to(root).as_posix()) for f in sorted(root.rglob("*")) if f.is_file()]
        if dst == "cbz" and src != "cbr":
            files = [(f, n) for f, n in files if f.suffix.lower() in _PICTURES]
            if not files:
                raise InputProblem("A comic book needs pictures, and there are none in this archive.")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        _pack(files, output_path, dst)
    return ConversionResult(output=output_path, extra={"files": len(files)})


_SOURCES = [*RW_FORMATS, "rar", "cbz", "cbr"]
for _src in _SOURCES:
    for _dst in (*RW_FORMATS, "cbz"):
        if _dst != _src:
            register(
                _src, _dst, backend={"7z": "py7zr", "rar": "rarfile", "cbr": "rarfile"}.get(_src, "native"), family="archive",
                description=f"{_src} → {_dst}", options=OPTIONS, lossiness="structural_loss" if _dst == "cbz" and _src != "cbr" else "lossless",
                terminal=_dst == "cbz" and _src != "cbr",
                requires_module={"7z": "py7zr", "rar": "rarfile", "cbr": "rarfile"}.get(_src) or ("py7zr" if _dst == "7z" else None),
            )(lambda i, o, _s=_src, _d=_dst, **opts: _repack(i, o, src=_s, dst=_d, **opts))


def _wrap(input_path: Path, output_path: Path, *, dst: str, **_: Any) -> ConversionResult:
    _pack([(input_path, input_path.name)], output_path, dst)
    return ConversionResult(output=output_path)


for _src in ("jpg", "png", "webp", "gif", "avif"):
    register(_src, "cbz", backend="native", family="archive", description=f"{_src} → cbz (a comic with one page)", terminal=True)(
        lambda i, o, **opts: _wrap(i, o, dst="cbz"))

# Anything can go into an archive.
for _dst in RW_FORMATS:
    register(WILDCARD, _dst, backend="native", family="archive", description=f"any file → {_dst} (packed as it is)", terminal=True,
             requires_module="py7zr" if _dst == "7z" else None)(lambda i, o, _d=_dst, **opts: _wrap(i, o, dst=_d))
