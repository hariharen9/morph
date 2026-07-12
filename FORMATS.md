# 🦋 Morph — Comprehensive Conversion Directory

This document provides a deep-dive analysis of all supported formats in the Morph registry, categorized by family. It lists all **direct conversions** (backend tools, options, and dependency requirements) and the **transitive target reachability** enabled by Morph's BFS routing engine.

## 📦 Family: 3D_MODEL

**Formats covered:** `blend`, `fbx`, `glb`, `gltf`, `obj`, `png`, `stl`

### Direct Routes

| Source | Target | Backend | Lossy? | Dependency | Description |
|---|---|---|---|---|---|
| `blend` | `fbx` | bpy | ✓ No | *none* | blend → fbx (blender/bpy) |
| `blend` | `glb` | bpy | ✓ No | *none* | blend → glb (blender/bpy) |
| `blend` | `gltf` | bpy | ✓ No | *none* | blend → gltf (blender/bpy) |
| `blend` | `obj` | bpy | ✓ No | *none* | blend → obj (blender/bpy) |
| `blend` | `png` | bpy | ✓ No | *none* | blend → png (blender/bpy headless render) |
| `blend` | `stl` | bpy | ✓ No | *none* | blend → stl (blender/bpy) |
| `fbx` | `blend` | bpy | ✓ No | *none* | fbx → blend (blender/bpy) |
| `fbx` | `glb` | bpy | ✓ No | *none* | fbx → glb (blender/bpy) |
| `fbx` | `gltf` | bpy | ✓ No | *none* | fbx → gltf (blender/bpy) |
| `fbx` | `obj` | bpy | ✓ No | *none* | fbx → obj (blender/bpy) |
| `fbx` | `png` | bpy | ✓ No | *none* | fbx → png (blender/bpy headless render) |
| `fbx` | `stl` | bpy | ✓ No | *none* | fbx → stl (blender/bpy) |
| `glb` | `blend` | bpy | ✓ No | *none* | glb → blend (blender/bpy) |
| `glb` | `fbx` | bpy | ✓ No | *none* | glb → fbx (blender/bpy) |
| `glb` | `gltf` | bpy | ✓ No | *none* | glb → gltf (blender/bpy) |
| `glb` | `obj` | bpy | ✓ No | *none* | glb → obj (blender/bpy) |
| `glb` | `png` | bpy | ✓ No | *none* | glb → png (blender/bpy headless render) |
| `glb` | `stl` | bpy | ✓ No | *none* | glb → stl (blender/bpy) |
| `gltf` | `blend` | bpy | ✓ No | *none* | gltf → blend (blender/bpy) |
| `gltf` | `fbx` | bpy | ✓ No | *none* | gltf → fbx (blender/bpy) |
| `gltf` | `glb` | bpy | ✓ No | *none* | gltf → glb (blender/bpy) |
| `gltf` | `obj` | bpy | ✓ No | *none* | gltf → obj (blender/bpy) |
| `gltf` | `png` | bpy | ✓ No | *none* | gltf → png (blender/bpy headless render) |
| `gltf` | `stl` | bpy | ✓ No | *none* | gltf → stl (blender/bpy) |
| `obj` | `blend` | bpy | ✓ No | *none* | obj → blend (blender/bpy) |
| `obj` | `fbx` | bpy | ✓ No | *none* | obj → fbx (blender/bpy) |
| `obj` | `glb` | bpy | ✓ No | *none* | obj → glb (blender/bpy) |
| `obj` | `gltf` | bpy | ✓ No | *none* | obj → gltf (blender/bpy) |
| `obj` | `png` | bpy | ✓ No | *none* | obj → png (blender/bpy headless render) |
| `obj` | `stl` | bpy | ✓ No | *none* | obj → stl (blender/bpy) |
| `stl` | `blend` | bpy | ✓ No | *none* | stl → blend (blender/bpy) |
| `stl` | `fbx` | bpy | ✓ No | *none* | stl → fbx (blender/bpy) |
| `stl` | `glb` | bpy | ✓ No | *none* | stl → glb (blender/bpy) |
| `stl` | `gltf` | bpy | ✓ No | *none* | stl → gltf (blender/bpy) |
| `stl` | `obj` | bpy | ✓ No | *none* | stl → obj (blender/bpy) |
| `stl` | `png` | bpy | ✓ No | *none* | stl → png (blender/bpy headless render) |

### Target Reachability (Transitive & Direct)

- **`blend`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `fbx`, `feather`, `gif`, `glb`, `gltf`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `obj`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `stl`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`fbx`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `blend`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `glb`, `gltf`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `obj`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `stl`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`glb`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `blend`, `bmp`, `csv`, `docx`, `epub`, `fbx`, `feather`, `gif`, `gltf`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `obj`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `stl`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`gltf`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `blend`, `bmp`, `csv`, `docx`, `epub`, `fbx`, `feather`, `gif`, `glb`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `obj`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `stl`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`obj`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `blend`, `bmp`, `csv`, `docx`, `epub`, `fbx`, `feather`, `gif`, `glb`, `gltf`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `stl`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`png`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`stl`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `blend`, `bmp`, `csv`, `docx`, `epub`, `fbx`, `feather`, `gif`, `glb`, `gltf`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `obj`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`

---

## 📦 Family: ARCHIVE

**Formats covered:** `7z`, `rar`, `tar`, `tar.bz2`, `tar.gz`, `tar.xz`, `zip`

### Direct Routes

| Source | Target | Backend | Lossy? | Dependency | Description |
|---|---|---|---|---|---|
| `7z` | `tar` | py7zr+stdlib | ✓ No | *none* | 7z -> tar |
| `7z` | `tar.bz2` | py7zr+stdlib | ✓ No | *none* | 7z -> tar.bz2 |
| `7z` | `tar.gz` | py7zr+stdlib | ✓ No | *none* | 7z -> tar.gz |
| `7z` | `tar.xz` | py7zr+stdlib | ✓ No | *none* | 7z -> tar.xz |
| `7z` | `zip` | py7zr+stdlib | ✓ No | *none* | 7z -> zip |
| `rar` | `7z` | rarfile+py7zr | ✓ No | *none* | rar -> 7z |
| `rar` | `tar` | rarfile+stdlib | ✓ No | *none* | rar -> tar |
| `rar` | `tar.bz2` | rarfile+stdlib | ✓ No | *none* | rar -> tar.bz2 |
| `rar` | `tar.gz` | rarfile+stdlib | ✓ No | *none* | rar -> tar.gz |
| `rar` | `tar.xz` | rarfile+stdlib | ✓ No | *none* | rar -> tar.xz |
| `rar` | `zip` | rarfile+stdlib | ✓ No | *none* | rar -> zip |
| `tar` | `7z` | stdlib+py7zr | ✓ No | *none* | tar -> 7z |
| `tar` | `tar.bz2` | stdlib | ✓ No | *none* | tar -> tar.bz2 |
| `tar` | `tar.gz` | stdlib | ✓ No | *none* | tar -> tar.gz |
| `tar` | `tar.xz` | stdlib | ✓ No | *none* | tar -> tar.xz |
| `tar` | `zip` | stdlib | ✓ No | *none* | tar -> zip |
| `tar.bz2` | `7z` | stdlib+py7zr | ✓ No | *none* | tar.bz2 -> 7z |
| `tar.bz2` | `tar` | stdlib | ✓ No | *none* | tar.bz2 -> tar |
| `tar.bz2` | `tar.gz` | stdlib | ✓ No | *none* | tar.bz2 -> tar.gz |
| `tar.bz2` | `tar.xz` | stdlib | ✓ No | *none* | tar.bz2 -> tar.xz |
| `tar.bz2` | `zip` | stdlib | ✓ No | *none* | tar.bz2 -> zip |
| `tar.gz` | `7z` | stdlib+py7zr | ✓ No | *none* | tar.gz -> 7z |
| `tar.gz` | `tar` | stdlib | ✓ No | *none* | tar.gz -> tar |
| `tar.gz` | `tar.bz2` | stdlib | ✓ No | *none* | tar.gz -> tar.bz2 |
| `tar.gz` | `tar.xz` | stdlib | ✓ No | *none* | tar.gz -> tar.xz |
| `tar.gz` | `zip` | stdlib | ✓ No | *none* | tar.gz -> zip |
| `tar.xz` | `7z` | stdlib+py7zr | ✓ No | *none* | tar.xz -> 7z |
| `tar.xz` | `tar` | stdlib | ✓ No | *none* | tar.xz -> tar |
| `tar.xz` | `tar.bz2` | stdlib | ✓ No | *none* | tar.xz -> tar.bz2 |
| `tar.xz` | `tar.gz` | stdlib | ✓ No | *none* | tar.xz -> tar.gz |
| `tar.xz` | `zip` | stdlib | ✓ No | *none* | tar.xz -> zip |
| `zip` | `7z` | stdlib+py7zr | ✓ No | *none* | zip -> 7z |
| `zip` | `tar` | stdlib | ✓ No | *none* | zip -> tar |
| `zip` | `tar.bz2` | stdlib | ✓ No | *none* | zip -> tar.bz2 |
| `zip` | `tar.gz` | stdlib | ✓ No | *none* | zip -> tar.gz |
| `zip` | `tar.xz` | stdlib | ✓ No | *none* | zip -> tar.xz |

### Target Reachability (Transitive & Direct)

- **`7z`** can convert to: `tar`, `tar.bz2`, `tar.gz`, `tar.xz`, `zip`
- **`rar`** can convert to: `7z`, `tar`, `tar.bz2`, `tar.gz`, `tar.xz`, `zip`
- **`tar`** can convert to: `7z`, `tar.bz2`, `tar.gz`, `tar.xz`, `zip`
- **`tar.bz2`** can convert to: `7z`, `tar`, `tar.gz`, `tar.xz`, `zip`
- **`tar.gz`** can convert to: `7z`, `tar`, `tar.bz2`, `tar.xz`, `zip`
- **`tar.xz`** can convert to: `7z`, `tar`, `tar.bz2`, `tar.gz`, `zip`
- **`zip`** can convert to: `7z`, `tar`, `tar.bz2`, `tar.gz`, `tar.xz`

---

## 📦 Family: AUDIO

**Formats covered:** `aac`, `flac`, `m4a`, `mp3`, `ogg`, `opus`, `wav`, `wma`

### Direct Routes

| Source | Target | Backend | Lossy? | Dependency | Description |
|---|---|---|---|---|---|
| `aac` | `flac` | ffmpeg | ✓ No | `ffmpeg` | aac → flac (ffmpeg) |
| `aac` | `m4a` | ffmpeg | ⚠️ Yes | `ffmpeg` | aac → m4a (ffmpeg) |
| `aac` | `mp3` | ffmpeg | ⚠️ Yes | `ffmpeg` | aac → mp3 (ffmpeg) |
| `aac` | `ogg` | ffmpeg | ⚠️ Yes | `ffmpeg` | aac → ogg (ffmpeg) |
| `aac` | `opus` | ffmpeg | ✓ No | `ffmpeg` | aac → opus (ffmpeg) |
| `aac` | `wav` | ffmpeg | ✓ No | `ffmpeg` | aac → wav (ffmpeg) |
| `aac` | `wma` | ffmpeg | ✓ No | `ffmpeg` | aac → wma (ffmpeg) |
| `flac` | `aac` | ffmpeg | ⚠️ Yes | `ffmpeg` | flac → aac (ffmpeg) |
| `flac` | `m4a` | ffmpeg | ⚠️ Yes | `ffmpeg` | flac → m4a (ffmpeg) |
| `flac` | `mp3` | ffmpeg | ⚠️ Yes | `ffmpeg` | flac → mp3 (ffmpeg) |
| `flac` | `ogg` | ffmpeg | ⚠️ Yes | `ffmpeg` | flac → ogg (ffmpeg) |
| `flac` | `opus` | ffmpeg | ✓ No | `ffmpeg` | flac → opus (ffmpeg) |
| `flac` | `wav` | ffmpeg | ✓ No | `ffmpeg` | flac → wav (ffmpeg) |
| `flac` | `wma` | ffmpeg | ✓ No | `ffmpeg` | flac → wma (ffmpeg) |
| `m4a` | `aac` | ffmpeg | ⚠️ Yes | `ffmpeg` | m4a → aac (ffmpeg) |
| `m4a` | `flac` | ffmpeg | ✓ No | `ffmpeg` | m4a → flac (ffmpeg) |
| `m4a` | `mp3` | ffmpeg | ⚠️ Yes | `ffmpeg` | m4a → mp3 (ffmpeg) |
| `m4a` | `ogg` | ffmpeg | ⚠️ Yes | `ffmpeg` | m4a → ogg (ffmpeg) |
| `m4a` | `opus` | ffmpeg | ✓ No | `ffmpeg` | m4a → opus (ffmpeg) |
| `m4a` | `wav` | ffmpeg | ✓ No | `ffmpeg` | m4a → wav (ffmpeg) |
| `m4a` | `wma` | ffmpeg | ✓ No | `ffmpeg` | m4a → wma (ffmpeg) |
| `mp3` | `aac` | ffmpeg | ⚠️ Yes | `ffmpeg` | mp3 → aac (ffmpeg) |
| `mp3` | `flac` | ffmpeg | ✓ No | `ffmpeg` | mp3 → flac (ffmpeg) |
| `mp3` | `m4a` | ffmpeg | ⚠️ Yes | `ffmpeg` | mp3 → m4a (ffmpeg) |
| `mp3` | `ogg` | ffmpeg | ⚠️ Yes | `ffmpeg` | mp3 → ogg (ffmpeg) |
| `mp3` | `opus` | ffmpeg | ✓ No | `ffmpeg` | mp3 → opus (ffmpeg) |
| `mp3` | `wav` | ffmpeg | ✓ No | `ffmpeg` | mp3 → wav (ffmpeg) |
| `mp3` | `wma` | ffmpeg | ✓ No | `ffmpeg` | mp3 → wma (ffmpeg) |
| `ogg` | `aac` | ffmpeg | ⚠️ Yes | `ffmpeg` | ogg → aac (ffmpeg) |
| `ogg` | `flac` | ffmpeg | ✓ No | `ffmpeg` | ogg → flac (ffmpeg) |
| `ogg` | `m4a` | ffmpeg | ⚠️ Yes | `ffmpeg` | ogg → m4a (ffmpeg) |
| `ogg` | `mp3` | ffmpeg | ⚠️ Yes | `ffmpeg` | ogg → mp3 (ffmpeg) |
| `ogg` | `opus` | ffmpeg | ✓ No | `ffmpeg` | ogg → opus (ffmpeg) |
| `ogg` | `wav` | ffmpeg | ✓ No | `ffmpeg` | ogg → wav (ffmpeg) |
| `ogg` | `wma` | ffmpeg | ✓ No | `ffmpeg` | ogg → wma (ffmpeg) |
| `opus` | `aac` | ffmpeg | ⚠️ Yes | `ffmpeg` | opus → aac (ffmpeg) |
| `opus` | `flac` | ffmpeg | ✓ No | `ffmpeg` | opus → flac (ffmpeg) |
| `opus` | `m4a` | ffmpeg | ⚠️ Yes | `ffmpeg` | opus → m4a (ffmpeg) |
| `opus` | `mp3` | ffmpeg | ⚠️ Yes | `ffmpeg` | opus → mp3 (ffmpeg) |
| `opus` | `ogg` | ffmpeg | ⚠️ Yes | `ffmpeg` | opus → ogg (ffmpeg) |
| `opus` | `wav` | ffmpeg | ✓ No | `ffmpeg` | opus → wav (ffmpeg) |
| `opus` | `wma` | ffmpeg | ✓ No | `ffmpeg` | opus → wma (ffmpeg) |
| `wav` | `aac` | ffmpeg | ⚠️ Yes | `ffmpeg` | wav → aac (ffmpeg) |
| `wav` | `flac` | ffmpeg | ✓ No | `ffmpeg` | wav → flac (ffmpeg) |
| `wav` | `m4a` | ffmpeg | ⚠️ Yes | `ffmpeg` | wav → m4a (ffmpeg) |
| `wav` | `mp3` | ffmpeg | ⚠️ Yes | `ffmpeg` | wav → mp3 (ffmpeg) |
| `wav` | `ogg` | ffmpeg | ⚠️ Yes | `ffmpeg` | wav → ogg (ffmpeg) |
| `wav` | `opus` | ffmpeg | ✓ No | `ffmpeg` | wav → opus (ffmpeg) |
| `wav` | `wma` | ffmpeg | ✓ No | `ffmpeg` | wav → wma (ffmpeg) |
| `wma` | `aac` | ffmpeg | ⚠️ Yes | `ffmpeg` | wma → aac (ffmpeg) |
| `wma` | `flac` | ffmpeg | ✓ No | `ffmpeg` | wma → flac (ffmpeg) |
| `wma` | `m4a` | ffmpeg | ⚠️ Yes | `ffmpeg` | wma → m4a (ffmpeg) |
| `wma` | `mp3` | ffmpeg | ⚠️ Yes | `ffmpeg` | wma → mp3 (ffmpeg) |
| `wma` | `ogg` | ffmpeg | ⚠️ Yes | `ffmpeg` | wma → ogg (ffmpeg) |
| `wma` | `opus` | ffmpeg | ✓ No | `ffmpeg` | wma → opus (ffmpeg) |
| `wma` | `wav` | ffmpeg | ✓ No | `ffmpeg` | wma → wav (ffmpeg) |

### Target Reachability (Transitive & Direct)

- **`aac`** can convert to: `flac`, `m4a`, `mp3`, `ogg`, `opus`, `wav`, `wma`
- **`flac`** can convert to: `aac`, `m4a`, `mp3`, `ogg`, `opus`, `wav`, `wma`
- **`m4a`** can convert to: `aac`, `flac`, `mp3`, `ogg`, `opus`, `wav`, `wma`
- **`mp3`** can convert to: `aac`, `flac`, `m4a`, `ogg`, `opus`, `wav`, `wma`
- **`ogg`** can convert to: `aac`, `flac`, `m4a`, `mp3`, `opus`, `wav`, `wma`
- **`opus`** can convert to: `aac`, `flac`, `m4a`, `mp3`, `ogg`, `wav`, `wma`
- **`wav`** can convert to: `aac`, `flac`, `m4a`, `mp3`, `ogg`, `opus`, `wma`
- **`wma`** can convert to: `aac`, `flac`, `m4a`, `mp3`, `ogg`, `opus`, `wav`

---

## 📦 Family: DATA

**Formats covered:** `csv`, `feather`, `html`, `json`, `ods`, `parquet`, `sqlite`, `toml`, `xlsx`, `xml`, `yaml`

### Direct Routes

| Source | Target | Backend | Lossy? | Dependency | Description |
|---|---|---|---|---|---|
| `csv` | `feather` | native | ✓ No | *none* | csv → feather |
| `csv` | `html` | native | ✓ No | *none* | csv → html (table) |
| `csv` | `json` | native | ✓ No | *none* | csv → json (records) |
| `csv` | `ods` | native | ✓ No | *none* | csv → ods |
| `csv` | `parquet` | native | ✓ No | *none* | csv → parquet |
| `csv` | `sqlite` | native | ✓ No | *none* | csv → sqlite |
| `csv` | `xlsx` | native | ✓ No | *none* | csv → xlsx (styled workbook) |
| `csv` | `xml` | native | ✓ No | *none* | csv → xml |
| `feather` | `csv` | native | ✓ No | *none* | feather → csv |
| `html` | `csv` | native | ✓ No | *none* | html (first table) → csv |
| `json` | `csv` | native | ⚠️ Yes | *none* | json (list of records) → csv |
| `json` | `toml` | tomlkit | ✓ No | *none* | json -> toml |
| `json` | `yaml` | native | ✓ No | *none* | json → yaml |
| `ods` | `csv` | native | ✓ No | *none* | ods → csv |
| `parquet` | `csv` | native | ✓ No | *none* | parquet → csv |
| `sqlite` | `csv` | native | ✓ No | *none* | sqlite → csv |
| `toml` | `json` | tomlkit | ✓ No | *none* | toml -> json |
| `toml` | `yaml` | tomlkit | ✓ No | *none* | toml -> yaml |
| `xlsx` | `csv` | native | ⚠️ Yes | *none* | xlsx → csv |
| `xml` | `csv` | native | ✓ No | *none* | xml → csv |
| `yaml` | `json` | native | ✓ No | *none* | yaml → json |
| `yaml` | `toml` | tomlkit | ✓ No | *none* | yaml -> toml |

### Target Reachability (Transitive & Direct)

- **`csv`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`feather`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`html`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`json`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`ods`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`parquet`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`sqlite`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`toml`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`xlsx`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xml`, `yaml`
- **`xml`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `yaml`
- **`yaml`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`

---

## 📦 Family: DOCUMENT

**Formats covered:** `adoc`, `asciidoc`, `csv`, `doc`, `docx`, `epub`, `html`, `ipynb`, `jpg`, `json`, `latex`, `man`, `md`, `odp`, `ods`, `odt`, `opml`, `org`, `pdf`, `png`, `ppt`, `pptx`, `py`, `rst`, `rtf`, `slides`, `svg`, `txt`, `xls`, `xlsx`

### Direct Routes

| Source | Target | Backend | Lossy? | Dependency | Description |
|---|---|---|---|---|---|
| `adoc` | `docx` | pandoc | ✓ No | `pandoc` | adoc → docx (pandoc) |
| `adoc` | `epub` | pandoc | ✓ No | `pandoc` | adoc → epub (pandoc) |
| `adoc` | `html` | pandoc | ✓ No | `pandoc` | adoc → html (pandoc) |
| `adoc` | `ipynb` | pandoc | ✓ No | `pandoc` | adoc → ipynb (pandoc) |
| `adoc` | `latex` | pandoc | ✓ No | `pandoc` | adoc → latex (pandoc) |
| `adoc` | `man` | pandoc | ✓ No | `pandoc` | adoc → man (pandoc) |
| `adoc` | `md` | pandoc | ✓ No | `pandoc` | adoc → md (pandoc) |
| `adoc` | `odt` | pandoc | ✓ No | `pandoc` | adoc → odt (pandoc) |
| `adoc` | `opml` | pandoc | ✓ No | `pandoc` | adoc → opml (pandoc) |
| `adoc` | `org` | pandoc | ✓ No | `pandoc` | adoc → org (pandoc) |
| `adoc` | `pdf` | pandoc | ⚠️ Yes | `pandoc` | adoc → pdf (pandoc) |
| `adoc` | `pptx` | pandoc | ✓ No | `pandoc` | adoc → pptx (pandoc) |
| `adoc` | `rst` | pandoc | ✓ No | `pandoc` | adoc → rst (pandoc) |
| `adoc` | `rtf` | pandoc | ✓ No | `pandoc` | adoc → rtf (pandoc) |
| `adoc` | `txt` | pandoc | ⚠️ Yes | `pandoc` | adoc → txt (pandoc) |
| `doc` | `docx` | soffice | ✓ No | `soffice` | doc → docx (modern Word document, via LibreOffice headless) |
| `doc` | `html` | soffice | ✓ No | `soffice` | doc → html (HTML, via LibreOffice headless) |
| `doc` | `odt` | soffice | ✓ No | `soffice` | doc → odt (ODF text document, via LibreOffice headless) |
| `doc` | `pdf` | soffice | ⚠️ Yes | `soffice` | doc → pdf (PDF (via LibreOffice), via LibreOffice headless) |
| `doc` | `txt` | soffice | ⚠️ Yes | `soffice` | doc → txt (plain text, via LibreOffice headless) |
| `docx` | `adoc` | pandoc | ✓ No | `pandoc` | docx → adoc (pandoc) |
| `docx` | `epub` | pandoc | ✓ No | `pandoc` | docx → epub (pandoc) |
| `docx` | `html` | pandoc | ✓ No | `pandoc` | docx → html (pandoc) |
| `docx` | `ipynb` | pandoc | ✓ No | `pandoc` | docx → ipynb (pandoc) |
| `docx` | `latex` | pandoc | ✓ No | `pandoc` | docx → latex (pandoc) |
| `docx` | `man` | pandoc | ✓ No | `pandoc` | docx → man (pandoc) |
| `docx` | `md` | pandoc | ✓ No | `pandoc` | docx → md (pandoc) |
| `docx` | `odt` | pandoc | ✓ No | `pandoc` | docx → odt (pandoc) |
| `docx` | `opml` | pandoc | ✓ No | `pandoc` | docx → opml (pandoc) |
| `docx` | `org` | pandoc | ✓ No | `pandoc` | docx → org (pandoc) |
| `docx` | `pdf` | pandoc | ⚠️ Yes | `pandoc` | docx → pdf (pandoc) |
| `docx` | `pptx` | pandoc | ✓ No | `pandoc` | docx → pptx (pandoc) |
| `docx` | `rst` | pandoc | ✓ No | `pandoc` | docx → rst (pandoc) |
| `docx` | `rtf` | pandoc | ✓ No | `pandoc` | docx → rtf (pandoc) |
| `docx` | `txt` | pandoc | ⚠️ Yes | `pandoc` | docx → txt (pandoc) |
| `epub` | `adoc` | pandoc | ✓ No | `pandoc` | epub → adoc (pandoc) |
| `epub` | `docx` | pandoc | ✓ No | `pandoc` | epub → docx (pandoc) |
| `epub` | `html` | pandoc | ✓ No | `pandoc` | epub → html (pandoc) |
| `epub` | `ipynb` | pandoc | ✓ No | `pandoc` | epub → ipynb (pandoc) |
| `epub` | `latex` | pandoc | ✓ No | `pandoc` | epub → latex (pandoc) |
| `epub` | `man` | pandoc | ✓ No | `pandoc` | epub → man (pandoc) |
| `epub` | `md` | pandoc | ✓ No | `pandoc` | epub → md (pandoc) |
| `epub` | `odt` | pandoc | ✓ No | `pandoc` | epub → odt (pandoc) |
| `epub` | `opml` | pandoc | ✓ No | `pandoc` | epub → opml (pandoc) |
| `epub` | `org` | pandoc | ✓ No | `pandoc` | epub → org (pandoc) |
| `epub` | `pdf` | pandoc | ⚠️ Yes | `pandoc` | epub → pdf (pandoc) |
| `epub` | `pptx` | pandoc | ✓ No | `pandoc` | epub → pptx (pandoc) |
| `epub` | `rst` | pandoc | ✓ No | `pandoc` | epub → rst (pandoc) |
| `epub` | `rtf` | pandoc | ✓ No | `pandoc` | epub → rtf (pandoc) |
| `epub` | `txt` | pandoc | ⚠️ Yes | `pandoc` | epub → txt (pandoc) |
| `html` | `adoc` | pandoc | ✓ No | `pandoc` | html → adoc (pandoc) |
| `html` | `docx` | pandoc | ✓ No | `pandoc` | html → docx (pandoc) |
| `html` | `epub` | pandoc | ✓ No | `pandoc` | html → epub (pandoc) |
| `html` | `ipynb` | pandoc | ✓ No | `pandoc` | html → ipynb (pandoc) |
| `html` | `latex` | pandoc | ✓ No | `pandoc` | html → latex (pandoc) |
| `html` | `man` | pandoc | ✓ No | `pandoc` | html → man (pandoc) |
| `html` | `md` | markdownify | ✓ No | *none* | html -> md (structure-preserving, markdownify) |
| `html` | `odt` | pandoc | ✓ No | `pandoc` | html → odt (pandoc) |
| `html` | `opml` | pandoc | ✓ No | `pandoc` | html → opml (pandoc) |
| `html` | `org` | pandoc | ✓ No | `pandoc` | html → org (pandoc) |
| `html` | `pdf` | weasyprint | ✓ No | `gtk3` | html -> pdf (CSS-faithful rendering via WeasyPrint) |
| `html` | `pptx` | pandoc | ✓ No | `pandoc` | html → pptx (pandoc) |
| `html` | `rst` | pandoc | ✓ No | `pandoc` | html → rst (pandoc) |
| `html` | `rtf` | pandoc | ✓ No | `pandoc` | html → rtf (pandoc) |
| `html` | `txt` | pandoc | ⚠️ Yes | `pandoc` | html → txt (pandoc) |
| `ipynb` | `adoc` | pandoc | ✓ No | `pandoc` | ipynb → adoc (pandoc) |
| `ipynb` | `asciidoc` | nbconvert | ⚠️ Yes | `jupyter` | ipynb -> asciidoc (nbconvert, with cell outputs) |
| `ipynb` | `docx` | pandoc | ✓ No | `pandoc` | ipynb → docx (pandoc) |
| `ipynb` | `epub` | pandoc | ✓ No | `pandoc` | ipynb → epub (pandoc) |
| `ipynb` | `html` | nbconvert | ✓ No | `jupyter` | ipynb -> html (nbconvert, with cell outputs) |
| `ipynb` | `latex` | nbconvert | ✓ No | `jupyter` | ipynb -> latex (nbconvert, with cell outputs) |
| `ipynb` | `man` | pandoc | ✓ No | `pandoc` | ipynb → man (pandoc) |
| `ipynb` | `md` | nbconvert | ⚠️ Yes | `jupyter` | ipynb -> md (nbconvert, with cell outputs) |
| `ipynb` | `odt` | pandoc | ✓ No | `pandoc` | ipynb → odt (pandoc) |
| `ipynb` | `opml` | pandoc | ✓ No | `pandoc` | ipynb → opml (pandoc) |
| `ipynb` | `org` | pandoc | ✓ No | `pandoc` | ipynb → org (pandoc) |
| `ipynb` | `pdf` | nbconvert | ⚠️ Yes | `jupyter` | ipynb -> pdf (nbconvert, with cell outputs) |
| `ipynb` | `pptx` | pandoc | ✓ No | `pandoc` | ipynb → pptx (pandoc) |
| `ipynb` | `py` | nbconvert | ⚠️ Yes | `jupyter` | ipynb -> py (nbconvert, with cell outputs) |
| `ipynb` | `rst` | nbconvert | ⚠️ Yes | `jupyter` | ipynb -> rst (nbconvert, with cell outputs) |
| `ipynb` | `rtf` | pandoc | ✓ No | `pandoc` | ipynb → rtf (pandoc) |
| `ipynb` | `slides` | nbconvert | ⚠️ Yes | `jupyter` | ipynb -> slides (nbconvert, with cell outputs) |
| `ipynb` | `txt` | pandoc | ⚠️ Yes | `pandoc` | ipynb → txt (pandoc) |
| `latex` | `adoc` | pandoc | ✓ No | `pandoc` | latex → adoc (pandoc) |
| `latex` | `docx` | pandoc | ✓ No | `pandoc` | latex → docx (pandoc) |
| `latex` | `epub` | pandoc | ✓ No | `pandoc` | latex → epub (pandoc) |
| `latex` | `html` | pandoc | ✓ No | `pandoc` | latex → html (pandoc) |
| `latex` | `ipynb` | pandoc | ✓ No | `pandoc` | latex → ipynb (pandoc) |
| `latex` | `man` | pandoc | ✓ No | `pandoc` | latex → man (pandoc) |
| `latex` | `md` | pandoc | ✓ No | `pandoc` | latex → md (pandoc) |
| `latex` | `odt` | pandoc | ✓ No | `pandoc` | latex → odt (pandoc) |
| `latex` | `opml` | pandoc | ✓ No | `pandoc` | latex → opml (pandoc) |
| `latex` | `org` | pandoc | ✓ No | `pandoc` | latex → org (pandoc) |
| `latex` | `pdf` | pandoc | ⚠️ Yes | `pandoc` | latex → pdf (pandoc) |
| `latex` | `pptx` | pandoc | ✓ No | `pandoc` | latex → pptx (pandoc) |
| `latex` | `rst` | pandoc | ✓ No | `pandoc` | latex → rst (pandoc) |
| `latex` | `rtf` | pandoc | ✓ No | `pandoc` | latex → rtf (pandoc) |
| `latex` | `txt` | pandoc | ⚠️ Yes | `pandoc` | latex → txt (pandoc) |
| `man` | `adoc` | pandoc | ✓ No | `pandoc` | man → adoc (pandoc) |
| `man` | `docx` | pandoc | ✓ No | `pandoc` | man → docx (pandoc) |
| `man` | `epub` | pandoc | ✓ No | `pandoc` | man → epub (pandoc) |
| `man` | `html` | pandoc | ✓ No | `pandoc` | man → html (pandoc) |
| `man` | `ipynb` | pandoc | ✓ No | `pandoc` | man → ipynb (pandoc) |
| `man` | `latex` | pandoc | ✓ No | `pandoc` | man → latex (pandoc) |
| `man` | `md` | pandoc | ✓ No | `pandoc` | man → md (pandoc) |
| `man` | `odt` | pandoc | ✓ No | `pandoc` | man → odt (pandoc) |
| `man` | `opml` | pandoc | ✓ No | `pandoc` | man → opml (pandoc) |
| `man` | `org` | pandoc | ✓ No | `pandoc` | man → org (pandoc) |
| `man` | `pdf` | pandoc | ⚠️ Yes | `pandoc` | man → pdf (pandoc) |
| `man` | `pptx` | pandoc | ✓ No | `pandoc` | man → pptx (pandoc) |
| `man` | `rst` | pandoc | ✓ No | `pandoc` | man → rst (pandoc) |
| `man` | `rtf` | pandoc | ✓ No | `pandoc` | man → rtf (pandoc) |
| `man` | `txt` | pandoc | ⚠️ Yes | `pandoc` | man → txt (pandoc) |
| `md` | `adoc` | pandoc | ✓ No | `pandoc` | md → adoc (pandoc) |
| `md` | `docx` | pandoc | ✓ No | `pandoc` | md → docx (pandoc) |
| `md` | `epub` | pandoc | ✓ No | `pandoc` | md → epub (pandoc) |
| `md` | `html` | pandoc | ✓ No | `pandoc` | md → html (pandoc) |
| `md` | `ipynb` | pandoc | ✓ No | `pandoc` | md → ipynb (pandoc) |
| `md` | `latex` | pandoc | ✓ No | `pandoc` | md → latex (pandoc) |
| `md` | `man` | pandoc | ✓ No | `pandoc` | md → man (pandoc) |
| `md` | `odt` | pandoc | ✓ No | `pandoc` | md → odt (pandoc) |
| `md` | `opml` | pandoc | ✓ No | `pandoc` | md → opml (pandoc) |
| `md` | `org` | pandoc | ✓ No | `pandoc` | md → org (pandoc) |
| `md` | `pdf` | pandoc | ⚠️ Yes | `pandoc` | md → pdf (pandoc) |
| `md` | `pptx` | pandoc | ✓ No | `pandoc` | md → pptx (pandoc) |
| `md` | `rst` | pandoc | ✓ No | `pandoc` | md → rst (pandoc) |
| `md` | `rtf` | pandoc | ✓ No | `pandoc` | md → rtf (pandoc) |
| `md` | `txt` | pandoc | ⚠️ Yes | `pandoc` | md → txt (pandoc) |
| `odt` | `adoc` | pandoc | ✓ No | `pandoc` | odt → adoc (pandoc) |
| `odt` | `docx` | pandoc | ✓ No | `pandoc` | odt → docx (pandoc) |
| `odt` | `epub` | pandoc | ✓ No | `pandoc` | odt → epub (pandoc) |
| `odt` | `html` | pandoc | ✓ No | `pandoc` | odt → html (pandoc) |
| `odt` | `ipynb` | pandoc | ✓ No | `pandoc` | odt → ipynb (pandoc) |
| `odt` | `latex` | pandoc | ✓ No | `pandoc` | odt → latex (pandoc) |
| `odt` | `man` | pandoc | ✓ No | `pandoc` | odt → man (pandoc) |
| `odt` | `md` | pandoc | ✓ No | `pandoc` | odt → md (pandoc) |
| `odt` | `opml` | pandoc | ✓ No | `pandoc` | odt → opml (pandoc) |
| `odt` | `org` | pandoc | ✓ No | `pandoc` | odt → org (pandoc) |
| `odt` | `pdf` | pandoc | ⚠️ Yes | `pandoc` | odt → pdf (pandoc) |
| `odt` | `pptx` | pandoc | ✓ No | `pandoc` | odt → pptx (pandoc) |
| `odt` | `rst` | pandoc | ✓ No | `pandoc` | odt → rst (pandoc) |
| `odt` | `rtf` | pandoc | ✓ No | `pandoc` | odt → rtf (pandoc) |
| `odt` | `txt` | pandoc | ⚠️ Yes | `pandoc` | odt → txt (pandoc) |
| `opml` | `adoc` | pandoc | ✓ No | `pandoc` | opml → adoc (pandoc) |
| `opml` | `docx` | pandoc | ✓ No | `pandoc` | opml → docx (pandoc) |
| `opml` | `epub` | pandoc | ✓ No | `pandoc` | opml → epub (pandoc) |
| `opml` | `html` | pandoc | ✓ No | `pandoc` | opml → html (pandoc) |
| `opml` | `ipynb` | pandoc | ✓ No | `pandoc` | opml → ipynb (pandoc) |
| `opml` | `latex` | pandoc | ✓ No | `pandoc` | opml → latex (pandoc) |
| `opml` | `man` | pandoc | ✓ No | `pandoc` | opml → man (pandoc) |
| `opml` | `md` | pandoc | ✓ No | `pandoc` | opml → md (pandoc) |
| `opml` | `odt` | pandoc | ✓ No | `pandoc` | opml → odt (pandoc) |
| `opml` | `org` | pandoc | ✓ No | `pandoc` | opml → org (pandoc) |
| `opml` | `pdf` | pandoc | ⚠️ Yes | `pandoc` | opml → pdf (pandoc) |
| `opml` | `pptx` | pandoc | ✓ No | `pandoc` | opml → pptx (pandoc) |
| `opml` | `rst` | pandoc | ✓ No | `pandoc` | opml → rst (pandoc) |
| `opml` | `rtf` | pandoc | ✓ No | `pandoc` | opml → rtf (pandoc) |
| `opml` | `txt` | pandoc | ⚠️ Yes | `pandoc` | opml → txt (pandoc) |
| `org` | `adoc` | pandoc | ✓ No | `pandoc` | org → adoc (pandoc) |
| `org` | `docx` | pandoc | ✓ No | `pandoc` | org → docx (pandoc) |
| `org` | `epub` | pandoc | ✓ No | `pandoc` | org → epub (pandoc) |
| `org` | `html` | pandoc | ✓ No | `pandoc` | org → html (pandoc) |
| `org` | `ipynb` | pandoc | ✓ No | `pandoc` | org → ipynb (pandoc) |
| `org` | `latex` | pandoc | ✓ No | `pandoc` | org → latex (pandoc) |
| `org` | `man` | pandoc | ✓ No | `pandoc` | org → man (pandoc) |
| `org` | `md` | pandoc | ✓ No | `pandoc` | org → md (pandoc) |
| `org` | `odt` | pandoc | ✓ No | `pandoc` | org → odt (pandoc) |
| `org` | `opml` | pandoc | ✓ No | `pandoc` | org → opml (pandoc) |
| `org` | `pdf` | pandoc | ⚠️ Yes | `pandoc` | org → pdf (pandoc) |
| `org` | `pptx` | pandoc | ✓ No | `pandoc` | org → pptx (pandoc) |
| `org` | `rst` | pandoc | ✓ No | `pandoc` | org → rst (pandoc) |
| `org` | `rtf` | pandoc | ✓ No | `pandoc` | org → rtf (pandoc) |
| `org` | `txt` | pandoc | ⚠️ Yes | `pandoc` | org → txt (pandoc) |
| `pdf` | `csv` | pdfplumber | ✓ No | *none* | pdf → csv (table extraction via pdfplumber) |
| `pdf` | `docx` | pdf2docx | ✓ No | *none* | pdf → docx (layout-preserving, via pdf2docx) |
| `pdf` | `html` | pymupdf | ✓ No | *none* | pdf → html (native layout export via pymupdf) |
| `pdf` | `jpg` | pymupdf | ⚠️ Yes | *none* | pdf → jpg (page render; multi-page output → zip of JPEGs) |
| `pdf` | `json` | pdfplumber | ✓ No | *none* | pdf → json (structured: page text + tables, via pdfplumber) |
| `pdf` | `md` | pymupdf | ⚠️ Yes | *none* | pdf → md (text extraction with heading/bold inference) |
| `pdf` | `png` | pymupdf | ✓ No | *none* | pdf → png (page render; multi-page output → zip of PNGs) |
| `pdf` | `txt` | pymupdf | ⚠️ Yes | *none* | pdf → txt (text extraction; OCR fallback for scanned PDFs) |
| `pdf` | `xlsx` | pdfplumber | ✓ No | *none* | pdf → xlsx (all tables, one sheet per table, via pdfplumber) |
| `ppt` | `odp` | soffice | ✓ No | `soffice` | ppt → odp (ODF presentation, via LibreOffice headless) |
| `ppt` | `pdf` | soffice | ⚠️ Yes | `soffice` | ppt → pdf (PDF (via LibreOffice), via LibreOffice headless) |
| `ppt` | `pptx` | soffice | ✓ No | `soffice` | ppt → pptx (modern PowerPoint file, via LibreOffice headless) |
| `pptx` | `adoc` | pandoc | ✓ No | `pandoc` | pptx → adoc (pandoc) |
| `pptx` | `docx` | pandoc | ✓ No | `pandoc` | pptx → docx (pandoc) |
| `pptx` | `epub` | pandoc | ✓ No | `pandoc` | pptx → epub (pandoc) |
| `pptx` | `html` | pandoc | ✓ No | `pandoc` | pptx → html (pandoc) |
| `pptx` | `ipynb` | pandoc | ✓ No | `pandoc` | pptx → ipynb (pandoc) |
| `pptx` | `latex` | pandoc | ✓ No | `pandoc` | pptx → latex (pandoc) |
| `pptx` | `man` | pandoc | ✓ No | `pandoc` | pptx → man (pandoc) |
| `pptx` | `md` | pandoc | ✓ No | `pandoc` | pptx → md (pandoc) |
| `pptx` | `odt` | pandoc | ✓ No | `pandoc` | pptx → odt (pandoc) |
| `pptx` | `opml` | pandoc | ✓ No | `pandoc` | pptx → opml (pandoc) |
| `pptx` | `org` | pandoc | ✓ No | `pandoc` | pptx → org (pandoc) |
| `pptx` | `pdf` | pandoc | ⚠️ Yes | `pandoc` | pptx → pdf (pandoc) |
| `pptx` | `rst` | pandoc | ✓ No | `pandoc` | pptx → rst (pandoc) |
| `pptx` | `rtf` | pandoc | ✓ No | `pandoc` | pptx → rtf (pandoc) |
| `pptx` | `txt` | pandoc | ⚠️ Yes | `pandoc` | pptx → txt (pandoc) |
| `rst` | `adoc` | pandoc | ✓ No | `pandoc` | rst → adoc (pandoc) |
| `rst` | `docx` | pandoc | ✓ No | `pandoc` | rst → docx (pandoc) |
| `rst` | `epub` | pandoc | ✓ No | `pandoc` | rst → epub (pandoc) |
| `rst` | `html` | pandoc | ✓ No | `pandoc` | rst → html (pandoc) |
| `rst` | `ipynb` | pandoc | ✓ No | `pandoc` | rst → ipynb (pandoc) |
| `rst` | `latex` | pandoc | ✓ No | `pandoc` | rst → latex (pandoc) |
| `rst` | `man` | pandoc | ✓ No | `pandoc` | rst → man (pandoc) |
| `rst` | `md` | pandoc | ✓ No | `pandoc` | rst → md (pandoc) |
| `rst` | `odt` | pandoc | ✓ No | `pandoc` | rst → odt (pandoc) |
| `rst` | `opml` | pandoc | ✓ No | `pandoc` | rst → opml (pandoc) |
| `rst` | `org` | pandoc | ✓ No | `pandoc` | rst → org (pandoc) |
| `rst` | `pdf` | pandoc | ⚠️ Yes | `pandoc` | rst → pdf (pandoc) |
| `rst` | `pptx` | pandoc | ✓ No | `pandoc` | rst → pptx (pandoc) |
| `rst` | `rtf` | pandoc | ✓ No | `pandoc` | rst → rtf (pandoc) |
| `rst` | `txt` | pandoc | ⚠️ Yes | `pandoc` | rst → txt (pandoc) |
| `rtf` | `adoc` | pandoc | ✓ No | `pandoc` | rtf → adoc (pandoc) |
| `rtf` | `docx` | pandoc | ✓ No | `pandoc` | rtf → docx (pandoc) |
| `rtf` | `epub` | pandoc | ✓ No | `pandoc` | rtf → epub (pandoc) |
| `rtf` | `html` | pandoc | ✓ No | `pandoc` | rtf → html (pandoc) |
| `rtf` | `ipynb` | pandoc | ✓ No | `pandoc` | rtf → ipynb (pandoc) |
| `rtf` | `latex` | pandoc | ✓ No | `pandoc` | rtf → latex (pandoc) |
| `rtf` | `man` | pandoc | ✓ No | `pandoc` | rtf → man (pandoc) |
| `rtf` | `md` | pandoc | ✓ No | `pandoc` | rtf → md (pandoc) |
| `rtf` | `odt` | pandoc | ✓ No | `pandoc` | rtf → odt (pandoc) |
| `rtf` | `opml` | pandoc | ✓ No | `pandoc` | rtf → opml (pandoc) |
| `rtf` | `org` | pandoc | ✓ No | `pandoc` | rtf → org (pandoc) |
| `rtf` | `pdf` | pandoc | ⚠️ Yes | `pandoc` | rtf → pdf (pandoc) |
| `rtf` | `pptx` | pandoc | ✓ No | `pandoc` | rtf → pptx (pandoc) |
| `rtf` | `rst` | pandoc | ✓ No | `pandoc` | rtf → rst (pandoc) |
| `rtf` | `txt` | pandoc | ⚠️ Yes | `pandoc` | rtf → txt (pandoc) |
| `svg` | `pdf` | cairosvg | ✓ No | *none* | svg → pdf (vector-preserving) |
| `txt` | `adoc` | pandoc | ✓ No | `pandoc` | txt → adoc (pandoc) |
| `txt` | `docx` | pandoc | ✓ No | `pandoc` | txt → docx (pandoc) |
| `txt` | `epub` | pandoc | ✓ No | `pandoc` | txt → epub (pandoc) |
| `txt` | `html` | pandoc | ✓ No | `pandoc` | txt → html (pandoc) |
| `txt` | `ipynb` | pandoc | ✓ No | `pandoc` | txt → ipynb (pandoc) |
| `txt` | `latex` | pandoc | ✓ No | `pandoc` | txt → latex (pandoc) |
| `txt` | `man` | pandoc | ✓ No | `pandoc` | txt → man (pandoc) |
| `txt` | `md` | pandoc | ✓ No | `pandoc` | txt → md (pandoc) |
| `txt` | `odt` | pandoc | ✓ No | `pandoc` | txt → odt (pandoc) |
| `txt` | `opml` | pandoc | ✓ No | `pandoc` | txt → opml (pandoc) |
| `txt` | `org` | pandoc | ✓ No | `pandoc` | txt → org (pandoc) |
| `txt` | `pdf` | pandoc | ⚠️ Yes | `pandoc` | txt → pdf (pandoc) |
| `txt` | `pptx` | pandoc | ✓ No | `pandoc` | txt → pptx (pandoc) |
| `txt` | `rst` | pandoc | ✓ No | `pandoc` | txt → rst (pandoc) |
| `txt` | `rtf` | pandoc | ✓ No | `pandoc` | txt → rtf (pandoc) |
| `xls` | `csv` | soffice | ⚠️ Yes | `soffice` | xls → csv (CSV (first sheet), via LibreOffice headless) |
| `xls` | `ods` | soffice | ✓ No | `soffice` | xls → ods (ODF spreadsheet, via LibreOffice headless) |
| `xls` | `pdf` | soffice | ⚠️ Yes | `soffice` | xls → pdf (PDF (via LibreOffice), via LibreOffice headless) |
| `xls` | `xlsx` | soffice | ✓ No | `soffice` | xls → xlsx (modern Excel workbook, via LibreOffice headless) |

### Target Reachability (Transitive & Direct)

- **`adoc`** can convert to: `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`asciidoc`** has no outgoing conversions (output-only/terminal format)
- **`csv`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`doc`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`docx`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`epub`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`html`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`ipynb`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`jpg`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`json`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`latex`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`man`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`md`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`odp`** has no outgoing conversions (output-only/terminal format)
- **`ods`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`odt`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`opml`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`org`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`pdf`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`png`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`ppt`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `odp`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`pptx`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`py`** has no outgoing conversions (output-only/terminal format)
- **`rst`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`rtf`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`slides`** has no outgoing conversions (output-only/terminal format)
- **`svg`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`txt`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `webp`, `xlsx`, `xml`, `yaml`
- **`xls`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`xlsx`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xml`, `yaml`

---

## 📦 Family: EBOOK

**Formats covered:** `azw3`, `epub`, `mobi`

### Direct Routes

| Source | Target | Backend | Lossy? | Dependency | Description |
|---|---|---|---|---|---|
| `azw3` | `epub` | calibre | ✓ No | `ebook-convert` | azw3 → epub (calibre) |
| `azw3` | `mobi` | calibre | ✓ No | `ebook-convert` | azw3 → mobi (calibre) |
| `epub` | `azw3` | calibre | ✓ No | `ebook-convert` | epub → azw3 (calibre) |
| `epub` | `mobi` | calibre | ✓ No | `ebook-convert` | epub → mobi (calibre) |
| `mobi` | `azw3` | calibre | ✓ No | `ebook-convert` | mobi → azw3 (calibre) |
| `mobi` | `epub` | calibre | ✓ No | `ebook-convert` | mobi → epub (calibre) |

### Target Reachability (Transitive & Direct)

- **`azw3`** can convert to: `adoc`, `asciidoc`, `avif`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`epub`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`mobi`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`

---

## 📦 Family: FONT

**Formats covered:** `otf`, `ttf`, `woff`, `woff2`

### Direct Routes

| Source | Target | Backend | Lossy? | Dependency | Description |
|---|---|---|---|---|---|
| `otf` | `woff` | fonttools | ✓ No | *none* | otf → woff (fontTools) |
| `otf` | `woff2` | fonttools | ✓ No | *none* | otf → woff2 (fontTools) |
| `ttf` | `woff` | fonttools | ✓ No | *none* | ttf → woff (fontTools) |
| `ttf` | `woff2` | fonttools | ✓ No | *none* | ttf → woff2 (fontTools) |
| `woff` | `otf` | fonttools | ✓ No | *none* | woff → otf (fontTools) |
| `woff` | `ttf` | fonttools | ✓ No | *none* | woff → ttf (fontTools) |
| `woff` | `woff2` | fonttools | ✓ No | *none* | woff → woff2 (fontTools) |
| `woff2` | `otf` | fonttools | ✓ No | *none* | woff2 → otf (fontTools) |
| `woff2` | `ttf` | fonttools | ✓ No | *none* | woff2 → ttf (fontTools) |
| `woff2` | `woff` | fonttools | ✓ No | *none* | woff2 → woff (fontTools) |

### Target Reachability (Transitive & Direct)

- **`otf`** can convert to: `ttf`, `woff`, `woff2`
- **`ttf`** can convert to: `otf`, `woff`, `woff2`
- **`woff`** can convert to: `otf`, `ttf`, `woff2`
- **`woff2`** can convert to: `otf`, `ttf`, `woff`

---

## 📦 Family: IMAGE

**Formats covered:** `3fr`, `arw`, `avif`, `bmp`, `cr2`, `cr3`, `dcr`, `dng`, `erf`, `gif`, `heic`, `icns`, `ico`, `jpeg`, `jpg`, `kdc`, `mef`, `mrw`, `nef`, `nrw`, `orf`, `pdf`, `pef`, `png`, `raf`, `raw`, `rw2`, `rwl`, `sr2`, `srf`, `srw`, `svg`, `tiff`, `txt`, `webp`, `x3f`

### Direct Routes

| Source | Target | Backend | Lossy? | Dependency | Description |
|---|---|---|---|---|---|
| `3fr` | `jpg` | rawpy | ⚠️ Yes | *none* | 3fr -> jpg (Camera RAW via rawpy/LibRaw) |
| `3fr` | `png` | rawpy | ✓ No | *none* | 3fr -> png (Camera RAW via rawpy/LibRaw) |
| `3fr` | `tiff` | rawpy | ✓ No | *none* | 3fr -> tiff (Camera RAW via rawpy/LibRaw) |
| `3fr` | `webp` | rawpy | ⚠️ Yes | *none* | 3fr -> webp (Camera RAW via rawpy/LibRaw) |
| `arw` | `jpg` | rawpy | ⚠️ Yes | *none* | arw -> jpg (Camera RAW via rawpy/LibRaw) |
| `arw` | `png` | rawpy | ✓ No | *none* | arw -> png (Camera RAW via rawpy/LibRaw) |
| `arw` | `tiff` | rawpy | ✓ No | *none* | arw -> tiff (Camera RAW via rawpy/LibRaw) |
| `arw` | `webp` | rawpy | ⚠️ Yes | *none* | arw -> webp (Camera RAW via rawpy/LibRaw) |
| `avif` | `bmp` | pillow | ✓ No | *none* | avif → bmp (Pillow) |
| `avif` | `gif` | pillow | ✓ No | *none* | avif → gif (Pillow) |
| `avif` | `heic` | pillow | ⚠️ Yes | *none* | avif → heic (Pillow) |
| `avif` | `icns` | pillow | ✓ No | *none* | avif → icns (Pillow) |
| `avif` | `ico` | pillow | ⚠️ Yes | *none* | avif → ico (Pillow) |
| `avif` | `jpeg` | pillow | ⚠️ Yes | *none* | avif → jpeg (Pillow) |
| `avif` | `jpg` | pillow | ⚠️ Yes | *none* | avif → jpg (Pillow) |
| `avif` | `pdf` | img2pdf | ✓ No | *none* | avif -> pdf (lossless, img2pdf) |
| `avif` | `png` | pillow | ✓ No | *none* | avif → png (Pillow) |
| `avif` | `tiff` | pillow | ✓ No | *none* | avif → tiff (Pillow) |
| `avif` | `webp` | pillow | ⚠️ Yes | *none* | avif → webp (Pillow) |
| `bmp` | `avif` | pillow | ⚠️ Yes | *none* | bmp → avif (Pillow) |
| `bmp` | `gif` | pillow | ✓ No | *none* | bmp → gif (Pillow) |
| `bmp` | `heic` | pillow | ⚠️ Yes | *none* | bmp → heic (Pillow) |
| `bmp` | `icns` | pillow | ✓ No | *none* | bmp → icns (Pillow) |
| `bmp` | `ico` | pillow | ⚠️ Yes | *none* | bmp → ico (Pillow) |
| `bmp` | `jpeg` | pillow | ⚠️ Yes | *none* | bmp → jpeg (Pillow) |
| `bmp` | `jpg` | pillow | ⚠️ Yes | *none* | bmp → jpg (Pillow) |
| `bmp` | `pdf` | img2pdf | ✓ No | *none* | bmp -> pdf (lossless, img2pdf) |
| `bmp` | `png` | pillow | ✓ No | *none* | bmp → png (Pillow) |
| `bmp` | `svg` | vtracer | ⚠️ Yes | *none* | bmp → svg (vectorize via vtracer) |
| `bmp` | `tiff` | pillow | ✓ No | *none* | bmp → tiff (Pillow) |
| `bmp` | `txt` | pyzbar | ⚠️ Yes | *none* | bmp -> txt (QR/barcode decode) |
| `bmp` | `webp` | pillow | ⚠️ Yes | *none* | bmp → webp (Pillow) |
| `cr2` | `jpg` | rawpy | ⚠️ Yes | *none* | cr2 -> jpg (Camera RAW via rawpy/LibRaw) |
| `cr2` | `png` | rawpy | ✓ No | *none* | cr2 -> png (Camera RAW via rawpy/LibRaw) |
| `cr2` | `tiff` | rawpy | ✓ No | *none* | cr2 -> tiff (Camera RAW via rawpy/LibRaw) |
| `cr2` | `webp` | rawpy | ⚠️ Yes | *none* | cr2 -> webp (Camera RAW via rawpy/LibRaw) |
| `cr3` | `jpg` | rawpy | ⚠️ Yes | *none* | cr3 -> jpg (Camera RAW via rawpy/LibRaw) |
| `cr3` | `png` | rawpy | ✓ No | *none* | cr3 -> png (Camera RAW via rawpy/LibRaw) |
| `cr3` | `tiff` | rawpy | ✓ No | *none* | cr3 -> tiff (Camera RAW via rawpy/LibRaw) |
| `cr3` | `webp` | rawpy | ⚠️ Yes | *none* | cr3 -> webp (Camera RAW via rawpy/LibRaw) |
| `dcr` | `jpg` | rawpy | ⚠️ Yes | *none* | dcr -> jpg (Camera RAW via rawpy/LibRaw) |
| `dcr` | `png` | rawpy | ✓ No | *none* | dcr -> png (Camera RAW via rawpy/LibRaw) |
| `dcr` | `tiff` | rawpy | ✓ No | *none* | dcr -> tiff (Camera RAW via rawpy/LibRaw) |
| `dcr` | `webp` | rawpy | ⚠️ Yes | *none* | dcr -> webp (Camera RAW via rawpy/LibRaw) |
| `dng` | `jpg` | rawpy | ⚠️ Yes | *none* | dng -> jpg (Camera RAW via rawpy/LibRaw) |
| `dng` | `png` | rawpy | ✓ No | *none* | dng -> png (Camera RAW via rawpy/LibRaw) |
| `dng` | `tiff` | rawpy | ✓ No | *none* | dng -> tiff (Camera RAW via rawpy/LibRaw) |
| `dng` | `webp` | rawpy | ⚠️ Yes | *none* | dng -> webp (Camera RAW via rawpy/LibRaw) |
| `erf` | `jpg` | rawpy | ⚠️ Yes | *none* | erf -> jpg (Camera RAW via rawpy/LibRaw) |
| `erf` | `png` | rawpy | ✓ No | *none* | erf -> png (Camera RAW via rawpy/LibRaw) |
| `erf` | `tiff` | rawpy | ✓ No | *none* | erf -> tiff (Camera RAW via rawpy/LibRaw) |
| `erf` | `webp` | rawpy | ⚠️ Yes | *none* | erf -> webp (Camera RAW via rawpy/LibRaw) |
| `gif` | `avif` | pillow | ⚠️ Yes | *none* | gif → avif (Pillow) |
| `gif` | `bmp` | pillow | ✓ No | *none* | gif → bmp (Pillow) |
| `gif` | `heic` | pillow | ⚠️ Yes | *none* | gif → heic (Pillow) |
| `gif` | `icns` | pillow | ✓ No | *none* | gif → icns (Pillow) |
| `gif` | `ico` | pillow | ⚠️ Yes | *none* | gif → ico (Pillow) |
| `gif` | `jpeg` | pillow | ⚠️ Yes | *none* | gif → jpeg (Pillow) |
| `gif` | `jpg` | pillow | ⚠️ Yes | *none* | gif → jpg (Pillow) |
| `gif` | `pdf` | img2pdf | ✓ No | *none* | gif -> pdf (lossless, img2pdf) |
| `gif` | `png` | pillow | ✓ No | *none* | gif → png (Pillow) |
| `gif` | `svg` | vtracer | ⚠️ Yes | *none* | gif → svg (vectorize via vtracer) |
| `gif` | `tiff` | pillow | ✓ No | *none* | gif → tiff (Pillow) |
| `gif` | `txt` | pyzbar | ⚠️ Yes | *none* | gif -> txt (QR/barcode decode) |
| `gif` | `webp` | pillow | ⚠️ Yes | *none* | gif → webp (Pillow) |
| `heic` | `avif` | pillow | ⚠️ Yes | *none* | heic → avif (Pillow) |
| `heic` | `bmp` | pillow | ✓ No | *none* | heic → bmp (Pillow) |
| `heic` | `gif` | pillow | ✓ No | *none* | heic → gif (Pillow) |
| `heic` | `icns` | pillow | ✓ No | *none* | heic → icns (Pillow) |
| `heic` | `ico` | pillow | ⚠️ Yes | *none* | heic → ico (Pillow) |
| `heic` | `jpeg` | pillow | ⚠️ Yes | *none* | heic → jpeg (Pillow) |
| `heic` | `jpg` | pillow | ⚠️ Yes | *none* | heic → jpg (Pillow) |
| `heic` | `pdf` | img2pdf | ✓ No | *none* | heic -> pdf (lossless, img2pdf) |
| `heic` | `png` | pillow | ✓ No | *none* | heic → png (Pillow) |
| `heic` | `tiff` | pillow | ✓ No | *none* | heic → tiff (Pillow) |
| `heic` | `webp` | pillow | ⚠️ Yes | *none* | heic → webp (Pillow) |
| `icns` | `avif` | pillow | ⚠️ Yes | *none* | icns → avif (Pillow) |
| `icns` | `bmp` | pillow | ✓ No | *none* | icns → bmp (Pillow) |
| `icns` | `gif` | pillow | ✓ No | *none* | icns → gif (Pillow) |
| `icns` | `heic` | pillow | ⚠️ Yes | *none* | icns → heic (Pillow) |
| `icns` | `ico` | pillow | ⚠️ Yes | *none* | icns → ico (Pillow) |
| `icns` | `jpeg` | pillow | ⚠️ Yes | *none* | icns → jpeg (Pillow) |
| `icns` | `jpg` | pillow | ⚠️ Yes | *none* | icns → jpg (Pillow) |
| `icns` | `pdf` | img2pdf | ✓ No | *none* | icns -> pdf (lossless, img2pdf) |
| `icns` | `png` | pillow | ✓ No | *none* | icns → png (Pillow) |
| `icns` | `tiff` | pillow | ✓ No | *none* | icns → tiff (Pillow) |
| `icns` | `webp` | pillow | ⚠️ Yes | *none* | icns → webp (Pillow) |
| `ico` | `avif` | pillow | ⚠️ Yes | *none* | ico → avif (Pillow) |
| `ico` | `bmp` | pillow | ✓ No | *none* | ico → bmp (Pillow) |
| `ico` | `gif` | pillow | ✓ No | *none* | ico → gif (Pillow) |
| `ico` | `heic` | pillow | ⚠️ Yes | *none* | ico → heic (Pillow) |
| `ico` | `icns` | pillow | ✓ No | *none* | ico → icns (Pillow) |
| `ico` | `jpeg` | pillow | ⚠️ Yes | *none* | ico → jpeg (Pillow) |
| `ico` | `jpg` | pillow | ⚠️ Yes | *none* | ico → jpg (Pillow) |
| `ico` | `pdf` | img2pdf | ✓ No | *none* | ico -> pdf (lossless, img2pdf) |
| `ico` | `png` | pillow | ✓ No | *none* | ico → png (Pillow) |
| `ico` | `tiff` | pillow | ✓ No | *none* | ico → tiff (Pillow) |
| `ico` | `webp` | pillow | ⚠️ Yes | *none* | ico → webp (Pillow) |
| `jpeg` | `avif` | pillow | ⚠️ Yes | *none* | jpeg → avif (Pillow) |
| `jpeg` | `bmp` | pillow | ✓ No | *none* | jpeg → bmp (Pillow) |
| `jpeg` | `gif` | pillow | ✓ No | *none* | jpeg → gif (Pillow) |
| `jpeg` | `heic` | pillow | ⚠️ Yes | *none* | jpeg → heic (Pillow) |
| `jpeg` | `icns` | pillow | ✓ No | *none* | jpeg → icns (Pillow) |
| `jpeg` | `ico` | pillow | ⚠️ Yes | *none* | jpeg → ico (Pillow) |
| `jpeg` | `jpg` | pillow | ⚠️ Yes | *none* | jpeg → jpg (Pillow) |
| `jpeg` | `pdf` | img2pdf | ✓ No | *none* | jpeg -> pdf (lossless, img2pdf) |
| `jpeg` | `png` | pillow | ✓ No | *none* | jpeg → png (Pillow) |
| `jpeg` | `svg` | vtracer | ⚠️ Yes | *none* | jpeg → svg (vectorize via vtracer) |
| `jpeg` | `tiff` | pillow | ✓ No | *none* | jpeg → tiff (Pillow) |
| `jpeg` | `txt` | pyzbar | ⚠️ Yes | *none* | jpeg -> txt (QR/barcode decode) |
| `jpeg` | `webp` | pillow | ⚠️ Yes | *none* | jpeg → webp (Pillow) |
| `jpg` | `avif` | pillow | ⚠️ Yes | *none* | jpg → avif (Pillow) |
| `jpg` | `bmp` | pillow | ✓ No | *none* | jpg → bmp (Pillow) |
| `jpg` | `gif` | pillow | ✓ No | *none* | jpg → gif (Pillow) |
| `jpg` | `heic` | pillow | ⚠️ Yes | *none* | jpg → heic (Pillow) |
| `jpg` | `icns` | pillow | ✓ No | *none* | jpg → icns (Pillow) |
| `jpg` | `ico` | pillow | ⚠️ Yes | *none* | jpg → ico (Pillow) |
| `jpg` | `jpeg` | pillow | ⚠️ Yes | *none* | jpg → jpeg (Pillow) |
| `jpg` | `pdf` | img2pdf | ✓ No | *none* | jpg -> pdf (lossless, img2pdf) |
| `jpg` | `png` | pillow | ✓ No | *none* | jpg → png (Pillow) |
| `jpg` | `svg` | vtracer | ⚠️ Yes | *none* | jpg → svg (vectorize via vtracer) |
| `jpg` | `tiff` | pillow | ✓ No | *none* | jpg → tiff (Pillow) |
| `jpg` | `txt` | pyzbar | ⚠️ Yes | *none* | jpg -> txt (QR/barcode decode) |
| `jpg` | `webp` | pillow | ⚠️ Yes | *none* | jpg → webp (Pillow) |
| `kdc` | `jpg` | rawpy | ⚠️ Yes | *none* | kdc -> jpg (Camera RAW via rawpy/LibRaw) |
| `kdc` | `png` | rawpy | ✓ No | *none* | kdc -> png (Camera RAW via rawpy/LibRaw) |
| `kdc` | `tiff` | rawpy | ✓ No | *none* | kdc -> tiff (Camera RAW via rawpy/LibRaw) |
| `kdc` | `webp` | rawpy | ⚠️ Yes | *none* | kdc -> webp (Camera RAW via rawpy/LibRaw) |
| `mef` | `jpg` | rawpy | ⚠️ Yes | *none* | mef -> jpg (Camera RAW via rawpy/LibRaw) |
| `mef` | `png` | rawpy | ✓ No | *none* | mef -> png (Camera RAW via rawpy/LibRaw) |
| `mef` | `tiff` | rawpy | ✓ No | *none* | mef -> tiff (Camera RAW via rawpy/LibRaw) |
| `mef` | `webp` | rawpy | ⚠️ Yes | *none* | mef -> webp (Camera RAW via rawpy/LibRaw) |
| `mrw` | `jpg` | rawpy | ⚠️ Yes | *none* | mrw -> jpg (Camera RAW via rawpy/LibRaw) |
| `mrw` | `png` | rawpy | ✓ No | *none* | mrw -> png (Camera RAW via rawpy/LibRaw) |
| `mrw` | `tiff` | rawpy | ✓ No | *none* | mrw -> tiff (Camera RAW via rawpy/LibRaw) |
| `mrw` | `webp` | rawpy | ⚠️ Yes | *none* | mrw -> webp (Camera RAW via rawpy/LibRaw) |
| `nef` | `jpg` | rawpy | ⚠️ Yes | *none* | nef -> jpg (Camera RAW via rawpy/LibRaw) |
| `nef` | `png` | rawpy | ✓ No | *none* | nef -> png (Camera RAW via rawpy/LibRaw) |
| `nef` | `tiff` | rawpy | ✓ No | *none* | nef -> tiff (Camera RAW via rawpy/LibRaw) |
| `nef` | `webp` | rawpy | ⚠️ Yes | *none* | nef -> webp (Camera RAW via rawpy/LibRaw) |
| `nrw` | `jpg` | rawpy | ⚠️ Yes | *none* | nrw -> jpg (Camera RAW via rawpy/LibRaw) |
| `nrw` | `png` | rawpy | ✓ No | *none* | nrw -> png (Camera RAW via rawpy/LibRaw) |
| `nrw` | `tiff` | rawpy | ✓ No | *none* | nrw -> tiff (Camera RAW via rawpy/LibRaw) |
| `nrw` | `webp` | rawpy | ⚠️ Yes | *none* | nrw -> webp (Camera RAW via rawpy/LibRaw) |
| `orf` | `jpg` | rawpy | ⚠️ Yes | *none* | orf -> jpg (Camera RAW via rawpy/LibRaw) |
| `orf` | `png` | rawpy | ✓ No | *none* | orf -> png (Camera RAW via rawpy/LibRaw) |
| `orf` | `tiff` | rawpy | ✓ No | *none* | orf -> tiff (Camera RAW via rawpy/LibRaw) |
| `orf` | `webp` | rawpy | ⚠️ Yes | *none* | orf -> webp (Camera RAW via rawpy/LibRaw) |
| `pef` | `jpg` | rawpy | ⚠️ Yes | *none* | pef -> jpg (Camera RAW via rawpy/LibRaw) |
| `pef` | `png` | rawpy | ✓ No | *none* | pef -> png (Camera RAW via rawpy/LibRaw) |
| `pef` | `tiff` | rawpy | ✓ No | *none* | pef -> tiff (Camera RAW via rawpy/LibRaw) |
| `pef` | `webp` | rawpy | ⚠️ Yes | *none* | pef -> webp (Camera RAW via rawpy/LibRaw) |
| `png` | `avif` | pillow | ⚠️ Yes | *none* | png → avif (Pillow) |
| `png` | `bmp` | pillow | ✓ No | *none* | png → bmp (Pillow) |
| `png` | `gif` | pillow | ✓ No | *none* | png → gif (Pillow) |
| `png` | `heic` | pillow | ⚠️ Yes | *none* | png → heic (Pillow) |
| `png` | `icns` | pillow | ✓ No | *none* | png → icns (Pillow) |
| `png` | `ico` | pillow | ⚠️ Yes | *none* | png → ico (Pillow) |
| `png` | `jpeg` | pillow | ⚠️ Yes | *none* | png → jpeg (Pillow) |
| `png` | `jpg` | pillow | ⚠️ Yes | *none* | png → jpg (Pillow) |
| `png` | `pdf` | img2pdf | ✓ No | *none* | png -> pdf (lossless, img2pdf) |
| `png` | `svg` | vtracer | ⚠️ Yes | *none* | png → svg (vectorize via vtracer) |
| `png` | `tiff` | pillow | ✓ No | *none* | png → tiff (Pillow) |
| `png` | `txt` | pyzbar | ⚠️ Yes | *none* | png -> txt (QR/barcode decode) |
| `png` | `webp` | pillow | ⚠️ Yes | *none* | png → webp (Pillow) |
| `raf` | `jpg` | rawpy | ⚠️ Yes | *none* | raf -> jpg (Camera RAW via rawpy/LibRaw) |
| `raf` | `png` | rawpy | ✓ No | *none* | raf -> png (Camera RAW via rawpy/LibRaw) |
| `raf` | `tiff` | rawpy | ✓ No | *none* | raf -> tiff (Camera RAW via rawpy/LibRaw) |
| `raf` | `webp` | rawpy | ⚠️ Yes | *none* | raf -> webp (Camera RAW via rawpy/LibRaw) |
| `raw` | `jpg` | rawpy | ⚠️ Yes | *none* | raw -> jpg (Camera RAW via rawpy/LibRaw) |
| `raw` | `png` | rawpy | ✓ No | *none* | raw -> png (Camera RAW via rawpy/LibRaw) |
| `raw` | `tiff` | rawpy | ✓ No | *none* | raw -> tiff (Camera RAW via rawpy/LibRaw) |
| `raw` | `webp` | rawpy | ⚠️ Yes | *none* | raw -> webp (Camera RAW via rawpy/LibRaw) |
| `rw2` | `jpg` | rawpy | ⚠️ Yes | *none* | rw2 -> jpg (Camera RAW via rawpy/LibRaw) |
| `rw2` | `png` | rawpy | ✓ No | *none* | rw2 -> png (Camera RAW via rawpy/LibRaw) |
| `rw2` | `tiff` | rawpy | ✓ No | *none* | rw2 -> tiff (Camera RAW via rawpy/LibRaw) |
| `rw2` | `webp` | rawpy | ⚠️ Yes | *none* | rw2 -> webp (Camera RAW via rawpy/LibRaw) |
| `rwl` | `jpg` | rawpy | ⚠️ Yes | *none* | rwl -> jpg (Camera RAW via rawpy/LibRaw) |
| `rwl` | `png` | rawpy | ✓ No | *none* | rwl -> png (Camera RAW via rawpy/LibRaw) |
| `rwl` | `tiff` | rawpy | ✓ No | *none* | rwl -> tiff (Camera RAW via rawpy/LibRaw) |
| `rwl` | `webp` | rawpy | ⚠️ Yes | *none* | rwl -> webp (Camera RAW via rawpy/LibRaw) |
| `sr2` | `jpg` | rawpy | ⚠️ Yes | *none* | sr2 -> jpg (Camera RAW via rawpy/LibRaw) |
| `sr2` | `png` | rawpy | ✓ No | *none* | sr2 -> png (Camera RAW via rawpy/LibRaw) |
| `sr2` | `tiff` | rawpy | ✓ No | *none* | sr2 -> tiff (Camera RAW via rawpy/LibRaw) |
| `sr2` | `webp` | rawpy | ⚠️ Yes | *none* | sr2 -> webp (Camera RAW via rawpy/LibRaw) |
| `srf` | `jpg` | rawpy | ⚠️ Yes | *none* | srf -> jpg (Camera RAW via rawpy/LibRaw) |
| `srf` | `png` | rawpy | ✓ No | *none* | srf -> png (Camera RAW via rawpy/LibRaw) |
| `srf` | `tiff` | rawpy | ✓ No | *none* | srf -> tiff (Camera RAW via rawpy/LibRaw) |
| `srf` | `webp` | rawpy | ⚠️ Yes | *none* | srf -> webp (Camera RAW via rawpy/LibRaw) |
| `srw` | `jpg` | rawpy | ⚠️ Yes | *none* | srw -> jpg (Camera RAW via rawpy/LibRaw) |
| `srw` | `png` | rawpy | ✓ No | *none* | srw -> png (Camera RAW via rawpy/LibRaw) |
| `srw` | `tiff` | rawpy | ✓ No | *none* | srw -> tiff (Camera RAW via rawpy/LibRaw) |
| `srw` | `webp` | rawpy | ⚠️ Yes | *none* | srw -> webp (Camera RAW via rawpy/LibRaw) |
| `svg` | `jpg` | cairosvg | ⚠️ Yes | *none* | svg → jpg (rasterize, flattened) |
| `svg` | `png` | cairosvg | ✓ No | *none* | svg → png (rasterize) |
| `tiff` | `avif` | pillow | ⚠️ Yes | *none* | tiff → avif (Pillow) |
| `tiff` | `bmp` | pillow | ✓ No | *none* | tiff → bmp (Pillow) |
| `tiff` | `gif` | pillow | ✓ No | *none* | tiff → gif (Pillow) |
| `tiff` | `heic` | pillow | ⚠️ Yes | *none* | tiff → heic (Pillow) |
| `tiff` | `icns` | pillow | ✓ No | *none* | tiff → icns (Pillow) |
| `tiff` | `ico` | pillow | ⚠️ Yes | *none* | tiff → ico (Pillow) |
| `tiff` | `jpeg` | pillow | ⚠️ Yes | *none* | tiff → jpeg (Pillow) |
| `tiff` | `jpg` | pillow | ⚠️ Yes | *none* | tiff → jpg (Pillow) |
| `tiff` | `pdf` | img2pdf | ✓ No | *none* | tiff -> pdf (lossless, img2pdf) |
| `tiff` | `png` | pillow | ✓ No | *none* | tiff → png (Pillow) |
| `tiff` | `svg` | vtracer | ⚠️ Yes | *none* | tiff → svg (vectorize via vtracer) |
| `tiff` | `txt` | pyzbar | ⚠️ Yes | *none* | tiff -> txt (QR/barcode decode) |
| `tiff` | `webp` | pillow | ⚠️ Yes | *none* | tiff → webp (Pillow) |
| `txt` | `jpg` | qrcode | ✓ No | *none* | txt -> jpg (QR code generation) |
| `txt` | `png` | qrcode | ✓ No | *none* | txt -> png (QR code generation) |
| `webp` | `avif` | pillow | ⚠️ Yes | *none* | webp → avif (Pillow) |
| `webp` | `bmp` | pillow | ✓ No | *none* | webp → bmp (Pillow) |
| `webp` | `gif` | pillow | ✓ No | *none* | webp → gif (Pillow) |
| `webp` | `heic` | pillow | ⚠️ Yes | *none* | webp → heic (Pillow) |
| `webp` | `icns` | pillow | ✓ No | *none* | webp → icns (Pillow) |
| `webp` | `ico` | pillow | ⚠️ Yes | *none* | webp → ico (Pillow) |
| `webp` | `jpeg` | pillow | ⚠️ Yes | *none* | webp → jpeg (Pillow) |
| `webp` | `jpg` | pillow | ⚠️ Yes | *none* | webp → jpg (Pillow) |
| `webp` | `pdf` | img2pdf | ✓ No | *none* | webp -> pdf (lossless, img2pdf) |
| `webp` | `png` | pillow | ✓ No | *none* | webp → png (Pillow) |
| `webp` | `svg` | vtracer | ⚠️ Yes | *none* | webp → svg (vectorize via vtracer) |
| `webp` | `tiff` | pillow | ✓ No | *none* | webp → tiff (Pillow) |
| `webp` | `txt` | pyzbar | ⚠️ Yes | *none* | webp -> txt (QR/barcode decode) |
| `x3f` | `jpg` | rawpy | ⚠️ Yes | *none* | x3f -> jpg (Camera RAW via rawpy/LibRaw) |
| `x3f` | `png` | rawpy | ✓ No | *none* | x3f -> png (Camera RAW via rawpy/LibRaw) |
| `x3f` | `tiff` | rawpy | ✓ No | *none* | x3f -> tiff (Camera RAW via rawpy/LibRaw) |
| `x3f` | `webp` | rawpy | ⚠️ Yes | *none* | x3f -> webp (Camera RAW via rawpy/LibRaw) |

### Target Reachability (Transitive & Direct)

- **`3fr`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`arw`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`avif`** can convert to: `adoc`, `asciidoc`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`bmp`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`cr2`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`cr3`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`dcr`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`dng`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`erf`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`gif`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`heic`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`icns`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`ico`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`jpeg`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`jpg`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`kdc`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`mef`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`mrw`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`nef`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`nrw`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`orf`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`pdf`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`pef`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`png`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`raf`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`raw`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`rw2`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`rwl`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`sr2`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`srf`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`srw`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`svg`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`tiff`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`txt`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `webp`, `xlsx`, `xml`, `yaml`
- **`webp`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `xlsx`, `xml`, `yaml`
- **`x3f`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`

---

## 📦 Family: OCR

**Formats covered:** `avif`, `heic`, `icns`, `ico`, `txt`

### Direct Routes

| Source | Target | Backend | Lossy? | Dependency | Description |
|---|---|---|---|---|---|
| `avif` | `txt` | tesseract | ⚠️ Yes | `tesseract` | avif → txt (OCR) |
| `heic` | `txt` | tesseract | ⚠️ Yes | `tesseract` | heic → txt (OCR) |
| `icns` | `txt` | tesseract | ⚠️ Yes | `tesseract` | icns → txt (OCR) |
| `ico` | `txt` | tesseract | ⚠️ Yes | `tesseract` | ico → txt (OCR) |

### Target Reachability (Transitive & Direct)

- **`avif`** can convert to: `adoc`, `asciidoc`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`heic`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`icns`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`ico`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`txt`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `webp`, `xlsx`, `xml`, `yaml`

---

## 📦 Family: SUBTITLE

**Formats covered:** `ass`, `sami`, `srt`, `ssa`, `sub`, `vtt`

### Direct Routes

| Source | Target | Backend | Lossy? | Dependency | Description |
|---|---|---|---|---|---|
| `ass` | `sami` | pysubs2 | ✓ No | *none* | ass -> sami (pysubs2) |
| `ass` | `srt` | pysubs2 | ⚠️ Yes | *none* | ass -> srt (pysubs2) |
| `ass` | `ssa` | pysubs2 | ✓ No | *none* | ass -> ssa (pysubs2) |
| `ass` | `sub` | pysubs2 | ⚠️ Yes | *none* | ass -> sub (pysubs2) |
| `ass` | `vtt` | pysubs2 | ⚠️ Yes | *none* | ass -> vtt (pysubs2) |
| `sami` | `ass` | pysubs2 | ✓ No | *none* | sami -> ass (pysubs2) |
| `sami` | `srt` | pysubs2 | ⚠️ Yes | *none* | sami -> srt (pysubs2) |
| `sami` | `ssa` | pysubs2 | ✓ No | *none* | sami -> ssa (pysubs2) |
| `sami` | `sub` | pysubs2 | ⚠️ Yes | *none* | sami -> sub (pysubs2) |
| `sami` | `vtt` | pysubs2 | ⚠️ Yes | *none* | sami -> vtt (pysubs2) |
| `srt` | `ass` | pysubs2 | ✓ No | *none* | srt -> ass (pysubs2) |
| `srt` | `sami` | pysubs2 | ✓ No | *none* | srt -> sami (pysubs2) |
| `srt` | `ssa` | pysubs2 | ✓ No | *none* | srt -> ssa (pysubs2) |
| `srt` | `sub` | pysubs2 | ⚠️ Yes | *none* | srt -> sub (pysubs2) |
| `srt` | `vtt` | pysubs2 | ⚠️ Yes | *none* | srt -> vtt (pysubs2) |
| `ssa` | `ass` | pysubs2 | ✓ No | *none* | ssa -> ass (pysubs2) |
| `ssa` | `sami` | pysubs2 | ✓ No | *none* | ssa -> sami (pysubs2) |
| `ssa` | `srt` | pysubs2 | ⚠️ Yes | *none* | ssa -> srt (pysubs2) |
| `ssa` | `sub` | pysubs2 | ⚠️ Yes | *none* | ssa -> sub (pysubs2) |
| `ssa` | `vtt` | pysubs2 | ⚠️ Yes | *none* | ssa -> vtt (pysubs2) |
| `sub` | `ass` | pysubs2 | ✓ No | *none* | sub -> ass (pysubs2) |
| `sub` | `sami` | pysubs2 | ✓ No | *none* | sub -> sami (pysubs2) |
| `sub` | `srt` | pysubs2 | ⚠️ Yes | *none* | sub -> srt (pysubs2) |
| `sub` | `ssa` | pysubs2 | ✓ No | *none* | sub -> ssa (pysubs2) |
| `sub` | `vtt` | pysubs2 | ⚠️ Yes | *none* | sub -> vtt (pysubs2) |
| `vtt` | `ass` | pysubs2 | ✓ No | *none* | vtt -> ass (pysubs2) |
| `vtt` | `sami` | pysubs2 | ✓ No | *none* | vtt -> sami (pysubs2) |
| `vtt` | `srt` | pysubs2 | ⚠️ Yes | *none* | vtt -> srt (pysubs2) |
| `vtt` | `ssa` | pysubs2 | ✓ No | *none* | vtt -> ssa (pysubs2) |
| `vtt` | `sub` | pysubs2 | ⚠️ Yes | *none* | vtt -> sub (pysubs2) |

### Target Reachability (Transitive & Direct)

- **`ass`** can convert to: `sami`, `srt`, `ssa`, `sub`, `vtt`
- **`sami`** can convert to: `ass`, `srt`, `ssa`, `sub`, `vtt`
- **`srt`** can convert to: `ass`, `sami`, `ssa`, `sub`, `vtt`
- **`ssa`** can convert to: `ass`, `sami`, `srt`, `sub`, `vtt`
- **`sub`** can convert to: `ass`, `sami`, `srt`, `ssa`, `vtt`
- **`vtt`** can convert to: `ass`, `sami`, `srt`, `ssa`, `sub`

---

## 📦 Family: VIDEO

**Formats covered:** `aac`, `avi`, `flac`, `flv`, `gif`, `m4a`, `mkv`, `mov`, `mp3`, `mp4`, `mpeg`, `ogg`, `opus`, `srt`, `vtt`, `wav`, `webm`, `webp`, `wma`, `wmv`

### Direct Routes

| Source | Target | Backend | Lossy? | Dependency | Description |
|---|---|---|---|---|---|
| `avi` | `aac` | ffmpeg | ⚠️ Yes | `ffmpeg` | avi → aac (extract audio track) |
| `avi` | `flac` | ffmpeg | ⚠️ Yes | `ffmpeg` | avi → flac (extract audio track) |
| `avi` | `flv` | ffmpeg | ✓ No | `ffmpeg` | avi → flv (ffmpeg) |
| `avi` | `gif` | ffmpeg | ⚠️ Yes | `ffmpeg` | avi → gif |
| `avi` | `m4a` | ffmpeg | ⚠️ Yes | `ffmpeg` | avi → m4a (extract audio track) |
| `avi` | `mkv` | ffmpeg | ✓ No | `ffmpeg` | avi → mkv (ffmpeg) |
| `avi` | `mov` | ffmpeg | ✓ No | `ffmpeg` | avi → mov (ffmpeg) |
| `avi` | `mp3` | ffmpeg | ⚠️ Yes | `ffmpeg` | avi → mp3 (extract audio track) |
| `avi` | `mp4` | ffmpeg | ✓ No | `ffmpeg` | avi → mp4 (ffmpeg) |
| `avi` | `mpeg` | ffmpeg | ✓ No | `ffmpeg` | avi → mpeg (ffmpeg) |
| `avi` | `ogg` | ffmpeg | ⚠️ Yes | `ffmpeg` | avi → ogg (extract audio track) |
| `avi` | `opus` | ffmpeg | ⚠️ Yes | `ffmpeg` | avi → opus (extract audio track) |
| `avi` | `srt` | ffmpeg | ⚠️ Yes | `ffmpeg` | avi → srt (extract subtitles) |
| `avi` | `vtt` | ffmpeg | ⚠️ Yes | `ffmpeg` | avi → vtt (extract subtitles) |
| `avi` | `wav` | ffmpeg | ⚠️ Yes | `ffmpeg` | avi → wav (extract audio track) |
| `avi` | `webm` | ffmpeg | ✓ No | `ffmpeg` | avi → webm (ffmpeg) |
| `avi` | `webp` | ffmpeg | ⚠️ Yes | `ffmpeg` | avi → webp |
| `avi` | `wma` | ffmpeg | ⚠️ Yes | `ffmpeg` | avi → wma (extract audio track) |
| `avi` | `wmv` | ffmpeg | ✓ No | `ffmpeg` | avi → wmv (ffmpeg) |
| `flv` | `aac` | ffmpeg | ⚠️ Yes | `ffmpeg` | flv → aac (extract audio track) |
| `flv` | `avi` | ffmpeg | ✓ No | `ffmpeg` | flv → avi (ffmpeg) |
| `flv` | `flac` | ffmpeg | ⚠️ Yes | `ffmpeg` | flv → flac (extract audio track) |
| `flv` | `gif` | ffmpeg | ⚠️ Yes | `ffmpeg` | flv → gif |
| `flv` | `m4a` | ffmpeg | ⚠️ Yes | `ffmpeg` | flv → m4a (extract audio track) |
| `flv` | `mkv` | ffmpeg | ✓ No | `ffmpeg` | flv → mkv (ffmpeg) |
| `flv` | `mov` | ffmpeg | ✓ No | `ffmpeg` | flv → mov (ffmpeg) |
| `flv` | `mp3` | ffmpeg | ⚠️ Yes | `ffmpeg` | flv → mp3 (extract audio track) |
| `flv` | `mp4` | ffmpeg | ✓ No | `ffmpeg` | flv → mp4 (ffmpeg) |
| `flv` | `mpeg` | ffmpeg | ✓ No | `ffmpeg` | flv → mpeg (ffmpeg) |
| `flv` | `ogg` | ffmpeg | ⚠️ Yes | `ffmpeg` | flv → ogg (extract audio track) |
| `flv` | `opus` | ffmpeg | ⚠️ Yes | `ffmpeg` | flv → opus (extract audio track) |
| `flv` | `srt` | ffmpeg | ⚠️ Yes | `ffmpeg` | flv → srt (extract subtitles) |
| `flv` | `vtt` | ffmpeg | ⚠️ Yes | `ffmpeg` | flv → vtt (extract subtitles) |
| `flv` | `wav` | ffmpeg | ⚠️ Yes | `ffmpeg` | flv → wav (extract audio track) |
| `flv` | `webm` | ffmpeg | ✓ No | `ffmpeg` | flv → webm (ffmpeg) |
| `flv` | `webp` | ffmpeg | ⚠️ Yes | `ffmpeg` | flv → webp |
| `flv` | `wma` | ffmpeg | ⚠️ Yes | `ffmpeg` | flv → wma (extract audio track) |
| `flv` | `wmv` | ffmpeg | ✓ No | `ffmpeg` | flv → wmv (ffmpeg) |
| `mkv` | `aac` | ffmpeg | ⚠️ Yes | `ffmpeg` | mkv → aac (extract audio track) |
| `mkv` | `avi` | ffmpeg | ✓ No | `ffmpeg` | mkv → avi (ffmpeg) |
| `mkv` | `flac` | ffmpeg | ⚠️ Yes | `ffmpeg` | mkv → flac (extract audio track) |
| `mkv` | `flv` | ffmpeg | ✓ No | `ffmpeg` | mkv → flv (ffmpeg) |
| `mkv` | `gif` | ffmpeg | ⚠️ Yes | `ffmpeg` | mkv → gif |
| `mkv` | `m4a` | ffmpeg | ⚠️ Yes | `ffmpeg` | mkv → m4a (extract audio track) |
| `mkv` | `mov` | ffmpeg | ✓ No | `ffmpeg` | mkv → mov (ffmpeg) |
| `mkv` | `mp3` | ffmpeg | ⚠️ Yes | `ffmpeg` | mkv → mp3 (extract audio track) |
| `mkv` | `mp4` | ffmpeg | ✓ No | `ffmpeg` | mkv → mp4 (ffmpeg) |
| `mkv` | `mpeg` | ffmpeg | ✓ No | `ffmpeg` | mkv → mpeg (ffmpeg) |
| `mkv` | `ogg` | ffmpeg | ⚠️ Yes | `ffmpeg` | mkv → ogg (extract audio track) |
| `mkv` | `opus` | ffmpeg | ⚠️ Yes | `ffmpeg` | mkv → opus (extract audio track) |
| `mkv` | `srt` | ffmpeg | ⚠️ Yes | `ffmpeg` | mkv → srt (extract subtitles) |
| `mkv` | `vtt` | ffmpeg | ⚠️ Yes | `ffmpeg` | mkv → vtt (extract subtitles) |
| `mkv` | `wav` | ffmpeg | ⚠️ Yes | `ffmpeg` | mkv → wav (extract audio track) |
| `mkv` | `webm` | ffmpeg | ✓ No | `ffmpeg` | mkv → webm (ffmpeg) |
| `mkv` | `webp` | ffmpeg | ⚠️ Yes | `ffmpeg` | mkv → webp |
| `mkv` | `wma` | ffmpeg | ⚠️ Yes | `ffmpeg` | mkv → wma (extract audio track) |
| `mkv` | `wmv` | ffmpeg | ✓ No | `ffmpeg` | mkv → wmv (ffmpeg) |
| `mov` | `aac` | ffmpeg | ⚠️ Yes | `ffmpeg` | mov → aac (extract audio track) |
| `mov` | `avi` | ffmpeg | ✓ No | `ffmpeg` | mov → avi (ffmpeg) |
| `mov` | `flac` | ffmpeg | ⚠️ Yes | `ffmpeg` | mov → flac (extract audio track) |
| `mov` | `flv` | ffmpeg | ✓ No | `ffmpeg` | mov → flv (ffmpeg) |
| `mov` | `gif` | ffmpeg | ⚠️ Yes | `ffmpeg` | mov → gif |
| `mov` | `m4a` | ffmpeg | ⚠️ Yes | `ffmpeg` | mov → m4a (extract audio track) |
| `mov` | `mkv` | ffmpeg | ✓ No | `ffmpeg` | mov → mkv (ffmpeg) |
| `mov` | `mp3` | ffmpeg | ⚠️ Yes | `ffmpeg` | mov → mp3 (extract audio track) |
| `mov` | `mp4` | ffmpeg | ✓ No | `ffmpeg` | mov → mp4 (ffmpeg) |
| `mov` | `mpeg` | ffmpeg | ✓ No | `ffmpeg` | mov → mpeg (ffmpeg) |
| `mov` | `ogg` | ffmpeg | ⚠️ Yes | `ffmpeg` | mov → ogg (extract audio track) |
| `mov` | `opus` | ffmpeg | ⚠️ Yes | `ffmpeg` | mov → opus (extract audio track) |
| `mov` | `srt` | ffmpeg | ⚠️ Yes | `ffmpeg` | mov → srt (extract subtitles) |
| `mov` | `vtt` | ffmpeg | ⚠️ Yes | `ffmpeg` | mov → vtt (extract subtitles) |
| `mov` | `wav` | ffmpeg | ⚠️ Yes | `ffmpeg` | mov → wav (extract audio track) |
| `mov` | `webm` | ffmpeg | ✓ No | `ffmpeg` | mov → webm (ffmpeg) |
| `mov` | `webp` | ffmpeg | ⚠️ Yes | `ffmpeg` | mov → webp |
| `mov` | `wma` | ffmpeg | ⚠️ Yes | `ffmpeg` | mov → wma (extract audio track) |
| `mov` | `wmv` | ffmpeg | ✓ No | `ffmpeg` | mov → wmv (ffmpeg) |
| `mp4` | `aac` | ffmpeg | ⚠️ Yes | `ffmpeg` | mp4 → aac (extract audio track) |
| `mp4` | `avi` | ffmpeg | ✓ No | `ffmpeg` | mp4 → avi (ffmpeg) |
| `mp4` | `flac` | ffmpeg | ⚠️ Yes | `ffmpeg` | mp4 → flac (extract audio track) |
| `mp4` | `flv` | ffmpeg | ✓ No | `ffmpeg` | mp4 → flv (ffmpeg) |
| `mp4` | `gif` | ffmpeg | ⚠️ Yes | `ffmpeg` | mp4 → gif |
| `mp4` | `m4a` | ffmpeg | ⚠️ Yes | `ffmpeg` | mp4 → m4a (extract audio track) |
| `mp4` | `mkv` | ffmpeg | ✓ No | `ffmpeg` | mp4 → mkv (ffmpeg) |
| `mp4` | `mov` | ffmpeg | ✓ No | `ffmpeg` | mp4 → mov (ffmpeg) |
| `mp4` | `mp3` | ffmpeg | ⚠️ Yes | `ffmpeg` | mp4 → mp3 (extract audio track) |
| `mp4` | `mpeg` | ffmpeg | ✓ No | `ffmpeg` | mp4 → mpeg (ffmpeg) |
| `mp4` | `ogg` | ffmpeg | ⚠️ Yes | `ffmpeg` | mp4 → ogg (extract audio track) |
| `mp4` | `opus` | ffmpeg | ⚠️ Yes | `ffmpeg` | mp4 → opus (extract audio track) |
| `mp4` | `srt` | ffmpeg | ⚠️ Yes | `ffmpeg` | mp4 → srt (extract subtitles) |
| `mp4` | `vtt` | ffmpeg | ⚠️ Yes | `ffmpeg` | mp4 → vtt (extract subtitles) |
| `mp4` | `wav` | ffmpeg | ⚠️ Yes | `ffmpeg` | mp4 → wav (extract audio track) |
| `mp4` | `webm` | ffmpeg | ✓ No | `ffmpeg` | mp4 → webm (ffmpeg) |
| `mp4` | `webp` | ffmpeg | ⚠️ Yes | `ffmpeg` | mp4 → webp |
| `mp4` | `wma` | ffmpeg | ⚠️ Yes | `ffmpeg` | mp4 → wma (extract audio track) |
| `mp4` | `wmv` | ffmpeg | ✓ No | `ffmpeg` | mp4 → wmv (ffmpeg) |
| `mpeg` | `aac` | ffmpeg | ⚠️ Yes | `ffmpeg` | mpeg → aac (extract audio track) |
| `mpeg` | `avi` | ffmpeg | ✓ No | `ffmpeg` | mpeg → avi (ffmpeg) |
| `mpeg` | `flac` | ffmpeg | ⚠️ Yes | `ffmpeg` | mpeg → flac (extract audio track) |
| `mpeg` | `flv` | ffmpeg | ✓ No | `ffmpeg` | mpeg → flv (ffmpeg) |
| `mpeg` | `gif` | ffmpeg | ⚠️ Yes | `ffmpeg` | mpeg → gif |
| `mpeg` | `m4a` | ffmpeg | ⚠️ Yes | `ffmpeg` | mpeg → m4a (extract audio track) |
| `mpeg` | `mkv` | ffmpeg | ✓ No | `ffmpeg` | mpeg → mkv (ffmpeg) |
| `mpeg` | `mov` | ffmpeg | ✓ No | `ffmpeg` | mpeg → mov (ffmpeg) |
| `mpeg` | `mp3` | ffmpeg | ⚠️ Yes | `ffmpeg` | mpeg → mp3 (extract audio track) |
| `mpeg` | `mp4` | ffmpeg | ✓ No | `ffmpeg` | mpeg → mp4 (ffmpeg) |
| `mpeg` | `ogg` | ffmpeg | ⚠️ Yes | `ffmpeg` | mpeg → ogg (extract audio track) |
| `mpeg` | `opus` | ffmpeg | ⚠️ Yes | `ffmpeg` | mpeg → opus (extract audio track) |
| `mpeg` | `srt` | ffmpeg | ⚠️ Yes | `ffmpeg` | mpeg → srt (extract subtitles) |
| `mpeg` | `vtt` | ffmpeg | ⚠️ Yes | `ffmpeg` | mpeg → vtt (extract subtitles) |
| `mpeg` | `wav` | ffmpeg | ⚠️ Yes | `ffmpeg` | mpeg → wav (extract audio track) |
| `mpeg` | `webm` | ffmpeg | ✓ No | `ffmpeg` | mpeg → webm (ffmpeg) |
| `mpeg` | `webp` | ffmpeg | ⚠️ Yes | `ffmpeg` | mpeg → webp |
| `mpeg` | `wma` | ffmpeg | ⚠️ Yes | `ffmpeg` | mpeg → wma (extract audio track) |
| `mpeg` | `wmv` | ffmpeg | ✓ No | `ffmpeg` | mpeg → wmv (ffmpeg) |
| `webm` | `aac` | ffmpeg | ⚠️ Yes | `ffmpeg` | webm → aac (extract audio track) |
| `webm` | `avi` | ffmpeg | ✓ No | `ffmpeg` | webm → avi (ffmpeg) |
| `webm` | `flac` | ffmpeg | ⚠️ Yes | `ffmpeg` | webm → flac (extract audio track) |
| `webm` | `flv` | ffmpeg | ✓ No | `ffmpeg` | webm → flv (ffmpeg) |
| `webm` | `gif` | ffmpeg | ⚠️ Yes | `ffmpeg` | webm → gif |
| `webm` | `m4a` | ffmpeg | ⚠️ Yes | `ffmpeg` | webm → m4a (extract audio track) |
| `webm` | `mkv` | ffmpeg | ✓ No | `ffmpeg` | webm → mkv (ffmpeg) |
| `webm` | `mov` | ffmpeg | ✓ No | `ffmpeg` | webm → mov (ffmpeg) |
| `webm` | `mp3` | ffmpeg | ⚠️ Yes | `ffmpeg` | webm → mp3 (extract audio track) |
| `webm` | `mp4` | ffmpeg | ✓ No | `ffmpeg` | webm → mp4 (ffmpeg) |
| `webm` | `mpeg` | ffmpeg | ✓ No | `ffmpeg` | webm → mpeg (ffmpeg) |
| `webm` | `ogg` | ffmpeg | ⚠️ Yes | `ffmpeg` | webm → ogg (extract audio track) |
| `webm` | `opus` | ffmpeg | ⚠️ Yes | `ffmpeg` | webm → opus (extract audio track) |
| `webm` | `srt` | ffmpeg | ⚠️ Yes | `ffmpeg` | webm → srt (extract subtitles) |
| `webm` | `vtt` | ffmpeg | ⚠️ Yes | `ffmpeg` | webm → vtt (extract subtitles) |
| `webm` | `wav` | ffmpeg | ⚠️ Yes | `ffmpeg` | webm → wav (extract audio track) |
| `webm` | `webp` | ffmpeg | ⚠️ Yes | `ffmpeg` | webm → webp |
| `webm` | `wma` | ffmpeg | ⚠️ Yes | `ffmpeg` | webm → wma (extract audio track) |
| `webm` | `wmv` | ffmpeg | ✓ No | `ffmpeg` | webm → wmv (ffmpeg) |
| `wmv` | `aac` | ffmpeg | ⚠️ Yes | `ffmpeg` | wmv → aac (extract audio track) |
| `wmv` | `avi` | ffmpeg | ✓ No | `ffmpeg` | wmv → avi (ffmpeg) |
| `wmv` | `flac` | ffmpeg | ⚠️ Yes | `ffmpeg` | wmv → flac (extract audio track) |
| `wmv` | `flv` | ffmpeg | ✓ No | `ffmpeg` | wmv → flv (ffmpeg) |
| `wmv` | `gif` | ffmpeg | ⚠️ Yes | `ffmpeg` | wmv → gif |
| `wmv` | `m4a` | ffmpeg | ⚠️ Yes | `ffmpeg` | wmv → m4a (extract audio track) |
| `wmv` | `mkv` | ffmpeg | ✓ No | `ffmpeg` | wmv → mkv (ffmpeg) |
| `wmv` | `mov` | ffmpeg | ✓ No | `ffmpeg` | wmv → mov (ffmpeg) |
| `wmv` | `mp3` | ffmpeg | ⚠️ Yes | `ffmpeg` | wmv → mp3 (extract audio track) |
| `wmv` | `mp4` | ffmpeg | ✓ No | `ffmpeg` | wmv → mp4 (ffmpeg) |
| `wmv` | `mpeg` | ffmpeg | ✓ No | `ffmpeg` | wmv → mpeg (ffmpeg) |
| `wmv` | `ogg` | ffmpeg | ⚠️ Yes | `ffmpeg` | wmv → ogg (extract audio track) |
| `wmv` | `opus` | ffmpeg | ⚠️ Yes | `ffmpeg` | wmv → opus (extract audio track) |
| `wmv` | `srt` | ffmpeg | ⚠️ Yes | `ffmpeg` | wmv → srt (extract subtitles) |
| `wmv` | `vtt` | ffmpeg | ⚠️ Yes | `ffmpeg` | wmv → vtt (extract subtitles) |
| `wmv` | `wav` | ffmpeg | ⚠️ Yes | `ffmpeg` | wmv → wav (extract audio track) |
| `wmv` | `webm` | ffmpeg | ✓ No | `ffmpeg` | wmv → webm (ffmpeg) |
| `wmv` | `webp` | ffmpeg | ⚠️ Yes | `ffmpeg` | wmv → webp |
| `wmv` | `wma` | ffmpeg | ⚠️ Yes | `ffmpeg` | wmv → wma (extract audio track) |

### Target Reachability (Transitive & Direct)

- **`aac`** can convert to: `flac`, `m4a`, `mp3`, `ogg`, `opus`, `wav`, `wma`
- **`avi`** can convert to: `aac`, `adoc`, `asciidoc`, `ass`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `flac`, `flv`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `m4a`, `man`, `md`, `mkv`, `mobi`, `mov`, `mp3`, `mp4`, `mpeg`, `ods`, `odt`, `ogg`, `opml`, `opus`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `sami`, `slides`, `sqlite`, `srt`, `ssa`, `sub`, `svg`, `tiff`, `toml`, `txt`, `vtt`, `wav`, `webm`, `webp`, `wma`, `wmv`, `xlsx`, `xml`, `yaml`
- **`flac`** can convert to: `aac`, `m4a`, `mp3`, `ogg`, `opus`, `wav`, `wma`
- **`flv`** can convert to: `aac`, `adoc`, `asciidoc`, `ass`, `avi`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `flac`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `m4a`, `man`, `md`, `mkv`, `mobi`, `mov`, `mp3`, `mp4`, `mpeg`, `ods`, `odt`, `ogg`, `opml`, `opus`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `sami`, `slides`, `sqlite`, `srt`, `ssa`, `sub`, `svg`, `tiff`, `toml`, `txt`, `vtt`, `wav`, `webm`, `webp`, `wma`, `wmv`, `xlsx`, `xml`, `yaml`
- **`gif`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`m4a`** can convert to: `aac`, `flac`, `mp3`, `ogg`, `opus`, `wav`, `wma`
- **`mkv`** can convert to: `aac`, `adoc`, `asciidoc`, `ass`, `avi`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `flac`, `flv`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `m4a`, `man`, `md`, `mobi`, `mov`, `mp3`, `mp4`, `mpeg`, `ods`, `odt`, `ogg`, `opml`, `opus`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `sami`, `slides`, `sqlite`, `srt`, `ssa`, `sub`, `svg`, `tiff`, `toml`, `txt`, `vtt`, `wav`, `webm`, `webp`, `wma`, `wmv`, `xlsx`, `xml`, `yaml`
- **`mov`** can convert to: `aac`, `adoc`, `asciidoc`, `ass`, `avi`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `flac`, `flv`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `m4a`, `man`, `md`, `mkv`, `mobi`, `mp3`, `mp4`, `mpeg`, `ods`, `odt`, `ogg`, `opml`, `opus`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `sami`, `slides`, `sqlite`, `srt`, `ssa`, `sub`, `svg`, `tiff`, `toml`, `txt`, `vtt`, `wav`, `webm`, `webp`, `wma`, `wmv`, `xlsx`, `xml`, `yaml`
- **`mp3`** can convert to: `aac`, `flac`, `m4a`, `ogg`, `opus`, `wav`, `wma`
- **`mp4`** can convert to: `aac`, `adoc`, `asciidoc`, `ass`, `avi`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `flac`, `flv`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `m4a`, `man`, `md`, `mkv`, `mobi`, `mov`, `mp3`, `mpeg`, `ods`, `odt`, `ogg`, `opml`, `opus`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `sami`, `slides`, `sqlite`, `srt`, `ssa`, `sub`, `svg`, `tiff`, `toml`, `txt`, `vtt`, `wav`, `webm`, `webp`, `wma`, `wmv`, `xlsx`, `xml`, `yaml`
- **`mpeg`** can convert to: `aac`, `adoc`, `asciidoc`, `ass`, `avi`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `flac`, `flv`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `m4a`, `man`, `md`, `mkv`, `mobi`, `mov`, `mp3`, `mp4`, `ods`, `odt`, `ogg`, `opml`, `opus`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `sami`, `slides`, `sqlite`, `srt`, `ssa`, `sub`, `svg`, `tiff`, `toml`, `txt`, `vtt`, `wav`, `webm`, `webp`, `wma`, `wmv`, `xlsx`, `xml`, `yaml`
- **`ogg`** can convert to: `aac`, `flac`, `m4a`, `mp3`, `opus`, `wav`, `wma`
- **`opus`** can convert to: `aac`, `flac`, `m4a`, `mp3`, `ogg`, `wav`, `wma`
- **`srt`** can convert to: `ass`, `sami`, `ssa`, `sub`, `vtt`
- **`vtt`** can convert to: `ass`, `sami`, `srt`, `ssa`, `sub`
- **`wav`** can convert to: `aac`, `flac`, `m4a`, `mp3`, `ogg`, `opus`, `wma`
- **`webm`** can convert to: `aac`, `adoc`, `asciidoc`, `ass`, `avi`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `flac`, `flv`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `m4a`, `man`, `md`, `mkv`, `mobi`, `mov`, `mp3`, `mp4`, `mpeg`, `ods`, `odt`, `ogg`, `opml`, `opus`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `sami`, `slides`, `sqlite`, `srt`, `ssa`, `sub`, `svg`, `tiff`, `toml`, `txt`, `vtt`, `wav`, `webp`, `wma`, `wmv`, `xlsx`, `xml`, `yaml`
- **`webp`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `xlsx`, `xml`, `yaml`
- **`wma`** can convert to: `aac`, `flac`, `m4a`, `mp3`, `ogg`, `opus`, `wav`
- **`wmv`** can convert to: `aac`, `adoc`, `asciidoc`, `ass`, `avi`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `flac`, `flv`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `m4a`, `man`, `md`, `mkv`, `mobi`, `mov`, `mp3`, `mp4`, `mpeg`, `ods`, `odt`, `ogg`, `opml`, `opus`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `sami`, `slides`, `sqlite`, `srt`, `ssa`, `sub`, `svg`, `tiff`, `toml`, `txt`, `vtt`, `wav`, `webm`, `webp`, `wma`, `xlsx`, `xml`, `yaml`

---

## 📦 Family: WEB

**Formats covered:** `html`, `md`, `txt`, `url`, `xml`

### Direct Routes

| Source | Target | Backend | Lossy? | Dependency | Description |
|---|---|---|---|---|---|
| `url` | `html` | trafilatura | ✓ No | *none* | url -> html (raw dump) |
| `url` | `md` | trafilatura | ✓ No | *none* | url -> md (clean article) |
| `url` | `txt` | trafilatura | ✓ No | *none* | url -> txt (clean article) |
| `url` | `xml` | trafilatura | ✓ No | *none* | url -> xml (clean article tree) |

### Target Reachability (Transitive & Direct)

- **`html`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`md`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`txt`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `webp`, `xlsx`, `xml`, `yaml`
- **`url`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `xml`, `yaml`
- **`xml`** can convert to: `adoc`, `asciidoc`, `avif`, `azw3`, `bmp`, `csv`, `docx`, `epub`, `feather`, `gif`, `heic`, `html`, `icns`, `ico`, `ipynb`, `jpeg`, `jpg`, `json`, `latex`, `man`, `md`, `mobi`, `ods`, `odt`, `opml`, `org`, `parquet`, `pdf`, `png`, `pptx`, `py`, `rst`, `rtf`, `slides`, `sqlite`, `svg`, `tiff`, `toml`, `txt`, `webp`, `xlsx`, `yaml`

---
