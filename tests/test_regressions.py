"""End-to-end regressions: conversions that failed, or lost data while reporting success."""

from __future__ import annotations

import base64
import dataclasses
import json
from pathlib import Path

import fitz
import openpyxl
import pytest
import tomlkit
from packaging.requirements import Requirement

import morph.converters  # noqa: F401
from morph import deps, engine
from morph.registry import ConversionResult

ROOT = Path(__file__).resolve().parent.parent


def _convert(src: Path, dst: Path, *, intent: str | None = None, **options) -> engine.ExecutionReport:
    plan = engine.plan_conversion(src, dst, intent=intent, raw_config={})
    assert plan is not None
    return engine.execute_plan(plan, options, record_history=False, raw_config={})


def _make_pdf(path: Path, pages: list[str]) -> Path:
    doc = fitz.open()
    for text in pages:
        doc.new_page().insert_text((72, 100), text, fontsize=28)
    doc.save(str(path))
    doc.close()
    return path


# ── pdf → txt ────────────────────────────────────────────────────────────────

def test_pdf_to_txt_default_route_extracts_digital_text(tmp_path):
    src = _make_pdf(tmp_path / "doc.pdf", ["Quarterly report"])
    dst = tmp_path / "doc.txt"

    report = _convert(src, dst)

    assert report.success, report.error
    assert "Quarterly report" in dst.read_text(encoding="utf-8")


@pytest.mark.skipif(not deps.is_installed("tesseract"), reason="needs tesseract")
def test_pdf_to_txt_ocr_intent_reads_every_page(tmp_path):
    src = _make_pdf(tmp_path / "scan.pdf", ["First page", "Second page"])
    dst = tmp_path / "scan.txt"

    report = _convert(src, dst, intent="ocr")

    assert report.success, report.error
    assert report.pages == 2
    text = dst.read_text(encoding="utf-8")
    assert "First page" in text and "Second page" in text


# ── csv → xlsx ───────────────────────────────────────────────────────────────

def _column_after_xlsx(tmp_path: Path, values: list[str], **options) -> list[object]:
    src = tmp_path / "in.csv"
    dst = tmp_path / "out.xlsx"
    rows = "".join(f"{i},{v}\n" for i, v in enumerate(values))
    src.write_text("id,value\n" + rows, encoding="utf-8")
    report = _convert(src, dst, **options)
    assert report.success, report.error
    wb = openpyxl.load_workbook(dst)
    out = [row[1].value for row in wb.active.iter_rows(min_row=2)]
    wb.close()
    return out


def test_csv_to_xlsx_keeps_text_in_mostly_numeric_column(tmp_path):
    values = [str(n) for n in range(10, 19)] + ["unknown"]
    assert _column_after_xlsx(tmp_path, values) == [*range(10, 19), "unknown"]


def test_csv_to_xlsx_keeps_text_in_mostly_date_column(tmp_path):
    values = [f"2026-03-0{d}" for d in range(1, 10)] + ["pending"]
    out = _column_after_xlsx(tmp_path, values)
    assert [v.day for v in out[:9]] == list(range(1, 10))
    assert out[9] == "pending"


def test_csv_to_xlsx_keeps_leading_zeros(tmp_path):
    values = ["01230", "00999", "94105"]
    assert _column_after_xlsx(tmp_path, values) == values


def test_csv_to_xlsx_still_types_decimals_below_one(tmp_path):
    assert _column_after_xlsx(tmp_path, ["0", "0.5", "-0.25"]) == [0, 0.5, -0.25]


def test_csv_to_xlsx_explicit_date_format_wins_over_leading_zeros(tmp_path):
    out = _column_after_xlsx(tmp_path, ["01032026", "02032026"], date_input_fmt="%d%m%Y")
    assert [(v.day, v.month, v.year) for v in out] == [(1, 3, 2026), (2, 3, 2026)]


# ── vtracer ──────────────────────────────────────────────────────────────────

def test_vtracer_requirement_excludes_incompatible_1x_api():
    project = tomlkit.parse((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    requirement = next(r for r in map(Requirement, project["dependencies"]) if r.name == "vtracer")

    assert requirement.specifier.contains("0.6.15")
    assert not requirement.specifier.contains("1.0.0")
    assert not requirement.specifier.contains("1.1.0")


# ── 3D → glTF ────────────────────────────────────────────────────────────────

def test_embed_gltf_resources_inlines_buffers_and_images(tmp_path):
    from morph.converters.models_3d import _embed_gltf_resources

    (tmp_path / "scene data.bin").write_bytes(b"\x01\x02")
    (tmp_path / "skin.png").write_bytes(b"png-bytes")
    src = tmp_path / "scene.gltf"
    src.write_text(json.dumps({
        "asset": {"version": "2.0"},
        "buffers": [{"uri": "scene%20data.bin", "byteLength": 2}],
        "images": [{"uri": "skin.png", "mimeType": "image/png"}, {"bufferView": 0}],
    }), encoding="utf-8")
    dst = tmp_path / "out" / "scene.gltf"
    dst.parent.mkdir()

    _embed_gltf_resources(src, dst)

    data = json.loads(dst.read_text(encoding="utf-8"))
    b64 = lambda raw: base64.b64encode(raw).decode("ascii")  # noqa: E731
    assert data["buffers"][0]["uri"] == "data:application/octet-stream;base64," + b64(b"\x01\x02")
    assert data["images"][0]["uri"] == "data:image/png;base64," + b64(b"png-bytes")
    assert data["images"][1] == {"bufferView": 0}


def test_obj_to_gltf_writes_one_self_contained_file(tmp_path, monkeypatch):
    pytest.importorskip("bpy")
    monkeypatch.chdir(tmp_path)  # Blender drops a .cache folder in the working directory
    src = tmp_path / "tri.obj"
    src.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", encoding="utf-8")
    out_dir = tmp_path / "out"
    dst = out_dir / "tri.gltf"

    report = _convert(src, dst)

    assert report.success, report.error
    assert [p.name for p in out_dir.iterdir()] == ["tri.gltf"]
    data = json.loads(dst.read_text(encoding="utf-8"))
    assert data["buffers"][0]["uri"].startswith("data:")


def test_engine_fails_when_converter_writes_no_output(tmp_path):
    src = tmp_path / "a.csv"
    src.write_text("a\n1\n", encoding="utf-8")
    plan = engine.plan_conversion(src, tmp_path / "a.json", raw_config={})
    assert plan is not None
    plan.path = [dataclasses.replace(plan.path[0], func=lambda i, o, **kw: ConversionResult(output=o))]

    report = engine.execute_plan(plan, record_history=False, raw_config={}, fallback=False)

    assert not report.success
    assert "no output" in report.error
    assert report.failed_step == "csv → json"
