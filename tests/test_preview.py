"""Safety-critical checks for preview.py atomic build, rollback, and source watching."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("preview", Path(__file__).resolve().parents[1] / "preview.py")
preview = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preview)


class PreviewTests(unittest.TestCase):
    def preview_root(self, root):
        for name in ("assets", "scripts", "_site"):
            (root / name).mkdir(parents=True)
        (root / "index.html").write_text("source")
        (root / "robots.txt").write_text("robots")
        (root / "_site/index.html").write_text("last good build")

    def test_failed_or_broken_build_keeps_last_good_site(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.preview_root(root)
            with patch.object(preview, "ROOT", root), patch.object(preview, "SITE", root / "_site"), \
                 patch.object(preview.site_build, "build", side_effect=ValueError("invalid")):
                with self.assertRaises(ValueError):
                    preview.build()
            self.assertEqual((root / "_site/index.html").read_text(), "last good build")
            self.assertEqual(list(root.glob(".preview-*")), [])

            def broken_render(source, staged, options):
                staged.mkdir()
                (staged / "index.html").write_text(
                    '<link rel="canonical" href="https://example.org/"><a href="missing.html">Broken</a>')
                return ([], [])

            with patch.object(preview, "ROOT", root), patch.object(preview, "SITE", root / "_site"), \
                 patch.object(preview.site_build, "build", side_effect=broken_render):
                with self.assertRaisesRegex(ValueError, "missing local resource"):
                    preview.build()
            self.assertEqual((root / "_site/index.html").read_text(), "last good build")

    def test_failed_publication_restores_previous_site(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.preview_root(root)

            def render(source, staged, options):
                staged.mkdir()
                (staged / "index.html").write_text('<link rel="canonical" href="https://example.org/">new')
                return ([], [])

            real_rename = Path.rename

            def fail_staged(path, destination):
                if path.name == "site":
                    raise OSError("publication failed")
                return real_rename(path, destination)

            with patch.object(preview, "ROOT", root), patch.object(preview, "SITE", root / "_site"), \
                 patch.object(preview.site_build, "build", side_effect=render), \
                 patch.object(Path, "rename", fail_staged):
                with self.assertRaises(OSError):
                    preview.build()
            self.assertEqual((root / "_site/index.html").read_text(), "last good build")

    def test_build_refuses_source_and_ancestor_destinations(self):
        with patch.object(preview.site_build, "build") as render:
            for path in (preview.ROOT, preview.ROOT.parent, preview.ROOT / "assets"):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    preview.build(destination=path)
            render.assert_not_called()

    def test_source_watcher_ignores_generated_outputs(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(preview, "ROOT", Path(directory)), \
             patch.object(preview.site_build, "SOURCE_FILES", ("robots.txt",)), \
             patch.object(preview.site_build, "SOURCE_DIRS", ("content",)):
            root = Path(directory)
            for folder in ("content", "assets", "scripts", "_site", ".venv", ".git"):
                (root / folder).mkdir(parents=True, exist_ok=True)
            (root / "index.html").write_text("home")
            original = preview.source_state()
            for generated in ("_site/index.html", "sitemap.xml", ".git/config", ".venv/test.py"):
                (root / generated).write_text("generated")
            self.assertEqual(preview.source_state(), original)
            source = root / "content/new.md"
            source.write_text("source")
            self.assertIn(source, preview.source_state())


if __name__ == "__main__":
    unittest.main()
