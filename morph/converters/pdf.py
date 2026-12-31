"""
converters/pdf.py — PDF in both directions, mostly through PyMuPDF.

Reading: text, Markdown, HTML, Word, tables, images. Pages that are only a
picture of text (scans) are run through OCR when Tesseract is installed.

Writing: PyMuPDF can open many formats itself, which gives morph a way to make
a PDF from Office files, ebooks and comics even when no other tool is present.
"""

from __future__ import annotations

import io
import re
import statistics
import zipfile
from pathlib import Path
from typing import Any, Iterator, Optional

from .. import deps
from ..context import InputProblem, record_warning
from ..registry import ConversionResult, OptionSpec, register

_PAGES = OptionSpec("page", ("-p", "--page", "--pages"), "Only these pages, e.g. '3' or '1-4,9'. Default: all.")
_PASSWORD = OptionSpec("password", ("--password",), "Password for an encrypted PDF.")
_DPI = OptionSpec("dpi", ("--dpi",), "Image resolution. Default: 150.", default=150, type=int)
_LANG = OptionSpec("lang", ("-l", "--lang"), "Language for reading scanned pages, e.g. 'eng' or 'eng+fra'.")
_READ = [_PAGES, _PASSWORD, _LANG]

_OCR_DPI = 220


# ── helpers ──────────────────────────────────────────────────────────────────

def _open_fitz(path: Path, password: Optional[str] = None) -> Any:
    import fitz

    fitz.TOOLS.mupdf_display_errors(False)
    if hasattr(fitz, "no_recommend_layout"):
        fitz.no_recommend_layout()  # it would print an advert to stdout
    try:
        doc = fitz.open(str(path), filetype="pdf" if path.suffix.lower() == ".pdf" else None)
    except Exception as exc:
        raise InputProblem(f"This file is damaged or is not a real {path.suffix.lstrip('.').upper()} file.") from exc
    if doc.needs_pass and not doc.authenticate(password or ""):
        doc.close()
        raise InputProblem("Incorrect PDF password." if password else "This PDF is encrypted. Provide the password with --password.")
    return doc


def _page_range(doc: Any, page: Any) -> list[int]:
    """0-based page indexes for '3', 3 or '1-4,9'."""
    if page in (None, ""):
        return list(range(len(doc)))
    from ..doc_tools import parse_page_ranges

    try:
        return parse_page_ranges(str(page), len(doc))
    except ValueError as exc:
        raise InputProblem(str(exc)) from exc


def _pixmap_image(page: Any, dpi: int) -> Any:
    from PIL import Image

    pix = page.get_pixmap(dpi=dpi, alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def _page_text(page: Any, lang: Optional[str], notes: set[str]) -> str:
    """Text of a page, falling back to OCR when the page is only a picture."""
    text = page.get_text("text", sort=True)
    if text.strip() or not (page.get_images() or page.get_drawings()):
        return text
    if not deps._installed_cached("tesseract"):
        notes.add("Some pages are scans. Install Tesseract to read them (morph deps install tesseract).")
        return ""
    from .ocr import ocr_image

    notes.add("Scanned pages were read with OCR; check the text for mistakes.")
    return ocr_image(_pixmap_image(page, _OCR_DPI), lang=lang)


def _write(path: Path, text: str, pages: int) -> ConversionResult:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return ConversionResult(output=path, pages=pages)


# ── reading ──────────────────────────────────────────────────────────────────

def _pdf_to_txt(input_path: Path, output_path: Path, *, page: Any = None, password: Optional[str] = None,
                lang: Optional[str] = None, **_: Any) -> ConversionResult:
    notes: set[str] = set()
    with _open_fitz(input_path, password) as doc:
        chunks = [_page_text(doc[i], lang, notes).rstrip() for i in _page_range(doc, page)]
    for n in notes:
        record_warning(n)
    return _write(output_path, "\n\n".join(chunks).strip() + "\n", len(chunks))


def _pdf_to_html(input_path: Path, output_path: Path, *, page: Any = None, password: Optional[str] = None, **_: Any) -> ConversionResult:
    """Positioned HTML that looks like the page. Good to view, not to convert on."""
    parts = ["<!DOCTYPE html><html><head><meta charset='utf-8'><style>body{background:#e9ebee;margin:0;padding:24px}"
             "body>div{background:#fff;margin:0 auto 24px;position:relative;box-shadow:0 1px 4px #0003}"
             "p{margin:0;position:absolute;white-space:pre}</style></head><body>"]
    with _open_fitz(input_path, password) as doc:
        pages = _page_range(doc, page)
        parts += [doc[i].get_text("html") for i in pages]
    return _write(output_path, "\n".join([*parts, "</body></html>"]), len(pages))


_BULLET = re.compile(r"^[•◦▪‣●○∙·–]\s*|^[-*]\s+")


def _pdf_to_md(input_path: Path, output_path: Path, *, page: Any = None, password: Optional[str] = None,
               lang: Optional[str] = None, **_: Any) -> ConversionResult:
    """Markdown with headings (from font size), lists, bold/italic, code and tables."""
    import fitz

    flags = fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_PRESERVE_LIGATURES & 0 | fitz.TEXT_DEHYPHENATE
    notes: set[str] = set()
    with _open_fitz(input_path, password) as doc:
        pages = _page_range(doc, page)
        sizes: list[float] = []
        layouts = []
        for i in pages:
            blocks = [b for b in doc[i].get_text("dict", flags=flags, sort=True)["blocks"] if b["type"] == 0]
            layouts.append(blocks)
            for b in blocks:
                for ln in b["lines"]:
                    for s in ln["spans"]:
                        if s["text"].strip():
                            sizes += [round(s["size"], 1)] * min(len(s["text"]), 60)
        body = statistics.median(sizes) if sizes else 11.0
        levels = {s: n + 1 for n, s in enumerate(sorted({s for s in sizes if s > body * 1.12}, reverse=True)[:4])}

        out: list[str] = []
        for i, blocks in zip(pages, layouts):
            pg = doc[i]
            if not blocks:
                out.append(_page_text(pg, lang, notes).strip())
                continue
            try:
                tables = [t for t in pg.find_tables().tables if t.row_count > 1 and t.col_count > 1]
            except Exception:
                tables = []
            pending = [(fitz.Rect(t.bbox), t) for t in tables]
            for b in blocks:
                box = fitz.Rect(b["bbox"])
                inside = next((p for p in pending if p[0].contains(box.tl + (box.br - box.tl) * 0.5)), None)
                if inside:
                    if inside[1] is not None:
                        out.append(_table_md(inside[1].extract()))
                        pending[pending.index(inside)] = (inside[0], None)
                    continue
                out.append(_block_md(b, body, levels))
    for n in notes:
        record_warning(n)
    text = "\n\n".join(p for p in out if p)
    text = re.sub(r"(?m)^(- .*)\n\n(?=- )", r"\1\n", text)
    return _write(output_path, text + "\n", len(pages))


def _table_md(rows: list[list[Optional[str]]]) -> str:
    cells = [[re.sub(r"\s*\n\s*", " ", c or "").replace("|", "\\|") for c in r] for r in rows]
    return "\n".join(["| " + " | ".join(cells[0]) + " |", "|" + " --- |" * len(cells[0]),
                      *("| " + " | ".join(r) + " |" for r in cells[1:])])


def _block_md(block: dict, body: float, levels: dict[float, int]) -> str:
    lines: list[str] = []
    level = 0
    mono = True
    for ln in block["lines"]:
        text = ""
        for s in ln["spans"]:
            raw = s["text"]
            if not raw.strip():
                text += " " if raw else ""
                continue
            level = max(level, levels.get(round(s["size"], 1), 0))
            mono = mono and bool(s["flags"] & 8)
            mark = ("**" if s["flags"] & 16 else "") + ("*" if s["flags"] & 2 else "")
            core = raw.strip()
            lead, trail = raw[: len(raw) - len(raw.lstrip())], raw[len(raw.rstrip()):]
            text += f"{lead}{mark}{core}{mark[::-1]}{trail}"
        text = text.replace("****", "").strip() if not mono else text.rstrip()
        if text:
            lines.append(text)
    if not lines:
        return ""
    if mono:
        return "```\n" + "\n".join(ln.replace("**", "") for ln in lines) + "\n```"
    if level:
        return "#" * level + " " + re.sub(r"\*+", "", " ".join(lines))
    # Merge wrapped lines into paragraphs, starting a new line at each bullet.
    merged: list[str] = []
    for ln in lines:
        if _BULLET.match(ln):
            merged.append("- " + _BULLET.sub("", ln))
        elif merged and merged[-1] == "- ":
            merged[-1] += ln
        elif merged:
            merged[-1] += " " + ln
        else:
            merged.append(ln)
    return "\n".join(merged)


def _pdf_to_docx(input_path: Path, output_path: Path, *, page: Any = None, password: Optional[str] = None, **_: Any) -> ConversionResult:
    import logging

    from pdf2docx import Converter

    logging.getLogger().setLevel(logging.ERROR)  # importing pdf2docx turns on logging of every page

    with _open_fitz(input_path, password) as doc:
        pages = _page_range(doc, page)
        if not any(doc[i].get_text("text").strip() for i in pages[:20]):
            # pdf2docx would only paste pictures; the Markdown route can OCR the scan into real text.
            if deps._installed_cached("tesseract"):
                raise RuntimeError("the PDF is a scan with no text to lay out")
            record_warning("This PDF is a scan, so the Word file contains pictures. Install Tesseract to get editable text.")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cv = Converter(str(input_path), password=password or "")
    try:
        cv.convert(str(output_path), pages=pages)
    finally:
        cv.close()
    return ConversionResult(output=output_path, pages=len(pages))


def _extract_tables(input_path: Path, page: Any, password: Optional[str]) -> "dict[str, Any]":
    """Tables per page: ruled ones first, then ones that are only aligned with whitespace."""
    import pandas as pd
    import pdfplumber

    with _open_fitz(input_path, password) as doc:
        pages = _page_range(doc, page)
    tables: dict[str, Any] = {}
    aligned = False
    with pdfplumber.open(str(input_path), password=password or "") as pdf:
        for i in pages:
            pg = pdf.pages[i]
            found = [t for t in pg.extract_tables() if len(t) > 1 and len(t[0]) > 1]
            if not found:
                guess = pg.extract_tables({"vertical_strategy": "text", "horizontal_strategy": "text", "min_words_vertical": 3})
                for t in guess:
                    rows = [r for r in t if any((c or "").strip() for c in r)]
                    filled = sum(bool((c or "").strip()) for r in rows for c in r) / max(1, sum(len(r) for r in rows))
                    if len(rows) > 2 and 2 <= len(rows[0]) <= 12 and filled > 0.6:
                        found.append(rows)
                        aligned = True
            for n, t in enumerate(found):
                rows = [[re.sub(r"\s*\n\s*", " ", c or "").strip() for c in r] for r in t]
                header, seen = [], set()
                for k, h in enumerate(rows[0]):
                    name = h or f"column_{k + 1}"
                    while name in seen:
                        name += "_"
                    seen.add(name)
                    header.append(name)
                tables[f"page{i + 1}_table{n + 1}"] = pd.DataFrame(rows[1:], columns=header)
    if not tables:
        raise InputProblem("No tables were found in this PDF. Convert it to txt, md or docx to get its text.")
    if aligned:
        record_warning("Some tables had no lines around them, so their columns were estimated.")
    # A table that continues over several pages repeats its header: join the parts.
    joined: dict[str, Any] = {}
    last = None
    for name, df in tables.items():
        if last is not None and list(joined[last].columns) == list(df.columns):
            joined[last] = pd.concat([joined[last], df], ignore_index=True)
        else:
            joined[name] = df
            last = name
    return joined


def _pdf_tables_to(dst: str) -> Any:
    def run(input_path: Path, output_path: Path, *, page: Any = None, password: Optional[str] = None, **_: Any) -> ConversionResult:
        from .tabular import WRITERS, Dataset, infer_types

        tables = {k: infer_types(df.replace("", None)) for k, df in _extract_tables(input_path, page, password).items()}
        outputs = WRITERS[dst](Dataset(tables), output_path, {})
        return ConversionResult(output=outputs[0], outputs=outputs, rows=sum(map(len, tables.values())))
    return run


def _pdf_to_json(input_path: Path, output_path: Path, *, page: Any = None, password: Optional[str] = None,
                 lang: Optional[str] = None, **_: Any) -> ConversionResult:
    import json

    notes: set[str] = set()
    with _open_fitz(input_path, password) as doc:
        pages = _page_range(doc, page)
        data = {
            "metadata": {k: v for k, v in (doc.metadata or {}).items() if v},
            "pages": [{"page": i + 1, "text": _page_text(doc[i], lang, notes),
                       "tables": [t.extract() for t in doc[i].find_tables().tables]} for i in pages],
        }
    for n in notes:
        record_warning(n)
    return _write(output_path, json.dumps(data, ensure_ascii=False, indent=2), len(pages))


# ── pages as pictures ────────────────────────────────────────────────────────

def _numbered(output_path: Path, index: int, total: int) -> Path:
    if total == 1:
        return output_path
    return output_path.with_name(f"{output_path.stem}_{index:0{max(3, len(str(total)))}d}{output_path.suffix}")


def render_pages(input_path: Path, *, page: Any, dpi: int, password: Optional[str]) -> Iterator[tuple[int, int, Any]]:
    with _open_fitz(input_path, password) as doc:
        pages = _page_range(doc, page)
        for i in pages:
            yield i + 1, len(pages), _pixmap_image(doc[i], dpi)


def _pdf_to_image(dst: str) -> Any:
    def run(input_path: Path, output_path: Path, *, page: Any = None, dpi: int = 150, password: Optional[str] = None,
            **_: Any) -> ConversionResult:
        from .images import save_image

        output_path.parent.mkdir(parents=True, exist_ok=True)
        outputs = []
        if dst == "tiff":  # TIFF holds many pages in one file
            frames = [img for _n, _t, img in render_pages(input_path, page=page, dpi=dpi, password=password)]
            frames[0].save(output_path, "TIFF", save_all=True, append_images=frames[1:], compression="tiff_lzw", dpi=(dpi, dpi))
            return ConversionResult(output=output_path, pages=len(frames))
        for number, total, img in render_pages(input_path, page=page, dpi=dpi, password=password):
            target = _numbered(output_path, number, total)
            save_image(img, target, dst)
            outputs.append(target)
        if len(outputs) > 1:
            record_warning(f"The document has {len(outputs)} pages, so each page is its own image.")
        return ConversionResult(output=outputs[0], outputs=outputs, pages=len(outputs))
    return run


def _pdf_to_svg(input_path: Path, output_path: Path, *, page: Any = None, password: Optional[str] = None, **_: Any) -> ConversionResult:
    outputs = []
    with _open_fitz(input_path, password) as doc:
        pages = _page_range(doc, page)
        for i in pages:
            target = _numbered(output_path, i + 1, len(pages))
            target.write_text(doc[i].get_svg_image(text_as_path=True), encoding="utf-8")
            outputs.append(target)
    return ConversionResult(output=outputs[0], outputs=outputs, pages=len(outputs))


def _pdf_to_pptx(input_path: Path, output_path: Path, *, page: Any = None, dpi: int = 150, password: Optional[str] = None,
                 **_: Any) -> ConversionResult:
    from .images import images_to_pptx

    frames = (img for _n, _t, img in render_pages(input_path, page=page, dpi=dpi, password=password))
    return ConversionResult(output=output_path, pages=images_to_pptx(frames, output_path))


def _pdf_to_cbz(input_path: Path, output_path: Path, *, page: Any = None, dpi: int = 150, password: Optional[str] = None,
                **_: Any) -> ConversionResult:
    count = 0
    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_STORED) as zf:
        for number, _total, img in render_pages(input_path, page=page, dpi=dpi, password=password):
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=88)
            zf.writestr(f"{number:04d}.jpg", buf.getvalue())
            count += 1
    return ConversionResult(output=output_path, pages=count)


# ── writing ──────────────────────────────────────────────────────────────────

def _rewrite_pdf(input_path: Path, output_path: Path, *, page: Any = None, password: Optional[str] = None,
                 compress: bool = False, rotate: Optional[int] = None, **_: Any) -> ConversionResult:
    """pdf → pdf: pick pages, rotate, unlock or shrink."""
    with _open_fitz(input_path, password) as doc:
        pages = _page_range(doc, page)
        if page not in (None, ""):
            doc.select(pages)
        if rotate:
            if rotate % 90:
                raise InputProblem("--rotate must be 90, 180 or 270.")
            for pg in doc:
                pg.set_rotation((pg.rotation + rotate) % 360)
        if compress:
            doc.rewrite_images(dpi_threshold=170, dpi_target=130, quality=72)
            doc.subset_fonts()
        import fitz

        doc.save(str(output_path), garbage=4, deflate=True, clean=True, use_objstms=1, encryption=fitz.PDF_ENCRYPT_NONE)
        return ConversionResult(output=output_path, pages=len(doc))


def _mupdf_to_pdf(input_path: Path, output_path: Path, *, password: Optional[str] = None, **_: Any) -> ConversionResult:
    import fitz

    with _open_fitz(input_path, password) as doc:
        if doc.is_reflowable:
            doc.layout(rect=fitz.paper_rect("a4"), fontsize=11)
        with fitz.open("pdf", doc.convert_to_pdf()) as pdf:
            toc = doc.get_toc()
            if toc:
                try:
                    pdf.set_toc(toc)
                except Exception:
                    pass
            pdf.save(str(output_path), garbage=4, deflate=True)
            return ConversionResult(output=output_path, pages=len(pdf))


def _ebook_to_html(input_path: Path, output_path: Path, **_: Any) -> ConversionResult:
    from .text import html_page

    with _open_fitz(input_path) as doc:
        body = "\n".join(re.sub(r"</?div[^>]*>", "", pg.get_text("xhtml")) for pg in doc)
        title = (doc.metadata or {}).get("title") or input_path.stem
    # Pages of a reflowable book are arbitrary; rejoin paragraphs split across them.
    body = re.sub(r"([a-z,;])</p>\s*<p>([a-z])", r"\1 \2", body)
    return _write(output_path, html_page(body, title=title), 0)


# ── registration ─────────────────────────────────────────────────────────────

_IMAGE_TARGETS = ("png", "jpg", "webp", "tiff", "bmp", "gif", "avif", "heic")


def _reg(dst: str, fn: Any, *, options: list, **kw: Any) -> None:
    register("pdf", dst, backend=kw.pop("backend", "pymupdf"), family="document", options=options,
             description=kw.pop("description", f"pdf → {dst}"), **kw)(fn)


_reg("txt", _pdf_to_txt, options=_READ, lossiness="structural_loss", description="pdf → txt (reads scans with OCR)")
_reg("md", _pdf_to_md, options=_READ, lossiness="metadata_loss", description="pdf → md (headings, lists, tables)")
_reg("html", _pdf_to_html, options=[_PAGES, _PASSWORD], lossiness="lossless", terminal=True, description="pdf → html (looks like the page)")
_reg("docx", _pdf_to_docx, options=_READ, backend="pdf2docx", lossiness="metadata_loss", description="pdf → docx (keeps the layout)")
_reg("json", _pdf_to_json, options=_READ, terminal=True, lossiness="metadata_loss", description="pdf → json (text and tables per page)")
_reg("svg", _pdf_to_svg, options=[_PAGES, _PASSWORD], lossiness="metadata_loss", multi_output=True, terminal=True)
_reg("pptx", _pdf_to_pptx, options=[_PAGES, _DPI, _PASSWORD], lossiness="visual_loss", terminal=True, requires_module="pptx",
     intent="render", caveats=("each page becomes a picture on a slide",))
_reg("cbz", _pdf_to_cbz, options=[_PAGES, _DPI, _PASSWORD], lossiness="visual_loss", terminal=True, intent="render")
for _dst in ("csv", "xlsx", "tsv", "sqlite"):
    _reg(_dst, _pdf_tables_to(_dst), options=[_PAGES, _PASSWORD], backend="pdfplumber", intent="extract", lossiness="structural_loss", priority=8,
         multi_output=_dst in ("csv", "tsv"), caveats=("only the tables in the document are converted",))
for _dst in _IMAGE_TARGETS:
    _reg(_dst, _pdf_to_image(_dst), options=[_PAGES, _DPI, _PASSWORD], intent="render", lossiness="visual_loss", multi_output=_dst != "tiff")

register("pdf", "pdf", backend="pymupdf", family="document", description="pdf → pdf (shrink, pick pages, rotate, unlock)", options=[
    _PAGES, _PASSWORD,
    OptionSpec("compress", ("--compress",), "Shrink the file by downsampling images.", default=False, action="store_true"),
    OptionSpec("rotate", ("--rotate",), "Turn every page by 90, 180 or 270 degrees.", type=int),
])(_rewrite_pdf)

for _src, _prio in (("xps", 20), ("cbz", 20), ("fb2", 12), ("epub", 9), ("mobi", 12), ("azw3", 9),
                    ("docx", 2), ("pptx", 5), ("xlsx", 1), ("html", 2), ("txt", 2), ("svg", 6)):
    register(_src, "pdf", backend="pymupdf", family="ebook" if _src in ("cbz", "fb2", "epub", "mobi", "azw3") else "document",
             description=f"{_src} → pdf (built in)", priority=_prio, lossiness="visual_loss" if _prio < 10 else "lossless")(_mupdf_to_pdf)
for _src, _prio in (("epub", 5), ("mobi", 12), ("azw3", 9), ("fb2", 5), ("xps", 9)):
    register(_src, "html", backend="pymupdf", family="ebook", description=f"{_src} → html (built in)", priority=_prio,
             lossiness="metadata_loss")(_ebook_to_html)
