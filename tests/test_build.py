"""Tests for article metadata, blog index, layout, image alt contract, and portable builds."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

import build
from blog_index import ROOT, build_index, check_index, get_post, post_slug, post_tags, write_index
from scripts import site_build
from site_metadata import site_url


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

    def test_tracked_blog_index_is_current(self):
        check_index(ROOT)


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

    def test_shared_layout_and_title_escaping(self):
        shared = build.shared_layout()
        self.assertNotIn("?v=", shared["css"] + shared["scripts"])
        self.assertIn('href="/assets/icons/favicon.svg"', shared["icons"])
        with patch.dict(build.SITE_METADATA, site_name="New & Name"):
            html = build.layout("Page", "Description", build.SITE + "/blog/", "<p>Body</p>", shared=shared)
        self.assertIn("<title>Page · New &amp; Name</title>", html)
        self.assertIn("<p>Body</p>", html)

    def test_full_portable_build_under_alternate_origin(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "renamed-private-website"
            root.mkdir()
            for name in site_build.SOURCE_FILES:
                shutil.copy2(ROOT / name, root / name)
            for name in ("posts", "assets", "scripts"):
                shutil.copytree(ROOT / name, root / name)
            home = root / "index.html"
            home.write_text(home.read_text(encoding="utf-8").replace(
                'href="' + site_url(root) + '/"', 'href="https://portable.example.org/"', 1), encoding="utf-8")
            site_build.assemble(root)
            site = root / "_site"
            for name in ("LICENSE", "LICENSE-CONTENT", "LICENSING.md", "README.md"):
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


if __name__ == "__main__":
    unittest.main()
