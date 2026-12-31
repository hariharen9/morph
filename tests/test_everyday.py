"""What people do with morph day to day: type a command, combine files, change their mind."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import fitz
import openpyxl
import pytest
from PIL import Image
from typer.testing import CliRunner

from morph import combine, engine, session
from morph.cli import app
from morph.converters.tabular import convert_table
from morph.formats import detect_format, suggest
from morph.history import undo_last
from morph.registry import registry

runner = CliRunner()


@pytest.fixture
def people(tmp_path) -> Path:
    path = tmp_path / "people.csv"
    path.write_text("id,name,zip\n1,Zoë,01234\n2,Li,00501\n", encoding="utf-8")
    return path


# ── data keeps its values in every format ──

@pytest.mark.parametrize("fmt", ["json", "jsonl", "yaml", "xml", "toml", "parquet", "feather", "sqlite", "sql", "xlsx", "ods", "tsv", "html", "md"])
def test_table_survives_a_round_trip(people, tmp_path, fmt):
    there, back = tmp_path / f"t.{fmt}", tmp_path / "back.json"
    convert_table(people, there, src="csv", dst=fmt)
    convert_table(there, back, src=fmt, dst="json")

    rows = json.loads(back.read_text(encoding="utf-8"))
    while isinstance(rows, dict):  # xml and toml need a named root
        rows = next(iter(rows.values()))
    assert [(str(r["id"]), r["name"], str(r["zip"])) for r in rows] == [("1", "Zoë", "01234"), ("2", "Li", "00501")]


def test_nested_json_to_yaml_keeps_its_shape(tmp_path):
    import yaml

    data = {"server": {"ports": [80, 443], "tls": True}, "name": "x"}
    src = tmp_path / "a.json"
    src.write_text(json.dumps(data), encoding="utf-8")
    convert_table(src, tmp_path / "a.yaml", src="json", dst="yaml")
    assert yaml.safe_load((tmp_path / "a.yaml").read_text(encoding="utf-8")) == data


# ── command line ──

def test_target_can_be_just_a_format(people):
    result = runner.invoke(app, [str(people), "json"])
    assert result.exit_code == 0, result.output
    assert people.with_suffix(".json").exists()


def test_options_can_come_before_the_files(people, tmp_path):
    result = runner.invoke(app, ["--delimiter", ",", str(people), str(tmp_path / "out.json")])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "out.json").exists()


def test_unknown_option_is_refused_and_nothing_is_written(people):
    result = runner.invoke(app, [str(people), "xlsx", "--heder-bg", "ff0000"])
    assert result.exit_code == 1
    assert "--header-bg" in result.output
    assert not people.with_suffix(".xlsx").exists()


def test_several_files_and_one_output_are_combined(people, tmp_path):
    other = tmp_path / "more.csv"
    other.write_text("x\n1\n", encoding="utf-8")
    result = runner.invoke(app, [str(people), str(other), str(tmp_path / "book.xlsx")])
    assert result.exit_code == 0, result.output
    wb = openpyxl.load_workbook(tmp_path / "book.xlsx")
    assert wb.sheetnames == ["people", "more"]
    wb.close()


def test_the_error_names_the_problem_with_the_file(people, tmp_path, monkeypatch):
    import dataclasses

    from morph.context import InputProblem

    def tool_failed(i, o, **kw):
        raise RuntimeError("tool crashed")

    def file_problem(i, o, **kw):
        raise InputProblem("The table is empty.")

    plan = engine.plan_conversion(people, tmp_path / "x.json", raw_config={})
    spec = plan.path[0]
    plan.path = [dataclasses.replace(spec, func=tool_failed)]
    second = dataclasses.replace(spec, func=file_problem, backend="second")
    monkeypatch.setattr(engine.registry, "find_path", lambda *a, **kw: [second])
    report = engine.execute_plan(plan, raw_config={})
    assert not report.success
    assert report.error == "The table is empty."


# ── combining ──

def test_pictures_and_text_become_one_pdf(tmp_path):
    Image.new("RGB", (60, 40), "red").save(tmp_path / "a.png")
    Image.new("RGB", (60, 40), "blue").save(tmp_path / "b.jpg")
    report = combine.combine([tmp_path / "a.png", tmp_path / "b.jpg"], tmp_path / "all.pdf")
    assert report.count == 2
    with fitz.open(tmp_path / "all.pdf") as doc:
        assert len(doc) == 2


def test_tables_become_one_database(people, tmp_path):
    other = tmp_path / "more.csv"
    other.write_text("x\n1\n", encoding="utf-8")
    combine.combine([people, other], tmp_path / "all.sqlite")
    con = sqlite3.connect(tmp_path / "all.sqlite")
    assert {r[0] for r in con.execute("select name from sqlite_master where type='table'")} == {"people", "more"}
    con.close()


# ── undo ──

def test_undo_brings_back_an_overwritten_file(people, tmp_path):
    out = tmp_path / "out.json"
    out.write_text("precious", encoding="utf-8")
    assert engine.execute_plan(engine.plan_conversion(people, out, raw_config={}), if_exists="overwrite", raw_config={}).success
    assert out.read_text(encoding="utf-8") != "precious"

    undo_last()
    assert out.read_text(encoding="utf-8") == "precious"


# ── choosing formats and routes ──

def test_a_wrong_extension_is_noticed(tmp_path):
    path = tmp_path / "photo.jpg"
    Image.new("RGB", (4, 4)).save(path, "PNG")
    assert detect_format(path) == "png"


def test_swapped_letters_are_understood():
    assert suggest("pfd", registry.all_formats())[0] == "pdf"


def test_a_failed_video_conversion_never_becomes_a_transcript():
    route = registry.find_path("avi", "mp4")
    assert route and [s.intent for s in route] == ["convert"]
    for path in registry.find_alternatives("avi", "mp4", limit=5):
        assert not {"transcribe", "speak"} <= {s.intent for s in path}


# ── what both apps use ──

def test_selection_of_mixed_files_offers_a_combined_pdf(people, tmp_path):
    Image.new("RGB", (60, 40), "red").save(tmp_path / "a.png")
    sel = session.Selection([str(tmp_path)])
    assert sel.formats == {"csv": 1, "png": 1}
    assert sel.can_combine("pdf")
    assert "pdf" in [t.fmt for _title, group in sel.targets() for t in group]


def test_dropped_paths_with_quotes_and_spaces():
    assert session.split_paths('"C:/my files/a.png" "C:/b.png"') == ["C:/my files/a.png", "C:/b.png"]
    assert session.split_paths("C:/my files/a.png") == ["C:/my files/a.png"]


def test_session_run_reports_problems_instead_of_raising(tmp_path):
    bad = tmp_path / "bad.xlsx"
    bad.write_bytes(b"not a workbook")
    outcome = session.run(session.Selection([str(bad)]), "csv", tmp_path / "bad.csv")
    assert not outcome.ok and outcome.errors
