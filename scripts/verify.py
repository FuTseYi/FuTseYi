#!/usr/bin/env python3
"""Verify generated static pages, SEO contracts, and local references before deployment."""
from __future__ import annotations

import json
import re
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree

if __package__:
    from .contributions import END as ACTIVITY_END, START as ACTIVITY_START, render as render_activity
    from .site_build import asset_versioner
    from .site_metadata import SOCIAL_REQUIRED_META, canonical_page_url, load_site_metadata, site_url
else:
    from contributions import END as ACTIVITY_END, START as ACTIVITY_START, render as render_activity
    from site_build import asset_versioner
    from site_metadata import SOCIAL_REQUIRED_META, canonical_page_url, load_site_metadata, site_url

ROOT = Path(__file__).resolve().parents[1] / "_site"


class Page(HTMLParser):
    def __init__(self, *, strict_ids: bool = False):
        super().__init__(convert_charrefs=True)
        self.strict_ids = strict_ids
        self.ids: set[str] = set()
        self.links: list[str] = []
        self.meta: dict[str, str] = {}
        self.canonicals: list[str] = []
        self.robots_directives: list[str] = []
        self.lang = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "html":
            self.lang = attrs.get("lang", "")
        if tag == "link" and "canonical" in attrs.get("rel", "").split():
            canonical = attrs.get("href", "")
            self.canonicals.append(canonical)
            self.meta["canonical"] = canonical
        if tag == "link" and "alternate" in attrs.get("rel", "").split() and attrs.get("type") == "application/rss+xml":
            self.meta["rss"] = attrs.get("href", "")
        if attrs.get("id"):
            if self.strict_ids and attrs["id"] in self.ids:
                raise ValueError(f"Duplicate HTML id: {attrs['id']}")
            self.ids.add(attrs["id"])
        if tag == "meta":
            key = attrs.get("property") or attrs.get("name")
            if key:
                self.meta[key] = attrs.get("content", "")
                if key.lower() in ("robots", "googlebot"):
                    self.robots_directives.append(self.meta[key])
                if key in ("og:image", "twitter:image") and self.meta[key]:
                    self.links.append(self.meta[key])
        for name in ("src", "href"):
            if attrs.get(name):
                self.links.append(attrs[name])
        if tag in ("img", "source") and attrs.get("srcset"):
            for candidate in attrs["srcset"].split(","):
                parts = candidate.strip().split()
                if parts:
                    self.links.append(parts[0])


class ArticleStructure(HTMLParser):
    """Inspect article markup without depending on exact HTML serialization."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.language = None
        self.h1_count = 0
        self.body_h1 = False
        self.article_found = False
        self.pre_count = 0
        self.pre_with_code = 0
        self.table_count = 0
        self.wrapped_table_count = 0
        self.image_errors = []
        self.toc_links = []
        self.pre_has_code = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        ancestors = [kind for _, kind in self.stack]
        classes = attrs.get("class", "").split()
        in_article = "article" in ancestors
        if tag == "html":
            self.language = attrs.get("lang")
        if tag == "h1":
            self.h1_count += 1
            self.body_h1 |= in_article
        if tag == "article" and "article" in classes:
            self.article_found = True
        if in_article:
            if tag == "pre":
                self.pre_count += 1
                self.pre_has_code.append(False)
            if tag == "code" and self.pre_has_code and "pre" in ancestors:
                self.pre_has_code[-1] = True
            if tag == "table":
                self.table_count += 1
                if "table-wrap" in ancestors:
                    self.wrapped_table_count += 1
            if tag == "img":
                if "alt" not in attrs:
                    self.image_errors.append("image missing alt attribute")
                if attrs.get("loading") != "lazy" or attrs.get("decoding") != "async":
                    self.image_errors.append("image missing native loading hints")
        if tag == "a" and "toc" in ancestors and attrs.get("href", "").startswith("#"):
            self.toc_links.append(attrs["href"][1:])
        if tag not in ("area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"):
            kind = ("article" if tag == "article" and "article" in classes else
                    "table-wrap" if "article-table" in classes else
                    "toc" if tag == "details" and "article-toc-inline" in classes else tag)
            self.stack.append((tag, kind))

    def handle_endtag(self, tag):
        if tag == "pre" and self.pre_has_code:
            self.pre_with_code += self.pre_has_code.pop()
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break


def verify_links(root: Path) -> int:
    """Verify local resources, anchors, duplicate IDs, and HTTPS same-origin links."""
    root = root.resolve()
    origin = site_url(root)
    host = urlsplit(origin).netloc
    pages = {}
    for path in root.rglob("*.html"):
        parsed = Page(strict_ids=True)
        parsed.feed(path.read_text(encoding="utf-8"))
        pages[path] = parsed
    if root / "index.html" not in pages:
        raise ValueError("Build did not produce index.html")
    for path, page in pages.items():
        route = "/" + path.relative_to(root).as_posix()
        for link in page.links:
            input_url = urlsplit(link)
            if input_url.scheme and input_url.scheme not in ("http", "https"):
                if input_url.scheme in ("mailto", "tel", "data"):
                    continue
                raise ValueError(f"{route}: unsupported URL scheme: {link}")
            url = urlsplit(urljoin(origin + route, link))
            if url.netloc != host:
                continue
            if url.scheme != "https":
                raise ValueError(f"{route}: non-HTTPS same-origin reference: {link}")
            target = (root / unquote(url.path).lstrip("/")).resolve()
            if not target.is_relative_to(root):
                raise ValueError(f"{route}: path escapes artifact: {link}")
            if target.is_dir() or url.path.endswith("/"):
                target /= "index.html"
            if not target.is_file():
                raise ValueError(f"{route}: missing local resource: {link}")
            if url.fragment and target in pages and unquote(url.fragment) not in pages[target].ids:
                raise ValueError(f"{route}: missing anchor: {link}")
    return len(pages)


def check_page_identity(pages: dict[Path, Page], root: Path, origin: str) -> list[str]:
    """Check each published HTML page against its actual canonical route."""
    errors = []
    for file, parsed in pages.items():
        name = file.relative_to(root)
        expected = canonical_page_url(origin, name)
        if len(parsed.canonicals) != 1:
            errors.append(f"{name}: expected exactly one canonical, found {len(parsed.canonicals)}")
        elif parsed.canonicals[0] != expected:
            errors.append(f"{name}: canonical {parsed.canonicals[0]!r} != {expected!r}")
        if any(re.search(r"\bnoindex\b", directive, flags=re.I)
               for directive in parsed.robots_directives):
            errors.append(f"{name}: unexpected robots noindex directive")
    return errors


def main():
    origin = site_url(ROOT.parent)
    assert (ROOT / "index.html").is_file(), "Missing homepage"
    assert (ROOT / "blog/index.html").is_file(), "Missing Writing index"
    assert (ROOT / "blog/posts.json").is_file(), "Missing Writing feed"
    assert (ROOT / "rss.xml").is_file(), "Missing RSS feed"
    assert not (ROOT / "rss").exists(), "Obsolete RSS page remains in site output"
    assert (ROOT / "pagefind/pagefind.js").is_file(), "Missing search index"
    assert (ROOT / "assets/icons/favicon.svg").is_file(), "Missing favicon"
    robot_lines = (ROOT / "robots.txt").read_text(encoding="utf-8").splitlines()
    sitemap_directives = [line.split(":", 1)[1].strip() for line in robot_lines
                          if re.match(r"(?i)^\s*sitemap\s*:", line)]
    assert sitemap_directives == [origin + "/sitemap.xml"], "Expected exactly one correct robots sitemap directive"

    version_assets = asset_versioner(ROOT)
    pages = {}
    for file in ROOT.rglob("*.html"):
        parsed = Page()
        html = file.read_text(encoding="utf-8")
        assert version_assets(html) == html, f"Stale shared asset version: {file}"
        parsed.feed(html)
        pages[file.resolve()] = parsed

    errors = check_page_identity(pages, ROOT, origin)
    home_html = (ROOT / "index.html").read_text(encoding="utf-8")
    try:
        snapshot = json.loads((ROOT / "contributions.json").read_text(encoding="utf-8"))
        activity = render_activity(snapshot)
        section = re.search(re.escape(ACTIVITY_START) + r"(.*?)" + re.escape(ACTIVITY_END), home_html, re.S)
        if section is None or section[1].strip() != activity:
            errors.append("Homepage contributions do not match contributions.json")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        errors.append(f"Invalid contributions.json: {error}")
    source_metadata = load_site_metadata(ROOT.parent)
    toc = re.search(r'<nav class="page-toc"[^>]*>(.*?)</nav>', home_html, re.S)
    actual_toc = re.findall(r'<a\s+href="#([^"]+)"[^>]*>(.*?)</a>', toc[1], re.S) if toc else []
    actual_toc = [(section_id, re.sub(r"<[^>]+>", "", label).strip()) for section_id, label in actual_toc]
    if actual_toc != source_metadata["toc_entries"]:
        errors.append(f"Homepage On This Page entries are {actual_toc}, expected {source_metadata['toc_entries']}")

    for file, parsed in pages.items():
        name = file.relative_to(ROOT)
        if urljoin(origin + "/", parsed.meta.get("rss", "")) != origin + "/rss.xml":
            errors.append(f"{name}: missing RSS auto-discovery")
        for key in SOCIAL_REQUIRED_META:
            if not parsed.meta.get(key):
                errors.append(f"{name}: missing social metadata {key}")
        if parsed.meta.get("og:image") != source_metadata["image"] or parsed.meta.get("twitter:image") != source_metadata["image"]:
            errors.append(f"{name}: social image does not follow the About portrait")
        for key, expected in (
            ("og:site_name", source_metadata["site_name"]),
            ("og:image:type", source_metadata["image_type"]),
            ("og:image:width", source_metadata["image_width"]),
            ("og:image:height", source_metadata["image_height"]),
            ("og:image:alt", source_metadata["image_alt"]),
            ("twitter:site", source_metadata["twitter_site"]),
            ("twitter:image:alt", source_metadata["image_alt"]),
        ):
            if parsed.meta.get(key) != expected:
                errors.append(f"{name}: {key} does not match homepage source data")
        if parsed.meta.get("og:title") != parsed.meta.get("twitter:title"):
            errors.append(f"{name}: Open Graph and X titles do not match")
        if parsed.meta.get("og:description") != parsed.meta.get("twitter:description") or parsed.meta.get("og:description") != parsed.meta.get("description"):
            errors.append(f"{name}: social descriptions do not match")
        if parsed.meta.get("og:url") != parsed.meta.get("canonical"):
            errors.append(f"{name}: social URL does not match the canonical URL")
        if parsed.meta.get("twitter:card") != "summary":
            errors.append(f"{name}: expected a summary card for the portrait image")
        if parsed.meta.get("og:type") not in ("website", "article"):
            errors.append(f"{name}: invalid Open Graph type")
        expected_locale = "zh_CN" if parsed.lang.lower().startswith("zh") else "en_US"
        if parsed.meta.get("og:locale") != expected_locale:
            errors.append(f"{name}: social locale does not match the page language")
        if file == (ROOT / "index.html").resolve():
            if parsed.meta.get("og:title") != source_metadata["title"] or parsed.meta.get("og:description") != source_metadata["description"]:
                errors.append("Homepage social title or description does not match its source metadata")
            if parsed.meta.get("og:url") != source_metadata["origin"] + "/" or parsed.meta.get("og:type") != "website":
                errors.append("Homepage social URL or Open Graph type is incorrect")
        elif len(name.parts) == 3 and name.parts[0] == "blog" and name.parts[1] != "tags":
            if parsed.meta.get("og:type") != "article":
                errors.append(f"{name}: article page Open Graph type must be article")

    for post_page in (ROOT / "blog").glob("*/index.html"):
        if post_page.parent.name == "tags":
            continue
        html = post_page.read_text(encoding="utf-8")
        name = post_page.relative_to(ROOT)
        parsed = ArticleStructure()
        parsed.feed(html)
        if parsed.language not in ("en", "zh-CN"):
            errors.append(f"{name}: missing or unsupported page language")
        if parsed.h1_count != 1 or parsed.body_h1:
            errors.append(f"{name}: expected one page H1 and no H1 inside article")
        if not parsed.article_found:
            errors.append(f"{name}: article body missing")
        if parsed.pre_count != parsed.pre_with_code:
            errors.append(f"{name}: code block missing code element")
        if parsed.table_count != parsed.wrapped_table_count:
            errors.append(f"{name}: table missing scroll wrapper")
        if parsed.image_errors:
            errors.extend(f"{name}: {issue}" for issue in parsed.image_errors)
        for anchor in parsed.toc_links:
            if anchor not in pages[post_page.resolve()].ids:
                errors.append(f"{name}: missing inline TOC target #{anchor}")
    posts = json.loads((ROOT / "blog/posts.json").read_text(encoding="utf-8"))
    assert isinstance(posts, list), "Post index is not a list"
    slugs = set()
    for post in posts:
        slug = post["slug"]
        if slug in slugs:
            errors.append(f"Duplicate post slug: {slug}")
        slugs.add(slug)
        if not (ROOT / "blog" / slug / "index.html").is_file():
            errors.append(f"Missing HTML for post: {slug}")

    rss = ElementTree.parse(ROOT / "rss.xml").getroot()
    if rss.tag != "rss" or rss.get("version") != "2.0":
        errors.append("RSS feed is not RSS 2.0")
    if rss.findtext("./channel/title") != source_metadata["site_name"] + " · Blog" or rss.findtext("./channel/description") != source_metadata["description"]:
        errors.append("RSS channel metadata differs from homepage")
    if rss.findtext("./channel/link") != origin + "/blog/":
        errors.append("RSS channel link differs from the canonical blog URL")
    items = rss.findall("./channel/item")
    if len(items) != len(posts):
        errors.append("RSS item count does not match posts")
    for post, item in zip(posts, items):
        url = origin + post["url"]
        if item.findtext("link") != url or item.findtext("guid") != url:
            errors.append(f"RSS URL or GUID differs for {post['slug']}")
        if item.findtext("title") != post["title"] or parsedate_to_datetime(item.findtext("pubDate")).date().isoformat() != post["date"]:
            errors.append(f"RSS title or date differs for {post['slug']}")
        body = item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded")
        if not body:
            errors.append(f"RSS body missing for {post['slug']}")
        else:
            article = Page()
            article.feed(body)
            for link in article.links:
                if not urlsplit(link).scheme:
                    errors.append(f"RSS body has a relative link for {post['slug']}: {link}")

    xml = ElementTree.parse(ROOT / "sitemap.xml")
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    sitemap_urls = [loc.text for loc in xml.findall(f".//{ns}loc")]
    expected_urls = {canonical_page_url(origin, file.relative_to(ROOT)) for file in pages}
    if set(sitemap_urls) != expected_urls or len(sitemap_urls) != len(expected_urls):
        errors.append("Sitemap does not match generated HTML pages")

    if errors:
        raise SystemExit("Static site verification failed:\n" + "\n".join(errors))
    print(f"Verified {len(pages)} HTML pages, {len(posts)} posts, RSS, sitemap and canonical URLs.")


if __name__ == "__main__":
    main()
