"""Tests for article metadata, blog index, build pipeline, SEO metadata, and verification."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build
from blog_index import ROOT, build_index, check_index, get_post, post_slug, post_tags, write_index
import verify as site_verify
from site_metadata import (
    canonical_page_url,
    load_site_metadata,
    render_homepage,
    render_social_metadata,
    site_url,
)


class Images(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = []

    def handle_starttag(self, tag, attributes):
        if tag == "img":
            self.images.append(dict(attributes))


class PostAndIndexTests(unittest.TestCase):
    def test_frontmatter_parsing_and_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "index.md"
            path.write_text('---\r\ntitle: "A title"\r\ndate: 2026-11-03\r\ntags: Notes, Python\r\n---\r\n\nBody\n',
                            encoding="utf-8", newline="")
            metadata, body = get_post(path)
            self.assertEqual(metadata["title"], "A title")
            self.assertEqual(body, "\nBody\n")
            self.assertEqual(post_tags({"tags": " Python, Notes, Python, , Notes "}), ["Python", "Notes"])
            self.assertEqual(post_slug(Path(directory) / "good-slug" / "index.md"), "good-slug")

            for content, pattern in (
                ("No metadata", "Missing --- frontmatter"),
                ("---\ntitle: Valid\ndate: 2026-11-03\nbroken\n---\nBody", "Invalid metadata line"),
                ("---\ndate: 2026-11-03\n---\nBody", "Missing title"),
                ("---\ntitle: Valid\ndate: not-a-date\n---\nBody", ""),
            ):
                path.write_text(content, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, pattern):
                    get_post(path)
            with self.assertRaisesRegex(ValueError, "lowercase URL slug"):
                post_slug(Path(directory) / "Bad Slug" / "index.md")

    def test_blog_index_sorting_and_stale_detection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for slug, title, day, tags in (
                ("older", "Older", "2026-10-01", "Notes, Python"),
                ("newer", "Newer", "2026-11-02", "Python, Notes, Python"),
            ):
                folder = root / "posts" / slug
                folder.mkdir(parents=True)
                (folder / "index.md").write_text(
                    f"---\ntitle: {title}\ndate: {day}\ntags: {tags}\n---\n\nBody.\n", encoding="utf-8")
            self.assertEqual([item["slug"] for item in build_index(root)], ["newer", "older"])
            write_index(root)
            check_index(root)
            (root / "posts/newer/index.md").write_text(
                "---\ntitle: Updated\ndate: 2026-11-02\ntags: Notes\n---\n\nBody.\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "out of date"):
                check_index(root)


class BuildPipelineTests(unittest.TestCase):
    def render_images(self, source):
        parsed = Images()
        parsed.feed(build.markdown_parser().convert(source))
        return parsed.images

    def test_markdown_image_alt_fallback_and_raw_html_preservation(self):
        for source, alt in (
            ("![My precise screenshot](assets/example-image.png)", "My precise screenshot"),
            ("![](assets/sample_image-name.webp)", "sample image name"),
            ("![](assets/示例-image_结果.png)", "示例 image 结果"),
            ("![](assets/r%26d-design.png?v=1#zoom)", "r&d design"),
            ('<img src="assets/decorative.png" alt="">', ""),
        ):
            with self.subTest(source=source):
                image, = self.render_images(source)
                self.assertEqual(image["alt"], alt)
        image, = self.render_images('<img src="assets/custom.png">')
        self.assertNotIn("alt", image)

    def test_fenced_code_language_metadata(self):
        source = (
            "```powershell\nResolve-DnsName example.com\n```\n\n"
            "```text\nplain output\n```\n\n"
            "```\nno language\n```\n"
        )
        html = build.markdown_parser().convert(source)
        self.assertIn('data-lang="PowerShell"', html)
        self.assertEqual(html.count("data-lang="), 1)

    def test_shared_layout_and_title_escaping(self):
        shared = build.shared_layout()
        self.assertNotIn("?v=", shared["css"] + shared["scripts"])
        with patch.dict(build.SITE_METADATA, site_name="New & Name"):
            html = build.layout("Page", "Description", build.SITE + "/blog/", "<p>Body</p>", shared=shared)
        self.assertIn("<title>Page · New &amp; Name</title>", html)
        self.assertIn("<p>Body</p>", html)

    def test_full_portable_build_under_alternate_origin(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "renamed-private-website"
            root.mkdir()
            for name in build.SOURCE_FILES:
                shutil.copy2(ROOT / name, root / name)
            for name in ("posts", "assets", "scripts"):
                shutil.copytree(ROOT / name, root / name)
            home = root / "index.html"
            home.write_text(home.read_text(encoding="utf-8").replace(
                'href="' + site_url(root) + '/"', 'href="https://portable.example.org/"', 1), encoding="utf-8")
            build.assemble(root)
            site = root / "_site"
            for name in ("LICENSE", "LICENSE-CONTENT", "LICENSING.md", "README.md", "rss.xml", "sitemap.xml"):
                self.assertTrue((site / name).is_file(), name)
            self.assertIn("https://portable.example.org/", (site / "index.html").read_text(encoding="utf-8"))
            self.assertIn("https://portable.example.org/blog/", (site / "sitemap.xml").read_text(encoding="utf-8"))
            self.assertIn("Sitemap: https://portable.example.org/sitemap.xml",
                          (site / "robots.txt").read_text(encoding="utf-8"))
            snapshot = site / "contributions.json"
            data = json.loads(snapshot.read_text(encoding="utf-8"))
            data["updated_at"] = "2020-01-01T00:00:00+00:00"
            snapshot.write_text(json.dumps(data), encoding="utf-8")
            check = subprocess.run([sys.executable, str(root / "scripts/verify.py")],
                                   cwd=root, capture_output=True, text=True)
            self.assertNotEqual(check.returncode, 0)
            self.assertIn("Homepage contributions do not match contributions.json", check.stdout + check.stderr)


class MetadataAndVerifyTests(unittest.TestCase):
    def test_homepage_social_metadata_and_toc_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "assets/images/profile/portrait.png"
            image.parent.mkdir(parents=True)
            image.write_bytes(b"test")
            source = """<!doctype html><html lang="zh-CN"><head>
<meta name="description" content="A &amp; B">
<title>Example &amp; Home</title>
<!-- SOCIAL-METADATA:START --><meta property="og:title" content="stale"><!-- SOCIAL-METADATA:END -->
<link rel="canonical" href="https://example.org/"></head><body>
<a href="https://x.com/example" rel="me">X</a>
<figure class="portrait"><img src="assets/images/profile/portrait.png" alt="A portrait" width="600" height="900"></figure>
<section id="second" data-toc-label="Second"></section><section id="unlisted"></section>
<section id="first" data-toc-label="First"></section>
<nav class="page-toc" aria-label="On this page"><!-- generated --></nav></body></html>"""
            (root / "index.html").write_text(source, encoding="utf-8")
            generated = render_homepage(source, load_site_metadata(root))
            for expected in (
                'property="og:title" content="Example &amp; Home"',
                'property="og:description" content="A &amp; B"',
                'name="twitter:site" content="@example"',
                'content="https://example.org/assets/images/profile/portrait.png"',
                'content="zh_CN"',
            ):
                self.assertIn(expected, generated)
            self.assertNotIn('content="stale"', generated)
            self.assertLess(generated.index('href="#second"'), generated.index('href="#first"'))
            self.assertNotIn('href="#unlisted"', generated)

    def test_portrait_dimensions_auto_detected_from_image_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "assets/images/profile/portrait.png"
            image.parent.mkdir(parents=True)
            # Minimal PNG header declaring 1024 x 1024.
            image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 8 + (1024).to_bytes(4, "big") + (1024).to_bytes(4, "big"))
            source = """<!doctype html><html lang="en"><head>
<meta name="description" content="Auto size">
<title>Auto</title>
<!-- SOCIAL-METADATA:START --><!-- SOCIAL-METADATA:END -->
<link rel="canonical" href="https://example.org/"></head><body>
<a href="https://x.com/example" rel="me">X</a>
<figure class="portrait"><div class="intro-portrait"><div class="portrait-frame"><img src="assets/images/profile/portrait.png" alt="Portrait" width="600" height="900"></div></div></figure>
<section id="about" data-toc-label="About"></section>
<nav class="page-toc" aria-label="On this page"></nav></body></html>"""
            (root / "index.html").write_text(source, encoding="utf-8")
            metadata = load_site_metadata(root)
            self.assertEqual((metadata["image_width"], metadata["image_height"]), ("1024", "1024"))
            generated = render_homepage(source, metadata)
            self.assertIn('property="og:image:width" content="1024"', generated)
            self.assertIn('property="og:image:height" content="1024"', generated)
            self.assertIn('width="1024" height="1024" style="--portrait-w:1024;--portrait-h:1024"', generated)
            # Also works when source <img> omits width/height attributes completely.
            no_dims = source.replace(' width="600" height="900"', "")
            (root / "index.html").write_text(no_dims, encoding="utf-8")
            self.assertIn('width="1024" height="1024" style="--portrait-w:1024;--portrait-h:1024"',
                          render_homepage(no_dims, load_site_metadata(root)))

    def test_canonical_origin_and_page_url_mapping(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "index.html"
            source.write_text('<link rel="canonical" href="https://www.example.org/">', encoding="utf-8")
            self.assertEqual(site_url(root), "https://www.example.org")
            for bad in ("http://example.org/", "https://example.org/path/", "https://example.org/?q=1"):
                source.write_text(f'<link rel="canonical" href="{bad}">', encoding="utf-8")
                with self.assertRaises(ValueError):
                    site_url(root)
        self.assertEqual(canonical_page_url("https://example.org", Path("index.html")), "https://example.org/")
        self.assertEqual(canonical_page_url("https://example.org", Path("blog/post/index.html")),
                         "https://example.org/blog/post/")
        for invalid in (Path("blog/article.html"), Path("../index.html")):
            with self.assertRaises(ValueError):
                canonical_page_url("https://example.org", invalid)

    def test_social_metadata_escaping(self):
        metadata = load_site_metadata(ROOT)
        rendered = render_social_metadata(metadata, 'A "quoted" title', "Description",
                                          metadata["origin"] + "/blog/test/", "en", "article", ["Python & Tools"])
        self.assertIn('content="A &quot;quoted&quot; title"', rendered)
        self.assertIn('content="Python &amp; Tools"', rendered)

    def test_seo_page_identity_and_noindex_contract(self):
        def page(*, canonical=None, duplicate=False, robots=None):
            canonicals = [canonical] * (2 if duplicate else 1) if canonical else []
            head = "".join(f'<link rel="canonical" href="{u}">' for u in canonicals)
            if robots:
                head += f'<meta name="robots" content="{robots}">'
            result = site_verify.Page()
            result.feed(f"<html><head>{head}</head><body></body></html>")
            return result

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "blog/example/index.html"
            self.assertEqual(site_verify.check_page_identity(
                {path: page(canonical="https://example.org/blog/example/")}, root, "https://example.org"), [])
            self.assertIn("canonical", " ".join(site_verify.check_page_identity(
                {path: page(canonical="https://example.org/")}, root, "https://example.org")))
            self.assertIn("exactly one", " ".join(site_verify.check_page_identity(
                {path: page(canonical="https://example.org/blog/example/", duplicate=True)}, root, "https://example.org")))
            self.assertIn("noindex", " ".join(site_verify.check_page_identity(
                {path: page(canonical="https://example.org/blog/example/", robots="NOINDEX")}, root, "https://example.org")))

    def test_final_artifact_link_and_https_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "blog").mkdir()
            (root / "assets").mkdir()
            (root / "assets/photo.png").write_bytes(b"photo")
            (root / "index.html").write_text(
                '<link rel="canonical" href="https://example.org/">'
                '<a href="https://example.org/blog/#section">Blog</a>'
                '<meta property="og:image" content="https://example.org/assets/photo.png">', encoding="utf-8")
            blog = root / "blog/index.html"
            blog.write_text('<div id="section"></div><img srcset="/assets/photo.png 1x">', encoding="utf-8")
            self.assertEqual(site_verify.verify_links(root), 2)
            blog.write_text('<div id="section"></div><img srcset="/assets/missing.png 1x">', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "missing local resource"):
                site_verify.verify_links(root)
            blog.write_text('<div id="section"></div><img src="http://example.org/assets/photo.png">', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "non-HTTPS"):
                site_verify.verify_links(root)


if __name__ == "__main__":
    unittest.main()
