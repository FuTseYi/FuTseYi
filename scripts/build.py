#!/usr/bin/env python3
"""Generate a static Blog archive from posts/*/index.md.

Dependencies: Python 3.12 + Python-Markdown 3.x (installed by GitHub Actions).
Pagefind indexes the generated HTML after this script runs.
"""
from __future__ import annotations
import json
import hashlib
from calendar import month_name
from functools import cache
from itertools import groupby
import re
import shutil
import subprocess
import sys
import unicodedata
from datetime import date, datetime, time, timezone
from email.utils import format_datetime
from html import escape, unescape
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape as xml_escape

try:
    from markdown.extensions.fenced_code import FencedBlockPreprocessor
    from markdown.treeprocessors import Treeprocessor
except ImportError:  # Allow preview.py to import build before installing requirements.
    FencedBlockPreprocessor = object
    Treeprocessor = object

if __package__:
    from .blog_index import post_tags, read_posts
    from .site_metadata import canonical_page_url, image_dimensions, load_site_metadata, render_homepage, render_social_metadata, site_url
else:
    from blog_index import post_tags, read_posts
    from site_metadata import canonical_page_url, image_dimensions, load_site_metadata, render_homepage, render_social_metadata, site_url

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "posts"
OUTPUT = ROOT / "blog"
SITE_METADATA = load_site_metadata(ROOT)
SITE = SITE_METADATA["origin"]
SOURCE_REPOSITORY = "https://github.com/FuTseYi/FuTseYi"
META_CALENDAR_ICON = '<svg class="meta-icon" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="18" rx="2.5"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>'
META_EDIT_ICON = '<svg class="meta-icon" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.375 2.625a2.121 2.121 0 1 1 3 3L12 15l-4 1 1-4Z"/></svg>'

class ArticleText(Treeprocessor):
    """Render image alternatives and external links consistently."""

    def run(self, root):
        for image in root.iter("img"):
            if not image.get("alt", "").strip():
                filename = Path(unquote(urlsplit(image.get("src", "")).path)).stem
                fallback = re.sub(r"[-_]+", " ", filename).strip()
                if fallback:
                    image.set("alt", fallback)

        for link in root.iter("a"):
            href = link.get("href", "")
            if href and not len(link) and not (link.text or "").strip():
                link.text = href
            url = urlsplit(urljoin(SITE, href))
            if url.scheme in {"http", "https"} and url.netloc != urlsplit(SITE).netloc:
                link.set("target", "_blank")
                rel = dict.fromkeys([*link.get("rel", "").split(), "noopener", "noreferrer"])
                link.set("rel", " ".join(rel))


def _visual_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in {"W", "F"} else 1 for ch in text)


def _cell_text(cell: ET.Element) -> str:
    return "".join(cell.itertext()).strip()


def _is_empty_cell(cell: ET.Element) -> bool:
    return not _cell_text(cell) and len(cell) == 0


def _add_class(element: ET.Element, name: str) -> None:
    classes = element.get("class", "").split()
    if name not in classes:
        classes.append(name)
        element.set("class", " ".join(classes))


class ArticleTables(Treeprocessor):
    def run(self, root):
        for parent in list(root.iter()):
            for index, table in enumerate(list(parent)):
                if table.tag != "table":
                    continue
                headers = table.findall("./thead/tr/th")
                for header in headers:
                    header.attrib.setdefault("scope", "col")

                group_cells: list[ET.Element] = []
                data_rows: list[tuple[ET.Element, list[ET.Element]]] = []
                for row in table.findall("./tbody/tr"):
                    cells = [c for c in list(row) if c.tag in {"th", "td"}]
                    if len(cells) >= 3 and _cell_text(cells[0]) and all(_is_empty_cell(c) for c in cells[1:]):
                        _add_class(row, "table-group-row")
                        cells[0].set("colspan", str(len(cells)))
                        style = ";".join(
                            p for p in cells[0].get("style", "").split(";")
                            if p.strip() and not p.strip().lower().startswith("text-align")
                        ).strip()
                        if style:
                            cells[0].set("style", style)
                        else:
                            cells[0].attrib.pop("style", None)
                        for extra in cells[1:]:
                            row.remove(extra)
                        group_cells.append(cells[0])
                    else:
                        data_rows.append((row, cells))

                if group_cells and data_rows and all(len(c) >= 2 and _is_empty_cell(c[0]) for _, c in data_rows):
                    if headers and (thead_tr := table.find("./thead/tr")) is not None:
                        thead_tr.remove(headers.pop(0))
                    for cell0 in group_cells:
                        cell0.set("colspan", str(max(1, int(cell0.get("colspan", "1")) - 1)))
                    for row, cells in data_rows:
                        row.remove(cells.pop(0))

                col_count = max([len(headers), *(len(c) for _, c in data_rows)], default=0)
                for col_idx in range(col_count):
                    col_cells = [c[col_idx] for _, c in data_rows if col_idx < len(c)]
                    non_empty = [t for c in col_cells if (t := _cell_text(c))]
                    if not non_empty:
                        continue
                    header = headers[col_idx] if col_idx < len(headers) else None
                    widths = [_visual_width(t) for t in non_empty]
                    if header is not None and (ht := _cell_text(header)):
                        widths.append(_visual_width(ht))
                    max_w = max(widths)
                    col_class = "table-compact" if max_w <= 18 else ("table-label" if max_w <= 34 else "table-prose")
                    if header is not None:
                        _add_class(header, col_class)
                    for cell in col_cells:
                        _add_class(cell, col_class)

                for cell in table.iter():
                    if cell.tag not in {"th", "td"}:
                        continue
                    text = _cell_text(cell)
                    if any(unicodedata.category(c) == "So" for c in text) and _visual_width(text) <= 18:
                        _add_class(cell, "table-symbols")
                    for link in cell.iter("a"):
                        if (lt := _cell_text(link)) and _visual_width(lt) <= 14:
                            _add_class(link, "table-link-nowrap")

                wrapper = ET.Element("div", {
                    "class": "article-table", "role": "region",
                    "aria-label": "Data table", "tabindex": "0",
                })
                parent.remove(table)
                wrapper.append(table)
                parent.insert(index, wrapper)


PLAIN_CODE_LANGUAGES = {"", "text", "txt", "plain", "plaintext", "none"}
CODE_LANGUAGE_LABELS = {
    "bash": "Bash",
    "c": "C",
    "c++": "C++",
    "cmake": "CMake",
    "console": "Console",
    "cpp": "C++",
    "css": "CSS",
    "diff": "Diff",
    "docker": "Dockerfile",
    "dockerfile": "Dockerfile",
    "doscon": "CMD",
    "go": "Go",
    "html": "HTML",
    "http": "HTTP",
    "ini": "INI",
    "java": "Java",
    "javascript": "JavaScript",
    "js": "JavaScript",
    "json": "JSON",
    "jsonc": "JSONC",
    "jsx": "JSX",
    "markdown": "Markdown",
    "md": "Markdown",
    "nginx": "Nginx",
    "powershell": "PowerShell",
    "ps1": "PowerShell",
    "pwsh": "PowerShell",
    "py": "Python",
    "python": "Python",
    "rust": "Rust",
    "scss": "SCSS",
    "sh": "Shell",
    "shell": "Shell",
    "sql": "SQL",
    "svg": "SVG",
    "toml": "TOML",
    "ts": "TypeScript",
    "tsx": "TSX",
    "typescript": "TypeScript",
    "xml": "XML",
    "yaml": "YAML",
    "yml": "YAML",
    "zsh": "Zsh",
}


def format_code_language(raw: str | None) -> str:
    if not raw:
        return ""
    key = raw.strip().lower()
    if key in PLAIN_CODE_LANGUAGES:
        return ""
    return CODE_LANGUAGE_LABELS.get(key, raw.strip())


class ArticleFencedCode(FencedBlockPreprocessor):
    """Attach normalized data-lang metadata and support indented fences inside list items."""

    INDENTED_FENCE_OPEN_RE = re.compile(r'^(?P<indent>[ \t]+)(?P<fence>`{3,}|~{3,})(?P<info>.*)$')
    TOP_FENCE_OPEN_RE = re.compile(r'^(`{3,}|~{3,})')
    CONTINUATION_RE = re.compile(r'^[ ]{1,3}\S')
    LIST_ITEM_RE = re.compile(r'^(?:\d+\.|[-*+])\s+')

    def _set_block_lang(self, block_index: int, label: str) -> None:
        if not label:
            return
        block = self.md.htmlStash.rawHtmlBlocks[block_index]
        if isinstance(block, str) and block.startswith("<div "):
            self.md.htmlStash.rawHtmlBlocks[block_index] = block.replace(
                "<div ", f'<div data-lang="{escape(label, quote=True)}" ', 1
            )

    def _attrs_lang(self, raw_attrs: str) -> str | None:
        from markdown.extensions.attr_list import get_attrs_and_remainder
        attrs, remainder = get_attrs_and_remainder(raw_attrs)
        if remainder:
            return None
        _, classes, _ = self.handle_attrs(attrs)
        return format_code_language(classes[0] if classes else "")

    def _info_lang(self, raw_info: str) -> str:
        info = raw_info.strip()
        if info.startswith("{") and info.endswith("}"):
            return self._attrs_lang(info[1:-1]) or ""
        return format_code_language(info.split()[0] if info else "")

    def _extract_indented_fences(self, lines: list[str]) -> list[str]:
        out: list[str] = []
        i, n = 0, len(lines)
        top_close_re: re.Pattern[str] | None = None
        while i < n:
            line = lines[i]
            if top_close_re is not None:
                if top_close_re.match(line):
                    top_close_re = None
                out.append(line)
                i += 1
                continue
            if top := self.TOP_FENCE_OPEN_RE.match(line):
                marker = top.group(1)
                top_close_re = re.compile(rf'^{re.escape(marker[0])}{{{len(marker)},}}[ \t]*$')
                out.append(line)
                i += 1
                continue
            if m := self.INDENTED_FENCE_OPEN_RE.match(line):
                fence, info = m.group("fence"), m.group("info")
                close_re = re.compile(rf'^[ \t]*{re.escape(fence[0])}{{{len(fence)},}}[ \t]*$')
                j = next((k for k in range(i + 1, n) if close_re.match(lines[k])), n)
                if j < n:
                    indent_cols = len(m.group("indent").expandtabs(4))
                    body = [
                        (exp := raw.expandtabs(4))[min(indent_cols, len(exp) - len(exp.lstrip(" "))):]
                        for raw in lines[i + 1 : j]
                    ]
                    before = len(self.md.htmlStash.rawHtmlBlocks)
                    rendered = super().run([fence + info, *body, fence])
                    if len(self.md.htmlStash.rawHtmlBlocks) == before + 1:
                        self._set_block_lang(before, self._info_lang(info))
                    if out and out[-1].strip():
                        out.append("")
                    out.extend("    " + r for r in rendered if r.strip())
                    if j + 1 < n and lines[j + 1].strip():
                        out.append("")
                    i = j + 1
                    had_cont = False
                    while i < n and self.CONTINUATION_RE.match(lines[i]):
                        out.append("    " + lines[i].lstrip(" "))
                        had_cont = True
                        i += 1
                    if had_cont and i < n and self.LIST_ITEM_RE.match(lines[i]):
                        out.append("")
                    continue
            out.append(line)
            i += 1
        return out

    def run(self, lines: list[str]) -> list[str]:
        lines = self._extract_indented_fences(lines)
        text = "\n".join(lines)
        langs: list[str] = []
        index = 0
        while match := self.FENCED_BLOCK_RE.search(text, index):
            if match.group("attrs"):
                label = self._attrs_lang(match.group("attrs"))
                if label is None:
                    index = match.end("attrs")
                    continue
                langs.append(label)
            else:
                langs.append(format_code_language(match.group("lang")))
            index = match.end()

        before = len(self.md.htmlStash.rawHtmlBlocks)
        result = super().run(lines)
        if len(self.md.htmlStash.rawHtmlBlocks) - before == len(langs):
            for offset, label in enumerate(langs):
                self._set_block_lang(before + offset, label)
        return result


def markdown_parser():
    import markdown
    parser = markdown.Markdown(extensions=["extra", "sane_lists", "toc", "codehilite"],
                               extension_configs={"codehilite": {"guess_lang": False, "linenums": False}})
    if "fenced_code_block" in parser.preprocessors:
        original = parser.preprocessors["fenced_code_block"]
        parser.preprocessors.register(ArticleFencedCode(parser, original.config), "fenced_code_block", 25)
    # Runs after Markdown's inline image conversion; raw HTML is not modified.
    parser.treeprocessors.register(ArticleText(parser), "article_text", 15)
    parser.treeprocessors.register(ArticleTables(parser), "article_tables", 1)
    return parser


def shared_layout(home: str | None = None) -> dict[str, str]:
    """Read homepage-owned chrome and asset references once per build."""
    if home is None:
        home = (ROOT / "index.html").read_text(encoding="utf-8")
    header = re.search(r'<header class="site-header".*?</header>', home, re.S)[0]
    header = re.sub(r'(aria-label="[^"]*), back to top"', r'\1 homepage"', header)
    header = re.sub(r'href="#([^"]+)"', r'href="/#\1"', header)
    header = header.replace('href="/blog/"', 'href="/blog/" class="is-active" aria-current="page"')
    return {
        "header": header,
        "icons": '\n'.join(re.findall(r'<link rel="(?:icon|apple-touch-icon|manifest)"[^>]*>', home)),
        "preloads": '\n'.join(re.findall(r'<link rel="preload"[^>]* data-shared>', home)),
        "footer": re.search(r'<footer class="site-footer">.*?</footer>', home, re.S)[0],
        "css": '/' + re.search(r'<link rel="stylesheet" href="([^"]+)"', home)[1],
        "theme_init": re.search(r'<script data-theme-init>.*?</script>', home, re.S)[0],
        "scripts": '\n'.join(
            f'<script src="{src if src.startswith("https://") else "/" + src}" defer></script>'
            for src in re.findall(r'<script src="([^"]+)"', home)
        ),
    }


def layout(title: str, description: str, url: str, content: str, body_class: str = "blog-page",
           lang: str = "en", social_type: str = "website", tags: list[str] | None = None,
           *, shared: dict[str, str]) -> str:
    social_meta = render_social_metadata(SITE_METADATA, title, description, url, lang, social_type, tags)
    title, description, url = (escape(value, quote=True) for value in (title, description, url))
    lang = escape(lang, quote=True)
    header, footer = shared["header"], shared["footer"]
    css, theme_init, scripts = shared["css"], shared["theme_init"], shared["scripts"]
    icons = shared["icons"]
    year_font = '<link rel="preload" href="/assets/fonts/bodoni-moda-numerals.ttf" as="font" type="font/ttf" crossorigin>\n' if url == f"{SITE}/blog/" else ""

    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="description" content="{description}">
{social_meta}
<title>{title} · {escape(SITE_METADATA["site_name"])}</title><link rel="canonical" href="{url}">
<link rel="alternate" type="application/rss+xml" title="Blog RSS" href="/rss.xml">
{icons}
{shared["preloads"]}
{year_font}{theme_init}
<link rel="stylesheet" href="{css}">{scripts}
</head>
<body class="{body_class}">
<a class="skip-link" href="#main">Skip to content</a>
{header}
<main class="blog-container wrap" id="main">{content}</main>
{footer}
</body></html>
"""


def article_description(article: str, fallback: str) -> str:
    match = re.search(r"<p\b[^>]*>(.*?)</p>", article, re.S)
    if not match:
        return fallback
    summary = unescape(re.sub(r"<[^>]+>", " ", match[1]))
    summary = " ".join(summary.split())
    if len(summary) > 180:
        summary = summary[:177].rstrip() + "…"
    return summary or fallback


def pretty_date(value: str) -> str:
    return date.fromisoformat(value).strftime("%b %d, %Y").replace(" 0", " ")

def tag_id(tag: str) -> str:
    return "tag-" + hashlib.sha1(tag.encode("utf-8")).hexdigest()[:12]

def size_article_images(article: str, folder: Path) -> str:
    def size(match: re.Match[str]) -> str:
        tag = match.group()
        source = re.search(r'(?<![\w-])src="([^"]+)"', tag)
        if not source:
            return tag
        for attribute, value in (("loading", "lazy"), ("decoding", "async")):
            if not re.search(rf'(?<![\w-]){attribute}=', tag):
                tag = tag[:-2].rstrip() + f' {attribute}="{value}" />' if tag.endswith("/>") else tag[:-1] + f' {attribute}="{value}">'
        if re.search(r'(?<![\w-])width=', tag):
            return tag
        image_url = urlsplit(unescape(source[1]))
        if image_url.scheme or image_url.netloc:
            return tag
        path = (folder / unquote(image_url.path)).resolve()
        if not path.is_relative_to(folder.resolve()) or not path.is_file():
            return tag
        dimensions = image_dimensions(path)
        if not dimensions:
            return tag
        width, height = dimensions
        return tag[:-2] + f' width="{width}" height="{height}" />' if tag.endswith("/>") else tag[:-1] + f' width="{width}" height="{height}">'
    return re.sub(r'<img\b[^>]*>', size, article)

def article_toc(tokens: list[dict]) -> tuple[str, str]:
    entries = []
    first_level = min((token["level"] for token in tokens), default=2)
    pending = list(reversed(tokens))
    while pending:
        token = pending.pop()
        pending.extend(reversed(token.get("children", [])))
        if first_level <= token["level"] <= first_level + 1:
            label = escape(unescape(re.sub(r"<[^>]+>", "", token["name"])))
            entries.append(f'<a href="#{escape(token["id"], quote=True)}" class="toc-level-{token["level"] - first_level + 1}">{label}</a>')
    if len(entries) < 3:
        return "", ""
    links = "".join(entries)
    sidebar = '<nav class="page-toc article-toc is-visible" aria-label="On this page"><span class="toc-title">ON THIS PAGE</span>' + links + '</nav>'
    inline = '<div class="article-toc-inline"><button class="article-toc-toggle" type="button" aria-expanded="false" aria-controls="article-toc-links">On this page</button><div class="article-toc-panel"><div class="article-toc-clip"><nav id="article-toc-links" aria-label="Article contents">' + links + '</nav></div></div></div>'
    return sidebar, inline


def linked_title(title: str) -> str:
    return (f'<span class="link-label">{escape(title[:-2])}'
            f'<span class="title-tail">{escape(title[-2:])}&nbsp;'
            '<span class="link-arrow" aria-hidden="true"></span></span></span>')


def render_recent_posts(homepage: str, posts: list[dict]) -> str:
    entries = []
    for post in posts[:6]:
        day = date.fromisoformat(post["date"])
        url = escape(post["url"], quote=True)
        entries.append(
            f'<article class="project-item"><time class="contribution-date" '
            f'datetime="{day.isoformat()}">{day:%Y.%m.%d}</time>'
            f'<div><h3><a href="{url}">{linked_title(post["title"])}</a></h3></div></article>'
        )
    content = '<div class="project-list" id="latest-posts">' + "".join(entries) + '</div>'
    if len(posts) > 6 or not posts:
        label = "View all articles" if posts else "Browse recent articles"
        content += f'<a class="list-toggle" href="/blog/">{label} <span class="link-arrow" aria-hidden="true"></span></a>'
    result, count = re.subn(r"<!-- LATEST-POSTS -->.*?<!-- /LATEST-POSTS -->", lambda _: content, homepage, flags=re.S)
    if count != 1:
        raise ValueError("index.html: expected one Latest Posts slot")
    return result


def main() -> None:
    # Validate article metadata before replacing generated pages.
    source_posts = read_posts(ROOT)
    if OUTPUT.exists():
        shutil.rmtree(OUTPUT)
    OUTPUT.mkdir(parents=True)
    posts: list[dict] = []
    feed_items: list[tuple[dict, str, str]] = []
    home = (ROOT / "index.html").read_text(encoding="utf-8")
    homepage = render_homepage(home, SITE_METADATA)
    shared = shared_layout(home)
    parser = markdown_parser()
    for position, (slug, meta, source) in enumerate(source_posts):
        page_url = canonical_page_url(SITE, Path("blog") / slug / "index.html")
        url = page_url.removeprefix(SITE)
        item = dict(slug=slug, url=url, title=meta["title"], date=meta["date"], tags=post_tags(meta))
        parser.reset()
        article = size_article_images(parser.convert(source), SOURCE / slug)
        # The frontmatter title is the page H1; preserve existing TOC IDs while shifting body headings.
        article = re.sub(r"<(/?)h([1-5])(?=[\s>])", lambda match: f"<{match[1]}h{int(match[2]) + 1}", article)
        tags = ''.join(f'<a class="post-tag" href="/blog/tags/#{tag_id(tag)}"># {escape(tag)}</a>' for tag in item["tags"])
        header = f'<a class="back-link" href="/blog/"><span class="link-arrow link-arrow-left" aria-hidden="true"></span>All posts</a><div class="article-head"><h1>{escape(item["title"])}</h1><div class="article-meta"><time class="post-date" datetime="{item["date"]}">{META_CALENDAR_ICON}<span>{pretty_date(item["date"])}</span></time><a class="post-date" href="{SOURCE_REPOSITORY}/edit/main/posts/{slug}/index.md" target="_blank" rel="noopener noreferrer">{META_EDIT_ICON}<em>Edit on GitHub</em></a></div><div class="post-tags">{tags}</div></div>'
        neighbors = []
        for offset, css_class in ((1, "previous"), (-1, "next")):
            other = position + offset
            if 0 <= other < len(source_posts):
                other_slug, other_meta, _ = source_posts[other]
                direction = '<i class="link-arrow link-arrow-left" aria-hidden="true"></i>Previous post' if offset == 1 else 'Next post<i class="link-arrow" aria-hidden="true"></i>'
                neighbors.append(f'<a class="post-neighbor {css_class}" href="/blog/{other_slug}/"><span class="post-neighbor-label">{direction}</span><strong>{escape(other_meta["title"])}</strong></a>')
        sidebar_toc, inline_toc = article_toc(parser.toc_tokens)
        content = '<div class="article-layout"><div class="article-main">' + header + inline_toc + '<article class="article" data-pagefind-body>' + article + '</article><div class="signature article-signature" aria-hidden="true"><!-- SIGNATURE --></div></div>' + sidebar_toc + '</div><nav class="post-neighbors" aria-label="Adjacent posts">' + ''.join(neighbors) + '</nav>'
        destination = OUTPUT / slug
        destination.mkdir(exist_ok=True)
        assets = SOURCE / slug / "assets"
        if assets.is_dir():
            shutil.copytree(assets, destination / "assets")
        page_lang = meta.get("lang", "zh-CN" if re.search(r"[\u3400-\u9fff]", meta["title"] + source) else "en")
        description = meta.get("description") or article_description(article, item["title"])
        feed_items.append((item, description, article))
        (destination / "index.html").write_text(
            layout(item["title"], description, page_url, content,
                   body_class="blog-page article-page", lang=page_lang,
                   social_type="article", tags=item["tags"], shared=shared),
            encoding="utf-8"
        )
        posts.append(item)

    entries = []
    toc_entries = []
    for year, year_posts_iter in groupby(posts, key=lambda post: post["date"][:4]):
        year_posts = list(year_posts_iter)
        entries.append(f'<section class="archive-year" id="year-{year}" aria-label="{year} posts"><div class="archive-heading"><h2>{year}</h2><span>{len(year_posts)} posts</span></div>')
        toc_entries.append(f'<a class="toc-level-1" href="#year-{year}">{year}</a>')
        for month, month_posts_iter in groupby(year_posts, key=lambda post: post["date"][5:7]):
            month_posts = list(month_posts_iter)
            month_id = f'month-{year}-{month}'
            toc_entries.append(f'<a class="toc-level-2" href="#{month_id}">{month_name[int(month)]}</a>')
            for position, post in enumerate(month_posts):
                anchor = f' id="{month_id}"' if position == 0 else ''
                entries.append(f'<a class="blog-entry" id="post-{post["slug"]}" href="{escape(post["url"], quote=True)}"><time class="post-date"{anchor} datetime="{post["date"]}">{pretty_date(post["date"])}</time><h3>{linked_title(post["title"])}</h3></a>')
        entries.append('</section>')
    tag_posts: dict[str, list[dict]] = {}
    for post in posts:
        for tag in post["tags"]:
            tag_posts.setdefault(tag, []).append(post)
    sorted_tags = sorted(tag_posts.items(), key=lambda pair: (-len(pair[1]), pair[0].casefold()))
    sidebar_tags = ''.join(f'<li><a class="post-tag" href="/blog/tags/#{tag_id(tag)}"># {escape(tag)} <span>({len(matches)})</span></a></li>' for tag, matches in sorted_tags[:30])
    sidebar = '<aside class="blog-sidebar"><h2>Tags</h2><a class="all-tags-link" href="/blog/tags/">View all<span class="link-arrow" aria-hidden="true"></span></a><ul>' + sidebar_tags + '</ul></aside>'
    archive_toc = '<nav class="page-toc archive-toc" aria-label="Archive by year and month"><span class="toc-title">ARCHIVE</span>' + ''.join(toc_entries) + '</nav>'
    search_icon = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="10.8" cy="10.8" r="6.8"/><path d="m16 16 4.2 4.2"/></svg>'
    search = '<dialog class="search-dialog" id="search-dialog" tabindex="-1" aria-label="Search articles"><div class="search-field">' + search_icon + '<input id="blog-search" type="search" placeholder="Search articles..." aria-label="Search articles" autocomplete="off" aria-controls="search-results"><button type="button" class="search-close" aria-label="Close search">×</button></div><div id="search-results" aria-live="polite"></div></dialog>'
    index = search + '<div class="blog-layout"><h1 class="blog-title">Blog<span style="color:var(--accent)">.</span></h1><div class="blog-actions"><button type="button" class="search-open" aria-haspopup="dialog" aria-keyshortcuts="Control+K Meta+K" aria-label="Search articles">' + search_icon + '<span class="search-label">Search</span><kbd>⌘/Ctrl K</kbd></button><a class="blog-tags-mobile" href="/blog/tags/">All tags <span class="link-arrow" aria-hidden="true"></span></a></div>' + archive_toc + '<div class="blog-list">' + ("".join(entries) if entries else "<p>No posts yet.</p>") + '</div>' + sidebar + '</div>'
    (OUTPUT / "index.html").write_text(layout("Blog", "Notes on AI, engineering and open-source experiments", canonical_page_url(SITE, Path("blog/index.html")), index, shared=shared), encoding="utf-8")
    tag_groups = []
    for tag, matches in sorted_tags:
        links = ''.join(f'<li><a href="{escape(post["url"], quote=True)}">{escape(post["title"])}</a></li>' for post in matches)
        tag_groups.append(f'<details class="tag-group" id="{tag_id(tag)}" open><summary># {escape(tag)} <span>({len(matches)})</span></summary><ul>{links}</ul></details>')
    tags_content = '<a class="back-link" href="/blog/"><span class="link-arrow link-arrow-left" aria-hidden="true"></span>All posts</a><h1>All Tags</h1><div class="tag-groups">' + ''.join(tag_groups) + '</div>'
    tags_output = OUTPUT / "tags"
    tags_output.mkdir()
    (tags_output / "index.html").write_text(layout("All Tags", "Browse blog posts by tag", canonical_page_url(SITE, Path("blog/tags/index.html")), tags_content, shared=shared), encoding="utf-8")
    (OUTPUT / "posts.json").write_text(json.dumps(posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ET.register_namespace("content", "http://purl.org/rss/1.0/modules/content/")
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = SITE_METADATA["site_name"] + " · Blog"
    ET.SubElement(channel, "link").text = SITE + "/blog/"
    ET.SubElement(channel, "description").text = SITE_METADATA["description"]
    ET.SubElement(channel, "language").text = SITE_METADATA["lang"]
    for post, description, article in feed_items:
        entry = ET.SubElement(channel, "item")
        url = SITE + post["url"]
        ET.SubElement(entry, "title").text = post["title"]
        ET.SubElement(entry, "link").text = url
        ET.SubElement(entry, "guid", isPermaLink="true").text = url
        ET.SubElement(entry, "pubDate").text = format_datetime(datetime.combine(date.fromisoformat(post["date"]), time.min, timezone.utc))
        ET.SubElement(entry, "description").text = description
        absolute_article = re.sub(r'\b(href|src)="([^"]+)"', lambda match: f'{match[1]}="{escape(urljoin(url, unescape(match[2])), quote=True)}"', article)
        ET.SubElement(entry, "{http://purl.org/rss/1.0/modules/content/}encoded").text = absolute_article
    (ROOT / "rss.xml").write_bytes(ET.tostring(rss, encoding="utf-8", xml_declaration=True) + b"\n")
    pages = [ROOT / "index.html", *sorted(OUTPUT.rglob("index.html"))]
    urls = [canonical_page_url(SITE, page.relative_to(ROOT)) for page in pages]
    sitemap = '<?xml version="1.0" encoding="utf-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(f"<url><loc>{xml_escape(url)}</loc></url>\n" for url in urls) + "</urlset>\n"
    (ROOT / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    site = ROOT / "_site"
    site.mkdir(exist_ok=True)
    (site / "index.html").write_text(render_recent_posts(homepage, posts), encoding="utf-8")
    print(f"Blog: generated {len(posts)} article(s)")


SOURCE_FILES = ("contributions.json", "index.html", "robots.txt", "LICENSE", "LICENSE-CONTENT", "LICENSING.md", "PUBLISHED_README.md")
SOURCE_DIRS = ("posts",)  # Used by preview.py source-change watcher.
ASSET_REFERENCE = re.compile(r'(href|src)="((?:\.\./|\./|/)?(assets/(?:css|js)/[^"?#]+))(?:\?[^"\s]*)?"')

# Summarize routine build output; retain unrecognized messages.
SUMMARY_RULES = (
    (re.compile(r"^Blog: generated (\d+) article", re.MULTILINE), r"\1 篇文章 / articles"),
    (re.compile(r"^Verified (\d+) HTML pages", re.MULTILINE), r"\1 个页面检查通过 / pages verified"),
    (re.compile(r"^Rendered (\d+) public contribution repositories", re.MULTILINE), r"\1 个贡献仓库 / contribution repositories"),
)


def asset_versioner(root: Path):
    """Content-address local CSS/JS URLs, reusing file digests within one pass."""
    @cache
    def digest(path: str) -> str:
        return hashlib.sha256((root / path).read_bytes()).hexdigest()[:12]

    def replace(match):
        return f'{match[1]}="{match[2]}?v={digest(match[3])}"'

    return lambda html: ASSET_REFERENCE.sub(replace, html)


def summarize(log):
    """Condense build output into counts, returning those parts plus anything unrecognized."""
    parts = [match.expand(template) for pattern, template in SUMMARY_RULES
             if (match := pattern.search(log))]
    unexpected = [line.strip() for line in log.splitlines()
                  if line.strip()
                  and not any(pattern.search(line) for pattern, _ in SUMMARY_RULES)]
    return parts, unexpected


def run(root, script, *args):
    """Run a build step, reporting failures."""
    result = subprocess.run([sys.executable, str(root / "scripts" / script), *args],
                            cwd=root, capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode:
        sys.stderr.write(result.stdout + result.stderr)
        raise subprocess.CalledProcessError(result.returncode, script)
    return result.stdout


def assemble(root):
    """Reuse the deployment builders inside an isolated source copy, returning a one-line summary."""
    site = root / "_site"
    log = run(root, "build.py")
    for name in ("robots.txt", "sitemap.xml", "rss.xml", "LICENSE", "LICENSE-CONTENT", "LICENSING.md"):
        shutil.copy2(root / name, site / name)
    shutil.copy2(root / "PUBLISHED_README.md", site / "README.md")
    signature = (root / "assets/images/profile/signature.svg").read_text(encoding="utf-8").strip()
    for name in ("assets", "blog"):
        shutil.copytree(root / name, site / name)
    log += run(root, "contributions.py", "--render")
    origin = site_url(root)
    robots = site / "robots.txt"
    robot_rules = robots.read_text(encoding="utf-8").strip()
    if re.search(r"(?im)^\s*sitemap\s*:", robot_rules):
        raise ValueError("Source robots.txt must not declare a Sitemap; it is generated during build")
    robots.write_text(robot_rules + "\nSitemap: " + origin + "/sitemap.xml\n", encoding="utf-8")
    version_assets = asset_versioner(site)
    same_origin_link = re.compile(r'(<a\b[^>]*\shref=[\'"])' + re.escape(origin) + r'(?=/)')
    for page in site.rglob("*.html"):
        html = page.read_text(encoding="utf-8").replace("<!-- SIGNATURE -->", signature)
        html = same_origin_link.sub(r'\1', html)
        page.write_text(version_assets(html), encoding="utf-8")
    # Pagefind's banner and progress lines are noise on success; surface them on failure.
    result = subprocess.run([sys.executable, "-m", "pagefind", "--site", str(site), "--force-language", "zh"],
                            cwd=root, capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode:
        sys.stderr.write(result.stdout + result.stderr)
        raise subprocess.CalledProcessError(result.returncode, "pagefind")
    return summarize(log + run(root, "verify.py"))


def build(root, destination, options):  # Preserve preview.py build interface.
    candidate = destination.parent / "source"
    candidate.mkdir()
    for name in SOURCE_FILES:
        shutil.copy2(root / name, candidate / name)
    for name in ("assets", "posts", "scripts"):
        shutil.copytree(root / name, candidate / name,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    # The tracked source snapshot is the authoritative baseline for every build.
    summary = assemble(candidate)
    (candidate / "_site").rename(destination)
    return summary


if __name__ == "__main__":
    main()
