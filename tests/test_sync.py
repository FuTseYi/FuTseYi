"""Tests for GitHub contribution snapshots and Profile README synchronization."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import contributions as activity
import sync_readme as sync
from blog_index import build_index

ROOT = Path(__file__).resolve().parents[1]


def entry(name, date="2026-01-01T00:00:00Z", description=""):
    return {"name": name, "date": date, "activity": "Commit",
            "description": description, "language": "Python"}


def snapshot(entries):
    return {"updated_at": "2026-11-08T04:36:39+00:00", "entries": entries}


class ActivityTests(unittest.TestCase):
    def test_tracked_snapshot_is_valid(self):
        data = json.loads((ROOT / "contributions.json").read_text(encoding="utf-8"))
        activity.validate_snapshot(data)

    def test_schema_rejects_invalid_entries(self):
        for bad in (
            snapshot([entry("Org/Repo"), entry("org/repo")]),
            snapshot([entry("../secret")]),
            snapshot([entry("FuTseYi/FuTseYi")]),
            snapshot([entry("org/repo", "2026-01-01T00:00:00")]),
            snapshot([entry("org/repo", "2999-01-01T00:00:00Z")]),
            snapshot([{"name": "org/repo", "date": "2026-01-01T00:00:00Z"}]),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                activity.validate_snapshot(bad)

    def test_render_escapes_untrusted_metadata(self):
        html = activity.render(snapshot([entry("org/repo", description="<script>alert(1)</script>")]))
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)

    def test_offline_build_and_bad_snapshot_protection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "_site").mkdir()
            (root / "_site/index.html").write_text(activity.START + activity.END)
            original = snapshot([entry("org/repo")])
            (root / "contributions.json").write_text(json.dumps(original))
            with patch.object(activity, "ROOT", root), \
                 patch.object(activity, "SNAPSHOT", root / "contributions.json"), \
                 patch.object(activity, "OUTPUT", root / "_site/contributions.json"):
                activity.render_site()
            self.assertIn("org/repo", (root / "_site/index.html").read_text())

            (root / "_site/index.html").write_text("last good build")
            (root / "contributions.json").write_text('{"entries":[]}')
            with patch.object(activity, "ROOT", root), \
                 patch.object(activity, "SNAPSHOT", root / "contributions.json"):
                with self.assertRaises(ValueError):
                    activity.render_site()
            self.assertEqual((root / "_site/index.html").read_text(), "last good build")

    def test_graphql_filtering_merge_and_empty_guard(self):
        fork = {"nameWithOwner": "FuTseYi/upstream-fork", "visibility": "PUBLIC",
                "isFork": True, "description": "", "primaryLanguage": None}
        self.assertIsNone(activity.contribution(fork, "2026-11-08T00:00:00Z", "Repository"))
        self.assertEqual(activity.contribution(fork, "2026-11-08T00:00:00Z", "Pull request")["activity"], "Pull request")
        self.assertEqual(activity.merge([entry("FuTseYi/FuTseYi")]), [])
        merged = activity.merge([entry("Org/Repo", "2025-01-01T00:00:00Z"),
                                 entry("org/repo", "2026-11-01T00:00:00Z"),
                                 entry("org/older", "2025-01-01T00:00:00Z")])
        self.assertEqual([x["name"] for x in merged], ["org/repo", "org/older"])

        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "contributions.json"
            old = snapshot([entry("org/historical")])
            file.write_text(json.dumps(old))
            with patch.object(activity, "SNAPSHOT", file), \
                 patch.object(activity, "collect", return_value=snapshot([])):
                with self.assertRaisesRegex(RuntimeError, "empty"):
                    activity.refresh_snapshot()
            self.assertEqual(json.loads(file.read_text()), old)


class SyncReadmeTests(unittest.TestCase):
    def test_profile_sync_writes_only_root_readme(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            readme = root / "README.md"
            readme.write_text("Old profile\n", encoding="utf-8")
            with patch.object(sync, "ROOT", root), \
                 patch.object(sys, "argv", ["sync_readme.py", "--sync-profile"]), \
                 patch.object(sync, "render", return_value="Profile content\n"):
                sync.main()
            self.assertEqual(readme.read_bytes(), b"Profile content\n")

    def test_profile_content_and_recent_posts_match_sources(self):
        home = sync.read_home()
        result = sync.render()
        self.assertEqual([line for line in result.splitlines() if line.startswith("#")],
                         ["## About", "## Active In", "## Recent Blog"])
        for text in [*home["paragraphs"], home["languages"], *home["quotes"], *home["links"]]:
            self.assertIn(text, result)
        expected_posts = [(sync.date.fromisoformat(item["date"]), item["slug"], item["title"])
                          for item in build_index(sync.ROOT)[:6]]
        self.assertEqual(sync.read_post_entries(), expected_posts)

    def test_markdown_inline_formatting_and_canonical_urls(self):
        self.assertEqual(sync.md('<strong class="name">Name</strong> and <em>note</em>'), "**Name** and *note*")
        self.assertEqual(sync.md("<em><a href='/about'><strong>A &amp; B</strong></a></em>"),
                         f"*[**A & B**]({sync.site_url()}/about)*")
        with patch.dict(os.environ, {"GITHUB_REPOSITORY": "NewOwner/NewOwner.github.io"}):
            result = sync.render()
        self.assertIn(f"{sync.site_url()}/blog/", result)


if __name__ == "__main__":
    unittest.main()
