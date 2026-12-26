from __future__ import annotations

import json
import zipfile
from pathlib import Path

from typer.testing import CliRunner

from morph import history as hist_mod
from morph.batch import collect_inputs, detect_collisions
from morph.cli import app

runner = CliRunner()


def test_version_reads_morphconv():
    res = runner.invoke(app, ["--version"])
    assert res.exit_code == 0
    assert "unknown" not in res.stdout.lower()
    assert "morph" in res.stdout.lower()


def test_explain_and_json_show_ocr_and_qr_alternatives(tmp_path):
    img = tmp_path / "photo.png"
    img.write_bytes(b"fake")
    out = tmp_path / "out.txt"

    res = runner.invoke(app, [str(img), str(out), "--explain", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.stdout)
    assert data["dry_run"] is True
    assert data["plan"]["hops"][0]["backend"] == "tesseract"
    assert data["plan"]["hops"][0]["intent"] == "ocr"
    alt_intents = [i for a in data["plan"]["alternatives"] for i in a["intents"]]
    assert "qr" in alt_intents

    # Explicitly select QR
    res_qr = runner.invoke(app, [str(img), str(out), "--intent", "qr", "--explain", "--json"])
    assert res_qr.exit_code == 0
    qr_data = json.loads(res_qr.stdout)
    assert qr_data["plan"]["hops"][0]["backend"] == "pyzbar"


def test_formats_and_deps_and_doctor_json():
    res_f = runner.invoke(app, ["formats", "--json"])
    assert res_f.exit_code == 0
    f_data = json.loads(res_f.stdout)
    assert f_data["total_formats"] >= 100
    assert f_data["total_specs"] > f_data["total_primary_routes"]  # multi-edges active!

    res_d = runner.invoke(app, ["deps", "--json"])
    assert res_d.exit_code == 0
    assert isinstance(json.loads(res_d.stdout), list)

    res_doc = runner.invoke(app, ["doctor", "--json"])
    assert res_doc.exit_code == 0
    doc = json.loads(res_doc.stdout)
    assert doc["registry_issues"] == []


def test_config_scoped_show_and_path(tmp_path, monkeypatch):
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    res_path = runner.invoke(app, ["config", "--path"])
    assert res_path.exit_code == 0
    assert ".morphrc" in res_path.stdout

    res_gen = runner.invoke(app, ["config"])
    assert res_gen.exit_code == 0
    text = (tmp_path / ".morphrc").read_text(encoding="utf-8")
    assert "family:" in text and "backend:" in text and "route:" in text

    res_show = runner.invoke(app, ["config", "--show"])
    assert res_show.exit_code == 0
    assert "global:" in res_show.stdout


def test_batch_collision_detection(tmp_path):
    (tmp_path / "photo.png").write_bytes(b"png")
    (tmp_path / "photo.jpg").write_bytes(b"jpg")
    jobs = collect_inputs([str(tmp_path)], "webp")
    collisions = detect_collisions(jobs)
    assert len(collisions) == 1
    assert next(iter(collisions)).name == "photo.webp"


def test_batch_json_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(hist_mod, "HISTORY_FILE", tmp_path / "hist.jsonl")
    (tmp_path / "a.csv").write_text("k,v\n1,2\n", encoding="utf-8")
    (tmp_path / "b.csv").write_text("k,v\n3,4\n", encoding="utf-8")
    out_dir = tmp_path / "out"

    res = runner.invoke(app, ["batch", str(tmp_path), "json", "--out-dir", str(out_dir), "--json", "-y"])
    assert res.exit_code == 0
    data = json.loads(res.stdout)
    assert data["converted"] == 2
    assert data["failed"] == 0
    assert (out_dir / "a.json").exists()
    assert (out_dir / "b.json").exists()


def test_pack_strip_top_level_and_dry_run(tmp_path):
    sub = tmp_path / "myproj" / "src"
    sub.mkdir(parents=True)
    (sub / "app.py").write_text("print(1)", encoding="utf-8")
    (sub / "util.py").write_text("print(2)", encoding="utf-8")
    archive = tmp_path / "bundle.zip"

    res_dry = runner.invoke(app, ["pack", str(tmp_path / "myproj"), str(archive), "-r", "--strip-top-level", "--dry-run"])
    assert res_dry.exit_code == 0
    assert not archive.exists()

    res = runner.invoke(app, ["pack", str(tmp_path / "myproj"), str(archive), "-r", "--strip-top-level", "-q"])
    assert res.exit_code == 0
    assert archive.exists()
    with zipfile.ZipFile(archive) as zf:
        names = set(zf.namelist())
        assert "app.py" in names and "util.py" in names


def test_undo_dry_run_and_execute(tmp_path, monkeypatch):
    monkeypatch.setattr(hist_mod, "HISTORY_FILE", tmp_path / "hist.jsonl")
    src = tmp_path / "data.csv"
    dst = tmp_path / "data.json"
    src.write_text("a,b\n1,2\n", encoding="utf-8")

    res_conv = runner.invoke(app, [str(src), str(dst), "-q"])
    assert res_conv.exit_code == 0
    assert dst.exists()

    res_dry = runner.invoke(app, ["undo", "--dry-run"])
    assert res_dry.exit_code == 0
    assert "delete" in res_dry.stdout
    assert dst.exists()

    res_undo = runner.invoke(app, ["undo", "-y"])
    assert res_undo.exit_code == 0
    assert not dst.exists()
    assert src.exists()
