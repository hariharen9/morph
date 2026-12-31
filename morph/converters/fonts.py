"""
converters/fonts.py — fonts, via fontTools.

woff and woff2 are compressed wrappers, so those conversions are exact. ttf and
otf draw curves differently (quadratic and cubic); converting between them
redraws every glyph to within a thousandth of the em, which no eye can see.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..context import InputProblem, record_warning
from ..registry import ConversionResult, OptionSpec, register

FORMATS = ("ttf", "otf", "woff", "woff2")


def _open(path: Path) -> Any:
    from fontTools.ttLib import TTFont, TTLibError

    try:
        return TTFont(str(path))
    except TTLibError as exc:
        raise InputProblem(f"This is not a usable font file ({exc}).") from exc


def _to_truetype(font: Any) -> None:
    """CFF (cubic) outlines -> glyf (quadratic) outlines, in place."""
    from fontTools.pens.cu2quPen import Cu2QuPen
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.ttLib import newTable

    order = font.getGlyphOrder()
    glyph_set = font.getGlyphSet()
    error = font["head"].unitsPerEm / 1000
    glyphs = {}
    for name in order:
        pen = TTGlyphPen(glyph_set)
        glyph_set[name].draw(Cu2QuPen(pen, error, reverse_direction=True))
        glyphs[name] = pen.glyph()
    font["loca"] = newTable("loca")
    glyf = font["glyf"] = newTable("glyf")
    glyf.glyphOrder, glyf.glyphs = order, glyphs
    for tag in ("CFF ", "CFF2", "VORG"):
        if tag in font:
            del font[tag]
    glyf.compile(font)
    maxp = font["maxp"]
    maxp.tableVersion = 0x00010000
    for field in ("maxZones", "maxTwilightPoints", "maxStorage", "maxFunctionDefs", "maxInstructionDefs", "maxStackElements",
                  "maxSizeOfInstructions", "maxComponentElements", "maxPoints", "maxContours", "maxCompositePoints",
                  "maxCompositeContours", "maxComponentDepth"):
        setattr(maxp, field, 1 if field == "maxZones" else 0)
    maxp.recalc(font)
    font["post"].formatType = 2.0
    font["post"].extraNames, font["post"].mapping, font["post"].glyphOrder = [], {}, order
    font.sfntVersion = "\000\001\000\000"


def _to_cff(font: Any) -> None:
    """glyf (quadratic) outlines -> CFF (cubic) outlines, in place."""
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.reverseContourPen import ReverseContourPen
    from fontTools.pens.t2CharStringPen import T2CharStringPen

    if "fvar" in font:
        raise InputProblem("Variable fonts cannot be converted to otf. Use woff2 or ttf.")
    glyph_set = font.getGlyphSet()
    strings = {}
    for name in font.getGlyphOrder():
        pen = T2CharStringPen(font["hmtx"][name][0], glyph_set)
        glyph_set[name].draw(ReverseContourPen(pen))
        strings[name] = pen.getCharString()
    ps_name = font["name"].getDebugName(6) or "Converted"
    info = {"FullName": font["name"].getDebugName(4) or ps_name, "FamilyName": font["name"].getDebugName(1) or ps_name}
    for tag in ("glyf", "loca", "gasp", "cvt ", "fpgm", "prep", "hdmx", "LTSH", "VDMX", "DSIG"):
        if tag in font:
            del font[tag]
    font.sfntVersion = "OTTO"
    builder = FontBuilder(font=font)
    builder.setupCFF(ps_name, info, strings, {})
    font["post"].formatType = 3.0
    maxp = font["maxp"]
    maxp.tableVersion = 0x00005000


def _font_convert(input_path: Path, output_path: Path, *, dst: str, **_: Any) -> ConversionResult:
    font = _open(input_path)
    is_truetype = "glyf" in font
    if not is_truetype and "CFF " not in font and "CFF2" not in font:
        raise InputProblem("This font only contains bitmaps, which cannot be converted.")
    if dst == "ttf" and not is_truetype:
        _to_truetype(font)
        record_warning("The curves were converted from cubic to quadratic; the difference is not visible.")
    elif dst == "otf" and is_truetype:
        _to_cff(font)
        record_warning("The curves were converted from quadratic to cubic, and screen hinting was removed.")
    font.flavor = dst if dst.startswith("woff") else None
    output_path.parent.mkdir(parents=True, exist_ok=True)
    font.save(str(output_path))
    return ConversionResult(output=output_path)


_SAMPLE = "The quick brown fox jumps over the lazy dog"


def _specimen(input_path: Path, output_path: Path, *, text: str = _SAMPLE, **_: Any) -> ConversionResult:
    """A picture that shows what the font looks like."""
    import io

    from PIL import Image, ImageDraw, ImageFont

    font = _open(input_path)
    title = font["name"].getDebugName(4) if "name" in font else input_path.stem
    if text == _SAMPLE and ord("e") not in (font.getBestCmap() or {}):  # an icon or non-Latin font: show what it has
        text = "".join(chr(c) for c in list(font.getBestCmap() or {})[:40])
    font.flavor = None
    data = io.BytesIO()
    font.save(data)

    def face(size: int) -> Any:
        return ImageFont.truetype(io.BytesIO(data.getvalue()), size)

    lines = [(text, s) for s in (72, 48, 32, 22)]
    if text == _SAMPLE:
        lines[1:1] = [("ABCDEFGHIJKLMNOPQRSTUVWXYZ", 44), ("abcdefghijklmnopqrstuvwxyz", 44), ("0123456789  !?&@#%()", 44)]
    y, placed, right = 90, [], 900
    for line, size in lines:
        f = face(size)
        box = f.getbbox(line)
        placed.append((y, line, f))
        right, y = max(right, int(box[2]) + 100), y + int(size * 1.55)
    img = Image.new("RGB", (min(right, 4000), y + 30), "white")
    draw = ImageDraw.Draw(img)
    draw.text((50, 36), str(title), fill="#6b7280", font=ImageFont.load_default(22))
    for top, line, f in placed:
        draw.text((50, top), line, fill="#111827", font=f)
    img.save(output_path)
    return ConversionResult(output=output_path)


for _src in FORMATS:
    for _dst in FORMATS:
        if _dst != _src:
            register(_src, _dst, backend="fonttools", family="font", description=f"{_src} → {_dst}",
                     lossiness="metadata_loss" if {_src, _dst} == {"ttf", "otf"} else "lossless")(
                lambda i, o, _d=_dst, **opts: _font_convert(i, o, dst=_d, **opts))
    register(_src, "png", backend="fonttools", family="font", intent="render", description=f"{_src} → png (sample of the font)",
             lossiness="structural_loss", caveats=("draws a sample sheet",), terminal=True,
             options=[OptionSpec("text", ("--text",), "Words to show in the sample.", default=_SAMPLE)])(_specimen)
