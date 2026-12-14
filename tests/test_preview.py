"""Safety-critical checks for preview.py atomic build, rollback, source watching, and port binding."""
import contextlib
import errno
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("preview", Path(__file__).resolve().parents[1] / "preview.py")
preview = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preview)


class DummyServer:
    def __init__(self, address, handler):
        self.server_address = (address[0], 54321 if address[1] == 0 else address[1])
        self.handler = handler

    def __enter__(self):
        return self

    def __exit__(self, *error):
        return False

    def serve_forever(self):
        pass

    def shutdown(self):
        pass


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
                 patch.object(preview.site_builder, "build", side_effect=ValueError("invalid")):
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
                 patch.object(preview.site_builder, "build", side_effect=broken_render):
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
                 patch.object(preview.site_builder, "build", side_effect=render), \
                 patch.object(Path, "rename", fail_staged):
                with self.assertRaises(OSError):
                    preview.build()
            self.assertEqual((root / "_site/index.html").read_text(), "last good build")

    def test_build_refuses_source_and_ancestor_destinations(self):
        with patch.object(preview.site_builder, "build") as render:
            for path in (preview.ROOT, preview.ROOT.parent, preview.ROOT / "assets"):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    preview.build(destination=path)
            render.assert_not_called()

    def test_source_watcher_ignores_generated_outputs(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(preview, "ROOT", Path(directory)), \
             patch.object(preview.site_builder, "SOURCE_FILES", ("robots.txt",)), \
             patch.object(preview.site_builder, "SOURCE_DIRS", ("content",)):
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

    def _run_main(self, argv, busy_ports=(), occupant=None):
        bound, stdout, stderr = [], io.StringIO(), io.StringIO()

        def fake_server(addr, handler):
            bound.append(addr)
            if addr[1] in busy_ports:
                raise OSError(errno.EADDRINUSE, "Address already in use")
            return DummyServer(addr, handler)

        with patch.object(preview.sys, "argv", ["preview.py", *argv]), \
             patch.object(preview, "ensure_dependencies"), \
             patch.object(preview, "rebuild", return_value=True), \
             patch.object(preview, "source_state", return_value={}), \
             patch.object(preview, "watch", side_effect=KeyboardInterrupt), \
             patch.object(preview, "PreviewServer", side_effect=fake_server), \
             patch.object(preview, "inspect_port_occupant", return_value=occupant) as inspect_mock, \
             contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            try:
                preview.main()
                code = 0
            except SystemExit as exited:
                code = exited.code
        return code, bound, stdout.getvalue(), stderr.getvalue(), inspect_mock

    def test_default_port_available_binds_without_lookup(self):
        code, bound, out, _, inspect_mock = self._run_main([])
        self.assertEqual((code, bound), (0, [("127.0.0.1", preview.DEFAULT_PORT)]))
        inspect_mock.assert_not_called()
        self.assertIn(f"{preview.SITE_NAME} http://127.0.0.1:{preview.DEFAULT_PORT}/", out)

    def test_default_port_in_use_falls_back_to_ephemeral_port(self):
        occupant = {"pid": 4321, "name": "python.exe", "cmdline": r'python.exe E:\GitHub\OtherSite\preview.py'}
        code, bound, out, _, inspect_mock = self._run_main([], busy_ports={preview.DEFAULT_PORT}, occupant=occupant)
        self.assertEqual((code, bound), (0, [("127.0.0.1", preview.DEFAULT_PORT), ("127.0.0.1", 0)]))
        inspect_mock.assert_called_once_with(preview.DEFAULT_PORT)
        self.assertIn("端口 8765 已被占用：OtherSite 本地预览（python.exe，PID 4321）", out)
        self.assertIn(f"{preview.SITE_NAME} 已切换到 http://127.0.0.1:54321/", out)

    def test_explicit_port_in_use_exits_without_fallback(self):
        occupant = {"pid": 9876, "name": "node.exe", "cmdline": "node server.js"}
        code, bound, _, err, inspect_mock = self._run_main(["--port", "8765"], busy_ports={8765}, occupant=occupant)
        self.assertEqual((code, bound), (1, [("127.0.0.1", 8765)]))
        inspect_mock.assert_called_once_with(8765)
        self.assertIn("端口 8765 已被占用：node.exe（PID 9876）", err)
        self.assertIn("--port", err)

    def test_explicit_port_zero_binds_ephemeral_directly(self):
        code, bound, out, _, inspect_mock = self._run_main(["--port", "0"])
        self.assertEqual((code, bound), (0, [("127.0.0.1", 0)]))
        inspect_mock.assert_not_called()
        self.assertIn(f"{preview.SITE_NAME} http://127.0.0.1:54321/", out)

    def test_format_port_in_use_variants(self):
        self.assertEqual(
            preview.format_port_in_use(8765, {"pid": 1234, "name": "python.exe", "cmdline": r'"C:\Python\python.exe" "E:\GitHub\DemoSite\preview.py"'}),
            "端口 8765 已被占用：DemoSite 本地预览（python.exe，PID 1234）",
        )
        self.assertEqual(
            preview.format_port_in_use(8765, {"pid": 5678, "name": "nginx.exe", "cmdline": "nginx.exe -g daemon off;"}),
            "端口 8765 已被占用：nginx.exe（PID 5678）",
        )
        self.assertEqual(preview.format_port_in_use(8765, None), "端口 8765 已被占用（无法识别占用进程）")
        self.assertEqual(preview.format_port_in_use(8765, {"pid": 5678, "name": "", "cmdline": ""}), "端口 8765 已被占用（无法识别占用进程）")


if __name__ == "__main__":
    unittest.main()
