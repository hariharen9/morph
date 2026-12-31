"""
converters/office.py — Office files through a real Office suite.

Only an office suite can lay out a Word or PowerPoint file exactly, so when one
is installed it is used for PDF output and for the old binary formats:
Microsoft Office on Windows, otherwise LibreOffice.
"""

from __future__ import annotations

import shutil
import tempfile
import threading
from pathlib import Path
from typing import Any

from .. import deps
from ..proc import ToolError, run_tool
from ..registry import ConversionResult, register
from .documents import count_pages

# Macros are force-disabled (AutomationSecurity 3) and dialogs are suppressed.
_SCRIPTS = {
    "Word": r"""
param([string]$In, [string]$Out, [int]$Format)
$ErrorActionPreference = 'Stop'
$app = New-Object -ComObject Word.Application
try {
  $app.Visible = $false; $app.DisplayAlerts = 0; $app.AutomationSecurity = 3
  $doc = $app.Documents.Open($In, $false, $true, $false, 'morph-no-password')
  if ($Format -eq 17) { $doc.ExportAsFixedFormat($Out, 17) } else { $doc.SaveAs2([ref]$Out, [ref]$Format) }
  $doc.Close([ref]0)
} finally { $app.Quit([ref]0); [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app) }
""",
    "Excel": r"""
param([string]$In, [string]$Out, [int]$Format)
$ErrorActionPreference = 'Stop'
$app = New-Object -ComObject Excel.Application
try {
  $app.Visible = $false; $app.DisplayAlerts = $false; $app.AutomationSecurity = 3
  $book = $app.Workbooks.Open($In, 0, $true, 5, 'morph-no-password')
  if ($Format -eq 0) {
    foreach ($s in $book.Worksheets) {
      try { $s.PageSetup.Zoom = $false; $s.PageSetup.FitToPagesWide = 1; $s.PageSetup.FitToPagesTall = $false
            if ($s.UsedRange.Columns.Count -gt 8) { $s.PageSetup.Orientation = 2 }
            # Dates and numbers print as ##### when their column is too narrow.
            $rows = [Math]::Min(30, $s.UsedRange.Rows.Count); $cols = [Math]::Min(40, $s.UsedRange.Columns.Count)
            for ($c = 1; $c -le $cols; $c++) { for ($r = 1; $r -le $rows; $r++) {
              if ($s.UsedRange.Cells.Item($r, $c).Text -like '##*') { [void]$s.UsedRange.Columns.Item($c).AutoFit(); break } } }
      } catch {}
    }
    $book.ExportAsFixedFormat(0, $Out)
  } else { $book.SaveAs($Out, $Format) }
  $book.Close($false)
} finally { $app.Quit(); [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app) }
""",
    # PowerPoint has a single shared instance: never quit one the user has open.
    "PowerPoint": r"""
param([string]$In, [string]$Out, [int]$Format)
$ErrorActionPreference = 'Stop'
$running = [bool](Get-Process POWERPNT -ErrorAction SilentlyContinue)
$app = New-Object -ComObject PowerPoint.Application
try {
  $security = $app.AutomationSecurity; $app.AutomationSecurity = 3
  $deck = $app.Presentations.Open($In, -1, 0, 0)
  $deck.SaveAs($Out, $Format)
  $deck.Close()
} finally { $app.AutomationSecurity = $security; if (-not $running) { $app.Quit() }; [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app) }
""",
}
_LOCKS = {app: threading.Lock() for app in _SCRIPTS}  # one document per app at a time


def _msoffice(input_path: Path, output_path: Path, *, app: str, code: int, **_: Any) -> ConversionResult:
    # Files marked as downloaded open in Protected View and block automation; a plain copy does not.
    with tempfile.TemporaryDirectory(prefix="morph_office_", ignore_cleanup_errors=True) as name:
        tmp = Path(name)
        source = tmp / f"in{input_path.suffix}"
        source.write_bytes(input_path.read_bytes())
        target = tmp / f"out{output_path.suffix}"
        script = tmp / "convert.ps1"
        script.write_text(_SCRIPTS[app], encoding="utf-8-sig")
        with _LOCKS[app]:
            run_tool(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script),
                      "-In", str(source), "-Out", str(target), "-Format", str(code)], name=f"Microsoft {app}", timeout=240)
        if not target.exists():
            raise ToolError(f"Microsoft {app} produced no file")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(target, output_path)
    return ConversionResult(output=output_path, pages=count_pages(output_path) if output_path.suffix == ".pdf" else None)


def _soffice(input_path: Path, output_path: Path, *, target: str, **_: Any) -> ConversionResult:
    with tempfile.TemporaryDirectory(prefix="morph_office_", ignore_cleanup_errors=True) as tmp:
        # A private profile lets conversions run in parallel and while LibreOffice is open.
        profile = (Path(tmp) / "profile").as_uri()
        run_tool(["soffice", f"-env:UserInstallation={profile}", "--headless", "--norestore", "--convert-to", target,
                  "--outdir", tmp, str(input_path.resolve())], name="LibreOffice", timeout=300)
        built = next((p for p in Path(tmp).glob(f"*.{target}")), None)
        if built is None:
            raise ToolError("LibreOffice could not read this file")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(built), str(output_path))
    return ConversionResult(output=output_path, pages=count_pages(output_path) if target == "pdf" else None)


# app -> (sources, {target: save-format code})
_MS = {
    "Word": (("docx", "doc", "rtf", "odt"), {"pdf": 17, "docx": 16, "rtf": 6, "odt": 23, "doc": 0}),
    "Excel": (("xlsx", "xls", "ods"), {"pdf": 0, "xlsx": 51, "ods": 60, "xls": 56}),
    "PowerPoint": (("pptx", "ppt", "odp"), {"pdf": 32, "pptx": 24, "odp": 35, "ppt": 1}),
}
_LO = {
    "Word": (("docx", "doc", "rtf", "odt"), ("pdf", "docx", "rtf", "odt", "doc", "txt")),
    "Excel": (("xlsx", "xls", "ods"), ("pdf", "xlsx", "ods", "xls")),
    "PowerPoint": (("pptx", "ppt", "odp"), ("pdf", "pptx", "odp", "ppt")),
}

for _app, (_sources, _targets) in _MS.items():
    for _src in _sources:
        for _dst, _code in _targets.items():
            if _src == _dst:
                continue
            register(
                _src, _dst, backend="msoffice", family="data" if _app == "Excel" else "document",
                description=f"{_src} → {_dst} (Microsoft {_app})", lossiness="metadata_loss" if _dst == "pdf" else "lossless",
                # The built-in data hub is faster and as good for sheet → sheet.
                priority=30 if (_dst == "pdf" or _app != "Excel") else 9,
                available=lambda _a=_app: _a in deps.ms_office_apps(),
            )(lambda i, o, _a=_app, _c=_code, **opts: _msoffice(i, o, app=_a, code=_c))

for _app, (_sources, _lo_targets) in _LO.items():
    for _src in _sources:
        for _dst in _lo_targets:
            if _src == _dst:
                continue
            register(
                _src, _dst, backend="libreoffice", requires_binary="soffice", family="data" if _app == "Excel" else "document",
                description=f"{_src} → {_dst} (LibreOffice)",
                lossiness="structural_loss" if _dst == "txt" else "metadata_loss" if _dst == "pdf" else "lossless",
                priority=9 if (_app == "Excel" and _dst != "pdf") or _dst == "txt" else 28,
            )(lambda i, o, _d=_dst, **opts: _soffice(i, o, target=_d))
