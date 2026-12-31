from pathlib import Path

import pytest



@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_json_to_yaml_accepts_optional_bom(tmp_path, encoding):
    import yaml
    from morph.converters.json_yaml import json_to_yaml

    source = tmp_path / "source.json"
    source.write_text('{"city": "Zürich"}', encoding=encoding)
    output = tmp_path / "result.yaml"
    json_to_yaml(source, output)
    assert yaml.safe_load(output.read_text(encoding="utf-8")) == {"city": "Zürich"}


def test_pandas_native_conversion(dummy_files):
    # Actually test csv -> parquet
    # PyArrow and pandas are installed, so this will work natively
    from morph.converters.pandas_extra import csv_to_parquet
    
    csv_file = dummy_files["csv"]
    parquet_out = dummy_files["dir"] / "out.parquet"
    
    result = csv_to_parquet(csv_file, parquet_out)
    
    assert result.output.exists()
    assert result.output.stat().st_size > 0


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


def test_ffmpeg_extract_audio_mocked(dummy_files, mocker):
    mock_run = mocker.patch("morph.converters.video.run_ffmpeg")
    from morph.converters.video import _extract_audio
    
    mp4_file = dummy_files["mp4"]
    mp3_out = dummy_files["dir"] / "out.mp3"
    
    _extract_audio(mp4_file, mp3_out, bitrate="192k")
    
    called_cmd = mock_run.call_args[0][0]
    assert "-vn" in called_cmd  # Video null (extract audio)
    assert "-b:a" in called_cmd
    assert "192k" in called_cmd


def test_pandoc_fallback_mocked(dummy_files, mocker):
    """Test that pandoc correctly falls back to pdflatex if xelatex fails."""
    # We mock subprocess.run in documents.py
    # xelatex fails (returncode 1), pdflatex succeeds (returncode 0)
    mock_run = mocker.patch("morph.converters.documents.subprocess.run")
    
    class MockCompletedProcess:
        def __init__(self, returncode, stderr):
            self.returncode = returncode
            self.stderr = stderr
            self.stdout = b""

    def mock_run_side_effect(cmd, **kwargs):
        if "xelatex" in cmd:
            return MockCompletedProcess(1, b"xelatex error")
        return MockCompletedProcess(0, b"")
        
    mock_run.side_effect = mock_run_side_effect
    mocker.patch("morph.converters.documents.shutil.which", return_value="path")
    
    from morph.converters.documents import _pandoc_convert
    
    md_file = dummy_files["md"]
    pdf_out = dummy_files["dir"] / "out.pdf"
    
    _pandoc_convert(md_file, pdf_out, src="md", dst="pdf")
    
    # It should have called subprocess.run at least twice (one for xelatex, one for pdflatex fallback)
    assert mock_run.call_count >= 2
    first_call_cmd = mock_run.call_args_list[0][0][0]
    assert "--pdf-engine" in first_call_cmd
    assert "xelatex" in first_call_cmd


def test_preprocess_svgs_fallback(dummy_files):
    from morph.converters.documents import _preprocess_svgs
    
    # Create a dummy markdown file referencing an SVG image
    md_content = "# Test\n![License](https://img.shields.io/badge/License-MIT-yellow.svg)\nSome text <img src=\"local.svg\" class=\"img\">"
    md_file = dummy_files["dir"] / "test_svg.md"
    md_file.write_text(md_content, encoding="utf-8")
    
    # We pass in a temporary directory for outputs
    tmp_out = dummy_files["dir"] / "tmp_preprocess"
    tmp_out.mkdir(exist_ok=True)
    
    # Process the file
    res_path = _preprocess_svgs(md_file, tmp_out, "md")
    
    # It should return a new preprocessed path
    assert res_path != md_file
    assert res_path.exists()
    
    new_content = res_path.read_text(encoding="utf-8")
    # Verify that the image was converted to a standard hyperlink/anchor
    assert "![License]" not in new_content
    assert "[License](https://img.shields.io/badge/License-MIT-yellow.svg)" in new_content
    assert "<img" not in new_content
    assert '<a href="local.svg">[SVG Image]</a>' in new_content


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

def test_models_3d_conversion(dummy_files):
    from morph.converters.models_3d import _3d_to_3d
    
    obj_in = dummy_files["dir"] / "cube.obj"
    obj_in.write_text(CUBE_OBJ, encoding="utf-8")
    glb_out = dummy_files["dir"] / "cube.glb"
    
    result = _3d_to_3d(obj_in, glb_out)
    
    assert result.output.exists()
    assert result.output.stat().st_size > 0


def test_models_3d_to_image(dummy_files):
    from morph.converters.models_3d import _3d_to_image
    
    obj_in = dummy_files["dir"] / "cube.obj"
    obj_in.write_text(CUBE_OBJ, encoding="utf-8")
    png_out = dummy_files["dir"] / "cube.png"
    
    result = _3d_to_image(obj_in, png_out)
    
    assert result.output.exists()
    assert result.output.stat().st_size > 0


def test_gtk3_dependency_check(mocker):
    from morph.deps import check
    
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

