"""
converters/media_links.py — videos, sound and subtitles from a web address.

  morph <link> mp4      the video
  morph <link> mp3      only the sound
  morph <link> srt      its subtitles; without any, morph transcribes the speech

yt-dlp does the downloading. YouTube is the site this is made for; others that
yt-dlp knows usually work too.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any, Optional

from .. import deps
from ..context import InputProblem, is_cancelled, record_command
from ..ffmpeg_utils import ProgressCallback, parse_duration_arg
from ..registry import ConversionResult, OptionSpec, register
from .video import _GIF_OPTIONS, _to_animated

_SITES = ("youtube.com/", "youtu.be/", "vimeo.com/", "twitter.com/", "//x.com/", "www.x.com/", "tiktok.com/", "soundcloud.com/", "twitch.tv/")

# What yt-dlp said about a link, so that asking for its title does not mean asking twice.
_known: dict[str, dict] = {}


def is_media_site(url: str) -> bool:
    """Links where the video is wanted rather than the page around it."""
    low = url.lower()
    return any(site in low for site in _SITES)


class _Silent:
    """yt-dlp prints errors itself unless it is given somewhere else to put them."""

    def debug(self, _msg: str) -> None: ...
    def info(self, _msg: str) -> None: ...
    def warning(self, _msg: str) -> None: ...
    def error(self, _msg: str) -> None: ...


def _downloader(**options: Any) -> Any:
    import yt_dlp

    ffmpeg = deps.find_binary("ffmpeg")
    return yt_dlp.YoutubeDL({
        "quiet": True, "no_warnings": True, "noprogress": True, "logger": _Silent(), "noplaylist": True,
        "js_runtimes": {"deno": {}, "node": {}, "bun": {}},  # YouTube needs one of these for its best formats
        **({"ffmpeg_location": str(ffmpeg)} if ffmpeg else {}), **options,
    })


def _explain(exc: Exception) -> InputProblem:
    """yt-dlp's reason, without its colours, prefixes and bug report instructions."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", str(exc)).replace("ERROR: ", "").strip()
    text = re.sub(r"^\[[\w:.+-]+\]\s*(\S+:\s)?", "", text).split("; please report")[0].split(" Use --cookies")[0].splitlines()[0]
    low = text.lower()
    if "unsupported url" in low or "no video formats" in low or "no media" in low:
        return InputProblem("No video or sound was found at this address.")
    if "not a bot" in low or "429" in low or "too many requests" in low:
        return InputProblem("The site is limiting this internet connection because of many requests. Wait a while, or try from another network.")
    if "sign in" in low or "log in" in low or "login" in low or "private" in low:
        return InputProblem(f"The site does not give this video to visitors who are not signed in. ({text})")
    if "403" in low or "unable to extract" in low or "requested format" in low or "json" in low:
        text += " Sites change often, so a newer yt-dlp may help."
    return InputProblem(text)


def link_info(url: str) -> dict:
    """Title, length, formats and subtitles of the video behind a link."""
    if url in _known:
        return _known[url]
    try:
        with _downloader(extract_flat="in_playlist") as ydl:
            info = ydl.extract_info(url, download=False) or {}
            if "entries" in info:
                entries = [e for _, e in zip(range(2), info["entries"]) if e]
                if len(entries) != 1:
                    raise InputProblem("This link is a list of videos. Give morph the link of one of them." if entries
                                       else "No video or sound was found at this address.")
                info = entries[0]
                if info.get("_type") in ("url", "url_transparent"):
                    info = ydl.extract_info(info["url"], download=False) or {}
            if info.get("is_live"):
                raise InputProblem("This is a live stream. It can be saved once it has ended.")
            if str(info.get("extractor_key") or info.get("extractor") or "").lower() in ("generic", "html5mediaembed"):
                info["title"] = re.sub(r" \(1\)$", "", str(info.get("title") or ""))  # it numbers the videos of a page, even a single one
            _known[url] = ydl.sanitize_info(info, True)
    except InputProblem:
        raise
    except Exception as exc:
        raise _explain(exc) from exc
    return _known[url]


def title_for(url: str) -> str:
    """The video's title as a file name that works on every system."""
    title = re.sub(r'[\x00-\x1f<>:"/\\|?*]+', " ", str(link_info(url).get("title") or ""))
    return re.sub(r"\s+", " ", title).strip(" .")[:100].strip(" .") or "video"


def _part(start: Optional[str], duration: Optional[str]) -> dict[str, Any]:
    """Download only a piece of the video."""
    if start is None and duration is None:
        return {}
    from yt_dlp.utils import download_range_func

    begin = parse_duration_arg(str(start)) if start is not None else 0.0
    length = parse_duration_arg(str(duration)) if duration is not None else None
    if begin is None or (duration is not None and not length):
        raise InputProblem("--start and --duration take seconds or a time such as 00:01:30.")
    return {"download_ranges": download_range_func(None, [(begin, begin + length if length else float("inf"))]), "force_keyframes_at_cuts": True}


def _fetch(url: str, output_path: Path, progress: Optional[ProgressCallback], **options: Any) -> ConversionResult:
    info = copy.deepcopy(link_info(url))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    record_command(["yt-dlp", "-f", options["format"], url, "-o", str(output_path)])
    finished: set[str] = set()

    def on_progress(d: dict) -> None:
        if is_cancelled():
            raise InterruptedError("Conversion cancelled by user.")
        name = str(d.get("filename") or "")
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d.get("status") == "finished":
            finished.add(name)
        elif progress and total:
            # Picture and sound usually come as two files; the picture is by far the larger one.
            share = (0.0, 0.93) if not finished else (0.93, 0.06)
            speed = d.get("speed")
            progress(share[0] + share[1] * min(1.0, d.get("downloaded_bytes", 0) / total), f"{speed / 1_000_000:.1f} MB/s" if speed else "")

    options.setdefault("postprocessors", []).append({"key": "FFmpegMetadata", "add_metadata": True})
    template = str(output_path.with_suffix("")).replace("%", "%%") + ".%(ext)s"
    try:
        with _downloader(outtmpl=template, progress_hooks=[on_progress], overwrites=True, **options) as ydl:
            ydl.process_ie_result(info, download=True)
    except InterruptedError:
        raise
    except Exception as exc:
        if is_cancelled():
            raise InterruptedError("Conversion cancelled by user.") from exc
        raise _explain(exc) from exc
    if not output_path.exists():
        made = [p.name for p in output_path.parent.glob(f"*{output_path.suffix}")]
        if len(made) != 1:
            raise RuntimeError(f"yt-dlp did not produce a {output_path.suffix.lstrip('.')} file")
        (output_path.parent / made[0]).replace(output_path)
    return ConversionResult(output=output_path)


_TRIM = [
    OptionSpec("start", ("--start",), "Start at this time, e.g. 00:01:30 or 90. Only the part you ask for is downloaded."),
    OptionSpec("duration", ("--duration",), "Keep this much, e.g. 00:00:30 or 30."),
]
_HEIGHT = OptionSpec("max_height", ("--max-height", "--dl-quality"),
                     "Largest picture height, e.g. 720. On YouTube mp4 stops at 1080 so that it plays everywhere; ask for 2160 to get 4K.")


def _order(fmt: str, limit: str) -> list[str]:
    """What matters most when several versions exist. mp4 is asked for because it plays everywhere, so its
    usual codecs come first, unless the size asked for only exists in newer ones. mkv holds anything."""
    codecs = {"mp4": ["vcodec:h264", "acodec:aac"], "webm": ["vcodec:vp9", "acodec:opus"]}.get(fmt, [])
    return ["res", *codecs] if codecs and limit and int(limit) > 1080 else codecs


def _video(url: str | Path, output_path: Path, *, max_height: Optional[str] = None, start: Optional[str] = None,
           duration: Optional[str] = None, _progress: Optional[ProgressCallback] = None, **_: Any) -> ConversionResult:
    limit = re.sub(r"\D", "", str(max_height or ""))
    if max_height and not limit and str(max_height).lower() != "best":
        raise InputProblem(f"--max-height takes a number such as 720, not {max_height}.")
    cap = f"[height<={limit}]" if limit else ""
    fmt = output_path.suffix.lstrip(".").lower()
    fit = "FFmpegVideoConvertor" if fmt == "webm" else "FFmpegVideoRemuxer"
    return _fetch(str(url), output_path, _progress, format=f"bv*{cap}+ba/b{cap}/bv*+ba/b", format_sort=_order(fmt, limit), merge_output_format=fmt,
                  postprocessors=[{"key": fit, "preferedformat": fmt}], **_part(start, duration))


def _animation(url: str | Path, output_path: Path, *, start: Optional[str] = None, duration: Optional[str] = None,
               _progress: Optional[ProgressCallback] = None, **options: Any) -> ConversionResult:
    clip = output_path.with_name("clip.mp4")
    _video(url, clip, max_height="720", start=start, duration=duration, _progress=_progress)
    try:
        return _to_animated(clip, output_path, **options)
    finally:
        clip.unlink(missing_ok=True)


_CODECS = {"mp3": "mp3", "m4a": "m4a", "opus": "opus", "ogg": "vorbis", "flac": "flac", "wav": "wav"}
_BITRATE = OptionSpec("bitrate", ("--bitrate",), "Sound quality, e.g. 192k. Default: as good as the original.")


def _sound(url: str | Path, output_path: Path, *, bitrate: Optional[str] = None, start: Optional[str] = None,
           duration: Optional[str] = None, _progress: Optional[ProgressCallback] = None, **_: Any) -> ConversionResult:
    rate = re.sub(r"\D", "", str(bitrate or ""))
    return _fetch(str(url), output_path, _progress, format="ba/b", postprocessors=[{
        "key": "FFmpegExtractAudio", "preferredcodec": _CODECS[output_path.suffix.lstrip(".").lower()], "preferredquality": rate or "0"}], **_part(start, duration))


_LANGUAGE = OptionSpec("lang", ("--lang",), "Language of the subtitles, e.g. en or de. Default: the language of the video.")


def _pick_track(info: dict, lang: Optional[str]) -> Optional[tuple[str, dict]]:
    """Subtitles made by people first, then the ones the site made from the speech."""
    spoken = str(info.get("language") or "").split("-")[0]
    for source in ("subtitles", "automatic_captions"):
        tracks = {k: v for k, v in (info.get(source) or {}).items() if v and k != "live_chat"}
        for wanted in [lang] if lang else [spoken, "en"]:
            names = [k for k in tracks if wanted and (k == wanted or k.startswith(wanted + "-"))]
            # "en-orig" is the speech itself; plain "en" may be a machine translation.
            names.sort(key=lambda k: (not k.endswith("-orig"), len(k)))
            for name in names:
                for ext in ("srt", "vtt", "ass", "ttml"):
                    if track := next((t for t in tracks[name] if t.get("ext") == ext and t.get("url")), None):
                        return name, track
        if tracks and not lang and source == "subtitles":
            name = next(iter(tracks))
            if track := next((t for t in tracks[name] if t.get("ext") in ("srt", "vtt", "ass", "ttml") and t.get("url")), None):
                return name, track
    return None


def _subtitles(url: str | Path, output_path: Path, *, lang: Optional[str] = None, **_: Any) -> ConversionResult:
    import pysubs2

    info = link_info(str(url))
    found = _pick_track(info, lang)
    if not found:
        if lang:
            have = sorted({*(info.get("subtitles") or {})} - {"live_chat"})
            raise InputProblem(f"This video has no subtitles in {lang}." + (f" It has: {', '.join(have[:12])}." if have else ""))
        # Not an InputProblem: the engine may still download the video and transcribe the speech.
        raise RuntimeError("the video has no subtitles")
    name, track = found
    record_command(["yt-dlp", "--write-subs", "--sub-langs", name, str(url)])
    try:
        with _downloader() as ydl:
            text = ydl.urlopen(track["url"]).read().decode("utf-8", errors="replace")
    except Exception as exc:
        raise RuntimeError(f"the site did not hand over its subtitles ({str(exc).splitlines()[0]})") from exc
    subs = pysubs2.SSAFile.from_string(text, format_=track["ext"])
    if not len(subs):
        raise RuntimeError("the subtitles are empty")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    subs.save(str(output_path))
    return ConversionResult(output=output_path)


_COMMON: dict[str, Any] = {"backend": "yt-dlp", "family": "web", "intent": "download", "requires_module": "yt_dlp"}

for _dst in ("mp4", "mkv", "webm"):
    register("url", _dst, description=f"video link → {_dst}", options=[_HEIGHT, *_TRIM], supports_progress=True, requires_binary="ffmpeg",
             lossiness="lossless" if _dst == "mkv" else "metadata_loss", caveats=("download only what you have the right to use",), **_COMMON)(_video)
for _dst in _CODECS:
    register("url", _dst, description=f"video or music link → {_dst}", options=[_BITRATE, *_TRIM], supports_progress=True, requires_binary="ffmpeg",
             lossiness="metadata_loss", caveats=("download only what you have the right to use",), **_COMMON)(_sound)
for _dst in ("srt", "vtt"):
    register("url", _dst, description=f"subtitles of a video link → {_dst}", options=[_LANGUAGE], lossiness="metadata_loss", **_COMMON)(_subtitles)
register("url", "gif", description="part of a video link → gif", supports_progress=True, requires_binary="ffmpeg", lossiness="visual_loss", terminal=True,
         options=[*_TRIM, *(o for o in _GIF_OPTIONS if o.name not in ("start", "duration"))],
         caveats=("download only what you have the right to use",), **_COMMON)(_animation)
