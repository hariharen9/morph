<div align="center">

# 🦋 MORPH

**The Universal File Converter for the Command Line.**

*One command. No format-specific tools to remember. No cloud upload. No API keys.*
*Convert anything, to anything.*

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Built with Typer](https://img.shields.io/badge/CLI-Typer-6C47FF.svg)](https://typer.tiangolo.com/)
[![Powered by Rich](https://img.shields.io/badge/output-Rich-8A2BE2.svg)](https://github.com/Textualize/rich)
[![TUI: Textual](https://img.shields.io/badge/TUI-Textual-4B0082.svg)](https://textual.textualize.io/)

```bash
morph report.docx report.pdf
morph data.csv data.xlsx --table-style TableStyleMedium2 --header-bg 2E7D32
morph logo.png logo.svg --mode spline
morph batch '*.mp4' mp3 --workers 4
morph pack '*.png' photos/ doc.pdf archive.zip
```

</div>

---

## ⚡ Why `morph` exists

`ffmpeg` converts media. `pandoc` converts documents. `ImageMagick` converts images. Each is an incredible piece of software, but using them together is a nightmare of different flag dialects, mental models, and obscure syntax errors. 

**`morph` doesn't reinvent codecs or file formats — it orchestrates the best tool for each job behind a single, predictable, and beautiful interface.**

Whether you are rendering a 3D `.blend` file to a `.png`, scraping a Wikipedia article into a Markdown file, vectorizing a `.jpg` into an `.svg`, or converting a batch of `.csv` files to `.parquet`, `morph` calculates the route, fetches the dependencies, and executes the job.

## ✨ Features

- **One Universal Verb.** `morph <input> <output>`. That's it. Omit the output, and `morph` acts as a wizard, presenting you with an interactive menu of all possible destination formats.
- **Smart Multi-Edge Weighted Routing.** Multiple backends and intents can coexist cleanly (for example, `png → txt` supports both Tesseract **OCR** and `pyzbar` **QR/barcode** decoding; `html → pdf` supports both WeasyPrint and Pandoc). Cost-aware routing prefers direct, lossless, high-priority, same-domain routes, and lets you override with `--backend` or `--intent`.
- **100% Route & Execution Transparency.** Pass `--explain` to inspect the exact chosen route, lossiness level, caveats, required tools, and alternate routes before running. Pass `--verbose` to stream the exact backend commands executed (`ffmpeg`, `pandoc`, etc.) and any fallback warnings. Pass `--json` on `run`, `batch`, `formats`, `deps`, `doctor`, or `history` for clean machine-readable output.
- **Atomic Safe Writes & Safe Undo.** Single-file outputs write to a temp file and atomically replace on success — no corrupt 0-byte leftovers on failure. Multi-output conversions (like multi-sheet `xlsx → csv`) track *every* created file. Run `morph undo --dry-run` to preview, and `morph undo` safely protects source files and keeps outputs modified after conversion (unless `--include-modified`).
- **Scoped Configuration (`~/.morphrc`).** Run `morph config` to generate a scoped config with `global`, `family`, `backend`, and `route` sections so options sharing names (`quality`, `fps`, `password`) never clobber each other. Inspect anytime with `morph config --show`.
- **Runtime Health Doctor.** Run `morph doctor` to inspect every external tool's version/path, Python library capabilities, and routing graph invariants. Install missing tools explicitly with `morph deps install <tool>`.
- **Output Verification & Collision Policies.** Use `--verify` for SHA-256 checksums and `--if-exists overwrite|skip|rename` to control collisions.
- **Batch Processing Engine.** `morph batch '*.mp4' mp3` converts concurrently via the shared engine with pre-flight collision detection, per-route option parsing, live Rich progress, `-y` auto-confirm, `--verify`, `--json`, and `Ctrl+C` cancellation.
- **Pack Command.** Run `morph pack *.png output.zip` (supports `--strip-top-level`, `--dry-run`, `--recursive`, and cross-drive Windows paths).
- **Unified TUI & GUI.** Launch the keyboard-first Textual TUI (`morph`) or CustomTkinter GUI (`morph gui`) — both run on the same shared `morph/engine.py` with route/backend switchers, transparency logs, history/undo, inline validation, cancellation, and safe argv-based dependency installers.
- **Transparent Remote Downloads.** Pass media URLs directly (`morph https://youtube.com/... video.mp4 --audio`) or use `morph -d <url>` for `yt-dlp`; pass article URLs to scrape via `trafilatura`/`markdownify` (or `--js` with `morphconv[web]`).
- **Local-First & Private.** No cloud uploads. No API keys. Everything runs on your machine.

---

## 📦 Installation

`morph` is natively distributed across all major operating systems. You do not need Python installed to use the standalone binaries!

### Windows
```powershell
# via Winget (Recommended)
winget install hariharen.morph

# via Scoop
scoop bucket add morph https://github.com/hariharen9/scoop-bucket.git
scoop install morph
```

### macOS & Linux
```bash
# via Homebrew
brew tap hariharen9/homebrew-tap
brew install morph
```

### Python Ecosystem (PyPI)
If you prefer managing via `pip` (or `pipx`), install it globally:
```bash
pipx install morphconv
```

### Development (Source)
```bash
git clone https://github.com/hariharen9/morph.git
cd morph
pip install -e .
```

`morph` relies on native Python libraries for data, web, and archives. For massive specialized packages, `morph` uses optional extras to keep your base installation blazing fast. If you need them, simply install them:
```bash
pip install -e ".[3d]"   # Installs bpy (Blender) for 3D conversions
pip install -e ".[web]"  # Installs crawl4ai and playwright for heavy JS rendering
```

For domain-specific external binaries (e.g., `ffmpeg`, `pandoc`), you don't need to install these upfront — `morph` will intelligently prompt you to install them the first time they are needed.

To see your current system dependencies at any time:
```bash
morph doctor
morph deps
morph deps install ffmpeg
```

---

## 🚀 Quickstart & Real-World Examples

### 🔍 Transparency, Routing & Verification
Inspect routes, choose alternate backends/intents, verify outputs, or script with JSON.

```bash
# Preview the chosen route, lossiness, caveats, and alternates without running
morph data.csv data.xlsx --explain

# Stream exact backend commands and fallback warnings live
morph report.md report.pdf --verbose

# Disambiguate OCR vs QR/barcode decoding on images
morph scan.png text.txt --intent ocr
morph qr.png decoded.txt --intent qr

# Force a specific backend (e.g., pandoc vs weasyprint)
morph page.html page.pdf --backend weasyprint

# Machine-readable JSON output & SHA-256 verification
morph data.csv data.json --verify --json

# Safely preview and undo the last conversion (protects source & modified files)
morph undo --dry-run
morph undo
```

### 📊 Data Processing
Switch between analytical formats effortlessly.

```bash
morph data.csv data.xlsx
morph data.json data.yaml
morph database.sqlite data.csv
```

### 📄 PDF & Document Utilities
```bash
morph merge a.pdf b.pdf combined.pdf
morph split book.pdf --pages 1-5 -o chapter1.pdf
morph split book.pdf --every 10 --out-dir ./chunks/
morph redact contract.pdf clean.pdf --text "SSN-123-45"
morph strip-meta photo.jpg clean.jpg
```

### 🖥️ OS Integration (Drag-and-Drop, Completions, Right-Click Menu)
```bash
# Shell completions (bash, zsh, fish, powershell)
morph completion powershell
morph --install-completion

# Windows Explorer "Convert with morph" right-click menu (HKCU — no admin required)
morph context-menu install
morph context-menu uninstall
```
The CustomTkinter GUI (`morph gui`) also supports native drag-and-drop across Convert, Batch, and Pack panels.

### 📄 Documents & Ebooks
```bash
morph notes.md notes.docx
morph report.docx report.pdf
morph book.epub book.mobi
```

### 🖼️ Images & Vectorization
Raster conversions, plus advanced raster-to-vector tracing.

```bash
# Standard image processing
morph photo.png photo.webp --quality 80 --resize 1200x
morph icon.png icon.ico

# Camera RAW (cr2, nef, arw, dng...) -> jpg/png via LibRaw
morph photo.CR2 photo.jpg --half-size

# QR Codes & Barcodes
echo "https://mysite.com" > url.txt && morph url.txt qr.png
morph qr.png decoded.txt

# Raster to Vector (via vtracer)
morph logo.png logo.svg --mode spline --hierarchical stacked
```

### 🎬 Audio & Video (via `ffmpeg`)
Media manipulation with real-time progress bars parsed directly from ffmpeg.

```bash
morph song.wav song.mp3 --bitrate 192k
morph clip.mp4 clip.gif --fps 10 --width 480
morph clip.mkv clip.mp3  # Extract audio
```

### 🌐 Web & Remote Files
Fetch data directly from the internet and transform it locally in one step. `morph` natively embeds `yt-dlp` to download almost any media from the web.

```bash
# Natively download video from YouTube, Twitter, etc.
morph https://youtube.com/watch?v=... video.mp4

# Extract audio only from a remote video with metadata embedded
morph https://youtube.com/watch?v=... audio.mp3 --audio

# Scrape an article into clean Markdown (via trafilatura)
morph https://en.wikipedia.org/wiki/Graph_theory graph_theory.md

# Download a remote CSV and style it as an Excel workbook natively
morph https://raw.githubusercontent.com/owid/covid-19-data/master/public/data/latest/owid-covid-latest.csv covid.xlsx --table-style TableStyleMedium2

# Scrape a JavaScript-heavy page (requires morphconv[web])
morph https://example.com/dynamic-article doc.pdf --js
```

### 🧊 3D Models & Rendering (Powered by Blender/`bpy`)
Seamlessly convert between 3D formats, or utilize headless rendering to generate images of your models.

```bash
# Format conversion
morph character.fbx character.glb
morph scene.obj scene.blend

# Headless 3D rendering (automatically places lights and cameras)
morph character.gltf character.png
```

---

## 🏎️ Batch Operations

Convert hundreds of files concurrently with a beautiful terminal dashboard.

```bash
# All MP4s to MP3 using 4 parallel workers
morph batch '*.mp4' mp3 --workers 4

# Recursively convert a whole directory and mirror its structure in an output folder
morph batch ./raw_footage/ mp3 --recursive --out-dir ./audio_only/ --mirror

# Skip files that have already been converted
morph batch '*.flac' mp3 --skip-existing
```

During batch conversions, `morph` displays a live status table:

```text
╭─ morph batch — 8 files → mp3 ─────────────────────────────────────╮
│  Status          File                    Time      Size             │
│  ✓ done          concert_01.flac         0:00:04   8.3MB → 4.1MB   │
│  ✓ done          concert_02.flac         0:00:03   7.9MB → 3.8MB   │
│  ▶ converting…   concert_03.flac         0:00:01                    │
│  · waiting       concert_04.wav                                     │
│                                                                      │
│  Overall  ████████░░░░░░░░  2/8  [0:00:07]                          │
╰──────────────────────────────────────────────────────────────────────╯
```

---

## 🗂️ Supported Formats

> - **Interactive visual map:** open [docs/formats-map.html](docs/formats-map.html) in any browser to explore routes, SVG hub graphs, the From × To heatmap matrix, alternate backends/intents, and copyable commands.
> - **Full Markdown table:** see [FORMATS.md](FORMATS.md) (**109 formats, 859 total edges** incl. alternates).

```mermaid
flowchart LR
    URL["Web / Media URLs"] -->|"trafilatura / markdownify / crawl4ai"| DOC["Documents (md, html, docx, odt, rtf, latex, rst, ...)"]
    URL -->|"yt-dlp"| MEDIA["Audio & Video (mp3, wav, flac, mp4, mkv, ...)"]
    OFFICE["Legacy Office (doc, xls, ppt)"] -->|"LibreOffice"| DOC
    OFFICE -->|"LibreOffice"| DATA["Data (csv, xlsx, json, yaml, toml, parquet, sqlite, xml, ...)"]
    EBOOK["Ebooks (epub, mobi, azw3)"] <-->|"Calibre / Pandoc"| DOC
    NB["Notebooks (ipynb)"] -->|"nbconvert"| DOC
    DOC <-->|"PyMuPDF / pdfplumber / pdf2docx / WeasyPrint"| PDF["PDF"]
    DOC <-->|"CSV/HTML/JSON tables"| DATA
    MEDIA -->|"ffmpeg"| SUB["Subtitles (srt, vtt, ass, ssa, sub, sami)"]
    MEDIA -->|"ffmpeg 2-pass palette"| IMG["Images (png, jpg, webp, gif, heic, avif, ico, ...)"]
    RAW["Camera RAW (cr2, nef, arw, dng, ...)"] -->|"rawpy / LibRaw"| IMG
    MODEL["3D Models (blend, fbx, glb, gltf, obj, stl)"] -->|"bpy render"| IMG
    IMG -->|"vtracer / cairosvg"| SVG["SVG"]
    IMG -->|"Tesseract OCR (--intent ocr)"| TXT["Plain Text"]
    IMG -->|"pyzbar (--intent qr)"| TXT
    TXT -->|"qrcode (--intent qr)"| IMG
    PDF -->|"PyMuPDF / img2pdf"| IMG
    ARCH["Archives (zip, 7z, tar.*, rar*)"]
    FONT["Fonts (ttf, otf, woff, woff2)"]
```

| Domain | Formats | Backend |
|---|---|---|
| **Data** | `csv`, `xlsx`, `json`, `yaml`, `toml`, `parquet`, `feather`, `ods`, `xml`, `html`, `sqlite` | Native (`pandas` / `tomlkit`) |
| **Documents** | `md`, `html`, `docx`, `odt`, `rtf`, `epub`, `latex`, `rst`, `txt`, `pptx`, `adoc`, `org`, `opml`, `man` | `pandoc` |
| **Legacy Office** | `doc`, `xls`, `ppt` | `LibreOffice (soffice)` |
| **Notebooks** | `ipynb` | `nbconvert` (executes & renders outputs) |
| **PDF** | `pdf` (layout, tables, HTML+CSS, images) | `pymupdf` / `weasyprint` / `img2pdf` / `pdf2docx` |
| **Images (Raster)** | `png`, `jpg/jpeg`, `webp`, `bmp`, `gif`, `tiff`, `ico`, `heic`, `avif`, `icns` | `Pillow` / `cairosvg` |
| **Camera RAW** | `cr2`, `nef`, `arw`, `dng`, `raf`, `orf`, `rw2`, etc. | `rawpy` (LibRaw) |
| **QR / Barcodes** | `txt/url` → `png/jpg` (gen), `img` → `txt` (decode) | `qrcode` / `pyzbar` |
| **Vectorization** | `png`/`jpg`/etc. → `svg` | `vtracer` |
| **3D Models** | `obj`, `stl`, `fbx`, `gltf`, `glb`, `blend`, `any → png` (Render) | `bpy` (Blender) |
| **Web Extraction** | `url` → `md`, `txt`, `xml`, `html` | `trafilatura` / `markdownify` / `crawl4ai` |
| **Audio** | `mp3`, `wav`, `flac`, `ogg`, `aac`, `m4a`, `opus`, `wma` | `ffmpeg` |
| **Video** | `mp4`, `mkv`, `mov`, `webm`, `avi`, `flv`, `wmv`, `mpeg` | `ffmpeg` |
| **Subtitles** | `srt`, `vtt`, `ass`, `ssa`, `sub`, `sami` | `pysubs2` |
| **Ebooks** | `epub`, `mobi`, `azw3` | `ebook-convert` |
| **Fonts** | `ttf`, `otf`, `woff`, `woff2` | `fontTools` |
| **OCR** | `png`, `jpg`, `webp`, `pdf`, etc. → `txt` | `tesseract` |
| **Archives** | `zip`, `7z`, `tar`, `tar.gz`, `tar.bz2`, `tar.xz`, `rar`* | Python stdlib / `py7zr` / `rarfile` |

*\* Note: RAR is an extract-only format (RAR creation requires proprietary tools).*

---

## 🛠️ Architecture & Under the Hood

The magic of `morph` lies in its modular graph architecture.

```text
morph/
├── cli.py                # Typer CLI (run, batch, pack, formats, history, undo, deps, doctor, config, gui)
├── engine.py             # Shared planning & atomic execution engine + structured events
├── registry.py           # Multi-edge weighted Dijkstra router (intents, priority, lossiness, caveats)
├── config.py             # Scoped ~/.morphrc loader & generator (route > backend > family > global)
├── context.py            # Per-hop command & warning collector (contextvars)
├── deps.py               # OS binary detection, argv-safe installer & runtime doctor
├── batch.py              # Parallel batch runner with collision detection & per-route options
├── history.py            # Thread-safe multi-output JSONL history & safe undo
├── ui_helpers.py         # Shared UI formatting, validation & argv-safe install runner
├── tui.py                # Textual keyboard-driven TUI (Convert, History/Undo, Deps/Doctor)
├── gui.py                # CustomTkinter desktop GUI (Convert, Batch, Pack, History, Formats, Deps)
└── converters/           # Auto-discovered converter plugins
```

### Adding a new conversion is trivial

Drop a file in `morph/converters/` and use the `@register` decorator. No central registry, no CLI parsers to update. 

```python
from pathlib import Path
from ..registry import ConversionResult, OptionSpec, register

@register("foo", "bar", backend="mytool", family="image")
def foo_to_bar(input_path: Path, output_path: Path, **kwargs) -> ConversionResult:
    # Do the conversion...
    return ConversionResult(output=output_path)
```

Because of `morph`'s graph routing, once `foo → bar` is registered, if a path exists from `bar → baz`, `morph` immediately knows how to convert `foo → baz`.

---

## 📜 History & Transparency

Every conversion is automatically logged. You can review your execution history at any time.

```bash
morph history
```

```text
┌──────────┬──────┬──────┬────────────────┬────────┬────────────┐
│ When     │ From │ To   │ File           │ Mode   │ Status     │
├──────────┼──────┼──────┼────────────────┼────────┼────────────┤
│ 2m ago   │ md   │ docx │ README.md      │ single │ ✓ 1.8s     │
│ 1h ago   │ mp4  │ mp3  │ intro.mp4      │ batch  │ ✓ 4.2s     │
└──────────┴──────┴──────┴────────────────┴────────┴────────────┘
```

---

## 🤝 Contributing

PRs are highly encouraged! If you are adding a new conversion, simply add the file in the `converters/` directory.

## ⚖️ License

Released under the [MIT License](LICENSE).
