"""
converters/ocr.py — OCR extraction from images via pytesseract (Tesseract).
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import pytesseract
from PIL import Image

from ..registry import ConversionResult, OptionSpec, register
from .images import FORMATS as IMAGE_FORMATS
from .pdf import _TEXT_OPTIONS as _PDF_TEXT_OPTIONS, _open_fitz, _page_range

_PDF_OCR_DPI = 200

_OCR_OPTIONS = [
    OptionSpec("lang", ("-l", "--lang"), "Language code(s) for OCR, e.g. 'eng', 'eng+fra'. Default: 'eng'."),
    OptionSpec("psm", ("--psm",), "Page Segmentation Mode (0-13). Default: 3 (Fully automatic).", type=int),
]

def _ocr_image(img: Image.Image, *, lang: Optional[str], psm: Optional[int]) -> str:
    # Build config string
    config = ""
    if psm is not None:
        config += f"--psm {psm} "

    # Run OCR
    try:
        return pytesseract.image_to_string(img, lang=lang, config=config.strip())
    except pytesseract.TesseractNotFoundError:
        raise RuntimeError("tesseract executable not found. Please install Tesseract OCR and ensure it is on your PATH.")
    except Exception as e:
        raise RuntimeError(f"OCR failed: {e}")


def _extract_text(input_path: Path, output_path: Path, *, lang: Optional[str] = None, psm: Optional[int] = None, **_options) -> ConversionResult:
    try:
        img = Image.open(input_path)
    except Exception as e:
        raise RuntimeError(f"Failed to open image for OCR: {e}")

    text = _ocr_image(img, lang=lang, psm=psm)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(text, encoding="utf-8")
    
    return ConversionResult(output=output_path)


def _extract_pdf_text(
    input_path: Path,
    output_path: Path,
    *,
    lang: Optional[str] = None,
    psm: Optional[int] = None,
    page: Optional[int] = None,
    password: Optional[str] = None,
    **_options,
) -> ConversionResult:
    """OCR each PDF page as a rendered image (Pillow cannot open PDFs directly)."""
    chunks: list[str] = []
    with _open_fitz(input_path, password) as doc:
        for i in _page_range(doc, page):
            pix = doc[i].get_pixmap(dpi=_PDF_OCR_DPI)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            chunks.append(_ocr_image(img, lang=lang, psm=psm))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n\f\n".join(chunks), encoding="utf-8")
    return ConversionResult(output=output_path, pages=len(chunks))


# Register from all valid image inputs to txt with explicit intent="ocr"
# so it coexists cleanly with qrcode.py's intent="qr" decoder.
for _src in IMAGE_FORMATS:
    if _src == "pdf":
        continue  # needs page rendering; registered separately below
    register(
        _src, "txt", backend="tesseract", requires_binary="tesseract", family="ocr",
        description=f"{_src} → txt (OCR via Tesseract)", lossy=True, options=_OCR_OPTIONS,
        intent="ocr", priority=20, lossiness="structural_loss",
        caveats=("extracts visible text via OCR; accuracy depends on image clarity",),
    )(_extract_text)

# Ranked below pdf.py's text extraction, which is exact for digital PDFs and
# already falls back to OCR for scans. Select this one with --intent ocr.
register(
    "pdf", "txt", backend="tesseract", requires_binary="tesseract", family="ocr",
    description="pdf → txt (OCR via Tesseract)", lossy=True, options=_OCR_OPTIONS + _PDF_TEXT_OPTIONS,
    intent="ocr", priority=5, lossiness="structural_loss",
    caveats=("extracts visible text via OCR; accuracy depends on image clarity",),
)(_extract_pdf_text)
