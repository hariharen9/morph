"""Convert real sample files to every sensible target and report what works.

    python scripts/audit_conversions.py testfolder --jobs 6
    python scripts/audit_conversions.py testfolder --only docx,pdf --all

Reads `test.<ext>` samples, writes to a temporary folder, and never touches the
samples or the conversion history. Tiny placeholder samples are skipped.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import morph.converters  # noqa: E402,F401
from morph import deps, engine  # noqa: E402
from morph.formats import detect_format, output_suffix, recommended_targets  # noqa: E402
from morph.registry import registry  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("samples", type=Path)
    ap.add_argument("--only", help="Comma-separated source formats.")
    ap.add_argument("--targets", help="Comma-separated target formats.")
    ap.add_argument("--all", action="store_true", help="Every reachable target, not just the recommended ones.")
    ap.add_argument("--max-hops", type=int, default=4)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--shard", default="1/1", help="Run part N of M, e.g. 2/4.")
    ap.add_argument("--keep", type=Path, help="Keep the outputs in this folder.")
    ap.add_argument("--json", type=Path, help="Write the results here.")
    args = ap.parse_args()

    only = set(args.only.split(",")) if args.only else None
    part, parts = map(int, args.shard.split("/"))
    jobs: list[tuple[Path, str, str]] = []
    skipped = []
    for sample in sorted(args.samples.glob("test.*")):
        src = detect_format(sample)
        if only and src not in only:
            continue
        if sample.stat().st_size < 30:
            skipped.append(sample.name)
            continue
        reach = registry.reachable_targets(src, is_available=deps.edge_available)
        runnable = {d for d, p in reach.items() if len(p) <= args.max_hops and all(deps.edge_available(s) for s in p)}
        if args.targets:
            targets = [t for t in args.targets.split(",") if t in runnable and t != src]
        else:
            targets = sorted(runnable - {src}) if args.all else recommended_targets(src, runnable)
        jobs += [(sample, src, t) for t in targets]
    jobs = jobs[part - 1::parts]

    with tempfile.TemporaryDirectory(prefix="morph_audit_", ignore_cleanup_errors=True) as tmp:
        root = args.keep or Path(tmp)

        def run(job: tuple[Path, str, str]) -> dict:
            sample, src, dst = job
            out = root / f"{src}_{dst}".replace(".", "-") / f"{sample.stem}{output_suffix(dst)}"
            t = time.perf_counter()
            plan = engine.plan_conversion(sample, out, src_fmt=src, dst_fmt=dst, include_alternatives=False, raw_config={})
            assert plan is not None
            r = engine.execute_plan(plan, record_history=False, raw_config={})
            return {"src": src, "dst": dst, "ok": r.success, "route": r.plan.hop_str, "via": r.plan.backends, "error": r.error,
                    "seconds": round(time.perf_counter() - t, 1), "bytes": r.output_size, "warnings": r.warnings}

        results = []
        with ThreadPoolExecutor(args.jobs) as pool:
            for f in as_completed([pool.submit(run, j) for j in jobs]):
                results.append(f.result())

    results.sort(key=lambda r: (r["src"], r["dst"]))
    for r in results:
        if not r["ok"]:
            print(f"FAIL {r['src']} -> {r['dst']} [{r['route']}] {' | '.join((r['error'] or '').splitlines())[:260]}")
    for r in sorted(results, key=lambda r: -r["seconds"])[:5]:
        print(f"slow {r['src']} -> {r['dst']}: {r['seconds']}s via {', '.join(r['via'])}")
    good = sum(r["ok"] for r in results)
    print(f"{good}/{len(results)} worked ({100 * good / max(1, len(results)):.1f}%). Placeholder samples skipped: {len(skipped)}")
    if args.json:
        args.json.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
