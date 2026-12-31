"""
converters/tabular.py — every data format to every other, through one model.

A file is read into a `Dataset`: named tables, plus the original nested tree
for formats that have one. Writers use whichever suits the target, so

  • xlsx → sqlite keeps every sheet as its own table
  • json → yaml keeps nesting, while json → xlsx flattens it sensibly
  • parquet → xlsx keeps numbers as numbers and dates as dates
  • values that only look numeric (ZIP codes, phone numbers) stay text
"""

from __future__ import annotations

import csv
import html as html_lib
import io
import json
import re
import warnings
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Optional

from ..context import InputProblem, record_warning
from ..registry import ConversionResult, OptionSpec, register

if TYPE_CHECKING:
    import pandas as pd


@dataclass
class Dataset:
    tables: "dict[str, pd.DataFrame]" = field(default_factory=dict)
    tree: Any = None          # nested data, for json/yaml/toml/xml/...
    has_tree: bool = False


# ── text decoding ────────────────────────────────────────────────────────────

def read_text(path: Path, encoding: Optional[str] = None) -> str:
    """Decode a text file, trying the encodings that occur in practice."""
    raw = path.read_bytes()
    if encoding:
        return raw.decode(encoding, errors="replace")
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    import chardet

    guess = chardet.detect(raw[:200_000]) or {}
    name = guess.get("encoding") if (guess.get("confidence") or 0) > 0.6 else None
    for enc in (name, "cp1252", "latin-1"):
        if enc:
            try:
                return raw.decode(enc)
            except (UnicodeDecodeError, LookupError):
                continue
    return raw.decode("utf-8", errors="replace")


def sniff_delimiter(text: str, default: str = ",") -> str:
    lines = [ln for ln in text.splitlines()[:50] if ln.strip()]
    if not lines:
        return default
    try:
        return csv.Sniffer().sniff("\n".join(lines), delimiters=",;\t|").delimiter
    except csv.Error:
        counts = {d: min(ln.count(d) for ln in lines) for d in ",;\t|"}
        best = max(counts, key=lambda d: counts[d])
        return best if counts[best] else default


_CODE_LIKE = re.compile(r"[+-]?0\d+(\.\d+)?|\+\d+|\d{16,}")


def infer_types(df: "pd.DataFrame") -> "pd.DataFrame":
    """Give text columns real types, only when every value survives the trip."""
    import pandas as pd

    df = df.copy()
    for i in range(len(df.columns)):
        col = df.iloc[:, i]
        values = col.dropna().astype(str).str.strip()
        if values.empty:
            continue
        converted = None
        if values.str.lower().isin({"true", "false"}).all():
            converted = col.map(lambda v: None if pd.isna(v) else str(v).strip().lower() == "true")
        elif not values.str.fullmatch(_CODE_LIKE).any():
            numbers = pd.to_numeric(values, errors="coerce")
            if numbers.notna().all():
                converted = pd.to_numeric(col.astype("string").str.strip(), errors="coerce")
                if (numbers % 1 == 0).all() and not values.str.contains(r"[.eE]").any():
                    converted = converted.astype("Int64")
            elif values.str.fullmatch(r"\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?)?").all():
                dates = pd.to_datetime(col, errors="coerce", format="mixed")
                if dates.notna().sum() == len(values):
                    converted = dates
        if converted is not None:
            df.isetitem(i, converted)
    return df


# ── nested data ⇄ tables ─────────────────────────────────────────────────────

def _is_records(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(v, dict) for v in value)


def _records_to_df(records: list[dict]) -> "pd.DataFrame":
    import pandas as pd

    df = pd.json_normalize(records, sep=".")
    for c in df.columns:
        if df[c].map(lambda v: isinstance(v, (list, dict))).any():
            df[c] = df[c].map(lambda v: _cell_text(v) if isinstance(v, (list, dict)) else v)
    return df


def _cell_text(value: Any) -> str:
    if isinstance(value, list) and all(not isinstance(v, (list, dict)) for v in value):
        return ", ".join("" if v is None else str(v) for v in value)
    return json.dumps(value, ensure_ascii=False, default=str)


def _flatten(value: Any, prefix: str = "") -> list[tuple[str, Any]]:
    if isinstance(value, dict) and value:
        return [kv for k, v in value.items() for kv in _flatten(v, f"{prefix}.{k}" if prefix else str(k))]
    if isinstance(value, list) and any(isinstance(v, (dict, list)) for v in value):
        return [kv for i, v in enumerate(value) for kv in _flatten(v, f"{prefix}[{i}]")]
    return [(prefix or "value", _cell_text(value) if isinstance(value, (list, dict)) else value)]


def tree_to_tables(tree: Any, name: str) -> "dict[str, pd.DataFrame]":
    """Lists of objects become tables; whatever is left becomes key/value rows."""
    import pandas as pd

    # Unwrap {"root": {"item": [...]}} style containers.
    while isinstance(tree, dict) and len(tree) == 1:
        key, inner = next(iter(tree.items()))
        if _is_records(inner):
            return {str(key): _records_to_df(inner)}
        if not isinstance(inner, dict):
            break
        tree = inner
    if _is_records(tree):
        return {name: _records_to_df(tree)}
    if isinstance(tree, list):
        if tree and all(isinstance(r, list) for r in tree):
            head, *body = tree
            if body and all(isinstance(h, str) for h in head) and all(len(r) == len(head) for r in body):
                return {name: pd.DataFrame(body, columns=head)}
            return {name: pd.DataFrame(tree)}
        return {name: pd.DataFrame({"value": [_cell_text(v) if isinstance(v, (list, dict)) else v for v in tree]})}
    if isinstance(tree, dict):
        tables = {str(k): _records_to_df(v) for k, v in tree.items() if _is_records(v)}
        rest = {k: v for k, v in tree.items() if not _is_records(v)}
        if rest:
            columns = list(rest.values())
            same_length = all(isinstance(v, list) for v in columns) and len({len(v) for v in columns}) == 1
            if same_length and not tables:
                return {name: pd.DataFrame(rest)}
            tables = {name if name not in tables else f"{name}_info":
                      pd.DataFrame(_flatten(rest), columns=["key", "value"]), **tables}
        return tables
    return {name: pd.DataFrame({"value": [tree]})}


def _plain(value: Any) -> Any:
    """Pandas/numpy scalar -> plain Python value, NaN -> None."""
    import pandas as pd

    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, (list, tuple)) or type(value).__name__ == "ndarray":
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        value = value.to_pydatetime()
    if hasattr(value, "item") and not isinstance(value, (date, datetime, time)):
        value = value.item()
    if isinstance(value, float) and value.is_integer() and abs(value) < 2 ** 53:
        return int(value)
    return value


def _iso(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == time(0) and value.tzinfo is None else value.isoformat()
    if isinstance(value, (date, time)):
        return value.isoformat()
    return value if isinstance(value, (str, int, float, bool, type(None))) else str(value)


def _records(df: "pd.DataFrame") -> list[dict]:
    names = [str(c) for c in df.columns]
    return [{n: _plain(v) for n, v in zip(names, row)} for row in df.itertuples(index=False, name=None)]


def dataset_tree(ds: Dataset) -> Any:
    if ds.has_tree:
        return ds.tree
    if len(ds.tables) == 1:
        return _records(next(iter(ds.tables.values())))
    return {name: _records(df) for name, df in ds.tables.items()}


# ── readers ──────────────────────────────────────────────────────────────────

def _read_delimited(path: Path, name: str, opts: dict, default: str) -> Dataset:
    import pandas as pd

    text = read_text(path, opts.get("encoding"))
    delimiter = opts.get("delimiter") or (default if default == "\t" else sniff_delimiter(text, default))
    delimiter = {"\\t": "\t", "tab": "\t"}.get(delimiter, delimiter)
    if not text.strip():
        raise InputProblem("The file is empty.")
    width = 0
    for row in csv.reader(io.StringIO(text), delimiter=delimiter):
        width = max(width, len(row))
    header = next(csv.reader(io.StringIO(text), delimiter=delimiter), [])
    kwargs: dict[str, Any] = {}
    if width > len(header):  # some rows are longer than the header: keep the extra cells
        kwargs = {"names": [*header, *(f"column_{i + 1}" for i in range(len(header), width))], "header": 0}
    df = pd.read_csv(io.StringIO(text), sep=delimiter, dtype=str, keep_default_na=False, na_values=[""],
                     engine="python" if len(delimiter) > 1 else "c", **kwargs)
    return Dataset({name: df if opts.get("infer_types") is False else infer_types(df)})


def _read_excel(path: Path, name: str, opts: dict, engine: str) -> Dataset:
    import pandas as pd

    # dtype=object keeps each cell as stored: text such as "01234" or "NA" must not turn into a number or a blank.
    sheets = pd.read_excel(path, sheet_name=None, engine=engine, dtype=object, keep_default_na=False, na_values=[""])
    tables = {}
    for title, df in sheets.items():
        df = df.dropna(how="all").dropna(axis=1, how="all")
        if len(df.columns):
            df.columns = [f"column_{i + 1}" if str(c).startswith("Unnamed:") else c for i, c in enumerate(df.columns)]
            tables[str(title)] = df.infer_objects().convert_dtypes(convert_string=False, convert_floating=False)
    if not tables:
        raise InputProblem("The workbook has no data in it.")
    return Dataset(tables)


def _read_xlsx(path: Path, name: str, opts: dict) -> Dataset:
    return _read_excel(path, name, opts, "openpyxl")


def _tree_dataset(tree: Any, name: str) -> Dataset:
    return Dataset(tree_to_tables(tree, name), tree, True)


def _read_json(path: Path, name: str, opts: dict) -> Dataset:
    text = read_text(path)
    try:
        return _tree_dataset(json.loads(text), name)
    except json.JSONDecodeError as exc:
        try:
            return _read_jsonl(path, name, opts)
        except json.JSONDecodeError:
            pass
        import yaml  # YAML accepts comments, trailing commas and single quotes

        try:
            tree = yaml.safe_load(re.sub(r"^\s*//.*$", "", text, flags=re.M))
        except yaml.YAMLError:
            tree = None
        if not isinstance(tree, (dict, list)):
            raise InputProblem(f"This is not valid JSON: {exc}") from exc
        record_warning("The JSON had syntax errors; it was read leniently.")
        return _tree_dataset(tree, name)


def _read_jsonl(path: Path, name: str, opts: dict) -> Dataset:
    return _tree_dataset([json.loads(ln) for ln in read_text(path).splitlines() if ln.strip()], name)


def _read_yaml(path: Path, name: str, opts: dict) -> Dataset:
    import yaml

    try:
        docs = [d for d in yaml.safe_load_all(read_text(path)) if d is not None]
    except yaml.YAMLError as exc:
        raise InputProblem(f"This is not valid YAML: {exc}") from exc
    return _tree_dataset(docs[0] if len(docs) == 1 else docs, name)


def _read_toml(path: Path, name: str, opts: dict) -> Dataset:
    import tomlkit

    try:
        return _tree_dataset(tomlkit.parse(read_text(path)).unwrap(), name)
    except tomlkit.exceptions.ParseError as exc:
        raise InputProblem(f"This is not valid TOML: {exc}") from exc


def _read_ini(path: Path, name: str, opts: dict) -> Dataset:
    import configparser

    text = read_text(path)
    parser = configparser.ConfigParser(interpolation=None, strict=False, allow_no_value=True)
    parser.optionxform = str  # type: ignore[assignment, method-assign]
    try:
        parser.read_string(text)
        tree: dict = {s: dict(parser.items(s, raw=True)) for s in parser.sections()}
    except configparser.MissingSectionHeaderError:
        parser.read_string("[__top__]\n" + text)
        tree = dict(parser.items("__top__", raw=True))
        tree.update({s: dict(parser.items(s, raw=True)) for s in parser.sections() if s != "__top__"})
    return _tree_dataset(tree, name)


def _read_plist(path: Path, name: str, opts: dict) -> Dataset:
    import plistlib

    return _tree_dataset(plistlib.loads(path.read_bytes()), name)


def _element_to_tree(el: Any) -> Any:
    out: dict[str, Any] = {f"@{_local(k)}": v for k, v in el.attrib.items()}
    for child in el:
        if not isinstance(child.tag, str):
            continue  # comment or processing instruction
        key, value = _local(child.tag), _element_to_tree(child)
        if key in out:
            if not isinstance(out[key], list):
                out[key] = [out[key]]
            out[key].append(value)
        else:
            out[key] = value
    text = (el.text or "").strip()
    if not out:
        return text or None
    if text:
        out["#text"] = text
    return out


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _read_xml(path: Path, name: str, opts: dict) -> Dataset:
    from lxml import etree

    parser = etree.XMLParser(resolve_entities=False, no_network=True, recover=True, huge_tree=True)
    root = etree.fromstring(path.read_bytes(), parser)
    if root is None:
        raise InputProblem("This is not valid XML.")
    ds = _tree_dataset({_local(root.tag): _element_to_tree(root)}, name)
    ds.tables = {title: infer_types(df) for title, df in ds.tables.items()}  # XML itself only knows text
    return ds


def _tables_from_html(markup: str, name: str) -> "dict[str, pd.DataFrame]":
    import pandas as pd

    try:
        found = pd.read_html(io.StringIO(markup), flavor="lxml")
        # Read again as plain text, now that the column names are known: pandas would drop leading zeros.
        names = {c: str for df in found for c in df.columns}
        found = pd.read_html(io.StringIO(markup), flavor="lxml", converters=names, keep_default_na=False)
    except (ValueError, ImportError):
        found = []
    found = [df for df in found if len(df.columns) and len(df)]
    if not found:
        raise InputProblem("There are no tables in this document to turn into data.")
    for df in found:
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [" ".join(dict.fromkeys(str(p) for p in c)) for c in df.columns]
    found = [infer_types(_without_thousands(df.replace("", None))) for df in found]
    if len(found) == 1:
        return {name: found[0]}
    return {f"table_{i + 1}": df for i, df in enumerate(found)}


def _without_thousands(df: "pd.DataFrame") -> "pd.DataFrame":
    """1,234 -> 1234 in columns that hold nothing but numbers."""
    for i in range(len(df.columns)):
        values = df.iloc[:, i].dropna().astype(str).str.strip()
        if values.str.contains(",").any() and values.str.fullmatch(r"-?(\d{1,3}(,\d{3})+|[1-9]\d*|0)(\.\d+)?").all():
            df.isetitem(i, df.iloc[:, i].map(lambda v: v if v is None or v != v else str(v).replace(",", "")))
    return df


def _read_html(path: Path, name: str, opts: dict) -> Dataset:
    return Dataset(_tables_from_html(read_text(path), name))


def _read_md(path: Path, name: str, opts: dict) -> Dataset:
    from .text import markdown_to_html

    return Dataset(_tables_from_html(markdown_to_html(read_text(path)), name))


def _read_txt(path: Path, name: str, opts: dict) -> Dataset:
    """Text laid out in columns (tabs, commas, or runs of spaces); otherwise one row per line."""
    import pandas as pd

    text = read_text(path, opts.get("encoding"))
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not re.fullmatch(r"[\s\-=+|_]+", ln)]
    if not lines:
        raise InputProblem("The file is empty.")
    for split in (lambda ln: ln.split("\t"), lambda ln: re.split(r"\s*\|\s*", ln.strip("| ")),
                  lambda ln: re.split(r" {2,}", ln), lambda ln: next(csv.reader([ln]))):
        rows = [split(ln) for ln in lines]
        width = max(len(r) for r in rows)
        if len(rows) > 1 and width > 1 and sum(len(r) == width for r in rows) >= 0.7 * len(rows) and len(rows[0]) == width:
            rows = [r + [""] * (width - len(r)) for r in rows]
            header = [h or f"column_{i + 1}" for i, h in enumerate(rows[0])]
            return Dataset({name: infer_types(pd.DataFrame(rows[1:], columns=header).replace("", None))})
    record_warning("The text has no columns, so each line became one row.")
    return Dataset({name: pd.DataFrame({"text": lines})})


def _read_arrow(kind: str) -> Callable[[Path, str, dict], Dataset]:
    def read(path: Path, name: str, opts: dict) -> Dataset:
        import pandas as pd

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            return Dataset({name: getattr(pd, f"read_{kind}")(path)})
    return read


def _read_sqlite_connection(con: Any, only: Optional[str]) -> Dataset:
    import pandas as pd

    names = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY rowid")]
    if only and only not in names:
        raise InputProblem(f"No table named {only!r}. Tables: {', '.join(names)}")
    if not names:
        raise InputProblem("The database has no tables.")
    quoted = lambda n: '"' + n.replace('"', '""') + '"'  # noqa: E731
    return Dataset({n: pd.read_sql_query(f"SELECT * FROM {quoted(n)}", con) for n in ([only] if only else names)})


def _read_sqlite(path: Path, name: str, opts: dict) -> Dataset:
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as con:
        con.text_factory = lambda b: b.decode("utf-8", errors="replace")
        return _read_sqlite_connection(con, opts.get("table"))


def _read_sql(path: Path, name: str, opts: dict) -> Dataset:
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(":memory:")) as con:
        # The script only gets an in-memory database: no attaching or writing real files.
        con.set_authorizer(lambda action, *_: sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_ATTACH else sqlite3.SQLITE_OK)
        try:
            con.executescript(read_text(path))
        except sqlite3.Error as exc:
            raise InputProblem(f"Only SQLite-compatible SQL scripts can be read ({exc}).") from exc
        con.set_authorizer(None)
        return _read_sqlite_connection(con, opts.get("table"))


def _unfold(text: str) -> list[tuple[str, str, str]]:
    """Parse iCalendar / vCard content lines into (name, params, value)."""
    out = []
    for line in re.sub(r"\r?\n[ \t]", "", text).splitlines():
        head, sep, value = line.partition(":")
        if sep:
            key, _, params = head.partition(";")
            value = re.sub(r"\\([,;\\])", r"\1", value.replace("\\n", "\n").replace("\\N", "\n"))
            out.append((key.rsplit(".", 1)[-1].upper(), params, value))
    return out


def _stamp(value: str) -> str:
    m = re.fullmatch(r"(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)(Z?))?", value)
    if not m:
        return value
    y, mo, d, h, mi, s, z = m.groups()
    return f"{y}-{mo}-{d}" + (f"T{h}:{mi}:{s}{z}" if h else "")


def _read_ics(path: Path, name: str, opts: dict) -> Dataset:
    rows: list[dict] = []
    current: Optional[dict] = None
    depth = 0
    for key, _params, value in _unfold(read_text(path)):
        if key == "BEGIN" and value in ("VEVENT", "VTODO") and current is None:
            current, depth = {"type": value[1:].lower()}, 0
        elif key == "BEGIN" and current is not None:
            depth += 1
        elif key == "END" and current is not None:
            if depth:
                depth -= 1
            else:
                rows.append(current)
                current = None
        elif current is not None and not depth:
            field_name = {"DTSTART": "start", "DTEND": "end", "DUE": "due"}.get(key, key.lower())
            value = _stamp(value.removeprefix("mailto:"))
            current[field_name] = f"{current[field_name]}, {value}" if field_name in current else value
    if not rows:
        raise InputProblem("The calendar has no events.")
    return _tree_dataset(rows, name)


def _read_vcf(path: Path, name: str, opts: dict) -> Dataset:
    names = {"FN": "name", "TEL": "phone", "EMAIL": "email", "ORG": "company", "TITLE": "title",
             "ADR": "address", "BDAY": "birthday", "URL": "url", "NOTE": "note", "NICKNAME": "nickname"}
    rows: list[dict] = []
    for key, _params, value in _unfold(read_text(path)):
        if key == "BEGIN":
            rows.append({})
        elif rows and key in names and value.strip(";"):
            value = ", ".join(p for p in value.split(";") if p) if key in ("ADR", "ORG") else value
            rows[-1][names[key]] = f"{rows[-1][names[key]]}, {value}" if names[key] in rows[-1] else value
    rows = [r for r in rows if r]
    if not rows:
        raise InputProblem("The file has no contacts.")
    return _tree_dataset(rows, name)


READERS: dict[str, Callable[[Path, str, dict], Dataset]] = {
    "csv": lambda p, n, o: _read_delimited(p, n, o, ","),
    "tsv": lambda p, n, o: _read_delimited(p, n, o, "\t"),
    "xlsx": _read_xlsx,
    "xls": lambda p, n, o: _read_excel(p, n, o, "xlrd"),
    "ods": lambda p, n, o: _read_excel(p, n, o, "odf"),
    "json": _read_json, "jsonl": _read_jsonl, "yaml": _read_yaml, "toml": _read_toml,
    "ini": _read_ini, "plist": _read_plist, "xml": _read_xml,
    "html": _read_html, "md": _read_md, "txt": _read_txt,
    "parquet": _read_arrow("parquet"), "feather": _read_arrow("feather"), "orc": _read_arrow("orc"),
    "sqlite": _read_sqlite, "sql": _read_sql, "ics": _read_ics, "vcf": _read_vcf,
}
TREE_FORMATS = {"json", "jsonl", "yaml", "toml", "ini", "plist", "xml"}


# ── writers ──────────────────────────────────────────────────────────────────

def _safe_name(name: str) -> str:
    return re.sub(r'[\\/*?:"<>|\x00-\x1f]', "_", name).strip(". ") or "table"


def _one_file_each(ds: Dataset, out: Path, write: "Callable[[pd.DataFrame, Path], None]") -> list[Path]:
    """Formats that hold one table get one file per table: data__Sheet1.csv, ..."""
    if len(ds.tables) == 1:
        write(next(iter(ds.tables.values())), out)
        return [out]
    paths = []
    for name, df in ds.tables.items():
        path = out.with_name(f"{out.stem}__{_safe_name(name)}{out.suffix}")
        write(df, path)
        paths.append(path)
    record_warning(f"The source has {len(paths)} tables, so each one was written to its own file.")
    return paths


def _write_delimited(ds: Dataset, out: Path, opts: dict, delimiter: str) -> list[Path]:
    def write(df: "pd.DataFrame", path: Path) -> None:
        rows = [[_iso(_plain(v)) for v in row] for row in df.itertuples(index=False, name=None)]
        # The BOM makes Excel open accented text correctly.
        with open(path, "w", newline="", encoding="utf-8-sig" if path.suffix == ".csv" else "utf-8") as f:
            w = csv.writer(f, delimiter=delimiter)
            w.writerow([str(c) for c in df.columns])
            w.writerows([["" if v is None else v for v in row] for row in rows])
    return _one_file_each(ds, out, write)


def _write_xlsx(ds: Dataset, out: Path, opts: dict) -> list[Path]:
    import openpyxl

    from .csv_to_xlsx import _apply_number_formats, _apply_table_style, _autofit_columns, _style_header

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    used: set[str] = set()
    for name, df in ds.tables.items():
        base = title = re.sub(r"[\[\]:*?/\\]", "_", name)[:31].strip("'") or "Sheet"
        n = 1
        while title.lower() in used:
            n += 1
            title = f"{base[:27]}_{n}"
        used.add(title.lower())
        ws = wb.create_sheet(title)
        headers: list[str] = []
        for c in map(str, df.columns):  # Excel tables need unique headers
            label, k = c or "column", 1
            while label.lower() in {h.lower() for h in headers}:
                k += 1
                label = f"{c}_{k}"
            headers.append(label)
        if len(df) > 1_048_575:
            record_warning(f"'{title}' has {len(df):,} rows; Excel holds 1,048,575, so the rest were left out.")
            df = df.iloc[:1_048_575]
        ws.append(headers)
        for row in df.itertuples(index=False, name=None):
            ws.append([_excel_cell(_plain(v)) for v in row])
        df = df.set_axis(headers, axis=1)
        _style_header(ws, len(headers))
        _autofit_columns(ws, df.head(2000))
        if len(df) <= 50_000:
            _apply_number_formats(ws, df)
        ws.freeze_panes = "A2"
        if len(df):
            _apply_table_style(ws, len(df), len(headers))
    wb.save(out)
    return [out]


def _excel_cell(value: Any) -> Any:
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.replace(tzinfo=None)
    if isinstance(value, (list, dict)):
        value = _cell_text(value)
    if isinstance(value, str):
        return ILLEGAL_CHARACTERS_RE.sub("", value)[:32767]
    return value if isinstance(value, (int, float, bool, date, datetime, time, type(None))) else str(value)


def _write_ods(ds: Dataset, out: Path, opts: dict) -> list[Path]:
    import pandas as pd

    with pd.ExcelWriter(out, engine="odf") as writer:
        for name, df in ds.tables.items():
            plain = pd.DataFrame([[_excel_cell(_plain(v)) for v in r] for r in df.itertuples(index=False, name=None)],
                                 columns=[str(c) for c in df.columns], dtype=object)
            plain.to_excel(writer, sheet_name=name[:31], index=False)
    return [out]


def _json_ready(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _json_ready(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(v) for v in value]
    if isinstance(value, float) and value != value:
        return None
    if isinstance(value, bytes):
        import base64
        return base64.b64encode(value).decode("ascii")
    return _iso(value)


def _write_json(ds: Dataset, out: Path, opts: dict) -> list[Path]:
    out.write_text(json.dumps(_json_ready(dataset_tree(ds)), indent=2, ensure_ascii=False), encoding="utf-8")
    return [out]


def _write_jsonl(ds: Dataset, out: Path, opts: dict) -> list[Path]:
    def dump(rows: list, path: Path) -> None:
        path.write_text("".join(json.dumps(_json_ready(r), ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    if ds.has_tree and isinstance(ds.tree, list):
        dump(ds.tree, out)
        return [out]
    return _one_file_each(ds, out, lambda df, path: dump(_records(df), path))


def _write_yaml(ds: Dataset, out: Path, opts: dict) -> list[Path]:
    import yaml

    tree = dataset_tree(ds)
    out.write_text(yaml.safe_dump(_yaml_ready(tree), sort_keys=False, allow_unicode=True, width=120), encoding="utf-8")
    return [out]


def _yaml_ready(value: Any) -> Any:
    if isinstance(value, dict):
        return {k if isinstance(k, (str, int)) else str(k): _yaml_ready(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_yaml_ready(v) for v in value]
    if isinstance(value, str):
        return str(value)
    return value if isinstance(value, (int, float, bool, date, datetime, type(None))) else _iso(value)


def _drop_nulls(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _drop_nulls(v) for k, v in value.items() if v is not None}
    if isinstance(value, (list, tuple)):
        return [_drop_nulls(v) for v in value if v is not None]
    return value


def _write_toml(ds: Dataset, out: Path, opts: dict) -> list[Path]:
    import tomlkit

    tree = _drop_nulls(dataset_tree(ds))
    if not isinstance(tree, dict):
        tree = {next(iter(ds.tables), "items") if _is_records(tree) else "items": tree}
    # TOML needs plain values before sub-tables.
    ordered = dict(sorted(tree.items(), key=lambda kv: isinstance(kv[1], dict) or _is_records(kv[1])))
    out.write_text(tomlkit.dumps(ordered), encoding="utf-8")
    return [out]


def _write_ini(ds: Dataset, out: Path, opts: dict) -> list[Path]:
    tree = dataset_tree(ds)
    if not isinstance(tree, dict):
        tree = {f"{i + 1}": row if isinstance(row, dict) else {"value": row} for i, row in enumerate(tree)} \
            if isinstance(tree, list) else {"value": tree}
    top = {k: v for k, v in tree.items() if not isinstance(v, dict)}
    lines: list[str] = []
    for section, body in ([(None, top)] if top else []) + [(k, v) for k, v in tree.items() if isinstance(v, dict)]:
        if section is not None:
            lines.append(f"\n[{section}]")
        for key, value in _flatten(body) if body else []:
            text = "" if value is None else str(_iso(value))
            lines.append(f"{key} = " + text.replace("\n", "\n    "))
    out.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    return [out]


def _write_plist(ds: Dataset, out: Path, opts: dict) -> list[Path]:
    import plistlib

    def ready(v: Any) -> Any:
        if isinstance(v, dict):
            return {str(k): ready(x) for k, x in v.items()}
        if isinstance(v, list):
            return [ready(x) for x in v]
        return v if isinstance(v, (str, int, float, bool, bytes, datetime)) else _iso(v)
    out.write_bytes(plistlib.dumps(ready(_drop_nulls(dataset_tree(ds))), sort_keys=False))
    return [out]


def _xml_name(key: Any) -> str:
    name = re.sub(r"[^\w.\-]", "_", str(key))
    return name if re.match(r"[A-Za-z_]", name) else f"_{name}"


def _write_xml(ds: Dataset, out: Path, opts: dict) -> list[Path]:
    from lxml import etree

    def fill(el: Any, value: Any) -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                if str(k).startswith("@") and not isinstance(v, (dict, list)):
                    el.set(_xml_name(str(k)[1:]), "" if v is None else str(_iso(v)))
                elif k == "#text":
                    el.text = str(v)
                else:
                    for item in v if isinstance(v, list) else [v]:
                        fill(etree.SubElement(el, _xml_name(k)), item)
        elif isinstance(value, list):
            for item in value:
                fill(etree.SubElement(el, "item"), item)
        elif value is not None:
            text = str(value).lower() if isinstance(value, bool) else str(_iso(value))
            el.text = re.sub(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", text)

    tree = dataset_tree(ds)
    if isinstance(tree, dict) and len(tree) == 1 and not isinstance(next(iter(tree.values())), list):
        (tag, tree), = tree.items()
        root = etree.Element(_xml_name(tag))
    else:
        root = etree.Element("data")
        if isinstance(tree, list):
            tree = {"row" if _is_records(tree) else "item": tree}
    fill(root, tree)
    out.write_bytes(etree.tostring(root, pretty_print=True, xml_declaration=True, encoding="UTF-8"))
    return [out]


def _table_like(ds: Dataset) -> bool:
    """Would people rather see this as tables than as nested text?"""
    if not ds.has_tree:
        return True
    tree = ds.tree
    while isinstance(tree, dict) and len(tree) == 1:
        tree = next(iter(tree.values()))
    return _is_records(tree) and all(not isinstance(v, (dict, list)) for r in tree[:50] for v in r.values())


def _display(value: Any) -> str:
    value = _iso(_plain(value))
    if value is None:
        return ""
    return f"{value:,.10g}" if isinstance(value, float) else str(value)


def _write_html(ds: Dataset, out: Path, opts: dict) -> list[Path]:
    from .text import code_block, html_page

    parts: list[str] = []
    if not _table_like(ds):
        parts.append(code_block(json.dumps(_json_ready(ds.tree), indent=2, ensure_ascii=False), "json"))
    else:
        for name, df in ds.tables.items():
            if len(ds.tables) > 1:
                parts.append(f"<h2>{html_lib.escape(name)}</h2>")
            numeric = [str(t) in ("int64", "Int64", "float64", "Float64") for t in df.dtypes]
            head = "".join(f"<th>{html_lib.escape(str(c))}</th>" for c in df.columns)
            body = "\n".join(
                "<tr>" + "".join(f"<td{' class=num' if n else ''}>{html_lib.escape(_display(v))}</td>"
                                 for v, n in zip(row, numeric)) + "</tr>"
                for row in df.itertuples(index=False, name=None))
            parts.append(f"<table><thead><tr>{head}</tr></thead><tbody>\n{body}\n</tbody></table>")
    widest = max((len(df.columns) for df in ds.tables.values()), default=0)
    out.write_text(html_page("\n".join(parts), title=out.stem, landscape=widest > 7), encoding="utf-8")
    return [out]


def _write_md(ds: Dataset, out: Path, opts: dict) -> list[Path]:
    if not _table_like(ds):
        out.write_text("```json\n" + json.dumps(_json_ready(ds.tree), indent=2, ensure_ascii=False) + "\n```\n", encoding="utf-8")
        return [out]
    cell = lambda v: _display(v).replace("|", "\\|").replace("\n", "<br>")  # noqa: E731
    parts = []
    for name, df in ds.tables.items():
        lines = [f"## {name}\n"] if len(ds.tables) > 1 else []
        lines.append("| " + " | ".join(cell(str(c)) for c in df.columns) + " |")
        lines.append("|" + "|".join(" ---: " if str(t) in ("int64", "Int64", "float64", "Float64") else " --- " for t in df.dtypes) + "|")
        lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in df.itertuples(index=False, name=None)]
        parts.append("\n".join(lines))
    out.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    return [out]


def _write_txt(ds: Dataset, out: Path, opts: dict) -> list[Path]:
    if not _table_like(ds):
        text = json.dumps(_json_ready(ds.tree), indent=2, ensure_ascii=False)
    else:
        blocks = []
        for name, df in ds.tables.items():
            rows = [[str(c) for c in df.columns]] + [[_display(v).replace("\n", " ") for v in r] for r in df.itertuples(index=False, name=None)]
            widths = [min(60, max(len(r[i]) for r in rows)) for i in range(len(rows[0]))]
            lines = ["  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in rows]
            lines.insert(1, "  ".join("-" * w for w in widths))
            blocks.append((f"{name}\n\n" if len(ds.tables) > 1 else "") + "\n".join(lines))
        text = "\n\n\n".join(blocks)
    out.write_text(text + "\n", encoding="utf-8")
    return [out]


def _write_arrow(kind: str) -> Callable[[Dataset, Path, dict], list[Path]]:
    def write_one(df: "pd.DataFrame", path: Path) -> None:
        df = df.copy()
        df.columns = [str(c) for c in df.columns]
        for i in range(len(df.columns)):  # columnar formats need one type per column
            col = df.iloc[:, i]
            if col.dtype == object and len({type(v) for v in col.dropna()}) > 1:
                df.isetitem(i, col.map(lambda v: None if _plain(v) is None else str(_iso(_plain(v)))))
        df = df.reset_index(drop=True)
        getattr(df, f"to_{kind}")(path)

    return lambda ds, out, opts: _one_file_each(ds, out, write_one)


def _sql_ready(value: Any) -> Any:
    value = _plain(value)
    if isinstance(value, (list, dict)):
        return _cell_text(value)
    return int(value) if isinstance(value, bool) else _iso(value)


def _fill_database(con: Any, ds: Dataset, only_name: Optional[str]) -> None:
    quote = lambda n: '"' + str(n).replace('"', '""') + '"'  # noqa: E731
    for name, df in ds.tables.items():
        table = only_name if only_name and len(ds.tables) == 1 else name
        kinds = {"i": "INTEGER", "u": "INTEGER", "f": "REAL", "b": "INTEGER"}
        cols, seen = [], set()
        for c, t in zip(map(str, df.columns), df.dtypes):
            label, k = c, 1
            while label.lower() in seen:
                k += 1
                label = f"{c}_{k}"
            seen.add(label.lower())
            cols.append(f"{quote(label)} {kinds.get(getattr(t, 'kind', 'O'), 'TEXT')}")
        con.execute(f"DROP TABLE IF EXISTS {quote(table)}")
        con.execute(f"CREATE TABLE {quote(table)} ({', '.join(cols)})")
        con.executemany(f"INSERT INTO {quote(table)} VALUES ({', '.join('?' * len(cols))})",
                        [[_sql_ready(v) for v in row] for row in df.itertuples(index=False, name=None)])
    con.commit()


def _write_sqlite(ds: Dataset, out: Path, opts: dict) -> list[Path]:
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(out)) as con:
        _fill_database(con, ds, opts.get("table"))
    return [out]


def _write_sql(ds: Dataset, out: Path, opts: dict) -> list[Path]:
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(":memory:")) as con:
        _fill_database(con, ds, opts.get("table"))
        out.write_text("\n".join(con.iterdump()) + "\n", encoding="utf-8")
    return [out]


WRITERS: dict[str, Callable[[Dataset, Path, dict], list[Path]]] = {
    "csv": lambda d, p, o: _write_delimited(d, p, o, o.get("delimiter") or ","),
    "tsv": lambda d, p, o: _write_delimited(d, p, o, "\t"),
    "xlsx": _write_xlsx, "ods": _write_ods,
    "json": _write_json, "jsonl": _write_jsonl, "yaml": _write_yaml, "toml": _write_toml,
    "ini": _write_ini, "plist": _write_plist, "xml": _write_xml,
    "html": _write_html, "md": _write_md, "txt": _write_txt,
    "parquet": _write_arrow("parquet"), "feather": _write_arrow("feather"), "orc": _write_arrow("orc"),
    "sqlite": _write_sqlite, "sql": _write_sql,
}


# ── conversion & registration ────────────────────────────────────────────────

def convert_table(input_path: Path, output_path: Path, *, src: str, dst: str, **opts: Any) -> ConversionResult:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    ds = READERS[src](Path(input_path), Path(input_path).stem, opts)
    wanted = opts.get("sheet") or (opts.get("table") if src not in ("sqlite", "sql") else None)
    if wanted and dst not in ("sqlite", "sql"):
        match = {k: v for k, v in ds.tables.items() if k.lower() == str(wanted).lower()}
        if not match:
            raise InputProblem(f"No table named {wanted!r}. Found: {', '.join(ds.tables)}")
        ds = Dataset(match)
    outputs = WRITERS[dst](ds, output_path, opts)
    return ConversionResult(output=outputs[0], outputs=outputs, rows=sum(len(df) for df in ds.tables.values()))


_IN_TEXT = [
    OptionSpec("delimiter", ("-d", "--delimiter"), "Field separator. Detected automatically if omitted."),
    OptionSpec("encoding", ("-e", "--encoding"), "Text encoding of the input. Detected automatically if omitted."),
    OptionSpec("infer_types", ("--no-infer",), "Keep every value as text instead of detecting numbers and dates.",
               default=True, action="store_false"),
]
_PICK = [OptionSpec("table", ("--table", "--sheet"), "Only convert this table or sheet.")]

_DOC_LIKE = {"html", "md", "txt"}
_LOSES_TYPES = {"csv", "tsv", "ini"}
_TABLE_TARGETS = {"csv", "tsv", "xlsx", "ods", "json", "sqlite", "parquet"}


def _register_all() -> None:
    for src in READERS:
        for dst in WRITERS:
            if src == dst or (src in _DOC_LIKE and dst not in _TABLE_TARGETS):
                continue
            nested_to_flat = src in TREE_FORMATS and dst not in TREE_FORMATS
            if src in _DOC_LIKE:
                loss, caveats = "structural_loss", (("each line becomes a row unless the text has columns",) if src == "txt"
                                                   else ("only the tables in the document are converted",))
            elif dst == "txt":
                loss, caveats = "structural_loss", ()
            elif dst in _DOC_LIKE:
                loss, caveats = "lossless", ()
            elif nested_to_flat:
                loss, caveats = "metadata_loss", ("nested values are flattened into columns",)
            elif dst in _LOSES_TYPES:
                loss, caveats = "metadata_loss", ()
            else:
                loss, caveats = "lossless", ()

            def run(i: Path, o: Path, _s: str = src, _d: str = dst, **opts: Any) -> ConversionResult:
                return convert_table(i, o, src=_s, dst=_d, **opts)

            register(
                src, dst, backend="native", family="data", description=f"{src} → {dst}",
                lossiness=loss, caveats=caveats,
                intent="extract" if src in _DOC_LIKE else "convert",
                options=(_IN_TEXT if src in ("csv", "tsv") else []) + _PICK,
                multi_output=dst in ("csv", "tsv", "parquet", "feather", "orc", "jsonl"),
                priority=12,
            )(run)


_register_all()
