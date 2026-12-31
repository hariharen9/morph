"""converters/ocr.py — read text out of pictures with Tesseract."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from ..context import InputProblem, record_warning
from ..registry import ConversionResult, OptionSpec, register
from .pdf import _PAGES, _PASSWORD, render_pages

_OCR_DPI = 220
_OPTIONS = [
    OptionSpec("lang", ("-l", "--lang"), "Language of the text, e.g. 'eng' or 'eng+fra'. Default: eng."),
    OptionSpec("psm", ("--psm",), "Tesseract page mode 0-13, e.g. 6 for one block, 11 for scattered text.", type=int),
]


def ocr_image(img: Any, *, lang: Optional[str] = None, psm: Optional[int] = None) -> str:
    import pytesseract
    from PIL import ImageOps, ImageStat

    from .. import deps

    exe = deps.find_binary("tesseract")
    if exe:
        pytesseract.pytesseract.tesseract_cmd = exe
    gray = ImageOps.grayscale(ImageOps.exif_transpose(img).convert("RGB"))
    # Tesseract expects dark text on light paper at roughly print resolution.
    if ImageStat.Stat(gray).mean[0] < 100:
        gray = ImageOps.invert(gray)
    if max(gray.size) < 1600:
        scale = min(3.0, 1600 / max(gray.size))
        gray = gray.resize((max(1, round(gray.width * scale)), max(1, round(gray.height * scale))))
    try:
        return pytesseract.image_to_string(ImageOps.autocontrast(gray), lang=lang, config=f"--psm {psm}" if psm is not None else "")
    except pytesseract.TesseractError as exc:
        if "Failed loading language" in str(exc):
            raise InputProblem(f"Tesseract has no data for language {lang!r}. Installed: {', '.join(pytesseract.get_languages())}") from exc
        raise


def _image_to_txt(input_path: Path, output_path: Path, *, lang: Optional[str] = None, psm: Optional[int] = None, **_: Any) -> ConversionResult:
    from PIL import ImageSequence

    from .images import open_image

    with open_image(input_path) as img:
        frames = [f.copy() for f in ImageSequence.Iterator(img)][:200] if getattr(img, "format", "") == "TIFF" else [img]
        text = "\n\n".join(ocr_image(f, lang=lang, psm=psm).strip() for f in frames)
    if not text.strip():
        text = _read_codes(input_path)
        if not text:
            raise InputProblem("No readable text was found in this picture.")
        record_warning("The picture has no text, so its QR code or barcode was read instead.")
    output_path.write_text(text.strip() + "\n", encoding="utf-8")
    return ConversionResult(output=output_path)


def _read_codes(path: Path) -> str:
    try:
        from pyzbar import pyzbar
    except Exception:  # pyzbar needs a system library that may be missing
        return ""
    from .images import open_image

    with open_image(path) as img:
        return "\n".join(c.data.decode("utf-8", errors="replace") for c in pyzbar.decode(img.convert("L")))


def _pdf_ocr(input_path: Path, output_path: Path, *, lang: Optional[str] = None, psm: Optional[int] = None,
             page: Any = None, password: Optional[str] = None, **_: Any) -> ConversionResult:
    chunks = [ocr_image(img, lang=lang, psm=psm).strip()
              for _n, _t, img in render_pages(input_path, page=page, dpi=_OCR_DPI, password=password)]
    if not any(chunks):
        raise InputProblem("No readable text was found on these pages.")
    output_path.write_text("\n\n".join(chunks) + "\n", encoding="utf-8")
    return ConversionResult(output=output_path, pages=len(chunks))


_COMMON: dict[str, Any] = {
    "backend": "tesseract", "requires_binary": "tesseract", "family": "ocr", "intent": "ocr", "lossiness": "structural_loss",
    "caveats": ("reads visible text; accuracy depends on how clear the image is",),
}
for _src in ("png", "jpg", "webp", "bmp", "gif", "tiff", "heic", "avif", "jp2", "tga", "ppm", "psd"):
    register(_src, "txt", description=f"{_src} → txt (OCR)", options=_OPTIONS, priority=20, **_COMMON)(_image_to_txt)
# pdf.py reads digital text exactly and only OCRs scans; ask for --intent ocr to force it everywhere.
register("pdf", "txt", description="pdf → txt (OCR every page)", options=[*_OPTIONS, _PAGES, _PASSWORD], priority=5, auto=False, **_COMMON)(_pdf_ocr)
