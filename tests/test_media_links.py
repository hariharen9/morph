"""Videos from links, tested against a small web page served by the test itself."""
from __future__ import annotations

import functools
import http.server
import shutil
import subprocess
import threading

import pytest
from typer.testing import CliRunner

import morph.converters  # noqa: F401
from morph.cli import app
from morph.cli_convert import suggested_targets
from morph.context import InputProblem
from morph.converters import media_links
from morph.registry import registry

runner = CliRunner()
needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs FFmpeg")

VTT = "WEBVTT\n\n00:00:00.000 --> 00:00:01.500\nHello from the page\n"


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


@pytest.fixture
def site(tmp_path, monkeypatch):
    root = tmp_path / "site"
    root.mkdir()
    (root / "talk").mkdir()
    (root / "talk" / "index.html").write_text(
        '<html><head><title>My talk: part 1/2</title></head><body><video src="/clip.mp4">'
        '<track kind="subtitles" srclang="en" src="/subs.vtt"></video></body></html>', encoding="utf-8")
    (root / "plain").mkdir()
    (root / "plain" / "index.html").write_text("<html><head><title>Words</title></head><body>Only words.</body></html>", encoding="utf-8")
    (root / "subs.vtt").write_text(VTT, encoding="utf-8")
    (root / "clip.mp4").write_bytes(b"\0" * 64)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(root)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    media_links._known.clear()
    yield f"http://127.0.0.1:{server.server_port}", root, work
    server.shutdown()
    server.server_close()


def _make_clip(path):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=160x120:r=10:d=2", "-f", "lavfi", "-i", "sine=d=2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)], check=True)


def _codecs(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return out.split()


@needs_ffmpeg
def test_link_to_mp4_is_named_after_the_title(site):
    base, root, work = site
    _make_clip(root / "clip.mp4")
    res = runner.invoke(app, ["run", f"{base}/talk/", "to", "mp4"])
    assert res.exit_code == 0, res.output
    (made,) = work.iterdir()
    assert made.name == "My talk part 1 2.mp4"
    assert _codecs(made) == ["h264", "aac"]


@needs_ffmpeg
def test_link_to_mp3_keeps_only_the_sound(site):
    base, root, work = site
    _make_clip(root / "clip.mp4")
    res = runner.invoke(app, ["run", f"{base}/talk/", "sound.mp3"])
    assert res.exit_code == 0, res.output
    assert _codecs(work / "sound.mp3") == ["mp3"]


def test_link_to_srt_downloads_the_subtitles(site):
    base, _root, work = site
    res = runner.invoke(app, ["run", f"{base}/talk/", "srt"])
    assert res.exit_code == 0, res.output
    (made,) = work.iterdir()
    assert "Hello from the page" in made.read_text(encoding="utf-8")


def test_a_page_without_video_says_so_and_writes_nothing(site):
    base, _root, work = site
    res = runner.invoke(app, ["run", f"{base}/plain/", "srt"])
    assert res.exit_code != 0
    assert "No video or sound was found" in res.output
    assert not list(work.iterdir())


def test_web_pages_still_become_documents():
    assert registry.find_path("url", "md")[0].backend == "trafilatura"
    assert registry.find_path("url", "pdf")[0].backend == "browser"


def test_video_sites_suggest_video_and_pages_suggest_documents():
    everything = registry.all_formats()
    assert suggested_targets("https://www.youtube.com/watch?v=x", "url", everything)[:3] == ["mp4", "mp3", "srt"]
    assert suggested_targets("https://example.com/", "url", everything)[0] == "md"


def test_word_to_between_file_and_format(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.csv").write_text("id\n1\n", encoding="utf-8")
    res = runner.invoke(app, ["run", "a.csv", "to", "json"])
    assert res.exit_code == 0, res.output
    assert (tmp_path / "a.json").exists()


@pytest.mark.parametrize("raw, expected", [
    ("ERROR: [youtube] abc: Sign in to confirm you’re not a bot. Use --cookies-from-browser", "limiting this internet connection"),
    ("ERROR: [youtube] abc: Unable to download webpage: HTTP Error 429: Too Many Requests", "limiting this internet connection"),
    ("ERROR: [youtube] abc: Private video. Sign in if you've been granted access", "not signed in"),
    ("ERROR: [generic] Unsupported URL: https://x.test", "No video or sound was found"),
    ("the JSON object must be str, bytes or bytearray, not NoneType", "newer yt-dlp"),
])
def test_download_errors_are_explained(raw, expected):
    problem = media_links._explain(Exception(raw))
    assert isinstance(problem, InputProblem)
    assert expected in str(problem)


def test_subtitles_prefer_people_then_the_original_speech():
    def track(name):
        return [{"ext": "vtt", "url": name}]

    auto = {"en": track("translated"), "en-orig": track("speech"), "de": track("german")}
    assert media_links._pick_track({"language": "en", "automatic_captions": auto}, None)[0] == "en-orig"
    assert media_links._pick_track({"language": "en", "subtitles": {"en": track("typed")}, "automatic_captions": auto}, None)[1]["url"] == "typed"
    assert media_links._pick_track({"automatic_captions": auto}, "de")[0] == "de"
    assert media_links._pick_track({"automatic_captions": auto}, "fr") is None


def test_mp4_plays_everywhere_unless_more_than_1080_is_asked_for():
    assert media_links._order("mp4", "")[0] == "vcodec:h264"
    assert media_links._order("mp4", "720")[0] == "vcodec:h264"
    assert media_links._order("mp4", "2160")[0] == "res"
