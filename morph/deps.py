"""
deps.py — detects, probes, and safely installs external binaries.

Design rules:
  • morph NEVER installs anything silently. Every install shows the exact
    command first and asks for confirmation (unless -y is explicitly passed).
  • Install commands are stored as argv lists (`install_argv`) — never run
    through `shell=True` or fragile `shlex.split` on Windows.
  • Package manager + package name are resolved per OS.
  • `doctor_report()` checks both external binaries and key Python/native
    capabilities so `morph doctor` tells the full truth about what works.
"""

from __future__ import annotations

import ctypes.util
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm

from .context import format_command

# ── package manager registry ──────────────────────────────────────────────

_MANAGERS_BY_OS = {
    "Darwin":  ["brew", "port"],
    "Linux":   ["apt", "dnf", "pacman", "zypper", "apk"],
    "Windows": ["winget", "choco", "scoop"],
}

_INSTALL_ARGV: dict[str, list[str]] = {
    "brew":   ["brew", "install", "{pkg}"],
    "port":   ["sudo", "port", "install", "{pkg}"],
    "apt":    ["sudo", "apt", "install", "-y", "{pkg}"],
    "dnf":    ["sudo", "dnf", "install", "-y", "{pkg}"],
    "pacman": ["sudo", "pacman", "-S", "--noconfirm", "{pkg}"],
    "zypper": ["sudo", "zypper", "install", "-y", "{pkg}"],
    "apk":    ["sudo", "apk", "add", "{pkg}"],
    "winget": ["winget", "install", "--id", "{pkg}", "-e"],
    "choco":  ["choco", "install", "{pkg}", "-y"],
    "scoop":  ["scoop", "install", "{pkg}"],
}

_PACKAGE_NAMES: dict[str, dict[str, str]] = {
    "ffmpeg": {"winget": "Gyan.FFmpeg", "scoop": "ffmpeg"},
    "pandoc": {"winget": "JohnMacFarlane.Pandoc"},
    "tesseract": {"winget": "UB-Mannheim.TesseractOCR"},
    "ebook-convert": {
        "apt": "calibre", "dnf": "calibre", "pacman": "calibre",
        "brew": "calibre", "winget": "calibre.calibre", "choco": "calibre",
    },
    "soffice": {
        "apt": "libreoffice", "dnf": "libreoffice", "pacman": "libreoffice-fresh",
        "brew": "libreoffice", "winget": "TheDocumentFoundation.LibreOffice",
        "choco": "libreoffice-fresh",
    },
    "wkhtmltopdf": {"winget": "wkhtmltopdf.wkhtmltox"},
    "gtk3": {
        "winget": "tschoonj.GTKForWindows",
        "choco": "gtk-runtime",
        "scoop": "gtk",
        "brew": "pango",
        "apt": "libpango-1.0-0",
        "pacman": "pango",
        "dnf": "pango",
    },
}

_VERSION_ARGS: dict[str, list[str]] = {
    "ffmpeg": ["-version"],
    "pandoc": ["--version"],
    "tesseract": ["--version"],
    "ebook-convert": ["--version"],
    "soffice": ["--version"],
    "jupyter": ["--version"],
    "wkhtmltopdf": ["--version"],
}

_WHY = {
    "pandoc": "converts between document formats (docx, md, html, epub, ...)",
    "ffmpeg": "converts audio, video, GIFs, and extracts media streams",
    "soffice": "converts legacy office formats (doc, xls, ppt) via LibreOffice",
    "wkhtmltopdf": "renders documents to PDF (lightweight PDF engine)",
    "xelatex": "renders documents to PDF with full LaTeX/typography support",
    "ebook-convert": "converts ebook formats (epub, mobi, azw3) — part of Calibre",
    "jupyter": "exports Jupyter notebooks (.ipynb) via nbconvert",
    "tesseract": "performs OCR text extraction from images and scanned PDFs",
    "playwright": "installs headless Chromium to render JavaScript pages (for --js)",
    "gtk3": "provides Cairo/Pango/GObject libraries required by WeasyPrint/CairoSVG",
}


@dataclass
class DependencyStatus:
    binary: str
    installed: bool
    manager: Optional[str]
    install_cmd: Optional[str]
    install_argv: Optional[list[str]] = None
    path: Optional[str] = None
    version: Optional[str] = None
    health_ok: bool = True
    health_note: str = ""
    why: str = ""


def _build_argv(mgr: str, pkg: str) -> list[str]:
    template = _INSTALL_ARGV[mgr]
    return [part.format(pkg=pkg) for part in template]


def detect_package_manager() -> Optional[str]:
    system = platform.system()
    for mgr in _MANAGERS_BY_OS.get(system, []):
        if shutil.which(mgr):
            return mgr
    return None


_path_refreshed = False


def _refresh_windows_path() -> None:
    """Pull the latest PATH from the Windows Registry into this process."""
    if platform.system() != "Windows":
        return
    import winreg

    new_paths: list[str] = []
    for root, subkey in (
        (winreg.HKEY_LOCAL_MACHINE, r"System\CurrentControlSet\Control\Session Manager\Environment"),
        (winreg.HKEY_CURRENT_USER, r"Environment"),
    ):
        try:
            with winreg.OpenKey(root, subkey) as key:
                val, _ = winreg.QueryValueEx(key, "Path")
                new_paths.extend(p for p in val.split(os.pathsep) if p)
        except Exception:
            pass

    well_known = [
        r"C:\Program Files\Tesseract-OCR",
        r"C:\Program Files (x86)\Tesseract-OCR",
        r"C:\Program Files\wkhtmltopdf\bin",
        r"C:\Program Files (x86)\wkhtmltopdf\bin",
        r"C:\Program Files\LibreOffice\program",
        r"C:\Program Files (x86)\LibreOffice\program",
        r"C:\Program Files\Calibre2",
    ]
    for p in well_known:
        if os.path.exists(p):
            new_paths.append(p)

    existing = {p.lower() for p in os.environ.get("PATH", "").split(os.pathsep) if p}
    additions = [p for p in new_paths if p.lower() not in existing]
    if additions:
        os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + os.pathsep.join(additions)


def find_binary(binary: str) -> Optional[str]:
    global _path_refreshed
    found = shutil.which(binary)
    if found:
        return found
    if platform.system() == "Windows" and not _path_refreshed:
        _refresh_windows_path()
        _path_refreshed = True
        return shutil.which(binary)
    return None


def is_installed(binary: str) -> bool:
    if binary in ("gtk3", "playwright"):
        return check(binary).installed
    if binary == "jupyter":
        return find_binary("jupyter") is not None or importlib.util.find_spec("nbconvert") is not None
    return find_binary(binary) is not None


def _probe_version(binary: str, path: str) -> Optional[str]:
    args = _VERSION_ARGS.get(binary)
    if not args:
        return None
    try:
        res = subprocess.run(
            [path, *args],
            capture_output=True, text=True, timeout=5, errors="replace",
        )
        out = (res.stdout or res.stderr or "").strip()
        return out.splitlines()[0][:100] if out else None
    except Exception:
        return None


def _check_gtk3() -> DependencyStatus:
    why = _WHY.get("gtk3", "")
    installed = False
    note = ""
    try:
        if platform.system() == "Windows":
            _refresh_windows_path()
        lib = ctypes.util.find_library("gobject-2.0") or ctypes.util.find_library("libgobject-2.0-0")
        if lib:
            installed = True
            note = f"found {lib}"
        else:
            import weasyprint  # noqa: F401
            installed = True
            note = "weasyprint import succeeded"
    except Exception as exc:
        note = str(exc).splitlines()[0][:120] if str(exc) else "missing"

    if installed:
        return DependencyStatus("gtk3", True, None, None, None, None, None, True, note, why)

    system = platform.system()
    active_mgr = detect_package_manager()
    argv: Optional[list[str]] = None
    mgr: Optional[str] = active_mgr

    if system == "Windows":
        if active_mgr == "choco":
            argv = ["choco", "install", "gtk-runtime", "-y"]
        elif active_mgr == "scoop":
            argv = ["scoop", "install", "gtk"]
        else:
            mgr = "winget"
            argv = ["winget", "install", "--id", "tschoonj.GTKForWindows", "-e"]
    elif system == "Darwin":
        mgr = "brew"
        argv = ["brew", "install", "pango", "cairo"]
    else:
        if active_mgr == "pacman":
            argv = ["sudo", "pacman", "-S", "--noconfirm", "pango", "cairo"]
        elif active_mgr == "dnf":
            argv = ["sudo", "dnf", "install", "-y", "pango", "cairo"]
        else:
            mgr = "apt"
            argv = ["sudo", "apt", "install", "-y", "libpango-1.0-0", "libpangoft2-1.0-0"]

    return DependencyStatus(
        "gtk3", False, mgr, format_command(argv), argv, None, None, False, note, why
    )


def _check_playwright() -> DependencyStatus:
    why = _WHY.get("playwright", "")
    installed = False
    has_cli = find_binary("playwright") is not None
    note = ""
    if has_cli:
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                exe = p.chromium.executable_path
                if os.path.exists(exe):
                    installed = True
                    note = exe
        except Exception as exc:
            note = str(exc).splitlines()[0][:120]
    argv = [sys.executable, "-m", "playwright", "install", "chromium"] if has_cli else [
        sys.executable, "-m", "pip", "install", "morphconv[web]"
    ]
    return DependencyStatus(
        "playwright", installed, "pip", format_command(argv), argv, None, None, installed, note, why
    )


def check(binary: str, *, probe_version: bool = False) -> DependencyStatus:
    if binary == "gtk3":
        return _check_gtk3()
    if binary == "playwright":
        return _check_playwright()

    why = _WHY.get(binary, "")
    found = find_binary(binary)
    if binary == "jupyter" and not found:
        if importlib.util.find_spec("nbconvert") is not None:
            return DependencyStatus(
                "jupyter", True, None, None, None,
                path=f"{sys.executable} -m nbconvert",
                version=None, health_ok=True,
                health_note="using python module nbconvert",
                why=why,
            )

    if found:
        ver = _probe_version(binary, found) if probe_version else None
        return DependencyStatus(binary, True, None, None, None, found, ver, True, "", why)

    mgr = detect_package_manager()
    if not mgr:
        return DependencyStatus(binary, False, None, None, None, None, None, False, "no package manager found", why)
    pkg = _PACKAGE_NAMES.get(binary, {}).get(mgr, binary)
    argv = _build_argv(mgr, pkg)
    return DependencyStatus(binary, False, mgr, format_command(argv), argv, None, None, False, "", why)


def ensure(binary: str, console: Optional[Console] = None, *, assume_yes: bool = False) -> bool:
    """Ensure `binary` is installed, prompting before running an argv install."""
    console = console or Console()
    status = check(binary)
    if status.installed:
        return True

    why = status.why or _WHY.get(binary, "is required for this conversion")
    if not status.install_argv:
        console.print(Panel.fit(
            f"[warning]{binary}[/warning] {why}, but it isn't installed and "
            f"morph couldn't find a supported package manager on this system.\n\n"
            f"Install it manually, then re-run this command.",
            title="Missing dependency", border_style="yellow",
        ))
        return False

    console.print(Panel.fit(
        f"[bold white]{binary}[/bold white] {why}, but it isn't installed.\n\n"
        f"morph can install it with:\n  [accent]{status.install_cmd}[/accent]",
        title="Missing dependency", border_style="yellow",
    ))

    if not assume_yes and not Confirm.ask("Run this now?", default=True):
        console.print(f"[muted]Skipped. Install it yourself with:[/muted] {status.install_cmd}")
        return False

    console.print(f"[info]→ running:[/info] {status.install_cmd}")
    try:
        result = subprocess.run(status.install_argv)
    except FileNotFoundError as e:
        console.print(f"[error]✗ Could not run installer:[/error] {e}")
        return False

    if result.returncode != 0:
        console.print(f"[error]✗ Install command exited with status {result.returncode}[/error]")
        return False

    if not is_installed(binary):
        _refresh_windows_path()

    if is_installed(binary):
        console.print(f"[success]✓ {binary} installed successfully[/success]")
        return True

    console.print(f"[error]✗ Install finished but {binary} still isn't on PATH (you may need a new terminal).[/error]")
    return False


def ensure_all(binaries: list[str], console: Optional[Console] = None, *, assume_yes: bool = False) -> bool:
    return all(ensure(b, console, assume_yes=assume_yes) for b in binaries)


def doctor_report(binaries: Optional[list[str]] = None) -> dict:
    """Comprehensive runtime health report for `morph doctor`."""
    from .registry import registry

    bin_list = sorted(binaries if binaries is not None else registry.known_binaries())
    binary_statuses = [check(b, probe_version=True) for b in bin_list]

    # Check key Python capabilities
    optional_checks = [
        ("pymupdf (fitz)", "fitz"),
        ("pdfplumber", "pdfplumber"),
        ("pdf2docx", "pdf2docx"),
        ("pillow", "PIL"),
        ("pillow-heif", "pillow_heif"),
        ("pillow-avif", "pillow_avif"),
        ("cairosvg", "cairosvg"),
        ("weasyprint", "weasyprint"),
        ("rawpy", "rawpy"),
        ("qrcode", "qrcode"),
        ("pyzbar", "pyzbar"),
        ("vtracer", "vtracer"),
        ("py7zr", "py7zr"),
        ("rarfile", "rarfile"),
        ("pysubs2", "pysubs2"),
        ("tomlkit", "tomlkit"),
        ("nbconvert", "nbconvert"),
        ("img2pdf", "img2pdf"),
        ("trafilatura", "trafilatura"),
        ("markdownify", "markdownify"),
        ("yt-dlp", "yt_dlp"),
        ("bpy (3D optional)", "bpy"),
        ("crawl4ai (web optional)", "crawl4ai"),
    ]
    python_caps: list[dict] = []
    for label, mod in optional_checks:
        ok = importlib.util.find_spec(mod) is not None
        note = ""
        if ok and mod in ("weasyprint", "cairosvg", "pyzbar"):
            try:
                __import__(mod)
            except Exception as exc:
                ok = False
                note = str(exc).splitlines()[0][:100]
        python_caps.append({"name": label, "module": mod, "ok": ok, "note": note})

    # Check registry invariants
    reg_issues = registry.validate()

    return {
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "package_manager": detect_package_manager(),
        "total_formats": len(registry.all_formats()),
        "total_primary_routes": len(registry._edges),
        "total_specs": len(registry.all_specs()),
        "registry_issues": reg_issues,
        "binaries": [
            {
                "binary": s.binary,
                "installed": s.installed,
                "path": s.path,
                "version": s.version,
                "install_cmd": s.install_cmd,
                "health_ok": s.health_ok,
                "health_note": s.health_note,
                "why": s.why,
            }
            for s in binary_statuses
        ],
        "python_capabilities": python_caps,
    }
