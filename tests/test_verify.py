"""Tests for SEO metadata, canonical URLs, and final artifact link verification."""
import tempfile
import unittest
from pathlib import Path

from scripts import verify as site_verify
from site_metadata import canonical_page_url, load_site_metadata, render_homepage, render_social_metadata, site_url

ROOT = Path(__file__).resolve().parents[1]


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
