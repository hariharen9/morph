"""
converters/images.py — pictures, via Pillow.

Animation, transparency, colour profiles and photo metadata survive whenever
the target format can hold them. When it cannot, transparency goes onto white.
"""

from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Any, Iterable, Optional

from ..context import InputProblem, record_warning
from ..registry import ConversionResult, OptionSpec, register

# format id -> Pillow format name
FORMATS: dict[str, str] = {
    "png": "PNG", "jpg": "JPEG", "webp": "WEBP", "gif": "GIF", "bmp": "BMP", "tiff": "TIFF", "ico": "ICO",
    "heic": "HEIF", "avif": "AVIF", "icns": "ICNS", "jp2": "JPEG2000", "tga": "TGA", "ppm": "PPM", "pcx": "PCX", "dds": "DDS",
}
READ_ONLY = ("psd", "cur")
WRITE_ONLY = {"eps": "EPS"}

_QUALITY = {"JPEG": 92, "WEBP": 88, "HEIF": 85, "AVIF": 75}
_NO_ALPHA = {"JPEG", "BMP", "PPM", "PCX", "EPS"}
_ANIMATED = {"GIF", "WEBP"}
_MULTIPAGE = {"TIFF"}
_KEEPS_EXIF = {"JPEG", "PNG", "WEBP", "TIFF", "HEIF", "AVIF"}


def open_image(path: Path) -> Any:
    from PIL import Image, UnidentifiedImageError

    try:
        import pillow_heif

        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    try:
        import pillow_avif  # noqa: F401
    except ImportError:
        pass
    Image.MAX_IMAGE_PIXELS = 500_000_000
    try:
        return Image.open(path)
    except UnidentifiedImageError as exc:
        raise InputProblem("This file is damaged or is not really an image.") from exc


def _parse_resize(spec: str, size: tuple[int, int]) -> tuple[int, int]:
    """'800x600', '800x', 'x600', '800' (longest side) or '50%'."""
    w, h = size
    s = spec.strip().lower()
    try:
        if s.endswith("%"):
            f = float(s[:-1]) / 100
            result = (round(w * f), round(h * f))
        elif "x" not in s:
            f = int(s) / max(w, h)
            result = (round(w * f), round(h * f))
        else:
            left, right = s.split("x")
            new_w, new_h = int(left) if left else None, int(right) if right else None
            if new_w is None and new_h is None:
                raise ValueError
            result = (new_w or round(w * new_h / h), new_h or round(h * new_w / w))  # type: ignore[operator]
        if min(result) < 0 or max(result) == 0:
            raise ValueError
    except ValueError:
        raise InputProblem(f"--resize {spec!r} is not a size. Use 800x600, 800x, 800 or 50%.") from None
    return (max(1, result[0]), max(1, result[1]))


def flatten(img: Any, background: str = "white") -> Any:
    from PIL import Image

    rgba = img.convert("RGBA")
    canvas = Image.new("RGB", rgba.size, background)
    canvas.paste(rgba, mask=rgba.getchannel("A"))
    return canvas


def _has_alpha(img: Any) -> bool:
    return "A" in img.getbands() or "transparency" in img.info


def _prepare(img: Any, fmt: str, background: str = "white") -> Any:
    """Give `img` a pixel mode that `fmt` can store."""
    if img.mode in ("I;16", "I;16B", "I;16L", "I", "F") and fmt not in ("PNG", "TIFF"):
        low, high = img.getextrema()
        scale = 255.0 / ((high - low) or 1)
        img = img.convert("F").point(lambda v: (v - low) * scale).convert("L")
    if fmt in _NO_ALPHA and _has_alpha(img):
        return flatten(img, background)
    if fmt == "GIF":
        return img if img.mode in ("P", "L", "RGB", "RGBA") else img.convert("RGBA" if _has_alpha(img) else "RGB")
    if fmt in ("ICO", "ICNS"):
        return img.convert("RGBA")
    if fmt == "PNG" and img.mode in ("1", "L", "LA", "P", "RGB", "RGBA", "I", "I;16"):
        return img
    if fmt == "TIFF" and img.mode != "P":
        return img
    if img.mode in ("L", "RGB") or (img.mode == "RGBA" and fmt not in _NO_ALPHA):
        return img
    if img.mode == "CMYK" and fmt == "JPEG":
        return img
    return img.convert("RGBA" if _has_alpha(img) else "RGB")


def save_image(img: Any, path: Path, dst: str, *, quality: Optional[int] = None, background: str = "white",
               exif: Optional[bytes] = None, icc: Optional[bytes] = None, frames: Optional[list] = None,
               lossless: bool = False, sizes: Optional[Iterable[int]] = None) -> None:
    from PIL import Image

    fmt = FORMATS.get(dst) or WRITE_ONLY[dst]
    img = _prepare(img, fmt, background)
    kw: dict[str, Any] = {}
    if fmt in _QUALITY:
        kw["quality"] = quality if quality is not None else _QUALITY[fmt]
    if fmt == "JPEG":
        kw.update(optimize=True, progressive=True)
        if kw["quality"] >= 90:
            kw["subsampling"] = 0
    if fmt == "PNG":
        kw["optimize"] = img.width * img.height < 4_000_000
    if fmt == "WEBP":
        kw["method"] = 4
        if lossless:
            kw["lossless"] = True
    if fmt == "TIFF":
        kw["compression"] = "tiff_lzw"
    if exif and fmt in _KEEPS_EXIF:
        kw["exif"] = exif
    if icc and fmt in _KEEPS_EXIF and img.mode != "L":
        kw["icc_profile"] = icc
    if fmt in ("ICO", "ICNS"):
        side = max(img.size)
        if img.width != img.height:  # icons are square: pad, never stretch
            square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
            square.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
            img = square
        if fmt == "ICO":
            wanted = [s for s in (sizes or (16, 24, 32, 48, 64, 128, 256)) if s <= side] or [min(side, 256)]
            kw["sizes"] = [(s, s) for s in wanted]
        elif side not in (16, 32, 64, 128, 256, 512, 1024):
            best = next((s for s in (1024, 512, 256, 128, 64, 32, 16) if s <= side), 16)
            img = img.resize((best, best), Image.Resampling.LANCZOS)
    if frames:
        kw.update(save_all=True, append_images=[_prepare(f, fmt, background) for f in frames])
        if fmt in _ANIMATED:
            durations = [img.info.get("duration", 100)] + [f.info.get("duration", 100) for f in frames]
            kw.update(duration=durations, loop=img.info.get("loop", 0))
            if fmt == "GIF":
                kw["disposal"] = 2
    img.save(path, fmt, **kw)


def _image_convert(input_path: Path, output_path: Path, *, dst: str, quality: Optional[int] = None, resize: Optional[str] = None,
                   background: str = "white", strip: bool = False, rotate: Optional[int] = None, grayscale: bool = False,
                   lossless: bool = False, **_: Any) -> ConversionResult:
    from PIL import Image, ImageOps, ImageSequence

    fmt = FORMATS.get(dst) or WRITE_ONLY[dst]
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open_image(input_path) as source:
        icc = source.info.get("icc_profile")
        count = getattr(source, "n_frames", 1) if source.format not in ("ICO", "ICNS", "PSD", "MPO", "HEIF", "JPEG") else 1

        def edit(im: Any) -> Any:
            info = dict(im.info)
            im = ImageOps.exif_transpose(im) if count == 1 else im.copy()
            if resize:
                if im.mode in ("P", "1"):
                    im = im.convert("RGBA" if _has_alpha(im) else "RGB")
                im = im.resize(_parse_resize(resize, im.size), Image.Resampling.LANCZOS)
            if rotate:
                im = im.rotate(-rotate, expand=True)
            if grayscale:
                im = im.convert("LA" if _has_alpha(im) else "L")
            if strip:
                im.info.clear()
            im.info.update({k: v for k, v in info.items() if k in ("duration", "loop", "transparency") and (k != "transparency" or im.mode == "P")})
            return im

        if count > 1 and (fmt in _ANIMATED or fmt in _MULTIPAGE):
            frames = [edit(f.convert("RGBA") if source.format != "TIFF" else f) for f in ImageSequence.Iterator(source)]
        else:
            if count > 1:
                record_warning(f"Only the first of {count} frames was kept; {dst} holds a single picture.")
            frames = [edit(source)]
        exif = None
        if not strip:
            data = frames[0].getexif() if count == 1 else None
            exif = data.tobytes() if data else None

    save_image(frames[0], output_path, dst, quality=quality, background=background, exif=exif,
               icc=icc, frames=frames[1:] or None, lossless=lossless)
    return ConversionResult(output=output_path, extra={"size": frames[0].size})


# ── picture → document ───────────────────────────────────────────────────────

def _img_to_pdf(input_path: Path, output_path: Path, *, resize: Optional[str] = None, **_: Any) -> ConversionResult:
    """JPEGs and plain PNGs are embedded untouched; everything else is stored losslessly."""
    import img2pdf
    from PIL import Image, ImageOps, ImageSequence

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open_image(input_path) as raw:
        rotated = raw.getexif().get(0x0112, 1) != 1
        pages = getattr(raw, "n_frames", 1) if raw.format == "TIFF" else 1
        if raw.format in ("JPEG", "PNG") and raw.mode in ("RGB", "L", "1") and not (resize or rotated or _has_alpha(raw)):
            output_path.write_bytes(img2pdf.convert(input_path.read_bytes()))
            return ConversionResult(output=output_path, pages=1)
        photo = raw.format in ("WEBP", "HEIF", "AVIF", "JPEG", "MPO")
        buffers = []
        for frame in ImageSequence.Iterator(raw) if pages > 1 else [raw]:
            img = ImageOps.exif_transpose(frame)
            img = flatten(img) if _has_alpha(img) else img.convert("L" if img.mode in ("L", "1") else "RGB")
            if resize:
                img = img.resize(_parse_resize(resize, img.size), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=95, subsampling=0) if photo else img.save(buf, "PNG")
            buffers.append(buf.getvalue())
    output_path.write_bytes(img2pdf.convert(buffers))
    return ConversionResult(output=output_path, pages=len(buffers))


def _web_ready(path: Path) -> tuple[bytes, str, tuple[int, int]]:
    """Bytes any viewer can show, the MIME type, and the pixel size."""
    from PIL import ImageOps

    with open_image(path) as img:
        if img.format in ("PNG", "JPEG", "GIF") and img.getexif().get(0x0112, 1) == 1:
            return path.read_bytes(), f"image/{img.format.lower()}", img.size
        img = ImageOps.exif_transpose(img)
        buf = io.BytesIO()
        img.convert("RGBA" if _has_alpha(img) else "RGB").save(buf, "PNG")
        return buf.getvalue(), "image/png", img.size


def _img_to_html(input_path: Path, output_path: Path, **_: Any) -> ConversionResult:
    from .text import html_page

    data, mime, _size = _web_ready(input_path)
    encoded = base64.b64encode(data).decode("ascii")
    output_path.write_text(html_page(f'<img alt="{input_path.stem}" src="data:{mime};base64,{encoded}">', title=input_path.stem), encoding="utf-8")
    return ConversionResult(output=output_path)


def _img_to_docx(input_path: Path, output_path: Path, **_: Any) -> ConversionResult:
    import docx

    data, _mime, (w, h) = _web_ready(input_path)
    document = docx.Document()
    section = document.sections[0]
    avail_w = section.page_width - section.left_margin - section.right_margin
    avail_h = section.page_height - section.top_margin - section.bottom_margin
    width = min(avail_w, int(avail_h * 0.95 * w / h))
    document.add_picture(io.BytesIO(data), width=width)
    document.save(str(output_path))
    return ConversionResult(output=output_path)


def images_to_pptx(frames: Iterable[Any], output_path: Path) -> int:
    """One full-bleed picture per slide; the deck takes the shape of the first picture."""
    from pptx import Presentation
    from pptx.util import Emu

    deck = Presentation()
    count = 0
    for img in frames:
        if not count:
            deck.slide_width = Emu(12192000)
            deck.slide_height = Emu(min(51206400, max(914400, round(12192000 * img.height / img.width))))
        assert deck.slide_width and deck.slide_height
        scale = min(deck.slide_width / img.width, deck.slide_height / img.height)
        w, h = round(img.width * scale), round(img.height * scale)
        buf = io.BytesIO()
        (flatten(img) if _has_alpha(img) else img.convert("RGB")).save(buf, "JPEG", quality=90)
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.shapes.add_picture(buf, (deck.slide_width - w) // 2, (deck.slide_height - h) // 2, w, h)
        count += 1
    deck.save(str(output_path))
    return count


def _img_to_pptx(input_path: Path, output_path: Path, **_: Any) -> ConversionResult:
    with open_image(input_path) as img:
        images_to_pptx([img], output_path)
    return ConversionResult(output=output_path)


# ── registration ─────────────────────────────────────────────────────────────

_RESIZE = OptionSpec("resize", ("--resize",), "New size: 800x600, 800x (keep shape), 1200 (longest side) or 50%.")
_EDIT = [
    _RESIZE,
    OptionSpec("rotate", ("--rotate",), "Rotate clockwise by this many degrees.", type=int),
    OptionSpec("grayscale", ("--grayscale",), "Remove colour.", default=False, action="store_true"),
    OptionSpec("strip", ("--strip",), "Leave out photo metadata such as GPS location.", default=False, action="store_true"),
    OptionSpec("background", ("--background",), "Colour behind transparent areas. Default: white.", default="white"),
]


def _options(dst: str) -> list[OptionSpec]:
    fmt = FORMATS.get(dst) or WRITE_ONLY[dst]
    extra = []
    if fmt in _QUALITY:
        extra.append(OptionSpec("quality", ("--quality",), f"Quality 1-100. Default: {_QUALITY[fmt]}.", type=int))
    if fmt == "WEBP":
        extra.append(OptionSpec("lossless", ("--lossless",), "Store every pixel exactly (larger file).", default=False, action="store_true"))
    return extra + _EDIT


for _src in (*FORMATS, *READ_ONLY):
    for _dst in (*FORMATS, *WRITE_ONLY):
        _lossy = _dst in ("jpg", "webp", "heic", "avif", "gif", "ico", "icns")
        register(
            _src, _dst, backend="pillow", family="image",
            description=f"{_src} → {_dst}" + (" (resize, compress, edit)" if _src == _dst else ""),
            lossiness="visual_loss" if _lossy else "lossless", options=_options(_dst),
        )(lambda i, o, _d=_dst, **opts: _image_convert(i, o, dst=_d, **opts))
    register(_src, "pdf", backend="img2pdf", family="image", description=f"{_src} → pdf (picture on a page)", priority=25,
             lossiness="lossless", options=[_RESIZE], terminal=True)(_img_to_pdf)
    for _dst, _fn, _mod in (("html", _img_to_html, None), ("docx", _img_to_docx, "docx"), ("pptx", _img_to_pptx, "pptx")):
        register(_src, _dst, backend="native", family="image", description=f"{_src} → {_dst} (picture placed on a page)", terminal=True,
                 lossiness="metadata_loss", requires_module=_mod, intent="render",
                 caveats=("the picture is embedded as it is; use --intent ocr to get its text instead",))(_fn)
