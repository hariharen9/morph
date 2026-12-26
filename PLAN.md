# Morph Enhancement & Overhaul Plan

**Goal:** Upgrade `morph` (`morphconv`) into a rock-solid, transparent, accurate, polished universal file converter across CLI, TUI, and GUI — keeping `pip install morphconv` **all-included** (only massive extras like `3d` and `web` remain optional) and preserving backward compatibility for `morph <input> <output>`.

**Core Principles:**
1. **Single Source of Truth:** CLI, Batch, TUI, and GUI all execute through `morph/engine.py` and `morph/registry.py`.
2. **Deterministic Routing:** Multi-edge weighted graph (no import-order overwriting) with explicit `intent`, `priority`, `lossiness`, and `caveats`.
3. **100% Transparency:** Every conversion produces a `ConversionPlan` (chosen route, alternatives, lossiness, caveats, dependencies, commands) and emits structured execution events (exact commands, progress, warnings, produced files, size delta, SHA-256).
4. **Atomic & Honest I/O:** Write outputs atomically via temp file + `os.replace()`, accurately track multi-output / redirected files, and never corrupt or silently overwrite user files.
5. **Safe by Default:** No `shell=True` dependency installs, zip-slip protection on all archive extractions, validated scoped config (`~/.morphrc`), and thread-safe history/undo.

---

## Phase 1 — Core Router, Execution Engine, History & Deps

**Deliverables:**
- **`morph/registry.py` (Multi-Edge Weighted Router v2)**
  - Store `list[ConverterSpec]` per `(src, dst)` instead of a single overwriting entry.
  - Extend `ConverterSpec` with: `intent` (`convert | extract | ocr | qr | render | vectorize`), `priority` (higher wins ties), `lossiness` (`lossless | metadata_loss | visual_loss | structural_loss`), `multi_output`, `caveats: tuple[str, ...]`.
  - Keep `lossy: bool` property/parameter backward-compatible.
  - Upgrade `ConversionResult` to support `outputs: list[Path]` (keeping `output: Path` property/field synchronized), `warnings: list[str]`, and `commands: list[str]`.
  - Implement cost-aware Dijkstra `find_path(src, dst, *, backend=None, intent=None, allow_cross_domain=True)` that prefers direct → lossless → high-priority → same-domain edges, plus `find_alternatives(src, dst)` and `direct_edges(src, dst)`.
  - Guard against duplicate `(src, dst, backend, intent)` registrations with `validate_registry()`.
  - Keep `registry._edges` compatibility view (primary winning edge per `(src, dst)`) so existing scripts keep working while internal code uses the new multi-edge API.
- **`morph/config.py` (Scoped Configuration)**
  - Hierarchical `~/.morphrc` loader supporting `global`, `family`, `backend`, and `route` (`"src->dst"`) sections with no cross-family option clobbering.
  - Precedence: `CLI > route > backend > family > global > OptionSpec.default`.
  - Keep flat-section fallback for backward compatibility with existing `~/.morphrc` files.
- **`morph/engine.py` (Unified Execution Engine)**
  - Dataclasses: `ConversionPlan`, `HopPlan`, `EngineEvent`, `ExecutionReport`, `IfExistsPolicy` (`overwrite | skip | rename`).
  - `plan_conversion(input_path, output_path, *, src_fmt=None, dst_fmt=None, backend=None, intent=None, allow_cross_domain=True, options=None) -> ConversionPlan`
  - `execute_plan(plan, options=None, *, on_event=None, cancel_event=None, if_exists="overwrite", verify=False, dry_run=False, record_history=True, mode="single", batch_id=None) -> ExecutionReport`
  - Atomic temp-file write + `os.replace()` for single final outputs, automatic intermediate temp directory cleanup, proper `src == dst` / same-file handling, `cancel_event` support, SHA-256 verification, size deltas, and full multi-output tracking.
  - Active context helper for converters to record executed commands and warnings transparently without breaking the `spec.func(in, out, **opts)` contract (`morph/context.py` using `contextvars`).
- **`morph/history.py` (Thread-Safe, Multi-Output History & Safe Undo)**
  - Thread lock around reads/writes; UUID-based `generate_batch_id()`.
  - Persist `outputs: list[str]`, `warnings: list[str]`, `commands: list[str]`, `output_mtimes: dict[str, float]`, `sha256: Optional[str]`.
  - Keep full read compatibility with old JSONL entries.
  - Add `peek_last_operation()` and safe `undo` checking that refuses to delete `src_path` and reports modified-since-conversion files.
- **`morph/deps.py` (Argv-Safe Installs & Runtime Health Diagnostics)**
  - Represent install commands as `install_argv: Optional[list[str]]` (plus formatted `install_cmd` string for display); never rely on `shell=True` or fragile `shlex.split` on Windows.
  - Add `version`, `path`, and `health_ok` / `health_note` fields and `doctor_report()` covering binaries and key Python/native capabilities.
  - Handle Windows `PATH` refresh reliably and improve `gtk3`/`playwright`/`soffice`/`tesseract`/`ffmpeg` probes.

**Verification:** Unit tests for multi-edge routing, cost ordering, intent/backend selection, `validate_registry()`, scoped config precedence, atomic writes, multi-output tracking, cancellation, context warnings/commands, history locking, safe undo, and argv-based `deps`. Commit Phase 1.

---

## Phase 2 — Converter Accuracy, Transparency & Security Fixes

**Deliverables:**
- **Eliminate silent `ocr.py` vs `qrcode.py` collision**
  - Register `ocr.py` with `intent="ocr", priority=20` and `qrcode.py` decode with `intent="qr", priority=10` (plus `txt -> png/jpg` QR generation with `intent="qr", priority=10`). Both coexist cleanly in the graph and are selectable via `--intent ocr` / `--intent qr` or `--backend`.
- **Documents, PDF, WeasyPrint, Notebooks, Legacy Office**
  - `documents.py`: read `.txt` as `plain` (not `markdown`), fix `_count_pdf_pages` regex (`\b/Type\s*/Page\b(?!s)` with `pymupdf` preferred), emit warnings when SVGs downgrade to links or when PDF engines fall back, record exact `pandoc` command via `context`.
  - `pdf.py`: median-based heading clustering for `pdf → md`, return page count from `pdf → docx`, emit clear warning and record real `.zip` output path for multi-page `pdf → png/jpg` (preserving caller awareness), remove bogus `morphconv[pdf]` hints, handle encrypted/empty PDFs cleanly.
  - `weasyprint_pdf.py`: explicit `priority=25` over pandoc for `html → pdf`, clear caveat/warning reporting.
  - `notebooks.py`: explicit `priority=25` over pandoc for `ipynb → *`, fallback to `sys.executable -m nbconvert` when `jupyter` binary isn't on PATH, record command.
  - `legacy_office.py`: fix broken `morph deps install soffice` hint (now real in Phase 3), record `soffice` command, add timeout.
- **Images, RAW, SVG, vtracer**
  - `images.py`: apply `ImageOps.exif_transpose()`, expose `--quality` for `heic`/`avif` too, fix alpha-channel check precedence, handle `--resize` on `img → pdf` (route/resize before `img2pdf` so `--resize` is never silently ignored), preserve `img2pdf` explicit `priority=25` over Pillow.
  - `raw_photo.py`: fix `--camera-wb/--no-camera-wb` toggle (`use_camera_wb` can actually be disabled), clamp/validate `--bps`.
  - `vtracer_converter.py`: pass parameters via JSON stdin/file or direct call cleanly (avoid brittle interpolated source code), add timeout, emit command/info.
  - `svg.py`: record cairosvg backend warnings cleanly and guard transparent-to-JPEG flattening.
- **Audio, Video, Subtitles**
  - `ffmpeg_utils.py`: record exact ffmpeg argv via `context`, add trim-aware `target_duration` for accurate progress percentage when `--start`/`--duration` are passed, safe UTF-8 decoding with `errors="replace"`.
  - `video.py`: true **2-pass palette GIF** (`palettegen` + `paletteuse`, with `--fast` single-pass option), add `--start`/`--duration` to `_extract_audio`, validate `--resolution`, handle missing subtitle stream gracefully in `_extract_subs`.
  - `audio.py`: forward `bitrate`/`sample_rate`/`channels` cleanly, validate numeric params.
  - `subtitles.py`: preserve accurate encoding fallback warnings via `context`.
- **Data**
  - `csv_to_xlsx.py`: stop coercing integer `0`/`1` columns into booleans by default (add `--bool-ints` opt-in), sanitize Excel `Table(displayName=...)` identifiers cleanly, emit warnings when bad lines are skipped.
  - `xlsx_to_csv.py`: return **all** generated CSV paths in `ConversionResult(outputs=...)`, emit warning when splitting sheets or skipping hidden sheets.
  - `pandas_extra.py`: build SQLite URLs safely with `sqlalchemy.engine.URL.create(...)`, dispose engines in `finally`, validate empty CSV/tables cleanly.
  - `toml.py` / `json_yaml.py`: safe handling of dates/decimals/non-string keys when serializing.
- **3D, Archives, Web, Ebooks**
  - `models_3d.py`: pass parameters via JSON over stdin/argv instead of interpolated script constants, compute mesh bounding box and **auto-frame camera & sun light** for headless renders, add timeout.
  - `archives.py`: add **zip-slip / path traversal protection** for `zip`, `7z`, and `rar` extractions (validating resolved target paths stay within `dst_dir`), report accurate member count.
  - `web.py`: add `js` as a real `OptionSpec("js", ("--js",), ...)`, add request timeout & user-agent, record extraction engine & warnings.
  - `ebooks.py`: add timeout and record `ebook-convert` command.

**Verification:** Real converter tests (OCR vs QR coexistence, TXT plain reading, PDF page count & multi-page zip output, `img → pdf` with `--resize`, CSV→XLSX `0/1` preservation & special sheet names, multi-sheet XLSX→CSV multi-output list, archive zip-slip rejection, 2-pass GIF ffmpeg args, SQLite special-char path). Commit Phase 2.

---

## Phase 3 — CLI, Batch, Pack, Config, Undo & Doctor Overhaul

**Deliverables:**
- **`morph/cli.py`**
  - Fix `--version` (`morphconv`), remove phantom `"init"` command from `MorphGroup`.
  - Route `morph <in> <out>` through `engine.plan_conversion` + `engine.execute_plan`.
  - Add transparency & control flags: `--explain`, `--verbose`, `--json`, `--backend`, `--intent`, `--allow-cross-domain`, `--overwrite` / `--if-exists`, `--debug`.
  - Fix positional URL handling: detect media URLs / `--audio` / `--quality` cleanly or unify `yt-dlp` download path with clear output, progress, and history logging.
  - Clean before/after Rich summary cards (route, backends, lossiness badge, caveats, warnings, size delta, SHA-256, all created output paths).
  - Contextual `morph <in> <out> --help` shows per-hop options, effective `~/.morphrc` defaults, and alternate backends/intents.
  - `morph formats [src]` with `--json`, `--all-routes`, lossiness/intent/backend badges, and missing-dep indicators.
  - `morph config` (`init`, `--show`, `--path`, scoped YAML template matching `morph/config.py`).
  - `morph undo` (`--dry-run`, `--yes`, safe check for modified files, deletes all `outputs`).
  - `morph deps` (with `install <tool>` subcommand and `--json`) + `morph doctor` (full runtime health report).
  - `morph pack`: implement `--strip-top-level`, fix cross-drive common-path handling on Windows, add `--dry-run` / `--overwrite` / history logging / zip-slip-free clean relative paths.
- **`morph/batch.py`**
  - Route every job through `engine.plan_conversion` + `engine.execute_plan`.
  - Detect output-path collisions *before* execution (e.g., `a.png` + `a.jpg` → `a.webp`).
  - Resolve options **per unique route** (not just `convertible_jobs[0]`).
  - Forward `-y/--yes`, `--verify`, `--backend`, `--intent`, `--allow-cross-domain`, `--if-exists`, `--verbose`, `--json`.
  - Add graceful `Ctrl+C` cancellation, real per-file error grouping, and Rich summary panel with warnings.

**Verification:** Expanded `tests/test_cli.py` and `tests/test_batch.py` covering `--version`, `--explain`, `--json`, `--js`, `--intent`, `--backend`, `config` scoping, `batch` collision detection & `-y`, `pack --strip-top-level`, `deps install`, `doctor`, and safe `undo`. Commit Phase 3.

---

## Phase 4 — TUI & GUI Polish on Shared Engine

**Deliverables:**
- **Shared UI Schema Helper (`morph/ui_helpers.py`)**
  - Reusable option metadata, format grouping, route badge formatting, size/time formatters, and safe dependency install runner (argv list, streaming output, no `shell=True`) shared by TUI and GUI.
- **TUI (`morph/tui.py`)**
  - Migrate conversion execution completely onto `engine.plan_conversion` / `engine.execute_plan` (fixes missing history, leaked `.hop*.ext` files, missing defaults, and atomic writes).
  - Multi-tab / multi-mode keyboard-first layout: **Convert**, **Batch**, **History & Undo**, **Deps / Doctor**.
  - Fuzzy search/filter in target format list; badges for `direct` vs `multi-hop`, `lossless` vs `lossy`, `missing dep`.
  - **Backend / Intent selector** when alternatives exist (e.g., switch OCR ↔ QR, WeasyPrint ↔ Pandoc).
  - **Transparency drawer**: route plan, caveats, warnings, exact executed commands, live per-hop progress, cancellation (`Ctrl+C` / Cancel button).
  - Inline option validation (invalid int/float shows error instead of silently defaulting).
  - Safe argv-based `InstallConfirmModal` (no `shell=True`).
- **GUI (`morph/gui.py`)**
  - Migrate Convert and Batch panels completely onto `engine.py` and `batch.py` (fixes missing history, dep checks, temp cleanup, error logs, collision detection).
  - Add **Pack** panel and upgrade **Deps** panel into **Deps & Doctor** (versions, paths, health probes, safe argv-based installer with no `shell=True`).
  - Route preview bar with lossiness badge, caveats, **Backend / Intent dropdown**, collapsible **Show Command / Details** panel, and **Cancel** button.
  - Chronological logs (oldest → newest with auto-scroll), cross-platform font fallback (`Segoe UI` on Windows, system defaults elsewhere), inline option validation, Undo preview/confirm, and optional drag-and-drop hook (`tkinterdnd2` if available).

**Verification:** Headless Textual pilot/import tests, GUI import & helper unit tests, and verification that both TUI and GUI call `engine.py` with zero `shell=True` calls remaining. Commit Phase 4.

---

## Phase 5 — Verification Matrix, Packaging & Docs

**Deliverables:**
- **Fix `run_all_conversions.py` & `create_test_files.py`**
  - Unique per-route output filenames (`{src}_to_{dst}.{dst}`) to eliminate parallel race conditions.
  - Better real-format fixtures in `create_test_files.py` where possible without bloating the repo.
- **Packaging (`morph.spec` & `.github/workflows/publish.yml`)**
  - Collect all `morph.converters.*` modules dynamically via PyInstaller `collect_submodules("morph.converters")` (plus `hiddenimports` / metadata) so standalone binaries include every converter.
  - Add binary smoke-test step to workflow (`morph --version`, `morph formats --json`, real CSV→JSON conversion).
- **Automated `FORMATS.md` generator (`scripts/generate_formats_md.py`) & updated `README.md`**
  - Regenerate `FORMATS.md` directly from the multi-edge registry (showing primary & alternate backends, intents, lossiness, dependencies, caveats).
  - Align `README.md` 100% with real CLI flags, `--explain`, `--verbose`, `--json`, `--intent`, `--backend`, `doctor`, `deps install`, TUI/GUI capabilities, and URL handling.
- **Final Verification**
  - Full `pytest` pass, registry invariant check (`0` unexpected collisions), clean `git status`, verify no leftover temp files. Commit Phase 5.
