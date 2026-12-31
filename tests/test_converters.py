from pathlib import Path

import pytest


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
@pytest.mark.parametrize("target", ["yaml", "toml", "csv"])
def test_json_accepts_optional_bom(tmp_path, monkeypatch, encoding, target):
    from morph.converters import tabular

    # A BOM is not a syntax error, so the lenient fallback must not be needed.
    monkeypatch.setattr(tabular, "record_warning", pytest.fail)
    source = tmp_path / "source.json"
    source.write_text('[{"city": "Zürich"}]' if target == "csv" else '{"city": "Zürich"}', encoding=encoding)
    output = tmp_path / f"result.{target}"
    tabular.convert_table(source, output, src="json", dst=target)

    text = output.read_text(encoding="utf-8-sig")
    assert text.split() == {"yaml": ["city:", "Zürich"], "toml": ["city", "=", '"Zürich"'], "csv": ["city", "Zürich"]}[target]


def test_csv_to_parquet(dummy_files):
    import pandas as pd
    from morph.converters.tabular import convert_table

    out = dummy_files["dir"] / "out.parquet"
    convert_table(dummy_files["csv"], out, src="csv", dst="parquet")

    assert pd.read_parquet(out).to_dict("records") == [{"a": 1, "b": 2, "c": 3}]


def test_ffmpeg_video_conversion_mocked(dummy_files, mocker):
    # We don't want to actually run ffmpeg, so we mock `run_ffmpeg`
    mock_run = mocker.patch("morph.converters.video.run_ffmpeg")
    from morph.converters.video import _video_convert
    
    mp4_file = dummy_files["mp4"]
    mkv_out = dummy_files["dir"] / "out.mkv"
    
    # We pass in some options to ensure they get appended
    _video_convert(
        mp4_file, 
        mkv_out, 
        resolution="1920x1080",
        fps=30,
        crf=18
    )
    
    # Verify the command construction
    mock_run.assert_called_once()
    called_cmd = mock_run.call_args[0][0]
    
    # Assert critical flags are in the ffmpeg command array
    assert "ffmpeg" in called_cmd
    assert "-i" in called_cmd
    assert str(mp4_file) in called_cmd
    assert "-r" in called_cmd
    assert "30" in called_cmd
    assert "-crf" in called_cmd
    assert "18" in called_cmd
    assert "-vf" in called_cmd
    assert any("scale=1920:1080" in flag for flag in called_cmd)


def test_extract_audio_passes_bitrate(dummy_files, mocker):
    mock_run = mocker.patch("morph.converters.video.run_ffmpeg")
    from morph.converters.video import _extract_audio

    _extract_audio(dummy_files["mp4"], dummy_files["dir"] / "out.mp3", bitrate="192k")

    cmd = mock_run.call_args[0][0]
    assert cmd[cmd.index("-b:a") + 1] == "192k"


def test_another_backend_takes_over_when_the_first_choice_fails(dummy_files, monkeypatch):
    import dataclasses
    import json
    from morph import engine

    def broken(i, o, **kw):
        raise RuntimeError("tool crashed")

    plan = engine.plan_conversion(dummy_files["csv"], dummy_files["dir"] / "data.json", raw_config={})
    plan.path = [dataclasses.replace(plan.path[0], func=broken)]
    report = engine.execute_plan(plan, raw_config={})

    assert report.success, report.error
    assert json.loads((dummy_files["dir"] / "data.json").read_text(encoding="utf-8")) == [{"a": 1, "b": 2, "c": 3}]
    assert any("tool crashed" in w for w in report.warnings)


def test_vtracer_vectorization(dummy_files):
    from morph.converters.vtracer_converter import _image_to_svg
    from PIL import Image
    import os
    
    png_file = Path("vector_test_tmp.png")
    svg_out = Path("out_tmp.svg")
    
    try:
        # Create a 100x100 dummy image
        img = Image.new("RGB", (100, 100), color="blue")
        img.save(png_file)
        
        result = _image_to_svg(png_file, svg_out)
        
        assert result.output.exists()
        assert result.output.stat().st_size > 0
        
        content = result.output.read_text(encoding="utf-8")
        assert "<svg" in content or "<SVG" in content
    finally:
        if png_file.exists():
            os.remove(png_file)
        if svg_out.exists():
            os.remove(svg_out)


CUBE_OBJ = """
v -1.0 -1.0 -1.0
v 1.0 -1.0 -1.0
v 1.0 1.0 -1.0
v -1.0 1.0 -1.0
v -1.0 -1.0 1.0
v 1.0 -1.0 1.0
v 1.0 1.0 1.0
v -1.0 1.0 1.0
f 1 2 3 4
f 5 8 7 6
f 1 5 6 2
f 2 6 7 3
f 3 7 8 4
f 5 1 4 8
"""

def test_obj_to_glb(dummy_files):
    trimesh = pytest.importorskip("trimesh")
    from morph.converters.models_3d import _with_trimesh

    obj_in = dummy_files["dir"] / "cube.obj"
    obj_in.write_text(CUBE_OBJ, encoding="utf-8")
    glb_out = dummy_files["dir"] / "cube.glb"

    _with_trimesh(obj_in, glb_out, src="obj", dst="glb")

    assert trimesh.load(glb_out, force="mesh").extents.tolist() == [2, 2, 2]


def test_obj_to_image_draws_the_model(dummy_files):
    pytest.importorskip("trimesh")
    from PIL import Image
    from morph.converters.models_3d import _simple_render

    obj_in = dummy_files["dir"] / "cube.obj"
    obj_in.write_text(CUBE_OBJ, encoding="utf-8")
    png_out = dummy_files["dir"] / "cube.png"

    _simple_render(obj_in, png_out, src="obj", size=200)

    with Image.open(png_out) as img:
        assert len(img.convert("RGB").getcolors(maxcolors=40000)) > 2


def test_gtk3_dependency_check(mocker):
    from morph.deps import check
    mocker.patch("morph.deps.platform.system", return_value="Windows")
    mocker.patch("morph.deps._refresh_windows_path")  # reads the registry, which only exists on Windows
    mocker.patch("morph.deps.detect_package_manager", return_value="winget")
    
    # 1. Mock ctypes.util.find_library to return a path (meaning installed)
    mock_find = mocker.patch("ctypes.util.find_library", return_value="some_gobject_lib")
    status = check("gtk3")
    assert status.installed is True
    
    # 2. Mock ctypes to fail and verify status is not installed, winget command is correct
    mock_find.return_value = None
    
    # We mock __import__ to fail for weasyprint specifically to simulate it missing/broken
    orig_import = __import__
    def mock_import(name, *args, **kwargs):
        if name == "weasyprint":
            raise ImportError
        return orig_import(name, *args, **kwargs)
        
    mocker.patch("builtins.__import__", side_effect=mock_import)
    
    status_missing = check("gtk3")
    assert status_missing.installed is False
    assert "tschoonj.GTKForWindows" in status_missing.install_cmd

