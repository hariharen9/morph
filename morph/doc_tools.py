"""
doc_tools.py — PDF & document utilities: merge, split, text redaction, and
metadata/EXIF stripping (images + PDFs).

All single-file outputs are written atomically via temp file + os.replace().
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Optional


def parse_page_ranges(spec: str, total_pages: int) -> list[int]:
    """Parse 1-indexed page specs like '1-3,5,8-10' into sorted unique 0-based indices."""
    if total_pages <= 0:
        raise ValueError("PDF has no pages.")
    indices: list[int] = []
    seen: set[int] = set()
    for part in spec.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", token)
            if not m:
                raise ValueError(f"Invalid page range: {token!r} (expected e.g. '1-5').")
            start, end = int(m.group(1)), int(m.group(2))
            if start < 1 or end < start or end > total_pages:
                raise ValueError(f"Page range {start}-{end} out of bounds (PDF has {total_pages} pages).")
            for p in range(start - 1, end):
                if p not in seen:
                    seen.add(p)
                    indices.append(p)
        else:
            if not token.isdigit():
                raise ValueError(f"Invalid page number: {token!r}.")
            p_num = int(token)
            if p_num < 1 or p_num > total_pages:
                raise ValueError(f"Page {p_num} out of bounds (PDF has {total_pages} pages).")
            idx = p_num - 1
            if idx not in seen:
                seen.add(idx)
                indices.append(idx)
    if not indices:
        raise ValueError(f"No valid pages parsed from {spec!r}.")
    return indices


def _atomic_save_pdf(doc, output_path: Path, **save_kwargs) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".morph_tmp_", suffix=".pdf", dir=str(output_path.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        doc.save(str(tmp_path), **save_kwargs)
        os.replace(str(tmp_path), str(output_path))
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def merge_pdfs(input_paths: list[Path], output_path: Path) -> dict:
    """Merge multiple PDF files into `output_path` in order."""
    import fitz

    if len(input_paths) < 2:
        raise ValueError("Provide at least two PDF files to merge.")
    merged = fitz.open()
    try:
        total_pages = 0
        for p in input_paths:
            if not p.exists():
                raise FileNotFoundError(f"File not found: {p}")
            with fitz.open(str(p)) as src:
                merged.insert_pdf(src)
                total_pages += len(src)
        _atomic_save_pdf(merged, output_path, garbage=4, deflate=True)
    finally:
        merged.close()
    return {"output": output_path, "inputs": len(input_paths), "pages": total_pages}


def split_pdf(
    input_path: Path,
    *,
    pages: Optional[str] = None,
    every: Optional[int] = None,
    output_path: Optional[Path] = None,
    out_dir: Optional[Path] = None,
) -> dict:
    """Split/extract pages from a PDF.

    - With `pages="1-3,5"`: writes a single PDF with those pages.
    - With `every=N`: writes chunks of N pages to `out_dir` (default: `<stem>_pages/`).
    - With neither: splits every single page into its own PDF inside `out_dir`.
    """
    import fitz

    if not input_path.exists():
        raise FileNotFoundError(f"File not found: {input_path}")

    with fitz.open(str(input_path)) as src:
        total = len(src)
        if total == 0:
            raise ValueError("PDF has no pages.")

        if pages:
            idxs = parse_page_ranges(pages, total)
            dest = output_path or input_path.with_name(f"{input_path.stem}_subset.pdf")
            out_doc = fitz.open()
            try:
                for i in idxs:
                    out_doc.insert_pdf(src, from_page=i, to_page=i)
                _atomic_save_pdf(out_doc, dest, garbage=4, deflate=True)
            finally:
                out_doc.close()
            return {"outputs": [dest], "pages": len(idxs), "total_source_pages": total}

        chunk = every if (every and every > 0) else 1
        target_dir = out_dir or input_path.with_name(f"{input_path.stem}_pages")
        target_dir.mkdir(parents=True, exist_ok=True)
        outputs: list[Path] = []
        for start in range(0, total, chunk):
            end = min(start + chunk - 1, total - 1)
            if chunk == 1:
                name = f"{input_path.stem}_p{start + 1:03d}.pdf"
            else:
                name = f"{input_path.stem}_p{start + 1:03d}-{end + 1:03d}.pdf"
            dest = target_dir / name
            part = fitz.open()
            try:
                part.insert_pdf(src, from_page=start, to_page=end)
                _atomic_save_pdf(part, dest, garbage=4, deflate=True)
            finally:
                part.close()
            outputs.append(dest)
        return {"outputs": outputs, "pages": total, "total_source_pages": total}


def redact_pdf(
    input_path: Path,
    output_path: Path,
    *,
    terms: list[str],
    case_sensitive: bool = False,
) -> dict:
    """Permanently redact matching text terms from a PDF (content + visual boxes)."""
    import fitz

    if not input_path.exists():
        raise FileNotFoundError(f"File not found: {input_path}")
    clean_terms = [t for t in terms if t]
    if not clean_terms:
        raise ValueError("Provide at least one --text term to redact.")

    matches = 0
    with fitz.open(str(input_path)) as doc:
        for page in doc:
            page_hits = 0
            for term in clean_terms:
                rects = page.search_for(term, quads=False)
                if not case_sensitive and not rects:
                    # fitz.search_for is case-insensitive by default; verify case if sensitive
                    pass
                for r in rects:
                    if case_sensitive:
                        snippet = page.get_textbox(r)
                        if term not in snippet:
                            continue
                    page.add_redact_annot(r, fill=(0, 0, 0))
                    page_hits += 1
            if page_hits:
                page.apply_redactions()
                matches += page_hits
        _atomic_save_pdf(doc, output_path, garbage=4, deflate=True, clean=True)
    return {"output": output_path, "redactions": matches}


def strip_metadata(input_path: Path, output_path: Path) -> dict:
    """Strip metadata / EXIF / GPS / XMP from an image or PDF cleanly."""
    if not input_path.exists():
        raise FileNotFoundError(f"File not found: {input_path}")

    ext = input_path.suffix.lower().lstrip(".")
    if ext == "pdf":
        import fitz
        with fitz.open(str(input_path)) as doc:
            had_meta = bool({k: v for k, v in (doc.metadata or {}).items() if v})
            doc.set_metadata({})
            try:
                doc.del_xml_metadata()
            except Exception:
                pass
            _atomic_save_pdf(doc, output_path, garbage=4, deflate=True)
        return {"output": output_path, "kind": "pdf", "had_metadata": had_meta}

    # Image metadata stripping via Pillow (preserves oriented pixels only)
    from PIL import Image, ImageOps

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(input_path) as raw:
        had_exif = bool(raw.getexif()) or bool(raw.info.get("exif")) or bool(raw.info.get("xmp"))
        oriented = ImageOps.exif_transpose(raw)
        clean = Image.new(oriented.mode, oriented.size)
        pixels = oriented.get_flattened_data() if hasattr(oriented, "get_flattened_data") else oriented.getdata()
        clean.putdata(list(pixels))

        dst_ext = output_path.suffix.lower().lstrip(".")
        fmt_map = {
            "jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP",
            "bmp": "BMP", "tiff": "TIFF", "tif": "TIFF", "gif": "GIF",
            "avif": "AVIF", "heic": "HEIF",
        }
        pil_fmt = fmt_map.get(dst_ext, oriented.format or "PNG")
        if pil_fmt in ("JPEG", "BMP") and clean.mode in ("RGBA", "LA", "P"):
            rgba = clean.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[-1])
            clean = bg

        fd, tmp_name = tempfile.mkstemp(prefix=".morph_tmp_", suffix=output_path.suffix, dir=str(output_path.parent))
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            clean.save(str(tmp_path), format=pil_fmt)
            os.replace(str(tmp_path), str(output_path))
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    return {"output": output_path, "kind": "image", "had_metadata": had_exif}
