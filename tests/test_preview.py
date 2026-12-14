"""Safety-critical checks for preview.py atomic build, rollback, source watching, and port binding."""
import contextlib
import errno
import importlib.util
import io
import re
import subprocess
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

    def test_default_port_available_binds_directly_without_diagnosis(self):
        bound = []

        def fake_server(address, handler):
            bound.append(address)
            return DummyServer(address, handler)

        stdout = io.StringIO()
        with patch.object(preview, "ensure_dependencies"), \
             patch.object(preview, "rebuild", return_value=True), \
             patch.object(preview, "source_state", return_value={}), \
             patch.object(preview, "watch", side_effect=KeyboardInterrupt), \
             patch.object(preview, "PreviewServer", side_effect=fake_server), \
             patch.object(preview, "inspect_port_occupant") as inspect_mock, \
             contextlib.redirect_stdout(stdout):
            preview.main([])

        self.assertEqual(bound, [("127.0.0.1", preview.DEFAULT_PORT)])
        inspect_mock.assert_not_called()
        output = stdout.getvalue()
        self.assertIn("FuTseYi", output)
        self.assertIn(f"http://127.0.0.1:{preview.DEFAULT_PORT}/", output)
        self.assertNotIn("已被占用", output)

    def test_default_port_occupied_falls_back_to_ephemeral_port(self):
        in_use = OSError(errno.EADDRINUSE, "Address already in use")
        in_use.winerror = 10048
        bound = []

        def fake_server(address, handler):
            bound.append(address)
            if address[1] == preview.DEFAULT_PORT:
                raise in_use
            return DummyServer(address, handler)

        occupant = {
            "pid": 4321,
            "name": "python.exe",
            "cmdline": r'C:\Python310\python.exe E:\GitHub\OtherSite\preview.py',
        }
        stdout = io.StringIO()
        with patch.object(preview, "ensure_dependencies"), \
             patch.object(preview, "rebuild", return_value=True), \
             patch.object(preview, "source_state", return_value={}), \
             patch.object(preview, "watch", side_effect=KeyboardInterrupt), \
             patch.object(preview, "PreviewServer", side_effect=fake_server), \
             patch.object(preview, "inspect_port_occupant", return_value=occupant) as inspect_mock, \
             contextlib.redirect_stdout(stdout):
            preview.main([])

        self.assertEqual(bound, [("127.0.0.1", preview.DEFAULT_PORT), ("127.0.0.1", 0)])
        inspect_mock.assert_called_once_with(preview.DEFAULT_PORT)
        output = stdout.getvalue()
        self.assertIn("端口 8765 已被占用：OtherSite 本地预览（python.exe，PID 4321）", output)
        self.assertIn("FuTseYi 已切换到 http://127.0.0.1:54321/", output)

        # Non-in-use bind errors must exit without falling back to port 0.
        permission_error = OSError(errno.EACCES, "Permission denied")
        stderr = io.StringIO()
        with patch.object(preview, "ensure_dependencies"), \
             patch.object(preview, "PreviewServer", side_effect=permission_error) as server_mock, \
             patch.object(preview, "inspect_port_occupant") as inspect_mock, \
             contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as exited:
                preview.main([])
        self.assertEqual(exited.exception.code, 1)
        self.assertEqual(server_mock.call_count, 1)
        inspect_mock.assert_not_called()

    def test_explicit_port_occupied_exits_nonzero_without_fallback(self):
        in_use = OSError(errno.EADDRINUSE, "Address already in use")
        in_use.winerror = 10048
        bound = []

        def fake_server(address, handler):
            bound.append(address)
            raise in_use

        occupant = {"pid": 9876, "name": "node.exe", "cmdline": "node server.js"}
        stderr = io.StringIO()
        with patch.object(preview, "ensure_dependencies"), \
             patch.object(preview, "PreviewServer", side_effect=fake_server), \
             patch.object(preview, "inspect_port_occupant", return_value=occupant) as inspect_mock, \
             contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as exited:
                preview.main(["--port", "8765"])

        self.assertEqual(exited.exception.code, 1)
        self.assertEqual(bound, [("127.0.0.1", 8765)])
        inspect_mock.assert_called_once_with(8765)
        error_text = stderr.getvalue()
        self.assertIn("端口 8765 已被占用：node.exe（PID 9876）", error_text)
        self.assertIn("--port", error_text)

    def test_explicit_port_zero_binds_ephemeral_port_directly(self):
        stdout = io.StringIO()
        with patch.object(preview, "ensure_dependencies"), \
             patch.object(preview, "rebuild", return_value=True), \
             patch.object(preview, "source_state", return_value={}), \
             patch.object(preview, "watch", side_effect=KeyboardInterrupt), \
             patch.object(preview, "inspect_port_occupant") as inspect_mock, \
             contextlib.redirect_stdout(stdout):
            preview.main(["--port", "0"])

        inspect_mock.assert_not_called()
        output = stdout.getvalue()
        self.assertIn("FuTseYi", output)
        match = re.search(r"http://127\.0\.0\.1:(\d+)/", output)
        self.assertIsNotNone(match)
        self.assertGreater(int(match.group(1)), 0)

    def test_occupant_identification_and_degraded_formatting(self):
        self.assertEqual(
            preview.format_port_in_use(8765, {
                "pid": 1111,
                "name": "python.exe",
                "cmdline": r'"C:\Python310\python.exe" "E:\GitHub\FuTseYi-Web\preview.py"',
            }),
            "端口 8765 已被占用：FuTseYi 本地预览（python.exe，PID 1111）",
        )
        self.assertEqual(
            preview.format_port_in_use(8765, {
                "pid": 2222,
                "name": "python3",
                "cmdline": "/usr/bin/python3 /home/user/AlphaSite/preview.py --port 8765",
            }),
            "端口 8765 已被占用：AlphaSite 本地预览（python3，PID 2222）",
        )
        self.assertEqual(
            preview.format_port_in_use(8765, {
                "pid": 2223,
                "name": "python.exe",
                "cmdline": f'python.exe "{preview.ROOT / "preview.py"}"',
            }),
            "端口 8765 已被占用：FuTseYi 本地预览（python.exe，PID 2223）",
        )
        self.assertEqual(
            preview.format_port_in_use(8765, {
                "pid": 2224,
                "name": "python.exe",
                "cmdline": r'"E:\GitHub\BetaSite\.venv\Scripts\python.exe" preview.py',
            }),
            "端口 8765 已被占用：BetaSite 本地预览（python.exe，PID 2224）",
        )
        self.assertEqual(
            preview.format_port_in_use(8765, {
                "pid": 3333,
                "name": "nginx.exe",
                "cmdline": "nginx.exe -g daemon off;",
            }),
            "端口 8765 已被占用：nginx.exe（PID 3333）",
        )
        self.assertEqual(
            preview.format_port_in_use(8765, None),
            "端口 8765 已被占用（无法识别占用进程）",
        )
        self.assertEqual(
            preview.format_port_in_use(8765, {"pid": 4444, "name": "", "cmdline": ""}),
            "端口 8765 已被占用（无法识别占用进程）",
        )

        sample_netstat = "\n".join([
            "  TCP    0.0.0.0:8765           0.0.0.0:0              LISTENING       1001",
            "  TCP    127.0.0.1:8765         0.0.0.0:0              LISTENING       2002",
            "  TCP    127.0.0.1:18765        0.0.0.0:0              LISTENING       3003",
            "  TCP    127.0.0.1:8765         127.0.0.1:50000        ESTABLISHED     4004",
        ])
        self.assertEqual(preview._parse_netstat_pid(sample_netstat, 8765), 2002)
        self.assertEqual(preview._parse_netstat_pid(sample_netstat, 18765), 3003)
        self.assertIsNone(preview._parse_netstat_pid(sample_netstat, 9999))

        with patch.object(preview.subprocess, "run", side_effect=subprocess.TimeoutExpired("netstat", 3)):
            self.assertIsNone(preview.inspect_port_occupant(8765))

        # Inspection failure must never block default-port fallback.
        in_use = OSError(errno.EADDRINUSE, "Address already in use")
        stdout = io.StringIO()
        calls = [in_use, DummyServer(("127.0.0.1", 0), None)]
        with patch.object(preview, "ensure_dependencies"), \
             patch.object(preview, "rebuild", return_value=True), \
             patch.object(preview, "source_state", return_value={}), \
             patch.object(preview, "watch", side_effect=KeyboardInterrupt), \
             patch.object(preview, "PreviewServer", side_effect=calls), \
             patch.object(preview, "inspect_port_occupant", return_value=None), \
             contextlib.redirect_stdout(stdout):
            preview.main([])
        output = stdout.getvalue()
        self.assertIn("端口 8765 已被占用（无法识别占用进程）", output)
        self.assertIn("FuTseYi 已切换到 http://127.0.0.1:54321/", output)


if __name__ == "__main__":
    unittest.main()
