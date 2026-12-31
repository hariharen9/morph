from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from morph import config as cfg_mod
from morph import deps
from morph import engine
from morph import history as hist_mod
from morph.context import record_command, record_warning
from morph.registry import ConversionResult, OptionSpec, Registry, registry


def test_multi_edge_coexistence_and_selection():
    reg = Registry()

    def fn_ocr(inp, out, **kw):
        out.write_text("ocr", encoding="utf-8")
        return ConversionResult(output=out)

    def fn_qr(inp, out, **kw):
        out.write_text("qr", encoding="utf-8")
        return ConversionResult(output=out)

    reg.register("png", "txt", backend="tesseract", family="ocr", intent="ocr", priority=20, lossiness="structural_loss")(fn_ocr)
    reg.register("png", "txt", backend="pyzbar", family="image", intent="qr", priority=10, lossiness="structural_loss")(fn_qr)

    # Both edges coexist cleanly
    edges = reg.direct_edges("png", "txt")
    assert len(edges) == 2
    assert edges[0].backend == "tesseract"
    assert edges[1].backend == "pyzbar"

    # Explicit intent/backend selection
    assert reg.find_path("png", "txt", intent="qr")[0].backend == "pyzbar"
    assert reg.find_path("png", "txt", backend="tesseract")[0].intent == "ocr"
    assert reg.validate() == []


def test_cost_aware_prefers_lossless_over_lossy():
    reg = Registry()

    def noop(inp, out, **kw):
        return ConversionResult(output=out)

    reg.register("a", "b", backend="lossy_tool", priority=10, lossiness="structural_loss")(noop)
    reg.register("a", "b", backend="lossless_tool", priority=10, lossiness="lossless")(noop)

    best = reg.find_path("a", "b")
    assert best is not None
    assert best[0].backend == "lossless_tool"


def test_scoped_config_precedence_no_clobber(tmp_path):
    reg = Registry()

    def noop(inp, out, **kw):
        return ConversionResult(output=out)

    reg.register(
        "png", "jpg", backend="pillow", family="image",
        options=[OptionSpec("quality", ("--quality",), default=75, type=int)],
    )(noop)
    reg.register(
        "mp4", "mp3", backend="ffmpeg", family="audio",
        options=[OptionSpec("quality", ("--quality",), default=5, type=int)],
    )(noop)

    raw = {
        "global": {"quality": 99},
        "family": {"image": {"quality": 85}, "audio": {"quality": 2}},
        "backend": {"pillow": {"quality": 90}},
        "route": {"png->jpg": {"quality": 92}},
    }
    img_spec = reg.direct("png", "jpg")
    aud_spec = reg.direct("mp4", "mp3")
    assert cfg_mod.resolve_options_for_spec(img_spec, raw)["quality"] == 92
    assert cfg_mod.resolve_options_for_spec(aud_spec, raw)["quality"] == 2


def test_engine_atomic_write_and_warnings(tmp_path, monkeypatch):
    monkeypatch.setattr(hist_mod, "HISTORY_FILE", tmp_path / "hist.jsonl")

    inp = tmp_path / "src.txt"
    inp.write_text("hello", encoding="utf-8")
    out = tmp_path / "dst.md"

    def custom_fail(i, o, **kw):
        o.write_text("partial garbage", encoding="utf-8")
        raise RuntimeError("boom")

    plan = engine.plan_conversion(inp, out, include_alternatives=False)
    assert plan is not None
    # Replace with failing func on a shallow copy of spec
    import dataclasses
    plan.path = [dataclasses.replace(plan.path[0], func=custom_fail)]

    events = []
    report = engine.execute_plan(plan, on_event=events.append, record_history=True, fallback=False)
    assert not report.success
    assert not out.exists()  # atomic temp file cleaned up!
    assert any(e.kind == "finished" for e in events)
    assert not list(tmp_path.glob(".morph_tmp_*"))

    # Now test success with warnings/commands
    def custom_ok(i, o, **kw):
        record_command(["fake-tool", str(i), str(o)])
        record_warning("test caveat triggered")
        o.write_text("clean output", encoding="utf-8")
        return ConversionResult(output=o)

    plan.path = [dataclasses.replace(plan.path[0], func=custom_ok)]
    report2 = engine.execute_plan(plan, verify=True, record_history=True)
    assert report2.success
    assert out.read_text(encoding="utf-8") == "clean output"
    assert report2.sha256 is not None and len(report2.sha256) == 64
    assert "test caveat triggered" in report2.warnings
    assert len(report2.commands) == 1

    # History recorded full metadata
    entries = hist_mod.read_entries(limit=5)
    assert len(entries) == 2
    assert entries[-1].sha256 == report2.sha256
    assert "test caveat triggered" in entries[-1].warnings


def test_engine_cancellation(tmp_path, monkeypatch):
    monkeypatch.setattr(hist_mod, "HISTORY_FILE", tmp_path / "hist.jsonl")
    inp = tmp_path / "src.txt"
    inp.write_text("hello", encoding="utf-8")
    out = tmp_path / "dst.md"
    plan = engine.plan_conversion(inp, out, include_alternatives=False)
    assert plan is not None
    cancel = threading.Event()
    cancel.set()
    report = engine.execute_plan(plan, cancel_event=cancel, record_history=False)
    assert not report.success
    assert report.cancelled is True


def test_history_safe_undo_protects_source_and_detects_modified(tmp_path, monkeypatch):
    monkeypatch.setattr(hist_mod, "HISTORY_FILE", tmp_path / "hist.jsonl")
    src = tmp_path / "in.csv"
    out = tmp_path / "out.json"
    src.write_text("a\n1\n", encoding="utf-8")
    out.write_text("[]", encoding="utf-8")

    entry = hist_mod.make_entry(src, "csv", out, "json", "csv → json", "native", True, 0.1, outputs=[out])
    hist_mod.append_entry(entry)

    # Fresh output is deletable
    plan = hist_mod.plan_undo(hist_mod.peek_last_operation())
    assert out in plan["deletable"]
    assert not plan["modified"]

    # Touch mtime to simulate user editing output after conversion
    import os
    future = time.time() + 10
    os.utime(out, (future, future))
    plan2 = hist_mod.plan_undo(hist_mod.peek_last_operation())
    assert out in plan2["modified"]
    assert not plan2["deletable"]

    # Source file is protected even if listed as output
    entry_bad = hist_mod.make_entry(src, "csv", src, "csv", "csv → csv", "native", True, 0.1, outputs=[src])
    plan3 = hist_mod.plan_undo([entry_bad])
    assert src in plan3["protected"]


def test_deps_check_uses_argv_and_doctor_report():
    st = deps.check("ffmpeg", probe_version=True)
    if not st.installed and st.manager:
        assert isinstance(st.install_argv, list) and len(st.install_argv) > 0
    doc = deps.doctor_report(["ffmpeg", "pandoc"])
    assert "binaries" in doc
    assert "python_capabilities" in doc
    assert doc["total_formats"] > 50


def test_registry_invariants():
    import morph.converters  # noqa: F401
    assert registry.validate() == []
