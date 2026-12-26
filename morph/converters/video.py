"""
converters/video.py — video family, powered by ffmpeg.

Includes two genuinely useful cross-domain edges beyond video<->video:
  • video -> audio  (extract the audio track, e.g. mp4 -> mp3)
  • video -> gif    (short animated clips; palette-generated for quality)

Every hop reports real fractional progress via ffmpeg's -progress stream.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..ffmpeg_utils import ProgressCallback, parse_duration_arg, probe_duration, run_ffmpeg
from ..registry import ConversionResult, OptionSpec, register
from .audio import FORMATS as AUDIO_FORMATS

FORMATS = ["mp4", "mkv", "mov", "webm", "avi", "flv", "wmv", "mpeg"]

_COMMON_OPTIONS = [
    OptionSpec("resolution", ("--resolution",), "Output resolution, e.g. '1280x720'. Default: keep source size."),
    OptionSpec("fps", ("--fps",), "Output frame rate.", type=int),
    OptionSpec("crf", ("--crf",), "Quality (lower = better/larger, 0-51). Default: encoder default (~23).", type=int),
    OptionSpec("video_codec", ("--vcodec",), "Force a video codec, e.g. 'libx264', 'libvpx-vp9'."),
    OptionSpec("audio_codec", ("--acodec",), "Force an audio codec, e.g. 'aac', 'libopus'."),
    OptionSpec("no_audio", ("--no-audio",), "Strip the audio track entirely.", default=False, action="store_true"),
    OptionSpec("start", ("--start",), "Trim start, e.g. '00:00:10' or seconds."),
    OptionSpec("duration", ("--duration",), "Trim duration, e.g. '00:00:05' or seconds."),
]


def _input_seek_args(start: Optional[str], duration: Optional[str]) -> list[str]:
    args = []
    if start:
        args += ["-ss", str(start)]
    if duration:
        args += ["-t", str(duration)]
    return args


def _video_convert(input_path: Path, output_path: Path, *, resolution: Optional[str] = None,
                    fps: Optional[int] = None, crf: Optional[int] = None,
                    video_codec: Optional[str] = None, audio_codec: Optional[str] = None,
                    no_audio: bool = False, start: Optional[str] = None,
                    duration: Optional[str] = None, _progress: Optional[ProgressCallback] = None,
                    **_options) -> ConversionResult:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *_input_seek_args(start, duration), "-i", str(input_path)]

    vf = []
    if resolution:
        parts = resolution.lower().split("x")
        if len(parts) != 2 or not all(p.isdigit() and int(p) > 0 for p in parts):
            raise ValueError(f"Invalid --resolution value: {resolution!r} (expected WIDTHxHEIGHT, e.g. 1280x720)")
        vf.append(f"scale={parts[0]}:{parts[1]}")
    if fps:
        cmd += ["-r", str(fps)]
    if vf:
        cmd += ["-vf", ",".join(vf)]
    if crf is not None:
        cmd += ["-crf", str(crf)]
    if video_codec:
        cmd += ["-c:v", video_codec]
    if no_audio:
        cmd.append("-an")
    elif audio_codec:
        cmd += ["-c:a", audio_codec]

    cmd.append(str(output_path))
    target_dur = _calc_target_duration(input_path, start, duration)
    run_ffmpeg(cmd, input_path=input_path, target_duration=target_dur, progress=_progress)
    return ConversionResult(output=output_path)


def _calc_target_duration(input_path: Path, start: Optional[str], duration: Optional[str]) -> Optional[float]:
    dur = parse_duration_arg(duration)
    if dur and dur > 0:
        return dur
    st = parse_duration_arg(start)
    if st and st > 0:
        total = probe_duration(input_path)
        if total and total > st:
            return total - st
    return None


def _extract_audio(input_path: Path, output_path: Path, *, bitrate: Optional[str] = None,
                    sample_rate: Optional[int] = None, channels: Optional[int] = None,
                    start: Optional[str] = None, duration: Optional[str] = None,
                    _progress: Optional[ProgressCallback] = None, **_options) -> ConversionResult:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *_input_seek_args(start, duration), "-i", str(input_path), "-vn"]
    if bitrate:
        cmd += ["-b:a", bitrate]
    if sample_rate:
        cmd += ["-ar", str(sample_rate)]
    if channels:
        cmd += ["-ac", str(channels)]
    cmd.append(str(output_path))
    target_dur = _calc_target_duration(input_path, start, duration)
    run_ffmpeg(cmd, input_path=input_path, target_duration=target_dur, progress=_progress)
    return ConversionResult(output=output_path)


_GIF_OPTIONS = [
    OptionSpec("fps", ("--fps",), "Output frame rate.", type=int, default=10),
    OptionSpec("width", ("--width",), "Output width in pixels (height auto-scales). Default: 480.", type=int, default=480),
    OptionSpec("start", ("--start",), "Trim start, e.g. '00:00:10' or seconds."),
    OptionSpec("duration", ("--duration",), "Trim duration, e.g. '00:00:05' or seconds. Recommended for long videos."),
    OptionSpec("fast", ("--fast",), "Skip 2-pass palette generation for faster (lower quality) GIF output.", default=False, action="store_true"),
]


def _to_animated(input_path: Path, output_path: Path, *, fps: int = 10, width: int = 480,
            start: Optional[str] = None, duration: Optional[str] = None, fast: bool = False,
            _progress: Optional[ProgressCallback] = None, **_options) -> ConversionResult:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    target_dur = _calc_target_duration(input_path, start, duration)
    is_gif = output_path.suffix.lower() == ".gif"
    if is_gif and not fast:
        vf = f"fps={fps},scale={width}:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse"
        note = "2-pass palettegen/paletteuse"
    else:
        vf = f"fps={fps},scale={width}:-1:flags=lanczos"
        note = "single-pass"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *_input_seek_args(start, duration),
           "-i", str(input_path), "-vf", vf, "-loop", "0", str(output_path)]
    run_ffmpeg(cmd, input_path=input_path, target_duration=target_dur, progress=_progress)
    return ConversionResult(output=output_path, extra={"note": note})


# video <-> video
for _src in FORMATS:
    for _dst in FORMATS:
        if _dst == _src:
            continue
        register(
            _src, _dst, backend="ffmpeg", requires_binary="ffmpeg", family="video",
            description=f"{_src} → {_dst} (ffmpeg)", options=_COMMON_OPTIONS, supports_progress=True,
        )(_video_convert)

# video -> audio (extract track)
_EXTRACT_AUDIO_OPTIONS = [
    OptionSpec("bitrate", ("-b", "--bitrate"), "Audio bitrate, e.g. '192k'."),
    OptionSpec("sample_rate", ("--sample-rate",), "Output sample rate in Hz.", type=int),
    OptionSpec("channels", ("--channels",), "Output channel count: 1 or 2.", type=int),
    OptionSpec("start", ("--start",), "Trim start, e.g. '00:00:10' or seconds."),
    OptionSpec("duration", ("--duration",), "Trim duration, e.g. '00:00:05' or seconds."),
]
for _src in FORMATS:
    for _dst in AUDIO_FORMATS:
        register(
            _src, _dst, backend="ffmpeg", requires_binary="ffmpeg", family="video",
            description=f"{_src} → {_dst} (extract audio track)", lossy=True,
            options=_EXTRACT_AUDIO_OPTIONS, supports_progress=True,
            intent="extract", lossiness="metadata_loss",
            caveats=("extracts audio stream only",),
        )(_extract_audio)

# video -> gif / webp
for _src in FORMATS:
    for _dst in ("gif", "webp"):
        register(
            _src, _dst, backend="ffmpeg", requires_binary="ffmpeg", family="video",
            description=f"{_src} → {_dst}", lossy=True, options=_GIF_OPTIONS, supports_progress=True,
            lossiness="visual_loss",
        )(_to_animated)

# video -> subtitles
def _extract_subs(input_path: Path, output_path: Path, **_options) -> ConversionResult:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(input_path), "-map", "0:s:0", str(output_path)]
    try:
        run_ffmpeg(cmd, input_path=input_path)
    except RuntimeError as exc:
        if "matches no streams" in str(exc).lower():
            raise RuntimeError(f"No embedded subtitle stream found in '{input_path.name}'.") from exc
        raise
    return ConversionResult(output=output_path)

for _src in FORMATS:
    for _dst in ("srt", "vtt"):
        register(
            _src, _dst, backend="ffmpeg", requires_binary="ffmpeg", family="video",
            description=f"{_src} → {_dst} (extract subtitles)", lossy=True,
            intent="extract", lossiness="metadata_loss",
            caveats=("extracts first embedded subtitle track only",),
        )(_extract_subs)
