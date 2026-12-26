from __future__ import annotations

import json
from pathlib import Path

import fitz
import pytest
from PIL import Image
from typer.testing import CliRunner

from morph import doc_tools
from morph import history as hist_mod
from morph import os_integration
from morph.cli import app

runner = CliRunner()


def _make_pdf(path: Path, pages_text: list[str], metadata: dict | None = None) -> Path:
    doc = fitz.open()
    for text in pages_text:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    if metadata:
        doc.set_metadata(metadata)
    doc.save(str(path))
    doc.close()
    return path


def test_parse_page_ranges():
    assert doc_tools.parse_page_ranges("1-3,5,2", 6) == [0, 1, 2, 4]
    with pytest.raises(ValueError):
        doc_tools.parse_page_ranges("0-2", 5)
    with pytest.raises(ValueError):
        doc_tools.parse_page_ranges("2-9", 5)


def test_merge_and_split_pdf_cli(tmp_path, monkeypatch):
    monkeypatch.setattr(hist_mod, "HISTORY_FILE", tmp_path / "hist.jsonl")
    p1 = _make_pdf(tmp_path / "a.pdf", ["Page A1", "Page A2"])
    p2 = _make_pdf(tmp_path / "b.pdf", ["Page B1", "Page B2", "Page B3"])
    merged = tmp_path / "merged.pdf"

    res_m = runner.invoke(app, ["merge", str(p1), str(p2), str(merged), "--json"])
    assert res_m.exit_code == 0
    mdata = json.loads(res_m.stdout)
    assert mdata["pages"] == 5 and merged.exists()

    subset = tmp_path / "subset.pdf"
    res_s = runner.invoke(app, ["split", str(merged), "--pages", "2-4", "-o", str(subset), "--json"])
    assert res_s.exit_code == 0
    assert json.loads(res_s.stdout)["pages"] == 3
    with fitz.open(str(subset)) as doc:
        assert len(doc) == 3

    split_dir = tmp_path / "chunks"
    res_e = runner.invoke(app, ["split", str(merged), "--every", "2", "--out-dir", str(split_dir), "--json"])
    assert res_e.exit_code == 0
    assert len(json.loads(res_e.stdout)["outputs"]) == 3


def test_redact_pdf_removes_text(tmp_path, monkeypatch):
    monkeypatch.setattr(hist_mod, "HISTORY_FILE", tmp_path / "hist.jsonl")
    src = _make_pdf(tmp_path / "secret.pdf", ["Account secret-12345 is confidential."])
    dst = tmp_path / "clean.pdf"

    res = runner.invoke(app, ["redact", str(src), str(dst), "--text", "secret-12345", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.stdout)
    assert data["redactions"] >= 1
    with fitz.open(str(dst)) as doc:
        text = doc[0].get_text()
        assert "secret-12345" not in text
        assert "confidential" in text


def test_strip_meta_pdf_and_image(tmp_path, monkeypatch):
    monkeypatch.setattr(hist_mod, "HISTORY_FILE", tmp_path / "hist.jsonl")
    pdf_in = _make_pdf(tmp_path / "meta.pdf", ["Hello"], metadata={"author": "Alice", "title": "Private"})
    pdf_out = tmp_path / "nometa.pdf"
    res_p = runner.invoke(app, ["strip-meta", str(pdf_in), str(pdf_out), "--json"])
    assert res_p.exit_code == 0
    with fitz.open(str(pdf_out)) as doc:
        assert not (doc.metadata or {}).get("author")

    img_in = tmp_path / "photo.jpg"
    img_out = tmp_path / "clean.jpg"
    img = Image.new("RGB", (40, 40), (10, 120, 200))
    exif = Image.Exif()
    exif[271] = "TestCamera"
    img.save(img_in, exif=exif.tobytes())

    res_i = runner.invoke(app, ["strip-meta", str(img_in), str(img_out), "--json"])
    assert res_i.exit_code == 0
    assert json.loads(res_i.stdout)["had_metadata"] is True
    with Image.open(img_out) as cleaned:
        assert 271 not in cleaned.getexif()


def test_completion_and_context_menu_cli():
    res = runner.invoke(app, ["completion", "powershell"])
    assert res.exit_code == 0
    assert "--install-completion powershell" in res.stdout

    res_bad = runner.invoke(app, ["completion", "unknownshell"])
    assert res_bad.exit_code == 1

    st = os_integration.context_menu_status()
    assert "supported" in st and "installed" in st


def test_morph_entry_importable():
    import morph_entry
    assert hasattr(morph_entry, "app")
