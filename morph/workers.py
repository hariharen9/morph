"""
workers.py — jobs that run in their own process.

Started by proc.run_worker(), never imported by the main program. Each job gets
a JSON payload on stdin and may return a JSON-serialisable result. Isolation
matters because these libraries can crash the interpreter or print to stdout.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def weasyprint_job(p: dict) -> None:
    import weasyprint

    css = [weasyprint.CSS(filename=p["stylesheet"])] if p.get("stylesheet") else []
    if p.get("css"):
        css.append(weasyprint.CSS(string=p["css"]))
    weasyprint.HTML(filename=p["input"], base_url=p["base_url"]).write_pdf(
        p["output"], stylesheets=css or None, presentational_hints=p.get("hints", False))


def vtracer_job(p: dict) -> None:
    import vtracer

    keys = ("colormode", "hierarchical", "mode", "filter_speckle", "color_precision", "layer_difference", "corner_threshold",
            "length_threshold", "max_iterations", "splice_threshold", "path_precision")
    vtracer.convert_image_to_svg_py(p["input"], p["output"], *(p[k] for k in keys))


def nbconvert_job(p: dict) -> None:
    from nbconvert.nbconvertapp import main

    main(argv=p["argv"])


def whisper_job(p: dict) -> dict:
    from faster_whisper import WhisperModel

    model = WhisperModel(p["model"], device="cpu", compute_type="int8")
    segments, info = model.transcribe(p["input"], language=p.get("language"), vad_filter=True,
                                      task="translate" if p.get("translate") else "transcribe")
    return {"language": info.language, "duration": info.duration,
            "segments": [{"start": s.start, "end": s.end, "text": s.text.strip()} for s in segments]}


def blender_job(p: dict) -> None:
    from .converters._blender import run

    run(p)


JOBS = {"weasyprint": weasyprint_job, "vtracer": vtracer_job, "nbconvert": nbconvert_job, "whisper": whisper_job, "blender": blender_job}


def main(argv: list[str]) -> int:
    name, result_file = argv[:2]
    payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    try:
        result = JOBS[name](payload)
    except SystemExit as exc:
        return int(exc.code or 0) if isinstance(exc.code, int) or exc.code is None else 1
    except BaseException as exc:  # noqa: BLE001 — report the cause, not a traceback
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    if result is not None:
        Path(result_file).write_text(json.dumps(result), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
