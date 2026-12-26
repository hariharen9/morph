"""
converters/web.py — extract clean documents from URLs.

Two extraction engines are available for URL → Markdown/text:

  trafilatura (default) — great for article-style pages; strips boilerplate
  markdownify           — structure-preserving HTML→MD; better for docs sites,
                          tables, and pages trafilatura mangles.

Use --engine markdownify to switch engines on any url→md or html→md route.
"""

from __future__ import annotations

from pathlib import Path

import trafilatura

from ..context import record_command, record_warning
from ..registry import ConversionResult, OptionSpec, register

_ENGINE_OPT = OptionSpec(
    "engine", ("--engine",),
    "Extraction engine: 'trafilatura' (default, best for articles) or "
    "'markdownify' (better for docs/tables/structured pages).",
    default="trafilatura",
)
_JS_OPT = OptionSpec(
    "js", ("--js",),
    "Use headless browser (crawl4ai/Playwright) to render JavaScript before extracting.",
    default=False, action="store_true",
)


def _markdownify_html(html: str) -> str:
    try:
        import markdownify
    except ImportError:
        raise RuntimeError(
            "markdownify is required for --engine markdownify.\n"
            "Install it with: pip install markdownify"
        )
    return markdownify.markdownify(html, heading_style="ATX", strip=["script", "style"])


def _fetch_static(url: str, output_format: str) -> str:
    downloaded = trafilatura.fetch_url(url)
    if not downloaded:
        raise RuntimeError(f"Failed to fetch {url}")

    if output_format == "html_raw":
        return downloaded

    result = trafilatura.extract(downloaded, output_format=output_format)
    if not result:
        raise RuntimeError(f"Failed to extract content from {url} (it might be empty or a captcha)")
    return result


def _fetch_dynamic(url: str, output_format: str) -> str:
    import asyncio

    try:
        from crawl4ai import AsyncWebCrawler
    except ImportError:
        raise RuntimeError("crawl4ai is required for --js, but it's not installed. Run: pip install morphconv[web]")

    async def run():
        async with AsyncWebCrawler() as crawler:
            return await crawler.arun(url)

    result = asyncio.run(run())
    if not result.success:
        raise RuntimeError(f"Failed to crawl {url} with JS: {result.error_message}")

    if output_format == "markdown":
        return result.markdown
    if output_format == "html_raw":
        return result.html

    # for txt and xml, fallback to trafilatura but feed it the JS-rendered HTML
    content = trafilatura.extract(result.html, output_format=output_format)
    if not content:
        raise RuntimeError(f"Failed to extract {output_format} from JS-rendered content.")
    return content


@register("url", "md", backend="trafilatura", family="web",
          description="url -> md (clean article)",
          options=[_ENGINE_OPT, _JS_OPT])
def url_to_md(input_path: str | Path, output_path: Path, **options) -> ConversionResult:
    url = str(input_path)
    engine = options.get("engine", "trafilatura")
    use_js = bool(options.get("js", False))
    record_command([engine if not use_js else "crawl4ai", url, str(output_path)])

    if engine == "markdownify":
        html = _fetch_dynamic(url, "html_raw") if use_js else _fetch_static(url, "html_raw")
        content = _markdownify_html(html)
    else:
        content = _fetch_dynamic(url, "markdown") if use_js else _fetch_static(url, "markdown")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    return ConversionResult(output=output_path)


@register("url", "txt", backend="trafilatura", family="web",
          description="url -> txt (clean article)",
          options=[_JS_OPT])
def url_to_txt(input_path: str | Path, output_path: Path, **options) -> ConversionResult:
    url = str(input_path)
    use_js = bool(options.get("js", False))
    record_command(["crawl4ai" if use_js else "trafilatura", url, str(output_path)])
    content = _fetch_dynamic(url, "txt") if use_js else _fetch_static(url, "txt")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    return ConversionResult(output=output_path)


@register("url", "xml", backend="trafilatura", family="web",
          description="url -> xml (clean article tree)",
          options=[_JS_OPT])
def url_to_xml(input_path: str | Path, output_path: Path, **options) -> ConversionResult:
    url = str(input_path)
    use_js = bool(options.get("js", False))
    record_command(["crawl4ai" if use_js else "trafilatura", url, str(output_path)])
    content = _fetch_dynamic(url, "xml") if use_js else _fetch_static(url, "xml")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    return ConversionResult(output=output_path)


@register("url", "html", backend="trafilatura", family="web",
          description="url -> html (raw dump)",
          options=[_JS_OPT])
def url_to_html(input_path: str | Path, output_path: Path, **options) -> ConversionResult:
    url = str(input_path)
    use_js = bool(options.get("js", False))
    record_command(["crawl4ai" if use_js else "trafilatura", url, str(output_path)])
    content = _fetch_dynamic(url, "html_raw") if use_js else _fetch_static(url, "html_raw")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    return ConversionResult(output=output_path)


# ── html → md  (local HTML file → Markdown, with engine choice) ──────────

@register("html", "md", backend="markdownify",
          family="document",
          description="html -> md (structure-preserving, markdownify)",
          options=[_ENGINE_OPT],
          priority=20)
def html_to_md(input_path: Path, output_path: Path, **options) -> ConversionResult:
    """Convert a local HTML file to Markdown.

    Default engine is markdownify (preserves tables, headings, code blocks
    faithfully). Pass --engine trafilatura for article-style boilerplate removal.
    """
    engine = options.get("engine", "markdownify")
    html = input_path.read_text(encoding="utf-8", errors="replace")

    if engine == "trafilatura":
        content = trafilatura.extract(html, output_format="markdown") or ""
        if not content:
            record_warning("trafilatura extracted empty content; try --engine markdownify.")
    else:
        content = _markdownify_html(html)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    return ConversionResult(output=output_path)
