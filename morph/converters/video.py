"""
converters/video.py — video files, via ffmpeg.

When the streams already suit the target container they are copied, which takes
seconds and loses nothing. Otherwise they are re-encoded with settings that play
everywhere: 4:2:0 colour, even dimensions, metadata at the front for streaming.
"""

from __future__ import annotations

import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from ..context import InputProblem, record_warning
from ..ffmpeg_utils import ProgressCallback, parse_duration_arg, probe, probe_duration, run_ffmpeg, streams
from ..proc import ToolError
from ..registry import ConversionResult, OptionSpec, register
from .audio import FORMATS as AUDIO_FORMATS
from .audio import OPTIONS as AUDIO_OPTIONS
from .audio import TRIM, convert_audio, seek_args, target_duration


@dataclass(frozen=True)
class Container:
    video: tuple[str, ...]                 # encoder arguments
    audio: tuple[str, ...]
    copy_video: frozenset[str]             # codecs the container can hold as they are
    copy_audio: frozenset[str]
    quality_flag: str = "-crf"             # what --crf maps to
    subtitles: Optional[str] = None        # codec for text subtitles
    extra: tuple[str, ...] = field(default_factory=tuple)


_X264 = ("-c:v", "libx264", "-preset", "medium", "-crf", "21")
_AAC = ("-c:a", "aac", "-b:a", "192k")
_ANY = frozenset({"*"})

CONTAINERS: dict[str, Container] = {
    "mp4": Container(_X264, _AAC, frozenset({"h264", "hevc", "av1"}), frozenset({"aac", "mp3", "ac3"}), subtitles="mov_text",
                     extra=("-movflags", "+faststart")),
    "mkv": Container(_X264, _AAC, _ANY, _ANY, subtitles="srt"),
    "mov": Container(_X264, _AAC, frozenset({"h264", "hevc", "prores", "mjpeg"}), frozenset({"aac", "mp3", "alac", "pcm_s16le"}),
                     subtitles="mov_text", extra=("-movflags", "+faststart")),
    "webm": Container(("-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0", "-row-mt", "1", "-cpu-used", "4"), ("-c:a", "libopus", "-b:a", "128k"),
                      frozenset({"vp8", "vp9", "av1"}), frozenset({"opus", "vorbis"}), subtitles="webvtt"),
    "avi": Container(("-c:v", "mpeg4", "-vtag", "xvid", "-q:v", "3"), ("-c:a", "libmp3lame", "-q:a", "2"),
                     frozenset({"mpeg4", "mjpeg", "msmpeg4v3"}), frozenset({"mp3", "ac3", "pcm_s16le"}), quality_flag="-q:v"),
    "flv": Container(_X264, ("-c:a", "aac", "-b:a", "160k", "-ar", "44100"), frozenset({"h264", "flv1"}), frozenset({"aac"})),
    "wmv": Container(("-c:v", "wmv2", "-q:v", "3"), ("-c:a", "wmav2", "-b:a", "192k"), frozenset({"wmv1", "wmv2", "wmv3", "vc1"}),
                     frozenset({"wmav1", "wmav2"}), quality_flag="-q:v"),
    "mpeg": Container(("-c:v", "mpeg2video", "-q:v", "3"), ("-c:a", "mp2", "-b:a", "192k", "-ac", "2", "-ar", "48000"), frozenset({"mpeg1video", "mpeg2video"}),
                      frozenset({"mp2"}), quality_flag="-q:v"),
    "3gp": Container(("-c:v", "libx264", "-profile:v", "baseline", "-crf", "24"), ("-c:a", "aac", "-b:a", "96k"),
                     frozenset({"h264", "h263"}), frozenset({"aac", "amr_nb", "amr_wb"})),
    "mts": Container(_X264, _AAC, frozenset({"h264", "hevc", "mpeg2video"}), frozenset({"aac", "ac3", "mp2"}), extra=("-f", "mpegts")),
    "ogv": Container(("-c:v", "libtheora", "-q:v", "7"), ("-c:a", "libvorbis", "-q:a", "5"), frozenset({"theora"}), frozenset({"vorbis"}),
                     quality_flag="-q:v"),
}
FORMATS = list(CONTAINERS)
_TEXT_SUBTITLES = {"subrip", "srt", "ass", "ssa", "webvtt", "mov_text", "text"}
_MPEG_RATES = (23.976, 24, 25, 29.97, 30, 50, 59.94, 60)

_COMMON_OPTIONS = [
    OptionSpec("resolution", ("--resolution",), "New size: '1280x720', '720p' or '50%'. Default: keep the size."),
    OptionSpec("fps", ("--fps",), "Frames per second.", type=int),
    OptionSpec("crf", ("--crf",), "Quality: lower is better and larger (18 is excellent, 28 is small).", type=int),
    OptionSpec("max_size", ("--max-size",), "Aim for a file no larger than this, e.g. '10MB'."),
    OptionSpec("video_codec", ("--vcodec",), "Force a video encoder, e.g. 'libx265'."),
    OptionSpec("audio_codec", ("--acodec",), "Force an audio encoder, e.g. 'libopus'."),
    OptionSpec("no_audio", ("--no-audio",), "Remove the sound.", default=False, action="store_true"),
    *TRIM,
]


def _rate(stream: dict) -> float:
    top, _, bottom = str(stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "0/1").partition("/")
    try:
        return float(top) / float(bottom or 1)
    except (ValueError, ZeroDivisionError):
        return 0.0


def _scale_filter(resolution: str) -> str:
    r = resolution.strip().lower()
    if m := re.fullmatch(r"(\d+)x(\d+)", r):
        if int(m[1]) and int(m[2]):
            return f"scale={int(m[1]) // 2 * 2}:{int(m[2]) // 2 * 2}"
    elif m := re.fullmatch(r"(\d+)p", r):
        if int(m[1]):
            return f"scale=-2:{int(m[1]) // 2 * 2}"
    elif m := re.fullmatch(r"(\d+(?:\.\d+)?)%", r):
        if float(m[1]):
            f = float(m[1]) / 100
            return f"scale=trunc(iw*{f}/2)*2:trunc(ih*{f}/2)*2"
    raise InputProblem(f"Invalid --resolution {resolution!r}. Use 1280x720, 720p or 50%.")


def _parse_size(text: str) -> int:
    m = re.fullmatch(r"([\d.]+)\s*([kmg]?)i?b?", str(text).strip().lower())
    try:
        size = int(float(m[1]) * {"": 1_000_000, "k": 1000, "m": 1_000_000, "g": 1_000_000_000}[m[2]]) if m else 0
    except ValueError:
        size = 0
    if size <= 0:
        raise InputProblem(f"--max-size {text!r} is not a size. Use something like 10MB.")
    return size


def _video_convert(input_path: Path, output_path: Path, *, resolution: Optional[str] = None, fps: Optional[int] = None,
                   crf: Optional[int] = None, max_size: Optional[str] = None, video_codec: Optional[str] = None,
                   audio_codec: Optional[str] = None, no_audio: bool = False, start: Optional[str] = None,
                   duration: Optional[str] = None, _progress: Optional[ProgressCallback] = None, _safe: bool = False, **_options: Any) -> ConversionResult:
    """`_safe` re-encodes everything and drops subtitles; it is the second try when copying streams fails."""
    dst = output_path.suffix.lower().lstrip(".")
    box = CONTAINERS.get(dst, CONTAINERS["mp4"])
    pictures, sounds = streams(input_path, "video"), streams(input_path, "audio")
    if probe(input_path) and not pictures:
        raise InputProblem("This file has no video in it.")
    seek = seek_args(start, duration)
    length = target_duration(input_path, start, duration)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *seek, "-i", str(input_path)]
    cmd += ["-map", f"0:{pictures[0]['index']}"] if pictures else ["-map", "0:v:0"]

    def fits(stream_list: list[dict], allowed: frozenset[str]) -> bool:
        return bool(stream_list) and (allowed == _ANY or stream_list[0].get("codec_name") in allowed)

    # Picture
    edits = resolution or fps or crf is not None or max_size or video_codec or seek
    copied = False
    if not edits and not _safe and fits(pictures, box.copy_video):
        copied = True
        cmd += ["-c:v", "copy"]
        if pictures[0].get("codec_name") == "hevc" and dst in ("mp4", "mov"):
            cmd += ["-tag:v", "hvc1"]  # without this Apple devices refuse to play it
    else:
        filters = [_scale_filter(resolution)] if resolution else ["scale=trunc(iw/2)*2:trunc(ih/2)*2"]
        cmd += ["-vf", ",".join(filters)]
        cmd += ["-c:v", video_codec] if video_codec else box.video
        if not video_codec or video_codec.startswith(("libx26", "mpeg")):
            cmd += ["-pix_fmt", "yuv420p"]
        if crf is not None:
            cmd += [box.quality_flag if not video_codec else "-crf",
                    str(crf if box.quality_flag == "-crf" or video_codec else max(1, min(31, round((crf - 15) / 2))))]
        if max_size:
            total = length or probe_duration(input_path)
            if not total:
                raise InputProblem("--max-size needs a video whose length can be measured.")
            budget = _parse_size(max_size) * 8 * 0.93 / total - (0 if no_audio or not sounds else 128_000)
            if budget < 60_000:
                raise InputProblem(f"{max_size} is too small for {total:.0f}s of video. Use a larger size or --duration.")
            for flag in ("-crf", "-q:v"):  # a target size replaces the quality setting
                while flag in cmd:
                    at = cmd.index(flag)
                    del cmd[at:at + 2]
            cmd += ["-b:v", str(int(budget)), "-maxrate", str(int(budget * 1.2)), "-bufsize", str(int(budget * 2))]
        if fps:
            cmd += ["-r", str(fps)]
        elif dst == "mpeg" and pictures:
            rate = _rate(pictures[0])
            if rate and min(abs(rate - r) for r in _MPEG_RATES) > 0.02:
                cmd += ["-r", str(min(_MPEG_RATES, key=lambda r: abs(r - rate)))]  # MPEG only allows these rates
        elif pictures and _rate(pictures[0]) > 120:
            cmd += ["-r", "60"]

    # Sound
    if no_audio:
        cmd.append("-an")
    else:
        cmd += ["-map", "0:a?" if dst in ("mkv", "mp4", "mov") else "0:a:0?"]
        same = len({s.get("codec_name") for s in sounds}) == 1
        if audio_codec:
            cmd += ["-c:a", audio_codec]
        elif not seek and not max_size and not _safe and same and fits(sounds, box.copy_audio):
            copied = True
            cmd += ["-c:a", "copy"]
        else:
            cmd += ["-c:a", "aac", "-b:a", "128k"] if max_size and box.audio == _AAC else box.audio

    # Subtitles
    subtitles = [s for s in streams(input_path, "subtitle") if s.get("codec_name") in _TEXT_SUBTITLES]
    if subtitles and box.subtitles and not _safe:
        copied = True
        for s in subtitles:
            cmd += ["-map", f"0:{s['index']}"]
        cmd += ["-c:s", box.subtitles]
    elif streams(input_path, "subtitle"):
        record_warning(f"The subtitles inside the video were left out; {dst} cannot hold them.")

    cmd += [*box.extra, str(output_path)]
    try:
        run_ffmpeg(cmd, input_path=input_path, target_duration=length, progress=_progress)
    except ToolError:
        if not copied:
            raise
        return _video_convert(input_path, output_path, resolution=resolution, fps=fps, crf=crf, max_size=max_size, video_codec=video_codec,
                              audio_codec=audio_codec, no_audio=no_audio, start=start, duration=duration, _progress=_progress, _safe=True)
    return ConversionResult(output=output_path, duration=probe_duration(output_path) if output_path.exists() else None)


def _extract_audio(input_path: Path, output_path: Path, **options: Any) -> ConversionResult:
    return convert_audio(input_path, output_path, _runner=run_ffmpeg, **options)


_GIF_OPTIONS = [
    OptionSpec("fps", ("--fps",), "Frames per second.", type=int, default=12),
    OptionSpec("width", ("--width",), "Width in pixels; small videos are never enlarged. Default: 480.", type=int, default=480),
    *TRIM,
    OptionSpec("fast", ("--fast",), "Skip building an optimal colour palette (faster, uglier).", default=False, action="store_true"),
]


def _to_animated(input_path: Path, output_path: Path, *, fps: int = 12, width: int = 480, start: Optional[str] = None,
                 duration: Optional[str] = None, fast: bool = False, _progress: Optional[ProgressCallback] = None,
                 **_options: Any) -> ConversionResult:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    seek = seek_args(start, duration)
    length = target_duration(input_path, start, duration)
    total = length or probe_duration(input_path) or 0
    if total > 60 and not parse_duration_arg(duration):
        record_warning(f"This is a {total:.0f}s animation, which makes a very large file. Use --start and --duration to pick a part.")
    shape = f"fps={fps},scale='min({width},iw)':-2:flags=lanczos"
    if output_path.suffix.lower() == ".gif":
        tail = [] if fast else ["split[s0][s1];[s0]palettegen=stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle"]
        encode: list[str] = []
    else:
        tail, encode = [], ["-c:v", "libwebp_anim", "-quality", "75", "-an"]
    run_ffmpeg(["ffmpeg", "-y", "-loglevel", "error", *seek, "-i", str(input_path), "-vf", ",".join([shape, *tail]), *encode,
                "-loop", "0", str(output_path)], input_path=input_path, target_duration=length, progress=_progress)
    return ConversionResult(output=output_path)


def _encode(dst: str) -> list[str]:
    box = CONTAINERS[dst]
    return [*box.video, "-pix_fmt", "yuv420p", *box.audio, *box.extra]


def _frame(input_path: Path, output_path: Path, *, at: Optional[str] = None, **_: Any) -> ConversionResult:
    """One still. Without --at, a representative frame from early in the video rather than a black first frame."""
    total = probe_duration(input_path) or 0
    when = parse_duration_arg(at)
    if at and when is None:
        raise InputProblem(f"--at {at!r} is not a time. Use seconds or HH:MM:SS.")
    if when is not None and total and when >= total:
        raise InputProblem(f"--at {at} is past the end; the video is {total:.1f}s long.")
    seek = when if when is not None else (total * 0.1 if total > 3 else 0)
    pick = [] if when is not None else ["-vf", "thumbnail=50"]
    from .images import open_image, save_image

    with tempfile.TemporaryDirectory() as tmp:
        still = Path(tmp) / "frame.png"
        run_ffmpeg(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{seek:.3f}", "-i", str(input_path), *pick, "-frames:v", "1",
                    "-update", "1", str(still)], input_path=input_path)
        with open_image(still) as img:
            save_image(img.convert("RGB"), output_path, output_path.suffix.lower().lstrip("."))
    return ConversionResult(output=output_path)


def _extract_subs(input_path: Path, output_path: Path, **_options: Any) -> ConversionResult:
    found = streams(input_path, "subtitle")
    text = next((s for s in found if s.get("codec_name") in _TEXT_SUBTITLES), None)
    if text is None:
        # Not an InputProblem: the engine may still transcribe the speech instead.
        raise RuntimeError("the video has only picture-based subtitles" if found
                           else "the video has no subtitles inside it (install faster-whisper to transcribe the speech)")
    run_ffmpeg(["ffmpeg", "-y", "-loglevel", "error", "-i", str(input_path), "-map", f"0:{text['index']}", str(output_path)],
               input_path=input_path)
    return ConversionResult(output=output_path)


def _audio_to_video(input_path: Path, output_path: Path, *, _progress: Optional[ProgressCallback] = None, **_: Any) -> ConversionResult:
    """A video for places that only accept video: the cover art if there is any, else a moving waveform."""
    has_cover = any((s.get("disposition") or {}).get("attached_pic") for s in probe(input_path).get("streams", []))
    picture = ("[0:v:0]loop=-1:1:0,scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:-1:-1:color=black,setsar=1,fps=5[v]"
               if has_cover else "[0:a:0]showwaves=s=1280x720:mode=cline:rate=25:colors=#60a5fa,format=yuv420p[v]")
    run_ffmpeg(["ffmpeg", "-y", "-loglevel", "error", "-i", str(input_path), "-filter_complex", picture, "-map", "[v]", "-map", "0:a:0",
                *_encode(output_path.suffix.lower().lstrip(".")), "-shortest", str(output_path)], input_path=input_path, progress=_progress)
    return ConversionResult(output=output_path)


def _slideshow(frames: Any, output_path: Path, seconds: float) -> int:
    """Pictures of any size -> one video, each shown for `seconds`."""
    from .images import flatten

    if seconds <= 0:
        raise InputProblem("--seconds must be more than 0.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        count, box = 0, (1920, 1080)
        for img in frames:
            if not count:  # the first picture decides the shape
                scale = min(1.0, 1920 / max(img.size))
                box = (max(2, round(img.width * scale) // 2 * 2), max(2, round(img.height * scale) // 2 * 2))
            flatten(img).save(Path(tmp) / f"{count:05d}.png")
            count += 1
        w, h = box
        run_ffmpeg(["ffmpeg", "-y", "-loglevel", "error", "-framerate", f"1/{seconds}", "-i", str(Path(tmp) / "%05d.png"), "-vf",
                    f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:-1:-1:color=white,setsar=1,fps=25",
                    *_encode(output_path.suffix.lower().lstrip(".")), "-t", str(seconds * count), str(output_path)])
    return count


def _image_to_video(input_path: Path, output_path: Path, *, seconds: float = 5, **options: Any) -> ConversionResult:
    from .images import _image_convert, open_image

    if input_path.suffix.lower() == ".gif":
        with open_image(input_path) as img:
            animated = getattr(img, "n_frames", 1) > 1
        if animated:
            return _video_convert(input_path, output_path, **options)
    with open_image(input_path) as img:
        if getattr(img, "n_frames", 1) > 1 and img.format in ("WEBP", "PNG", "AVIF"):
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                gif = Path(tmp) / "a.gif"
                _image_convert(input_path, gif, dst="gif")
                return _video_convert(gif, output_path, **options)
        _slideshow([img], output_path, seconds)
    return ConversionResult(output=output_path)


def _pdf_to_video(input_path: Path, output_path: Path, *, seconds: float = 5, page: Any = None, password: Optional[str] = None,
                  **_: Any) -> ConversionResult:
    from .pdf import render_pages

    count = _slideshow((img for _n, _t, img in render_pages(input_path, page=page, dpi=150, password=password)), output_path, seconds)
    return ConversionResult(output=output_path, pages=count)


_COMMON: dict[str, Any] = {"backend": "ffmpeg", "requires_binary": "ffmpeg", "family": "video"}

for _src in FORMATS:
    for _dst in FORMATS:
        register(_src, _dst, description=f"{_src} → {_dst}" + (" (shrink, trim, resize)" if _src == _dst else ""),
                 options=_COMMON_OPTIONS, supports_progress=True, lossiness="metadata_loss", **_COMMON)(_video_convert)
    for _dst in AUDIO_FORMATS:
        register(_src, _dst, description=f"{_src} → {_dst} (sound only)", options=AUDIO_OPTIONS, supports_progress=True, intent="extract",
                 lossiness="metadata_loss", caveats=("keeps only the sound",), **_COMMON)(_extract_audio)
    for _dst in ("gif", "webp"):
        register(_src, _dst, description=f"{_src} → {_dst} (animation)", options=_GIF_OPTIONS, supports_progress=True,
                 lossiness="visual_loss", terminal=True, **_COMMON)(_to_animated)
    for _dst in ("png", "jpg", "bmp", "tiff", "avif", "heic"):
        register(_src, _dst, description=f"{_src} → {_dst} (one frame)", intent="render", lossiness="structural_loss", terminal=True,
                 caveats=("takes a single frame; choose it with --at",),
                 options=[OptionSpec("at", ("--at",), "Time of the frame, e.g. '00:01:30' or 90. Default: a good one near the start.")],
                 **_COMMON)(_frame)
    for _dst in ("srt", "vtt", "ass"):
        register(_src, _dst, description=f"{_src} → {_dst} (subtitles inside the video)", intent="extract", lossiness="metadata_loss",
                 caveats=("uses subtitles inside the video, or transcribes the speech when there are none",), priority=14, **_COMMON)(_extract_subs)

_PICTURES = ("png", "jpg", "webp", "gif", "bmp", "tiff", "heic", "avif")
_SECONDS = OptionSpec("seconds", ("--seconds",), "How long to show each picture. Default: 5.", type=float, default=5.0)
for _dst in ("mp4", "webm", "mov", "mkv", "avi"):
    for _src in _PICTURES:
        register(_src, _dst, description=f"{_src} → {_dst} (animation, or a still shown for a few seconds)", options=[_SECONDS],
                 lossiness="metadata_loss", terminal=True, **_COMMON)(_image_to_video)
    for _src in AUDIO_FORMATS:
        register(_src, _dst, description=f"{_src} → {_dst} (cover art or moving waveform)", supports_progress=True, intent="render",
                 lossiness="metadata_loss", terminal=True, **_COMMON)(_audio_to_video)
    register("pdf", _dst, description=f"pdf → {_dst} (slideshow of the pages)", intent="render", lossiness="structural_loss", terminal=True,
             caveats=("shows each page for a few seconds",), options=[_SECONDS], **_COMMON)(_pdf_to_video)
