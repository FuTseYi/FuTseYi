"""The site chrome is prepared once while metadata stays page-specific."""
import unittest
from unittest.mock import patch

import build


class LayoutTests(unittest.TestCase):
    def test_shared_layout_is_reused_before_final_asset_versioning(self):
        shared = build.shared_layout()
        first = build.layout("First", "First page", build.SITE + "/blog/first/",
                             "<p>First body</p>", shared=shared)
        second = build.layout("Second", "Second page", build.SITE + "/blog/second/",
                              "<p>Second body</p>", shared=shared)
        self.assertNotIn("?v=", shared["css"])
        self.assertNotIn("?v=", shared["scripts"])
        self.assertIn("<p>First body</p>", first)
        self.assertIn("<p>Second body</p>", second)
        self.assertIn('content="First page"', first)
        self.assertIn('content="Second page"', second)
        self.assertIn(shared["header"], first)
        self.assertIn(shared["icons"], first)
        self.assertIn(shared["icons"], second)
        self.assertIn('href="/assets/icons/favicon.svg"', shared["icons"])
        self.assertNotIn('href="assets/icons/', shared["icons"])
        self.assertIn(shared["header"], second)
        self.assertIn(shared["footer"], first)
        self.assertIn(shared["footer"], second)

        self.assertIn('as="font"', shared["preloads"])
        self.assertIn(shared["preloads"], first)
        self.assertIn(shared["preloads"], second)
        with patch.dict(build.SITE_METADATA, site_name="New & Name"):
            renamed = build.layout("Page", "Description", build.SITE + "/blog/",
                                   "", shared=shared)
        self.assertIn("<title>Page · New &amp; Name</title>", renamed)


if __name__ == "__main__":
    unittest.main()
