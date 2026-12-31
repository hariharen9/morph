"""
converters/documents.py — word-processing and markup formats, via pandoc.

PDF output goes through HTML with morph's own page design, rendered by
WeasyPrint. That handles any language, wide tables and images without a LaTeX
installation. LaTeX is still used for .tex files and for documents with maths.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any, Optional

from .. import deps
from ..context import InputProblem, record_warning
from ..proc import ToolError, error_tail, run_tool, run_worker
from ..registry import ConversionResult, OptionSpec, register

# format id -> (pandoc reader, pandoc writer)
FORMATS: dict[str, tuple[Optional[str], Optional[str]]] = {
    "md": ("markdown+lists_without_preceding_blankline+autolink_bare_uris+emoji", "gfm"),
    "html": ("html", "html5"), "docx": ("docx", "docx"), "odt": ("odt", "odt"), "rtf": ("rtf", "rtf"),
    "epub": ("epub", "epub3"), "fb2": ("fb2", "fb2"), "latex": ("latex", "latex"), "typst": ("typst", "typst"),
    "rst": ("rst", "rst"), "adoc": ("asciidoc", "asciidoc"), "org": ("org", "org"), "opml": ("opml", "opml"),
    "man": ("man", "man"), "ipynb": ("ipynb", "ipynb"), "pptx": ("pptx", "pptx"), "docbook": ("docbook", "docbook5"),
    "mediawiki": ("mediawiki", "mediawiki"), "textile": ("textile", "textile"), "jira": ("jira", "jira"),
    "txt": (None, "plain"), "slides": (None, "revealjs"),
}
# Targets whose images are written next to the file instead of inside it.
_LINKS_MEDIA = {"md", "rst", "adoc", "org", "latex", "typst", "mediawiki", "textile", "jira"}
# Reading these keeps the text but not the look, or writing them forces a new layout.
_WEAK_SOURCE = {"pptx", "man", "opml"}
_WEAK_TARGET = {"txt": "structural_loss", "opml": "structural_loss", "man": "metadata_loss", "jira": "metadata_loss",
                "pptx": "metadata_loss", "slides": "metadata_loss", "ipynb": "metadata_loss"}


def _pandoc(input_path: Path, output_path: Path, reader: str, writer: str, dst: str, *extra: str) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    source = input_path.resolve()
    target = output_path.resolve()
    cmd = ["pandoc", str(source), "-f", reader, "-t", writer, "-o", str(target), "--wrap=none",
           f"--resource-path={source.parent}", *extra]
    if dst not in ("txt",):
        cmd.append("--standalone")
    if dst in ("html", "slides"):
        cmd.append("--embed-resources")
    if dst in _LINKS_MEDIA:
        cmd.append(f"--extract-media={target.stem}_media")
    if dst in ("html", "epub", "slides"):
        cmd += ["--metadata", f"pagetitle={input_path.stem}"]
    if dst == "epub":
        cmd += ["--metadata", f"title={input_path.stem}"]
    result = run_tool(cmd, name="pandoc", cwd=target.parent, timeout=600, check=False)
    if result.returncode != 0:
        message = error_tail(result.stderr) or f"exit code {result.returncode}"
        raise ToolError(f"pandoc failed: {message}")
    missing = re.findall(r"Could not fetch resource (\S+)", result.stderr)
    if missing:
        record_warning(f"{len(missing)} image(s) could not be found and were left out: {', '.join(missing[:3])}")


def _convert(input_path: Path, output_path: Path, *, src: str, dst: str, toc: bool = False,
             template: Optional[str] = None, **_: Any) -> ConversionResult:
    reader, writer = FORMATS[src][0], FORMATS[dst][1]
    assert reader and writer
    extra = ["--toc"] if toc else []
    if template:
        extra.append(f"--reference-doc={Path(template).resolve()}")
    if dst == "html":
        from .text import PAGE_CSS

        with tempfile.TemporaryDirectory() as tmp:
            style = Path(tmp) / "style.html"
            style.write_text(f"<style>{PAGE_CSS}</style>", encoding="utf-8")
            _pandoc(input_path, output_path, reader, writer, dst, "--mathml", "-V", "document-css=false",
                    f"--include-in-header={style}", *extra)
    else:
        _pandoc(input_path, output_path, reader, writer, dst, *extra)
    return ConversionResult(output=output_path)


# ── PDF ──────────────────────────────────────────────────────────────────────

def count_pages(pdf: Path) -> Optional[int]:
    try:
        import fitz

        with fitz.open(str(pdf)) as doc:
            return len(doc) or None
    except Exception:
        return None


def html_to_pdf(input_path: Path, output_path: Path, *, base_url: Optional[str] = None, stylesheets: Optional[str] = None,
                presentational_hints: bool = False, page_size: Optional[str] = None, **_: Any) -> ConversionResult:
    """Render HTML with WeasyPrint, in a worker so its native libraries can't take morph down."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if stylesheets and not Path(stylesheets).is_file():
        raise InputProblem(f"Stylesheet not found: {stylesheets}")
    run_worker("weasyprint", {
        "input": str(input_path.resolve()), "output": str(output_path.resolve()),
        "base_url": base_url or input_path.resolve().parent.as_uri() + "/",
        "stylesheet": str(Path(stylesheets).resolve()) if stylesheets else None,
        "hints": presentational_hints,
        "css": f"@page {{ size: {page_size} }}" if page_size else None,
    }, timeout=600)
    return ConversionResult(output=output_path, pages=count_pages(output_path))


def _to_pdf(input_path: Path, output_path: Path, *, src: str, toc: bool = False, page_size: Optional[str] = None,
            **_: Any) -> ConversionResult:
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / f"{input_path.stem}.html"
        _convert(input_path, page, src=src, dst="html", toc=toc)
        if deps.latex_engine() and re.search(r"<math[ >]", page.read_text(encoding="utf-8", errors="ignore")):
            try:
                return _latex_pdf(input_path, output_path, src=src)
            except ToolError as exc:
                record_warning(f"LaTeX could not typeset the formulas ({str(exc).splitlines()[-1][:100]}); they may look rough.")
        return html_to_pdf(page, output_path, page_size=page_size)


def _latex_args(engine: str) -> list[str]:
    path = deps.find_binary(engine) or ""
    # MiKTeX would otherwise open a dialog asking to download missing packages.
    return ["-disable-installer"] if "miktex" in path.lower() and engine != "tectonic" else []


def _latex_pdf(input_path: Path, output_path: Path, *, src: str, pdf_engine: Optional[str] = None, **_: Any) -> ConversionResult:
    """Pandoc's classic route: document → LaTeX → PDF."""
    engine = pdf_engine or deps.latex_engine()
    if not engine:
        raise ToolError("No LaTeX engine is installed.")
    reader = FORMATS[src][0]
    assert reader
    options = [f"--pdf-engine-opt={a}" for a in _latex_args(engine)]
    _pandoc(input_path, output_path, reader, "pdf", "pdf", f"--pdf-engine={engine}", "-V", "geometry:margin=2.2cm",
            "-V", "colorlinks=true", *options)
    return ConversionResult(output=output_path, pages=count_pages(output_path), extra={"pdf_engine": engine})


def _compile_tex(input_path: Path, output_path: Path, **_: Any) -> ConversionResult:
    """Typeset a real .tex document exactly as written."""
    engine = deps.latex_engine()
    assert engine
    source = input_path.read_text(encoding="utf-8", errors="replace")
    if "\\begin{document}" not in source:
        raise ToolError("not a complete LaTeX document")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        if engine == "tectonic":
            run_tool([engine, "-o", tmp, str(input_path.resolve())], cwd=input_path.resolve().parent)
        else:
            cmd = [engine, "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", *_latex_args(engine),
                   f"-output-directory={tmp}", "-jobname=out", str(input_path.resolve())]
            passes = 2 if re.search(r"\\(ref|cite|tableofcontents|label)\b", source) else 1
            for _i in range(passes):
                result = run_tool(cmd, cwd=input_path.resolve().parent, timeout=240, check=False)
                if result.returncode != 0:
                    errors = [ln for ln in result.stdout.splitlines() if ln.startswith("!")]
                    raise ToolError(f"{engine} failed: {errors[0] if errors else error_tail(result.stdout)}")
        built = next(Path(tmp).glob("*.pdf"), None)
        if built is None:
            raise ToolError(f"{engine} produced no PDF")
        output_path.write_bytes(built.read_bytes())
    return ConversionResult(output=output_path, pages=count_pages(output_path))


# ── browser rendering (Chrome / Edge) ────────────────────────────────────────

def _browser(target: str, *args: str) -> None:
    exe = deps.browser_path()
    assert exe
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        run_tool([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--hide-scrollbars",
                  "--disable-extensions", f"--user-data-dir={profile}", "--virtual-time-budget=8000", *args, target],
                 name="browser", timeout=120)


def _browser_ref(source: Path | str) -> str:
    return source if isinstance(source, str) else source.resolve().as_uri()


def _browser_pdf(source: Path | str, output_path: Path, **_: Any) -> ConversionResult:
    _browser(_browser_ref(source), f"--print-to-pdf={output_path.resolve()}", "--no-pdf-header-footer")
    return ConversionResult(output=output_path, pages=count_pages(output_path))


def _browser_png(source: Path | str, output_path: Path, *, width: int = 1280, height: int = 6000, **_: Any) -> ConversionResult:
    from PIL import Image, ImageChops

    _browser(_browser_ref(source), f"--screenshot={output_path.resolve()}", f"--window-size={width},{height}")
    if not output_path.exists():
        raise ToolError("the browser took no screenshot")
    with Image.open(output_path) as img:
        shot = img.convert("RGB")
    # The page rarely fills the window: cut the empty area below it.
    blank = Image.new("RGB", shot.size, shot.getpixel((0, shot.height - 1)))
    box = ImageChops.difference(shot, blank).getbbox()
    if box:
        shot.crop((0, 0, shot.width, min(shot.height, box[3] + 24))).save(output_path, "PNG")
    return ConversionResult(output=output_path)


# ── registration ─────────────────────────────────────────────────────────────

_TOC = OptionSpec("toc", ("--toc",), "Add a table of contents.", default=False, action="store_true")
_PAGE = OptionSpec("page_size", ("--page-size",), "Paper size, e.g. 'A4', 'Letter' or 'A4 landscape'. Default: A4.")
_TEMPLATE = OptionSpec("template", ("--template",), "Word/ODT/PowerPoint file whose styles to copy.")
_ENGINE = OptionSpec("pdf_engine", ("--pdf-engine",), "LaTeX engine: xelatex, lualatex, pdflatex or tectonic.")
_HTML_PDF = [
    OptionSpec("base_url", ("--base-url",), "Base address for relative links. Default: the file's folder."),
    OptionSpec("stylesheets", ("--stylesheet",), "Extra CSS file to apply before rendering."),
    OptionSpec("presentational_hints", ("--presentational-hints",), "Respect old-style HTML attributes (bgcolor, width).",
               default=False, action="store_true"),
    _PAGE,
]


def _can_read(reader: str) -> Any:
    base = re.split(r"[+-]", reader)[0]
    return lambda: base in deps.pandoc_formats("input")


for _src, (_reader, _w) in FORMATS.items():
    if not _reader:
        continue
    for _dst, (_r, _writer) in FORMATS.items():
        if _dst == _src or not _writer:
            continue
        register(
            _src, _dst, backend="pandoc", requires_binary="pandoc", family="document",
            description=f"{_src} → {_dst} (pandoc)",
            options=[*([_TOC] if _dst in ("html", "docx", "epub", "odt", "latex") else []),
                     *([_TEMPLATE] if _dst in ("docx", "odt", "pptx") else [])],
            lossiness=_WEAK_TARGET.get(_dst) or ("visual_loss" if _src in _WEAK_SOURCE else "lossless"),
            available=_can_read(_reader) if _src in ("pptx", "adoc", "typst", "docbook") else None,
            terminal=_dst in ("slides", "ipynb", "opml", "man"),
        )(lambda i, o, _s=_src, _d=_dst, **opts: _convert(i, o, src=_s, dst=_d, **opts))
    if _src != "html":
        register(
            _src, "pdf", backend="pandoc+weasyprint", requires_binary="pandoc", family="document",
            description=f"{_src} → pdf (designed pages)", options=[_TOC, _PAGE], lossiness="visual_loss" if _src in _WEAK_SOURCE else "metadata_loss",
            priority=20, available=lambda: deps._installed_cached("gtk3"),
        )(lambda i, o, _s=_src, **opts: _to_pdf(i, o, src=_s, **opts))
    register(
        _src, "pdf", backend="latex", requires_binary="pandoc", family="document",
        description=f"{_src} → pdf (typeset with LaTeX)", options=[_ENGINE], lossiness="visual_loss",
        priority=7, available=lambda: deps.latex_engine() is not None,
    )(lambda i, o, _s=_src, **opts: _latex_pdf(i, o, src=_s, **opts))

register("latex", "pdf", backend="tex", family="document", description="latex → pdf (typeset as written)", lossiness="lossless",
         priority=26, available=lambda: deps.latex_engine() is not None)(_compile_tex)
register("html", "pdf", backend="weasyprint", requires_binary="gtk3", family="document", description="html → pdf (full CSS)",
         options=_HTML_PDF, priority=25, lossiness="lossless")(html_to_pdf)

_has_browser = lambda: deps.browser_path() is not None  # noqa: E731
_SHOT = [OptionSpec("width", ("--width",), "Browser window width in pixels.", type=int, default=1280),
         OptionSpec("height", ("--height",), "Tallest page to capture, in pixels.", type=int, default=6000)]
register("html", "pdf", backend="browser", family="document", description="html → pdf (Chrome/Edge, runs JavaScript)",
         priority=15, lossiness="lossless", available=_has_browser)(_browser_pdf)
register("url", "pdf", backend="browser", family="web", description="web page → pdf (Chrome/Edge)",
         priority=20, lossiness="metadata_loss", available=_has_browser)(_browser_pdf)
for _src in ("html", "url"):
    register(_src, "png", backend="browser", family="web", description="web page → png (full-page screenshot)", intent="render",
             priority=20, lossiness="visual_loss", available=_has_browser, options=_SHOT)(_browser_png)
