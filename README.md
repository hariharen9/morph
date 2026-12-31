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
morph report.docx pdf                      # just name the format
morph data.csv data.xlsx --header-bg 2E7D32
morph *.heic jpg                           # many files at once
morph cover.png chapter.docx all.pdf       # many files into one
morph talk.mp4 srt                         # subtitles from speech
```

</div>

---

## ⚡ Why `morph` exists

`ffmpeg` converts media. `pandoc` converts documents. `ImageMagick` converts images. Each is an incredible piece of software, but using them together is a nightmare of different flag dialects, mental models, and obscure syntax errors. 

**`morph` doesn't reinvent codecs or file formats — it orchestrates the best tool for each job behind a single, predictable, and beautiful interface.**

Whether you are rendering a 3D `.blend` file to a `.png`, scraping a Wikipedia article into a Markdown file, vectorizing a `.jpg` into an `.svg`, or converting a batch of `.csv` files to `.parquet`, `morph` calculates the route, fetches the dependencies, and executes the job.

## ✨ Features

- **One verb, forgiving syntax.** `morph <file> <format>` or `morph <input> <output>`. Options go anywhere. Misspelled files, formats and options get a suggestion, and an unknown option stops the run instead of being ignored. `morph report.docx` alone lists what the file can become, best choices first.
- **Many files, or many into one.** `morph *.png webp` converts each file. `morph a.png b.docx c.csv all.pdf` combines them: PDFs, workbooks (`.xlsx`, one sheet per file), databases (`.sqlite`), slideshows (`.pptx`, `.mp4`, `.gif`), comics (`.cbz`) and archives.
- **A second way when the first fails.** Most conversions have several backends. When one is missing or fails, `morph` tries the next and tells you. It never swaps in something of a different kind: a failed `avi → mp4` does not turn into a transcript.
- **Refuses useless results.** A picture without text, a silent video or a document without tables gives a clear message, not an empty file.
- **Uses what you have.** Microsoft Office (Windows) or LibreOffice for exact Office rendering, Chrome or Edge for web pages, Pandoc, FFmpeg, Tesseract, calibre and Blender. `morph doctor` shows what is installed and what each missing tool would add.
- **Nothing is lost by accident.** Files are written completely or not at all. Overwritten files are backed up, and `morph undo` brings them back. Files you edited after converting are kept.
- **Transparent.** `--explain` shows the route, its quality and the alternatives. `--verbose` shows the exact commands. `--json` works on `run`, `batch`, `formats`, `deps`, `doctor` and `history`.
- **Your defaults.** `morph config` writes `~/.morphrc`, where options can be set globally or per family, backend or route.
- **A terminal app and a desktop window.** `morph` opens the first, `morph gui` the second. Both take files, folders and web addresses, convert or combine, and can undo.
- **Local and private.** No uploads, no API keys.

---

## 📦 Installation

Pick whichever you already use. The website is at [morphcli.netlify.app](https://morphcli.netlify.app).

### uv, pipx or pip
```bash
uv tool install morphconv      # recommended; uv brings its own Python
pipx install morphconv
pip install morphconv
```

With all the extras (speech recognition, Blender, and a browser for pages that need JavaScript):
```bash
uv tool install "morphconv[all]"
pipx install "morphconv[all]"
pip install "morphconv[all]"
```
Blender itself is only published for Python 3.11 and 3.13; on other versions the rest is installed without it. With uv or pipx you can choose: `uv tool install --python 3.13 "morphconv[all]"`. To add just one extra, use `morphconv[speech]`, `morphconv[3d]` or `morphconv[web]`.

### Homebrew (macOS and Linux)
```bash
brew tap hariharen9/homebrew-tap
brew install morph
```

### Scoop (Windows)
```powershell
scoop bucket add morph https://github.com/hariharen9/scoop-bucket
scoop install morph
```

### Standalone programs
Homebrew and Scoop install a standalone program that does not need Python. You can also [download it](https://github.com/hariharen9/morph/releases/latest) yourself. It does not include the extras.

### Development (source)
```bash
git clone https://github.com/hariharen9/morph.git
cd morph
pip install -e ".[dev]"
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
Every data format converts to every other one. Values stay as they are: `01234` keeps its zero, and a word in a column of numbers stays a word.

```bash
morph data.csv xlsx
morph data.json yaml
morph database.sqlite xlsx            # one sheet per table
morph calendar.ics csv
morph invoice.pdf xlsx                # tables inside a PDF
morph jan.csv feb.csv mar.csv year.xlsx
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
The right-click entry opens the desktop window with that file loaded. You can also drop files and folders onto the window.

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
morph clip.mkv mp3                 # extract the sound
morph interview.mp3 txt            # transcribe (needs the speech extra)
morph talk.mp4 srt                 # subtitles, from the video or from speech
morph clip.mp4 gif --help          # the options of any conversion
```

### 🌐 Web & Remote Files
Fetch data directly from the internet and transform it locally in one step. `morph` includes `yt-dlp`, so a YouTube link works like a file.

```bash
# A YouTube video, named after its title
morph "https://youtube.com/watch?v=..." mp4
morph "https://youtube.com/watch?v=..." mp4 --max-height 720

# Only its sound, its subtitles, or 5 seconds of it as a GIF
morph "https://youtube.com/watch?v=..." mp3
morph "https://youtube.com/watch?v=..." srt
morph "https://youtube.com/watch?v=..." gif --start 00:01:10 --duration 5

# Scrape an article into clean Markdown (via trafilatura)
morph https://en.wikipedia.org/wiki/Graph_theory graph_theory.md

# Download a remote CSV and style it as an Excel workbook natively
morph https://raw.githubusercontent.com/owid/covid-19-data/master/public/data/latest/owid-covid-latest.csv covid.xlsx --table-style TableStyleMedium2

# Scrape a JavaScript-heavy page (requires morphconv[web])
morph https://example.com/dynamic-article doc.pdf --js
```

Keep the quotes around the link: YouTube addresses contain characters that terminals treat specially. YouTube needs [Deno](https://deno.com) or [Node.js](https://nodejs.org) on your computer for its full range of formats, and FFmpeg to join picture and sound. Download only what you have the right to use.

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

A progress line shows what is being converted. Files that fail are listed with the reason at the end, and the rest carry on.

---

## 🗂️ Supported Formats

> - **Interactive visual map:** open [docs/formats-map.html](docs/formats-map.html) in any browser to explore routes, SVG hub graphs, the From × To heatmap matrix, alternate backends/intents, and copyable commands.
> - **Full Markdown table:** see [FORMATS.md](FORMATS.md) (**164 formats, 2,491 direct conversions**, plus everything reachable in several steps).

```mermaid
flowchart LR
    URL["Web / Media URLs"] -->|"trafilatura / markdownify / crawl4ai"| DOC["Documents (md, html, docx, odt, rtf, latex, rst, ...)"]
    URL -->|"yt-dlp"| MEDIA["Audio & Video (mp3, wav, flac, mp4, mkv, ...)"]
    OFFICE["Office files (doc, xls, ppt)"] -->|"Microsoft Office / LibreOffice"| DOC
    OFFICE -->|"built in"| DATA["Data (csv, xlsx, json, yaml, toml, parquet, sqlite, xml, ...)"]
    EBOOK["Ebooks (epub, mobi, azw3)"] <-->|"Calibre / Pandoc"| DOC
    NB["Notebooks (ipynb)"] -->|"nbconvert"| DOC
    DOC <-->|"PyMuPDF / pdfplumber / pdf2docx / WeasyPrint"| PDF["PDF"]
    DOC <-->|"CSV/HTML/JSON tables"| DATA
    MEDIA -->|"ffmpeg"| SUB["Subtitles (srt, vtt, ass, ssa, sub, sami)"]
    MEDIA -->|"ffmpeg 2-pass palette"| IMG["Images (png, jpg, webp, gif, heic, avif, ico, ...)"]
    RAW["Camera RAW (cr2, nef, arw, dng, ...)"] -->|"rawpy / LibRaw"| IMG
    MODEL["3D Models (blend, fbx, glb, gltf, obj, stl, ply)"] -->|"Blender / trimesh"| IMG
    MEDIA <-->|"faster-whisper / system voices"| TXT
    IMG -->|"vtracer / cairosvg"| SVG["SVG"]
    IMG -->|"Tesseract OCR (--intent ocr)"| TXT["Plain Text"]
    IMG -->|"pyzbar (--intent qr)"| TXT
    TXT -->|"qrcode (--intent qr)"| IMG
    PDF -->|"PyMuPDF / img2pdf"| IMG
    ARCH["Archives (zip, 7z, tar.*, rar*)"]
    FONT["Fonts (ttf, otf, woff, woff2)"]
```

| Domain | Formats | Done by |
|---|---|---|
| **Documents** | `docx`, `doc`, `pptx`, `ppt`, `odt`, `rtf`, `md`, `html`, `txt`, `latex`, `typst`, `rst`, `adoc`, `org`, `eml` and more | Microsoft Office / LibreOffice / `pandoc` / built in |
| **PDF** | to text, Word, Excel, PowerPoint, pictures; from nearly everything | `pymupdf` / `pdf2docx` / `weasyprint` |
| **Data** | `csv`, `tsv`, `xlsx`, `xls`, `ods`, `json`, `jsonl`, `yaml`, `toml`, `xml`, `ini`, `plist`, `parquet`, `feather`, `orc`, `sqlite`, `sql`, `ics`, `vcf` | built in (`pandas`) |
| **Images** | `png`, `jpg`, `webp`, `gif`, `heic`, `avif`, `tiff`, `ico`, `icns`, `bmp`, `psd`, `jp2`, `tga`, `svg` and more | `Pillow` / `cairosvg` / `vtracer` |
| **Camera RAW** | `cr2`, `cr3`, `nef`, `arw`, `dng`, `raf`, `orf`, `rw2` and more | `rawpy` |
| **Text in images** | pictures and scans → text, documents, tables; QR and barcodes | `tesseract` / `pyzbar` / `qrcode` |
| **Audio** | `mp3`, `wav`, `flac`, `ogg`, `aac`, `m4a`, `opus`, `wma`, `aiff`, `ac3` | `ffmpeg` |
| **Speech** | audio and video → text and subtitles; text → spoken audio | `faster-whisper` / system voices |
| **Video** | `mp4`, `mkv`, `mov`, `webm`, `avi`, `flv`, `wmv`, `mpeg`, `3gp`, `ogv` | `ffmpeg` |
| **Subtitles** | `srt`, `vtt`, `ass`, `ssa`, `sub`, `sami` | `pysubs2` |
| **Ebooks & comics** | `epub`, `fb2`, `mobi`, `azw3`, `cbz`, `cbr`* | `pandoc` / calibre |
| **Notebooks & code** | `ipynb`, `py` and source files | `nbconvert` / built in |
| **3D models** | `obj`, `stl`, `ply`, `glb`, `gltf`, `3mf`, `off`, `fbx`, `blend`, `usdz`; also as a picture | Blender / `trimesh` |
| **Fonts** | `ttf`, `otf`, `woff`, `woff2`; also a specimen picture | `fontTools` |
| **Archives** | `zip`, `7z`, `tar`, `tar.gz`, `tar.bz2`, `tar.xz`, `rar`* | built in / `py7zr` / `rarfile` |

What cannot be converted well: scans and photos are only as good as the text recognition, a PDF turned into Word is a reconstruction, and Kindle formats need calibre.

*\* Read only: creating RAR files requires proprietary tools.*

---

## 🛠️ Architecture & Under the Hood

The magic of `morph` lies in its modular graph architecture.

```text
morph/
├── cli.py, cli_convert.py   # The command line
├── session.py               # What the terminal app and the window share
├── tui.py, gui.py           # The terminal app and the desktop window
├── engine.py                # Plans a route, runs it safely, falls back to another
├── registry.py              # Finds the best route between two formats
├── formats.py               # Names, extensions, aliases, detection, suggestions
├── batch.py, combine.py     # Many files, and many files into one
├── history.py               # What was converted, and undo
├── deps.py, proc.py         # External tools: finding, installing, running
├── workers.py               # Libraries that can crash or hang run in their own process
└── converters/              # One file per kind of conversion, found automatically
```

To check conversions against your own files, put `test.<ext>` files in a folder and run `python scripts/audit_conversions.py <folder>`.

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
