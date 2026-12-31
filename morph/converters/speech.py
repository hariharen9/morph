"""
converters/speech.py — speech to text, and text to speech.

Transcription runs Whisper locally (pip install "morphconv[speech]"); nothing is
uploaded. Reading aloud uses the voice built into the operating system.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, Optional

from .. import deps
from ..context import InputProblem, record_warning
from ..proc import run_tool, run_worker
from ..registry import ConversionResult, OptionSpec, register
from .audio import FORMATS as AUDIO_FORMATS
from .video import FORMATS as VIDEO_FORMATS

_LISTEN = [
    OptionSpec("model", ("--model",), "Whisper model: tiny, base, small, medium or large-v3. Bigger is slower and more accurate. "
                                      "Default: base. A model is downloaded the first time it is used.", default="base"),
    OptionSpec("lang", ("-l", "--lang"), "Spoken language, e.g. 'en' or 'ta'. Default: detected."),
    OptionSpec("translate", ("--translate",), "Translate the speech into English.", default=False, action="store_true"),
]


def _clock(seconds: float, mark: str) -> str:
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{mark}{ms % 1000:03d}"


def _transcribe(input_path: Path, output_path: Path, *, dst: str, model: str = "base", lang: Optional[str] = None,
                translate: bool = False, **_: Any) -> ConversionResult:
    result = run_worker("whisper", {"input": str(input_path.resolve()), "model": model, "language": lang, "translate": translate},
                        timeout=12 * 3600)
    segments = [s for s in result.get("segments", []) if s["text"]]
    if not segments:
        raise InputProblem("No speech was found in this recording.")
    if dst == "json":
        text = json.dumps(result, ensure_ascii=False, indent=2)
    elif dst == "srt":
        text = "\n".join(f"{n}\n{_clock(s['start'], ',')} --> {_clock(s['end'], ',')}\n{s['text']}\n" for n, s in enumerate(segments, 1))
    elif dst == "vtt":
        text = "WEBVTT\n\n" + "\n".join(f"{_clock(s['start'], '.')} --> {_clock(s['end'], '.')}\n{s['text']}\n" for s in segments)
    else:  # a long pause starts a new paragraph
        text = segments[0]["text"]
        for before, now in zip(segments, segments[1:]):
            text += ("\n\n" if now["start"] - before["end"] > 1.5 else " ") + now["text"]
        text += "\n"
    record_warning(f"Transcribed automatically (language: {result.get('language')}); check names and numbers.")
    output_path.write_text(text, encoding="utf-8")
    return ConversionResult(output=output_path, duration=result.get("duration"))


for _src in (*AUDIO_FORMATS, *VIDEO_FORMATS):
    for _dst in ("txt", "srt", "vtt", "json"):
        register(
            _src, _dst, backend="whisper", family="video" if _src in VIDEO_FORMATS else "audio", intent="transcribe",
            description=f"{_src} → {_dst} (transcribe speech)", options=_LISTEN, requires_module="faster_whisper",
            lossiness="structural_loss" if _dst in ("txt", "json") else "metadata_loss",
            caveats=("automatic transcription can contain mistakes",), terminal=_dst == "json",
        )(lambda i, o, _d=_dst, **opts: _transcribe(i, o, dst=_d, **opts))


_SAPI = r"""
param([string]$In, [string]$Out, [string]$Voice, [int]$Rate)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
if ($Voice) { $s.SelectVoice(($s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name } | Where-Object { $_ -like "*$Voice*" } | Select-Object -First 1)) }
$s.Rate = $Rate
$s.SetOutputToWaveFile($Out)
$s.Speak([IO.File]::ReadAllText($In, [Text.Encoding]::UTF8))
$s.Dispose()
"""


def _speak(input_path: Path, output_path: Path, *, voice: Optional[str] = None, rate: int = 0, **_: Any) -> ConversionResult:
    from .tabular import read_text

    text = read_text(input_path).strip()
    if not text:
        raise InputProblem("There is no text to read aloud.")
    engine = deps.speech_engine()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        source, target = Path(tmp) / "in.txt", Path(tmp) / "out.wav"
        source.write_text(text, encoding="utf-8")
        if engine == "sapi":
            script = Path(tmp) / "speak.ps1"
            script.write_text(_SAPI, encoding="utf-8-sig")
            run_tool(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script), "-In", str(source),
                      "-Out", str(target), "-Voice", voice or "", "-Rate", str(max(-10, min(10, rate)))], name="Windows speech", timeout=3600)
        elif engine == "say":
            run_tool(["say", "-f", str(source), "-o", str(target), "--data-format=LEI16@22050", "-r", str(180 + rate * 15),
                      *(["-v", voice] if voice else [])], timeout=3600)
        else:
            assert engine
            run_tool([engine, "-f", str(source), "-w", str(target), "-s", str(165 + rate * 15), *(["-v", voice] if voice else [])], timeout=3600)
        output_path.write_bytes(target.read_bytes())
    return ConversionResult(output=output_path)


register("txt", "wav", backend="system-voice", family="document", intent="speak", description="txt → wav (read aloud)",
         lossiness="structural_loss", caveats=("the text is read aloud by a computer voice",),
         available=lambda: deps.speech_engine() is not None, options=[
             OptionSpec("voice", ("--voice",), "Part of the name of an installed voice, e.g. 'Zira'."),
             OptionSpec("rate", ("--rate",), "Reading speed from -10 (slow) to 10 (fast).", type=int, default=0),
         ])(_speak)
