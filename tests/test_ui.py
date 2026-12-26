from __future__ import annotations

import asyncio
from pathlib import Path

from morph import ui_helpers as uih
from morph.registry import OptionSpec, registry


def test_parse_option_value_validation():
    opt_int = OptionSpec("fps", ("--fps",), type=int, default=30)
    assert uih.parse_option_value(opt_int, "") == (30, None)
    assert uih.parse_option_value(opt_int, "60") == (60, None)
    val, err = uih.parse_option_value(opt_int, "abc")
    assert val == 30 and err is not None and "integer" in err

    opt_choice = OptionSpec("mode", ("--mode",), default="spline", choices=("spline", "polygon"))
    assert uih.parse_option_value(opt_choice, "polygon") == ("polygon", None)
    _, err2 = uih.parse_option_value(opt_choice, "invalid")
    assert err2 is not None

    opt_flag_off = OptionSpec("wb", ("--no-wb",), default=True, action="store_false")
    assert uih.parse_option_value(opt_flag_off, False) == (True, None)
    assert uih.parse_option_value(opt_flag_off, True) == (False, None)


def test_no_shell_true_in_morph_package():
    import ast
    root = Path(__file__).resolve().parent.parent / "morph"
    hits = []
    for py_file in root.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        hits.append(f"{py_file}:{node.lineno}")
    assert hits == [], f"Found shell=True calls in: {hits}"


def test_tui_and_gui_import_and_tui_mounts():
    import morph.tui as tui_mod
    import morph.gui as gui_mod

    assert hasattr(tui_mod, "MorphApp")
    assert hasattr(gui_mod, "App")

    async def _smoke():
        app = tui_mod.MorphApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            assert app.query_one("#path_field") is not None
            assert app.query_one("#route_summary") is not None

    asyncio.run(_smoke())


def test_route_label_includes_intent():
    path = registry.find_path("png", "txt", intent="qr")
    assert path is not None
    label = uih.route_label("png", path)
    assert "pyzbar" in label and "qr" in label
