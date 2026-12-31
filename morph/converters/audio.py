"""
converters/audio.py — sound files, via ffmpeg.

Each target gets an encoder and quality chosen to sound transparent, instead of
ffmpeg's bare defaults. Cover art and tags are kept when the target can hold them.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from ..context import InputProblem
from ..ffmpeg_utils import ProgressCallback, parse_duration_arg, probe, probe_duration, run_ffmpeg, streams
from ..registry import ConversionResult, OptionSpec, register

# format id -> (encoder arguments, the same when --bitrate is given, codecs that can be copied as they are)
ENCODERS: dict[str, tuple[list[str], list[str], set[str]]] = {
    "mp3": (["-c:a", "libmp3lame", "-q:a", "2"], ["-c:a", "libmp3lame"], {"mp3"}),
    "wav": (["-c:a", "pcm_s16le"], ["-c:a", "pcm_s16le"], {"pcm_s16le", "pcm_s24le"}),
    "flac": (["-c:a", "flac"], ["-c:a", "flac"], {"flac"}),
    "ogg": (["-c:a", "libvorbis", "-q:a", "6"], ["-c:a", "libvorbis"], {"vorbis"}),
    "m4a": (["-c:a", "aac", "-b:a", "192k"], ["-c:a", "aac"], {"aac", "alac"}),
    "aac": (["-c:a", "aac", "-b:a", "192k"], ["-c:a", "aac"], {"aac"}),
    "opus": (["-c:a", "libopus", "-b:a", "128k"], ["-c:a", "libopus"], {"opus"}),
    "wma": (["-c:a", "wmav2", "-b:a", "192k"], ["-c:a", "wmav2"], {"wmav2"}),
    "aiff": (["-c:a", "pcm_s16be"], ["-c:a", "pcm_s16be"], {"pcm_s16be"}),
    "ac3": (["-c:a", "ac3", "-b:a", "384k"], ["-c:a", "ac3"], {"ac3"}),
}
FORMATS = list(ENCODERS)
_LOSSLESS = {"wav", "flac", "aiff"}
_COVER_ART = {"mp3", "flac", "m4a"}

TRIM = [
    OptionSpec("start", ("--start",), "Start at this time, e.g. '00:01:30' or 90."),
    OptionSpec("duration", ("--duration",), "Keep this much, e.g. '00:00:30' or 30."),
]
OPTIONS = [
    OptionSpec("bitrate", ("-b", "--bitrate"), "Audio bitrate, e.g. '192k'. Default: high quality for the format."),
    OptionSpec("sample_rate", ("--sample-rate",), "Samples per second, e.g. 44100.", type=int),
    OptionSpec("channels", ("--channels",), "1 for mono, 2 for stereo.", type=int),
    OptionSpec("normalize", ("--normalize",), "Even out the loudness (EBU R128).", default=False, action="store_true"),
    *TRIM,
]


def seek_args(start: Any, duration: Any) -> list[str]:
    args = []
    for flag, value, name in (("-ss", start, "--start"), ("-t", duration, "--duration")):
        if value not in (None, ""):
            if parse_duration_arg(value) is None:
                raise InputProblem(f"{name} {value!r} is not a time. Use seconds or HH:MM:SS.")
            args += [flag, str(value)]
    return args


def target_duration(input_path: Path, start: Any, duration: Any) -> Optional[float]:
    """Length of the result, for the progress bar. None means "the whole file"."""
    wanted = parse_duration_arg(duration)
    if wanted:
        return wanted
    skipped = parse_duration_arg(start)
    total = probe_duration(input_path) if skipped else None
    return total - skipped if total and skipped and total > skipped else None


def convert_audio(input_path: Path, output_path: Path, *, bitrate: Optional[str] = None, sample_rate: Optional[int] = None,
                  channels: Optional[int] = None, normalize: bool = False, start: Optional[str] = None,
                  duration: Optional[str] = None, _progress: Optional[ProgressCallback] = None, _runner: Any = None,
                  **_options: Any) -> ConversionResult:
    dst = output_path.suffix.lower().lstrip(".")
    default, with_bitrate, copyable = ENCODERS[dst]
    found = streams(input_path, "audio")
    if probe(input_path) and not found:
        raise InputProblem("This file has no sound in it.")
    seek = seek_args(start, duration)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *seek, "-i", str(input_path), "-map", "0:a:0"]
    untouched = not (bitrate or sample_rate or channels or normalize or seek)
    if untouched and found and found[0].get("codec_name") in copyable:
        cmd += ["-c:a", "copy"]  # already in the right codec: no quality loss, and instant
    else:
        cmd += [*with_bitrate, "-b:a", bitrate] if bitrate else default
        if sample_rate:
            cmd += ["-ar", str(sample_rate)]
        if channels:
            cmd += ["-ac", str(channels)]
        if normalize:
            cmd += ["-af", "loudnorm=I=-16:TP=-1.5:LRA=11", *([] if sample_rate else ["-ar", "48000"])]
    if dst in _COVER_ART and input_path.suffix.lower().lstrip(".") in _COVER_ART:
        cmd += ["-map", "0:v?", "-c:v", "copy", "-disposition:v", "attached_pic"]
    cmd += ["-map_metadata", "0", str(output_path)]
    (_runner or run_ffmpeg)(cmd, input_path=input_path, target_duration=target_duration(input_path, start, duration), progress=_progress)
    return ConversionResult(output=output_path, duration=probe_duration(output_path) if output_path.exists() else None)


def _waveform(input_path: Path, output_path: Path, *, width: int = 1600, **_: Any) -> ConversionResult:
    height = max(120, width // 5)
    run_ffmpeg(["ffmpeg", "-y", "-loglevel", "error", "-i", str(input_path), "-filter_complex",
                f"color=white:s={width}x{height}[bg];[0:a:0]aformat=channel_layouts=mono,showwavespic=s={width}x{height}:colors=#2563eb[fg];"
                "[bg][fg]overlay=format=auto", "-frames:v", "1", str(output_path)], input_path=input_path)
    return ConversionResult(output=output_path)


for _src in FORMATS:
    for _dst in FORMATS:
        register(
            _src, _dst, backend="ffmpeg", requires_binary="ffmpeg", family="audio",
            description=f"{_src} → {_dst}" + (" (trim, re-encode, normalize)" if _src == _dst else ""),
            lossiness="lossless" if _dst in _LOSSLESS else "metadata_loss", options=OPTIONS, supports_progress=True,
        )(convert_audio)
    register(_src, "png", backend="ffmpeg", requires_binary="ffmpeg", family="audio", description=f"{_src} → png (picture of the waveform)",
             intent="render", lossiness="structural_loss", terminal=True, caveats=("draws the sound wave",),
             options=[OptionSpec("width", ("--width",), "Picture width in pixels.", type=int, default=1600)])(_waveform)
