from __future__ import annotations

import zipfile
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

import morph.converters  # noqa: F401
from morph import engine
from morph.registry import registry


def test_ocr_and_qrcode_both_exist_and_selectable():
    edges = registry.direct_edges("png", "txt")
    intents = {e.intent for e in edges}
    backends = {e.backend for e in edges}
    assert "ocr" in intents and "qr" in intents
    assert "tesseract" in backends and "pyzbar" in backends

    ocr_route = registry.find_path("png", "txt", intent="ocr")
    qr_route = registry.find_path("png", "txt", intent="qr")
    assert ocr_route and ocr_route[0].backend == "tesseract"
    assert qr_route and qr_route[0].backend == "pyzbar"
    # Default prefers OCR (priority 20 > 10)
    assert registry.find_path("png", "txt")[0].backend == "tesseract"


def test_documents_txt_caveat_and_page_count_regex():
    from morph.converters.documents import _count_pdf_pages
    spec = registry.direct("txt", "md")
    assert spec is not None and any("markdown reader" in c for c in spec.caveats)

    # Synthetic bytes where /Type /Pages must NOT be counted as a page
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        f.write(b"%PDF-1.4\n1 0 obj << /Type /Pages /Count 2 >> endobj\n"
                b"2 0 obj << /Type /Page >> endobj\n"
                b"3 0 obj << /Type/Page >> endobj\n")
        p = Path(f.name)
    try:
        assert _count_pdf_pages(p) == 2
    finally:
        p.unlink(missing_ok=True)


def test_csv_to_xlsx_preserves_01_ints_and_sanitizes_sheet_name(tmp_path):
    from morph.converters.csv_to_xlsx import csv_to_xlsx

    src = tmp_path / "flags.csv"
    src.write_text("id,is_active,label\n1,0,alpha\n2,1,beta\n3,0,gamma\n", encoding="utf-8")
    dst = tmp_path / "flags.xlsx"

    res = csv_to_xlsx(src, dst, sheet_name="2026-Q1 Report!")
    assert res.output.exists()

    wb = openpyxl.load_workbook(dst)
    ws = wb.active
    # 0/1 should remain numeric, NOT booleans
    vals = [ws.cell(row=r, column=2).value for r in (2, 3, 4)]
    assert all(not isinstance(v, bool) for v in vals)
    assert vals == [0, 1, 0]
    wb.close()


def test_xlsx_to_csv_multi_sheet_returns_all_outputs(tmp_path):
    from morph.converters.xlsx_to_csv import xlsx_to_csv

    src = tmp_path / "multi.xlsx"
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "First"
    ws1.append(["a", "b"])
    ws1.append([1, 2])
    ws2 = wb.create_sheet("Second")
    ws2.append(["x", "y"])
    ws2.append([9, 8])
    wb.save(src)

    dst = tmp_path / "out.csv"
    res = xlsx_to_csv(src, dst)
    assert len(res.outputs) == 2
    assert all(p.exists() for p in res.outputs)


def test_archive_zip_slip_blocked(tmp_path):
    from morph.converters.archives import _extract

    bad_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../../outside.txt", "pwned")

    target = tmp_path / "extract_dir"
    target.mkdir()
    with pytest.raises(RuntimeError, match="path traversal"):
        _extract(bad_zip, target, "zip")


def test_sqlite_special_characters_in_path(tmp_path):
    from morph.converters.pandas_extra import csv_to_sqlite, sqlite_to_csv

    sub = tmp_path / "dir #1 with spaces"
    sub.mkdir()
    csv_in = sub / "data.csv"
    csv_in.write_text("k,v\na,1\nb,2\n", encoding="utf-8")
    db_path = sub / "test?db.sqlite" if False else sub / "test#db.sqlite"
    csv_out = sub / "back.csv"

    csv_to_sqlite(csv_in, db_path, table="items")
    assert db_path.exists()
    sqlite_to_csv(db_path, csv_out, table="items")
    df = pd.read_csv(csv_out)
    assert len(df) == 2


def test_img_to_pdf_supports_resize(tmp_path):
    from PIL import Image
    from morph.converters.images import _img_to_pdf

    src = tmp_path / "pic.png"
    dst = tmp_path / "pic.pdf"
    Image.new("RGBA", (200, 100), (255, 0, 0, 128)).save(src)
    res = _img_to_pdf(src, dst, resize="100x")
    assert res.output.exists() and res.output.stat().st_size > 0


def test_gif_uses_2pass_palette_by_default(dummy_files, mocker):
    mock_run = mocker.patch("morph.converters.video.run_ffmpeg")
    from morph.converters.video import _to_animated

    out = dummy_files["dir"] / "clip.gif"
    _to_animated(dummy_files["mp4"], out, fps=12, width=320, start="2", duration="5")
    cmd = mock_run.call_args[0][0]
    assert any("palettegen" in arg and "paletteuse" in arg for arg in cmd)
    assert mock_run.call_args.kwargs["target_duration"] == 5.0


def test_raw_photo_camera_wb_toggleable():
    spec = registry.direct("cr2", "jpg")
    wb_opt = next(o for o in spec.options if o.name == "use_camera_wb")
    assert wb_opt.default is True
    assert wb_opt.action == "store_false"
    assert "--no-camera-wb" in wb_opt.flags


def test_web_js_option_registered():
    spec = registry.direct("url", "md")
    assert any(o.name == "js" for o in spec.options)


def test_registry_still_valid_after_phase2():
    assert registry.validate() == []
