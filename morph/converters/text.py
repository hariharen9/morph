"""
converters/text.py — plain text, source code, Markdown, HTML and email.

Pure Python, so basic document conversion works before pandoc or anything else
is installed. Also home of the page design used whenever morph renders a PDF.
"""

from __future__ import annotations

import html as html_lib
import json
import re
from pathlib import Path
from typing import Any, Optional

from ..context import InputProblem, record_warning
from ..formats import CODE_FORMATS
from ..registry import ConversionResult, OptionSpec, register

PAGE_CSS = """
@page { size: A4; margin: 20mm 18mm 18mm; @bottom-center { content: counter(page) " / " counter(pages); font: 8.5pt sans-serif; color: #8a8f98; } }
@page landscape { size: A4 landscape; margin: 14mm; }
html { font-size: 10.5pt; }
body { font-family: "Segoe UI", "Helvetica Neue", Helvetica, Arial, "Noto Sans", "DejaVu Sans", sans-serif; line-height: 1.55; color: #1c1f24; max-width: 52rem; margin: 0 auto; }
body.landscape { page: landscape; max-width: none; }
@media screen { body { padding: 2.5rem 1.5rem; } }
@media print { body { max-width: none; } }
h1, h2, h3, h4 { line-height: 1.25; margin: 1.5em 0 .5em; break-after: avoid; }
h1 { font-size: 1.9em; } h2 { font-size: 1.45em; } h3 { font-size: 1.2em; }
h1:first-child, h2:first-child { margin-top: 0; }
p, li { overflow-wrap: anywhere; }
img, svg { max-width: 100%; height: auto; }
a { color: #0b57d0; }
table { border-collapse: collapse; width: 100%; margin: 1em 0; font-size: .92em; }
thead { display: table-header-group; } tr { break-inside: avoid; }
th { text-align: left; background: #eef1f5; font-weight: 600; }
th, td { border: 1px solid #d5dae1; padding: .4em .6em; vertical-align: top; overflow-wrap: anywhere; }
td.num { text-align: right; font-variant-numeric: tabular-nums; }
code, pre { font-family: "Cascadia Mono", Consolas, Menlo, "DejaVu Sans Mono", monospace; font-size: .9em; }
pre { background: #f6f7f9; border: 1px solid #e3e6eb; border-radius: 4px; padding: .8em 1em; white-space: pre-wrap; overflow-wrap: anywhere; }
blockquote { margin: 1em 0; padding: .1em 1em; border-left: 3px solid #c9ced6; color: #4a4f57; }
.plain { white-space: pre-wrap; overflow-wrap: anywhere; font: inherit; background: none; border: 0; padding: 0; }
.mail-head { border-bottom: 1px solid #d5dae1; margin-bottom: 1.5em; padding-bottom: 1em; }
.mail-head div { margin: .15em 0; } .mail-head b { display: inline-block; min-width: 4.5em; color: #5b616a; }
"""


def html_page(body: str, *, title: str = "", landscape: bool = False, head: str = "") -> str:
    cls = ' class="landscape"' if landscape else ""
    return (f'<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{html_lib.escape(title)}</title>\n<style>{PAGE_CSS}</style>\n{head}</head>\n<body{cls}>\n{body}\n</body>\n</html>\n")


def code_block(source: str, language: str) -> str:
    """Syntax-highlighted code as self-contained HTML."""
    try:
        from pygments import highlight
        from pygments.formatters import HtmlFormatter
        from pygments.lexers import get_lexer_by_name
        from pygments.util import ClassNotFound

        aliases = {"cs": "csharp", "ps1": "powershell", "rs": "rust", "rb": "ruby", "kt": "kotlin", "pl": "perl", "bat": "batch"}
        try:
            lexer = get_lexer_by_name(aliases.get(language, language), stripnl=False)
        except ClassNotFound:
            return f"<pre>{html_lib.escape(source)}</pre>"
        return highlight(source, lexer, HtmlFormatter(noclasses=True, nobackground=True, style="friendly"))
    except ImportError:
        return f"<pre>{html_lib.escape(source)}</pre>"


def markdown_to_html(source: str) -> str:
    import mistune

    render = mistune.create_markdown(escape=False, plugins=["table", "strikethrough", "footnotes", "task_lists", "url"])
    return str(render(re.sub(r"\A---\n.*?\n---\n", "", source, flags=re.S)))


_BLOCKS = {"p", "div", "section", "article", "header", "footer", "main", "aside", "nav", "ul", "ol", "table", "pre", "figure",
           "blockquote", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "dl", "dt", "dd", "form", "address", "hr", "li"}


def parse_html(markup: str) -> Any:
    from lxml import html as lxml_html

    root = lxml_html.fromstring(markup.encode("utf-8"), parser=lxml_html.HTMLParser(encoding="utf-8"))
    for el in root.xpath("//script|//style|//noscript|//template|//comment()"):
        el.drop_tree()
    return root


def html_to_text(markup: str) -> str:
    """Readable plain text: paragraphs, bullets and aligned table cells survive."""
    out: list[str] = []

    def add(text: Optional[str], pre: bool) -> None:
        if text:
            out.append(text if pre else re.sub(r"\s+", " ", text))

    def walk(el: Any, pre: bool, depth: int) -> None:
        tag = el.tag if isinstance(el.tag, str) else ""
        if tag in ("head", "title"):
            return
        if tag == "br":
            out.append("\n")
        if tag in _BLOCKS:
            out.append("\n" if tag in ("li", "tr", "dt", "dd") else "\n\n")
        if tag == "li":
            parent = el.getparent()
            ordered = parent is not None and parent.tag == "ol"
            index = [c for c in parent if c.tag == "li"].index(el) + 1 if ordered else 0
            out.append("  " * depth + (f"{index}. " if ordered else "- "))
        inner = pre or tag == "pre"
        add(el.text, inner)
        for child in el:
            walk(child, inner, depth + (tag in ("ul", "ol") and depth >= 0 and el.getparent() is not None and el.getparent().tag == "li"))
            if tag == "tr" and child.tag in ("td", "th"):
                out.append("\t")
            add(child.tail, inner)
        if tag in _BLOCKS and tag not in ("li", "tr"):
            out.append("\n\n")

    walk(parse_html(markup), False, 0)
    text = "".join(out)
    text = re.sub(r"[ \t]+\n", "\n", re.sub(r"\n +(?![ \-\d])", "\n", text))
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


def text_to_html(source: str, title: str) -> str:
    """Plain text keeps its own line breaks; only blank lines separate paragraphs."""
    source = source.replace("\r\n", "\n").replace("\x0c", "\n\n").expandtabs(4)
    aligned = len(re.findall(r"\S {3,}\S", source)) > 3  # columns drawn with spaces need a fixed-width font
    if aligned:
        return html_page(f"<pre>{html_lib.escape(source)}</pre>", title=title)
    paragraphs = [p.strip("\n") for p in re.split(r"\n\s*\n", source) if p.strip()]
    body = "\n".join("<p>" + html_lib.escape(p).replace("\n", "<br>\n") + "</p>" for p in paragraphs)
    return html_page(body, title=title)


# ── converters ───────────────────────────────────────────────────────────────

def _read(path: Path) -> str:
    from .tabular import read_text

    return read_text(path).replace("\r\n", "\n")


def _done(path: Path, text: str) -> ConversionResult:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return ConversionResult(output=path)


@register("txt", "html", backend="native", family="document", description="txt → html (keeps line breaks)", priority=16)
def txt_to_html(i: Path, o: Path, **_: Any) -> ConversionResult:
    return _done(o, text_to_html(_read(i), i.stem))


@register("txt", "md", backend="native", family="document", description="txt → md (keeps line breaks)", priority=16)
def txt_to_md(i: Path, o: Path, **_: Any) -> ConversionResult:
    return _done(o, re.sub(r"(?<=\S)\n(?=\S)", "  \n", _read(i).strip()) + "\n")


@register("md", "html", backend="native", family="document", description="md → html (built in)", priority=6)
def md_to_html(i: Path, o: Path, **_: Any) -> ConversionResult:
    return _done(o, html_page(markdown_to_html(_read(i)), title=i.stem))


@register("md", "txt", backend="native", family="document", description="md → txt (built in)", priority=6, lossiness="structural_loss")
def md_to_txt(i: Path, o: Path, **_: Any) -> ConversionResult:
    return _done(o, html_to_text(markdown_to_html(_read(i))))


@register("html", "txt", backend="native", family="document", description="html → txt", priority=12, lossiness="structural_loss")
def html_to_txt(i: Path, o: Path, **_: Any) -> ConversionResult:
    return _done(o, html_to_text(_read(i)))


@register("html", "md", backend="markdownify", family="document", description="html → md (keeps tables, links and headings)", priority=20,
          options=[OptionSpec("engine", ("--engine",), "'markdownify' keeps the whole page; 'trafilatura' keeps only the article.",
                              default="markdownify", choices=("markdownify", "trafilatura"))])
def html_to_md(i: Path, o: Path, *, engine: str = "markdownify", **_: Any) -> ConversionResult:
    markup = _read(i)
    if engine == "trafilatura":
        import trafilatura

        article = trafilatura.extract(markup, output_format="markdown", include_tables=True)
        if article:
            return _done(o, article + "\n")
        record_warning("No article found in the page, so the whole page was converted.")
    return _done(o, clean_markdown(markup))


def clean_markdown(markup: str) -> str:
    import markdownify
    from lxml import html as lxml_html

    root = parse_html(markup)
    for head in root.xpath("//head"):
        head.drop_tree()
    text = markdownify.markdownify(lxml_html.tostring(root, encoding="unicode"), heading_style="ATX", bullets="-")
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


# ── source code ──────────────────────────────────────────────────────────────

def _code_to_html(i: Path, o: Path, *, language: str) -> ConversionResult:
    return _done(o, html_page(f"<h2>{html_lib.escape(i.name)}</h2>\n{code_block(_read(i), language)}", title=i.name))


def _code_to_md(i: Path, o: Path, *, language: str) -> ConversionResult:
    source = _read(i)
    fence = "`" * max(3, max((len(m) for m in re.findall(r"`+", source)), default=0) + 1)
    return _done(o, f"# {i.name}\n\n{fence}{language}\n{source.rstrip()}\n{fence}\n")


for _lang, _name in CODE_FORMATS.items():
    register(_lang, "html", backend="pygments", family="document", description=f"{_name} → html (syntax highlighted)", priority=12)(
        lambda i, o, _l=_lang, **_: _code_to_html(i, o, language=_l))
    register(_lang, "md", backend="native", family="document", description=f"{_name} → md (code block)", priority=12)(
        lambda i, o, _l=_lang, **_: _code_to_md(i, o, language=_l))
    register(_lang, "txt", backend="native", family="document", description=f"{_name} → txt", priority=12)(
        lambda i, o, **_: _done(o, _read(i)))


@register("py", "ipynb", backend="native", family="document", description="py → ipynb (cells split at '# %%')", priority=14)
def py_to_ipynb(i: Path, o: Path, **_: Any) -> ConversionResult:
    cells = []
    for chunk in re.split(r"^# ?(?:%%|In\[[\d ]*\]:?).*\n?", _read(i), flags=re.M):
        if not chunk.strip():
            continue
        lines = chunk.strip("\n").splitlines(keepends=True)
        if all(ln.startswith("#") for ln in lines if ln.strip()):
            cells.append({"cell_type": "markdown", "metadata": {}, "source": [re.sub(r"^# ?", "", ln) for ln in lines]})
        else:
            cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": lines})
    for n, cell in enumerate(cells):
        cell["id"] = f"cell-{n}"
    return _done(o, json.dumps({
        "cells": cells, "nbformat": 4, "nbformat_minor": 5,
        "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                     "language_info": {"name": "python"}},
    }, indent=1))


@register("ipynb", "py", backend="native", family="document", description="ipynb → py (cells marked with '# %%')", priority=16)
def ipynb_to_py(i: Path, o: Path, **_: Any) -> ConversionResult:
    try:
        notebook = json.loads(_read(i))
        cells = notebook.get("cells") or [c for ws in notebook.get("worksheets", []) for c in ws["cells"]]
    except (ValueError, AttributeError) as exc:
        raise InputProblem("This is not a valid notebook.") from exc
    parts = []
    for cell in cells:
        source = cell.get("source", cell.get("input", ""))
        source = "".join(source) if isinstance(source, list) else source
        if not source.strip():
            continue
        if cell.get("cell_type") == "code":
            # Magics and shell lines are not Python; keep them as comments.
            parts.append("# %%\n" + re.sub(r"(?m)^(\s*)([%!].*)$", r"\1# \2", source.rstrip()))
        else:
            parts.append("# %% [markdown]\n" + "\n".join(("# " + ln).rstrip() for ln in source.splitlines()))
    return _done(o, "\n\n".join(parts) + "\n")


# ── email ────────────────────────────────────────────────────────────────────

@register("eml", "html", backend="native", family="document", description="eml → html (headers, body and inline images)", priority=14)
def eml_to_html(i: Path, o: Path, **_: Any) -> ConversionResult:
    import base64
    from email import policy
    from email.parser import BytesParser

    msg = BytesParser(policy=policy.default).parsebytes(i.read_bytes())
    if not msg.keys():
        raise InputProblem("This does not look like an email message.")
    esc = lambda v: html_lib.escape(str(v))  # noqa: E731
    head = "".join(f"<div><b>{h}</b> {esc(msg[h])}</div>" for h in ("From", "To", "Cc", "Date") if msg[h])
    part = msg.get_body(preferencelist=("html", "plain"))
    body = ""
    if part is not None:
        content = part.get_content()
        if part.get_content_subtype() == "html":
            m = re.search(r"<body[^>]*>(.*)</body>", content, flags=re.S | re.I)
            body = re.sub(r"<script.*?</script>", "", m.group(1) if m else content, flags=re.S | re.I)
            for sub in msg.walk():
                cid = (sub.get("Content-ID") or "").strip("<> ")
                if cid and sub.get_content_maintype() == "image":
                    data = base64.b64encode(sub.get_payload(decode=True) or b"").decode("ascii")
                    body = body.replace(f"cid:{cid}", f"data:{sub.get_content_type()};base64,{data}")
        else:
            body = f'<pre class="plain">{esc(content)}</pre>'
    names = [a.get_filename() for a in msg.iter_attachments() if a.get_filename()]
    if names:
        body += "<hr><p><b>Attachments:</b> " + ", ".join(map(esc, names)) + "</p>"
        record_warning(f"Attachments are listed but not included: {', '.join(names[:5])}")
    title = str(msg["Subject"] or "(no subject)")
    return _done(o, html_page(f'<div class="mail-head"><h2>{esc(title)}</h2>{head}</div>{body}', title=title))


# ── Word documents without pandoc ────────────────────────────────────────────

def _docx_to_html(i: Path, o: Path, **_: Any) -> ConversionResult:
    import docx
    from docx.table import Table

    esc = html_lib.escape

    def paragraph(p: Any) -> str:
        text = ""
        for run in p.runs:
            piece = esc(run.text).replace("\n", "<br>")
            for on, tag in ((run.bold, "b"), (run.italic, "i"), (run.underline, "u")):
                piece = f"<{tag}>{piece}</{tag}>" if on and piece.strip() else piece
            text += piece
        style = (p.style.name if p.style is not None else "").lower()
        level = re.match(r"heading (\d)", style)
        if style == "title" or level:
            n = int(level.group(1)) if level else 1
            return f"<h{min(n, 6)}>{text}</h{min(n, 6)}>"
        if "list" in style:
            return f"<ul><li>{text}</li></ul>"
        return f"<p>{text}</p>" if text else ""

    parts = []
    for block in docx.Document(str(i)).iter_inner_content():
        if isinstance(block, Table):
            rows = ["<tr>" + "".join(f"<td>{esc(c.text)}</td>" for c in r.cells) + "</tr>" for r in block.rows]
            parts.append("<table>" + "".join(rows) + "</table>")
        else:
            parts.append(paragraph(block))
    return _done(o, html_page("\n".join(filter(None, parts)).replace("</ul>\n<ul>", ""), title=i.stem))


def _html_to_docx(i: Path, o: Path, **_: Any) -> ConversionResult:
    import docx

    document = docx.Document()

    def runs(target: Any, el: Any, fmt: frozenset = frozenset()) -> None:
        def add(text: Optional[str]) -> None:
            text = re.sub(r"\s+", " ", text or "")
            if text:
                run = target.add_run(text)
                run.bold, run.italic = "b" in fmt or None, "i" in fmt or None
        add(el.text)
        for child in el:
            tag = child.tag if isinstance(child.tag, str) else ""
            if tag == "br":
                target.add_run("\n")
            elif tag not in ("ul", "ol", "table"):
                runs(target, child, fmt | ({"b"} if tag in ("b", "strong", "th") else {"i"} if tag in ("i", "em") else set()))
            add(child.tail)

    def walk(el: Any, depth: int = 0) -> None:
        tag = el.tag if isinstance(el.tag, str) else ""
        if tag in ("head", "title"):
            return
        if re.fullmatch(r"h[1-6]", tag):
            runs(document.add_heading(level=int(tag[1])), el)
        elif tag in ("p", "dt", "dd", "address", "figcaption"):
            runs(document.add_paragraph(), el)
        elif tag == "pre":
            document.add_paragraph().add_run(el.text_content()).font.name = "Consolas"
        elif tag == "li":
            ordered = el.getparent().tag == "ol"
            runs(document.add_paragraph(style="List Number" if ordered else "List Bullet"), el)
            for child in el:
                if child.tag in ("ul", "ol"):
                    walk(child, depth + 1)
        elif tag == "table":
            grid = [[c for c in tr if c.tag in ("td", "th")] for tr in el.iter("tr")]
            width = max((len(r) for r in grid), default=0)
            if width:
                table = document.add_table(rows=len(grid), cols=width, style="Table Grid")
                for r, row in enumerate(grid):
                    for c, cell in enumerate(row):
                        runs(table.cell(r, c).paragraphs[0], cell)
        else:
            if (el.text or "").strip():
                document.add_paragraph(re.sub(r"\s+", " ", el.text).strip())
            for child in el:
                walk(child, depth)
                if (child.tail or "").strip():
                    document.add_paragraph(re.sub(r"\s+", " ", child.tail).strip())

    walk(parse_html(_read(i)))
    o.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(o))
    return ConversionResult(output=o)


register("docx", "html", backend="python-docx", family="document", description="docx → html (built in)", priority=5,
         lossiness="metadata_loss", requires_module="docx")(_docx_to_html)
register("html", "docx", backend="python-docx", family="document", description="html → docx (built in)", priority=5,
         lossiness="metadata_loss", requires_module="docx")(_html_to_docx)
