"""
formats.py — what file formats exist, what they are called, and how to spot them.

Everything that turns a filename into a format id goes through here, so
`.yml`, `.htm`, `.tif` or a file with no extension at all behave the same in
the CLI, batch mode, the TUI and the GUI.
"""

from __future__ import annotations

import difflib
import zipfile
from pathlib import Path
from typing import Iterable, Optional

# extension -> canonical format id
ALIASES: dict[str, str] = {
    "yml": "yaml", "htm": "html", "xhtml": "html", "shtml": "html",
    "tif": "tiff", "jpeg": "jpg", "jpe": "jpg", "jfif": "jpg", "heif": "heic", "hif": "heic",
    "dib": "bmp", "apng": "png", "j2k": "jp2", "jpf": "jp2", "pbm": "ppm", "pgm": "ppm", "pnm": "ppm",
    "tex": "latex", "ltx": "latex", "markdown": "md", "mdown": "md", "mkd": "md", "qmd": "md", "rmd": "md",
    "asciidoc": "adoc", "asc": "adoc", "text": "txt", "log": "txt", "nfo": "txt", "readme": "txt",
    "docm": "docx", "dotx": "docx", "dot": "doc", "xlsm": "xlsx", "xltx": "xlsx", "xlt": "xls",
    "pptm": "pptx", "ppsx": "pptx", "potx": "pptx", "pps": "ppt",
    "tab": "tsv", "ndjson": "jsonl", "geojson": "json", "webmanifest": "json", "json5": "json",
    "db": "sqlite", "sqlite3": "sqlite", "db3": "sqlite", "pq": "parquet", "arrow": "feather",
    "cfg": "ini", "conf": "ini", "properties": "ini", "rss": "xml", "atom": "xml", "kml": "xml", "gpx": "xml",
    "mpg": "mpeg", "mpe": "mpeg", "m2v": "mpeg", "vob": "mpeg", "m4v": "mp4", "qt": "mov", "m2ts": "mts", "3g2": "3gp",
    "aif": "aiff", "aifc": "aiff", "oga": "ogg", "m4b": "m4a", "wave": "wav",
    "smi": "sami", "ical": "ics", "vcard": "vcf", "azw": "azw3", "prc": "mobi",
    "tgz": "tar.gz", "tbz2": "tar.bz2", "tbz": "tar.bz2", "txz": "tar.xz",
    "pyw": "py", "mjs": "js", "cjs": "js", "jsx": "js", "tsx": "ts", "cc": "cpp", "cxx": "cpp",
    "hpp": "cpp", "hh": "cpp", "h": "c", "bash": "sh", "zsh": "sh", "psm1": "ps1", "cmd": "bat",
    "scss": "css", "less": "css", "kts": "kt",
}

COMPOUND_EXTENSIONS: dict[str, str] = {
    ".tar.gz": "tar.gz", ".tgz": "tar.gz",
    ".tar.bz2": "tar.bz2", ".tbz2": "tar.bz2",
    ".tar.xz": "tar.xz", ".txz": "tar.xz",
}

# Source-code formats: readable text with syntax highlighting. id -> human name
CODE_FORMATS: dict[str, str] = {
    "py": "Python", "js": "JavaScript", "ts": "TypeScript", "java": "Java", "c": "C", "cpp": "C++",
    "cs": "C#", "go": "Go", "rs": "Rust", "rb": "Ruby", "php": "PHP", "sh": "Shell script",
    "ps1": "PowerShell", "bat": "Batch file", "css": "CSS", "swift": "Swift", "kt": "Kotlin",
    "lua": "Lua", "r": "R", "pl": "Perl", "scala": "Scala", "dart": "Dart", "diff": "Diff",
}

# (kind id, title, members in the order people are likely to want them)
KINDS: list[tuple[str, str, tuple[str, ...]]] = [
    ("document", "Documents", ("pdf", "docx", "md", "html", "txt", "pptx", "odt", "rtf", "latex", "typst", "rst", "adoc",
                               "org", "opml", "man", "doc", "ppt", "odp", "xps", "eml", "slides", "mediawiki", "textile",
                               "docbook", "jira")),
    ("ebook", "Ebooks & comics", ("epub", "mobi", "azw3", "fb2", "cbz", "cbr")),
    ("data", "Data & spreadsheets", ("xlsx", "csv", "json", "yaml", "sqlite", "parquet", "tsv", "xml", "toml", "jsonl",
                                     "ods", "sql", "feather", "orc", "ini", "plist", "xls", "ics", "vcf")),
    ("image", "Images", ("png", "jpg", "webp", "svg", "gif", "avif", "heic", "ico", "tiff", "bmp", "icns", "jp2",
                         "tga", "ppm", "pcx", "dds", "eps", "psd", "cur")),
    ("raw", "Camera RAW", ("cr2", "cr3", "nef", "nrw", "arw", "srf", "sr2", "dng", "raf", "orf", "rw2", "pef", "srw",
                           "x3f", "3fr", "mef", "mrw", "raw", "rwl", "erf", "kdc", "dcr")),
    ("audio", "Audio", ("mp3", "wav", "m4a", "flac", "ogg", "opus", "aac", "aiff", "wma", "ac3")),
    ("video", "Video", ("mp4", "mkv", "webm", "mov", "avi", "mpeg", "wmv", "flv", "3gp", "mts", "ogv")),
    ("subtitle", "Subtitles", ("srt", "vtt", "ass", "ssa", "sub", "sami")),
    ("3d", "3D models", ("glb", "gltf", "obj", "stl", "ply", "fbx", "blend", "3mf", "off", "usdz")),
    ("font", "Fonts", ("ttf", "otf", "woff2", "woff")),
    ("archive", "Archives", ("zip", "7z", "tar.gz", "tar", "tar.xz", "tar.bz2", "rar")),
    ("code", "Code & notebooks", ("ipynb", *CODE_FORMATS)),
    ("web", "Web", ("url",)),
]

KIND_TITLES: dict[str, str] = {k: title for k, title, _ in KINDS}
_KIND_OF: dict[str, str] = {f: k for k, _, members in KINDS for f in members}
_RANK: dict[str, int] = {f: i for _, _, members in KINDS for i, f in enumerate(members)}

NAMES: dict[str, str] = {
    "pdf": "PDF document", "docx": "Word document", "doc": "Word 97-2003", "md": "Markdown", "html": "Web page",
    "txt": "Plain text", "pptx": "PowerPoint", "ppt": "PowerPoint 97-2003", "odt": "OpenDocument text",
    "odp": "OpenDocument slides", "ods": "OpenDocument sheet", "rtf": "Rich text", "latex": "LaTeX source",
    "typst": "Typst source", "rst": "reStructuredText", "adoc": "AsciiDoc", "org": "Emacs Org", "opml": "Outline",
    "man": "Unix manual page", "xps": "XPS document", "eml": "Email message", "slides": "HTML slideshow",
    "mediawiki": "MediaWiki markup", "textile": "Textile markup", "docbook": "DocBook XML", "jira": "Jira markup",
    "epub": "EPUB ebook", "mobi": "Kindle (old)", "azw3": "Kindle", "fb2": "FictionBook", "cbz": "Comic book", "cbr": "Comic book (RAR)",
    "xlsx": "Excel workbook", "xls": "Excel 97-2003", "csv": "Comma-separated table", "tsv": "Tab-separated table",
    "json": "JSON data", "jsonl": "JSON, one record per line", "yaml": "YAML data", "toml": "TOML config", "xml": "XML data", "ini": "INI config",
    "plist": "Apple property list", "sqlite": "SQLite database", "sql": "SQL script", "parquet": "Parquet columns", "feather": "Feather/Arrow",
    "orc": "ORC columns", "ics": "Calendar", "vcf": "Contacts",
    "png": "PNG image", "jpg": "JPEG photo", "webp": "WebP image", "svg": "Vector image", "gif": "GIF (animated)",
    "avif": "AVIF image", "heic": "HEIC photo", "ico": "Windows icon", "icns": "macOS icon", "tiff": "TIFF image",
    "bmp": "Bitmap", "jp2": "JPEG 2000", "psd": "Photoshop", "eps": "PostScript image", "tga": "Targa image",
    "mp3": "MP3 audio", "wav": "WAV audio", "m4a": "AAC audio (m4a)", "flac": "Lossless audio", "ogg": "Ogg Vorbis",
    "opus": "Opus audio", "mp4": "MP4 video", "mkv": "Matroska video", "webm": "Web video", "mov": "QuickTime video",
    "srt": "Subtitles", "vtt": "Web subtitles", "ass": "Styled subtitles",
    "glb": "glTF binary", "gltf": "glTF scene", "obj": "Wavefront model", "stl": "3D-print mesh", "fbx": "Autodesk FBX",
    "blend": "Blender project", "3mf": "3D-print package", "ply": "Polygon mesh", "usdz": "USD / AR model",
    "ttf": "TrueType font", "otf": "OpenType font", "woff2": "Web font", "woff": "Web font (old)",
    "zip": "ZIP archive", "7z": "7-Zip archive", "tar.gz": "Gzipped tar", "rar": "RAR archive",
    "ipynb": "Jupyter notebook", "url": "Web address", **CODE_FORMATS,
}

# Suggested targets per source kind, best first.
_RECOMMENDED: dict[str, tuple[str, ...]] = {
    "document": ("pdf", "docx", "md", "html", "txt", "epub"),
    "ebook": ("epub", "pdf", "docx", "txt", "azw3"),
    "data": ("xlsx", "csv", "json", "pdf", "html", "sqlite"),
    "image": ("jpg", "png", "webp", "pdf", "txt", "svg"),
    "raw": ("jpg", "png", "tiff", "webp"),
    "audio": ("mp3", "wav", "m4a", "txt", "srt", "mp4"),
    "video": ("mp4", "mp3", "gif", "srt", "webm", "jpg"),
    "subtitle": ("srt", "vtt", "ass", "txt", "csv"),
    "3d": ("glb", "stl", "obj", "png", "ply"),
    "font": ("woff2", "ttf", "otf", "woff", "png"),
    "archive": ("zip", "7z", "tar.gz"),
    "code": ("pdf", "html", "md", "docx", "ipynb"),
    "web": ("md", "pdf", "docx", "mp4", "mp3", "srt"),
}
_RECOMMENDED_FOR: dict[str, tuple[str, ...]] = {
    "pdf": ("docx", "txt", "md", "png", "xlsx", "html"),
    "pptx": ("pdf", "png", "md", "docx", "txt"), "ppt": ("pdf", "pptx", "png", "docx", "txt"),
    "gif": ("mp4", "webp", "png", "webm", "jpg"), "svg": ("png", "pdf", "jpg", "webp", "ico"),
    "ipynb": ("html", "pdf", "py", "md", "docx"), "eml": ("pdf", "html", "txt", "docx"),
}


def normalize(fmt: str) -> str:
    """Canonical format id for an extension or format name: '.YML' -> 'yaml'."""
    f = fmt.strip().lower().lstrip(".")
    return ALIASES.get(f, f)


def kind_of(fmt: str) -> str:
    return _KIND_OF.get(normalize(fmt), "other")


def describe(fmt: str) -> str:
    f = normalize(fmt)
    if f in NAMES:
        return NAMES[f]
    return f"{KIND_TITLES[kind_of(f)]}" if kind_of(f) in KIND_TITLES else f.upper()


def recommended_targets(src: str, reachable: Iterable[str], limit: int = 6) -> list[str]:
    """The handful of targets most people want from `src`, limited to reachable ones."""
    src = normalize(src)
    available = set(reachable)
    wanted = _RECOMMENDED_FOR.get(src) or _RECOMMENDED.get(kind_of(src), ("pdf", "txt", "zip"))
    return [f for f in wanted if f in available and f != src][:limit]


MEDIA_LINK_TARGETS = ("mp4", "mp3", "srt", "gif", "wav")


def group_targets(targets: Iterable[str]) -> list[tuple[str, str, list[str]]]:
    """Group formats as (kind, title, formats) with the most useful formats first."""
    buckets: dict[str, list[str]] = {}
    for t in targets:
        buckets.setdefault(kind_of(t), []).append(t)
    order = [k for k, _, _ in KINDS] + ["other"]
    return [
        (k, KIND_TITLES.get(k, "Other"), sorted(buckets[k], key=lambda f: (_RANK.get(f, 999), f)))
        for k in order if k in buckets
    ]


def suggest(fmt: str, known: Iterable[str], n: int = 3) -> list[str]:
    """Closest known formats for a typo."""
    f = normalize(fmt)
    known = set(known)
    swapped = [f[:i] + f[i + 1] + f[i] + f[i + 2:] for i in range(len(f) - 1)]  # pfd -> pdf
    typos = [normalize(s) for s in swapped if normalize(s) in known]
    if typos:
        return typos[:1]
    pool = sorted(known | {a for a, target in ALIASES.items() if target in known})
    return list(dict.fromkeys(normalize(m) for m in difflib.get_close_matches(f, pool, n=n + 3, cutoff=0.55)))[:n]


# ── content sniffing ─────────────────────────────────────────────────────────

_MAGIC: list[tuple[int, bytes, str]] = [
    (0, b"%PDF-", "pdf"), (0, b"\x89PNG\r\n\x1a\n", "png"), (0, b"\xff\xd8\xff", "jpg"),
    (0, b"GIF8", "gif"), (0, b"II*\x00", "tiff"), (0, b"MM\x00*", "tiff"), (0, b"8BPS", "psd"),
    (0, b"{\\rtf", "rtf"), (0, b"7z\xbc\xaf\x27\x1c", "7z"), (0, b"Rar!\x1a\x07", "rar"),
    (0, b"SQLite format 3\x00", "sqlite"), (0, b"PAR1", "parquet"), (0, b"ARROW1", "feather"), (0, b"ORC", "orc"),
    (0, b"\x1f\x8b", "tar.gz"), (0, b"BZh", "tar.bz2"), (0, b"\xfd7zXZ\x00", "tar.xz"), (257, b"ustar", "tar"),
    (0, b"ID3", "mp3"), (0, b"\xff\xfb", "mp3"), (0, b"\xff\xf3", "mp3"), (0, b"fLaC", "flac"), (0, b"FORM", "aiff"),
    (0, b"OggS", "ogg"), (0, b"\x1aE\xdf\xa3", "mkv"), (0, b"FLV\x01", "flv"), (0, b"\x00\x00\x01\xba", "mpeg"),
    (0, b"0&\xb2u\x8ef\xcf\x11", "wmv"), (0, b"wOFF", "woff"), (0, b"wOF2", "woff2"),
    (0, b"OTTO", "otf"), (0, b"\x00\x01\x00\x00\x00", "ttf"), (0, b"glTF", "glb"), (0, b"BLENDER", "blend"),
    (0, b"Kaydara FBX", "fbx"), (0, b"ply\n", "ply"), (0, b"BM", "bmp"),
]


def sniff_format(path: Path) -> Optional[str]:
    """Best guess at a file's format from its content, or None when it is unrecognisable."""
    try:
        with open(path, "rb") as f:
            head = f.read(4096)
    except OSError:
        return None
    if not head:
        return None

    if head[:4] == b"PK\x03\x04":
        return _sniff_zip(path)
    if head[:4] == b"RIFF":
        return {b"WAVE": "wav", b"WEBP": "webp", b"AVI ": "avi"}.get(head[8:12])
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"heic", b"heix", b"mif1", b"heif"):
            return "heic"
        if brand == b"avif":
            return "avif"
        return {b"M4A ": "m4a", b"qt  ": "mov"}.get(brand, "mp4")
    for offset, magic, fmt in _MAGIC:
        if head[offset:offset + len(magic)] == magic:
            return fmt

    if b"\x00" in head and head[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        return None
    text = head.decode("utf-8", errors="ignore").lstrip("\ufeff \t\r\n").lower()
    if text.startswith(("<!doctype html", "<html")):
        return "html"
    if text.startswith("<svg") or (text.startswith("<?xml") and "<svg" in text):
        return "svg"
    if text.startswith("<?xml"):
        return "xml"
    if text.startswith("begin:vcalendar"):
        return "ics"
    if text.startswith("begin:vcard"):
        return "vcf"
    if text.startswith(("{", "[")):
        import json
        try:
            json.loads(path.read_text(encoding="utf-8-sig"))
            return "json"
        except (ValueError, OSError):
            pass
    return "txt"


def _sniff_zip(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            if "mimetype" in names:
                mime = zf.read("mimetype").decode("ascii", errors="ignore").strip()
                for token, fmt in (("epub", "epub"), ("opendocument.text", "odt"),
                                   ("opendocument.spreadsheet", "ods"), ("opendocument.presentation", "odp")):
                    if token in mime:
                        return fmt
    except (zipfile.BadZipFile, OSError):
        return "zip"
    for prefix, fmt in (("word/", "docx"), ("xl/", "xlsx"), ("ppt/", "pptx"), ("3D/", "3mf")):
        if any(n.startswith(prefix) for n in names):
            return fmt
    return "zip"


# Downloads often carry the wrong one of these extensions.
_RENAMED = frozenset({"png", "jpg", "gif", "webp", "bmp", "heic", "avif", "pdf"})


def detect_format(path: Path | str) -> str:
    """Format id for a path.

    The extension decides when it is a known one. Files with no extension, an
    unknown extension, or a legacy Office extension hiding a different format
    (common with exported reports) are identified by content.
    """
    path = Path(path)
    name = path.name.lower()
    for ext, fmt in COMPOUND_EXTENSIONS.items():
        if name.endswith(ext):
            return fmt
    fmt = normalize(path.suffix)
    if fmt in _KIND_OF:
        if fmt in ("doc", "xls", "ppt") and path.is_file():
            actual = sniff_format(path)
            if actual in ("docx", "xlsx", "pptx", "rtf", "html", "xml", "pdf"):
                return actual
        if fmt in _RENAMED and path.is_file():
            actual = sniff_format(path)
            if actual in _RENAMED:
                return actual
        return fmt
    if path.is_file():
        return sniff_format(path) or fmt
    return fmt


def output_suffix(fmt: str) -> str:
    """File extension to use when morph names the output itself."""
    return {"latex": ".tex", "typst": ".typ", "docbook": ".dbk", "mediawiki": ".wiki", "slides": ".slides.html"}.get(fmt, f".{fmt}")


def with_format(path: Path, fmt: str) -> Path:
    """`report.tar.gz` + `zip` -> `report.zip`; keeps dots inside the stem."""
    name = path.name
    for ext in COMPOUND_EXTENSIONS:
        if name.lower().endswith(ext):
            return path.with_name(name[: -len(ext)] + output_suffix(fmt))
    return path.with_name(path.stem + output_suffix(fmt))


ALIASES.update({"typ": "typst", "dbk": "docbook", "wiki": "mediawiki"})
