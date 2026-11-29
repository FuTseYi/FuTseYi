"""Tests for homepage-owned identity, social metadata, and generated navigation."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import site_metadata
from site_metadata import canonical_page_url, load_site_metadata, render_homepage, render_social_metadata, site_url

ROOT = Path(__file__).resolve().parents[1]


class SiteMetadataTests(unittest.TestCase):
    def test_load_site_metadata_parses_homepage_only_once(self):
        with patch.object(site_metadata, "_parse_homepage",
                          wraps=site_metadata._parse_homepage) as parse:
            metadata = load_site_metadata(ROOT)
        self.assertEqual(metadata["origin"], site_url(ROOT))
        parse.assert_called_once_with(ROOT)

    def test_homepage_generation_uses_source_order_and_portrait(self):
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
            metadata = load_site_metadata(root)
            generated = render_homepage(source, metadata)
            self.assertEqual(metadata["title"], "Example & Home")
            self.assertEqual(metadata["site_name"], metadata["title"])
            self.assertIn('property="og:title" content="Example &amp; Home"', generated)
            self.assertIn('property="og:site_name" content="Example &amp; Home"', generated)
            self.assertIn('property="og:description" content="A &amp; B"', generated)
            self.assertIn('name="twitter:description" content="A &amp; B"', generated)
            self.assertIn('property="og:url" content="https://example.org/"', generated)
            self.assertEqual(generated.count('name="twitter:site"'), 1)
            self.assertIn('name="twitter:site" content="@example"', generated)
            self.assertNotIn('content="stale"', generated)
            self.assertIn('content="https://example.org/assets/images/profile/portrait.png"', generated)
            self.assertIn('content="A portrait"', generated)
            self.assertLess(generated.index('href="#second"'), generated.index('href="#first"'))
            self.assertNotIn('href="#unlisted"', generated)
            self.assertIn('content="zh_CN"', generated)
            changed = source.replace('Example &amp; Home', 'New identity').replace(
                'A &amp; B', 'New description').replace('example.org', 'new.example').replace(
                'x.com/example', 'x.com/new_account')
            (root / "index.html").write_text(changed, encoding="utf-8")
            updated = render_homepage(changed, load_site_metadata(root))
            for value in ("New identity", "New description", "https://new.example/",
                          "https://new.example/assets/images/profile/portrait.png", "@new_account"):
                with self.subTest(value=value):
                    self.assertIn(f'content="{value}"', updated)

    def test_canonical_origin_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "index.html"
            for origin in ("https://example.org", "https://www.example.org"):
                with self.subTest(origin=origin):
                    source.write_text(f'<link rel="canonical" href="{origin}/">', encoding="utf-8")
                    self.assertEqual(site_url(root), origin)
            for url in ("http://example.org/", "https://example.org/path/", "https://example.org/?test=1"):
                with self.subTest(url=url):
                    source.write_text(f'<link rel="canonical" href="{url}">', encoding="utf-8")
                    with self.assertRaises(ValueError):
                        site_url(root)

    def test_canonical_page_url_maps_generated_index_files(self):
        self.assertEqual(canonical_page_url("https://example.org", Path("index.html")),
                         "https://example.org/")
        self.assertEqual(canonical_page_url("https://example.org", Path("blog/index.html")),
                         "https://example.org/blog/")
        self.assertEqual(canonical_page_url("https://example.org", Path("blog/example/index.html")),
                         "https://example.org/blog/example/")
        for invalid in (Path("blog/article.html"), Path("../index.html"),
                        Path(Path.cwd().anchor) / "tmp/index.html"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                canonical_page_url("https://example.org", invalid)

    def test_social_metadata_is_shared_and_escaped(self):
        metadata = load_site_metadata(ROOT)
        rendered = render_social_metadata(metadata, 'A "quoted" title', "Description",
                                          metadata["origin"] + "/blog/test/", "en", "article",
                                          ["Python & Tools"])
        self.assertIn('content="A &quot;quoted&quot; title"', rendered)
        self.assertIn('content="Python &amp; Tools"', rendered)
        self.assertIn('name="twitter:card"', rendered)
        self.assertIn('property="og:image"', rendered)


if __name__ == "__main__":
    unittest.main()
