#!/usr/bin/env python3
"""Parse Markdown article front matter and manage the generated BLOG_INDEX.json."""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def get_post(path: Path) -> tuple[dict[str, str], str]:
    """Parse the repository's deliberately small, flat front-matter format."""
    raw = path.read_text(encoding="utf-8")
    match = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n", raw, re.S)
    if not match:
        raise ValueError(f"{path}: Missing --- frontmatter")
    metadata: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            raise ValueError(f"{path}: Invalid metadata line {line!r}")
        key, value = line.split(":", 1)
        metadata[key.strip()] = value.strip().strip('"').strip("'")
    for key in ("title", "date"):
        if not metadata.get(key):
            raise ValueError(f"{path}: Missing {key}")
    date.fromisoformat(metadata["date"])
    return metadata, raw[match.end():]


def post_slug(path: Path) -> str:
    """Return a valid lowercase URL slug for an article source path."""
    slug = path.parent.name
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError(f"{path}: Post directory must be a lowercase URL slug")
    return slug


def read_posts(root: Path) -> list[tuple[str, dict[str, str], str]]:
    """Read and order article sources once for every publication consumer."""
    posts = [(post_slug(path), *get_post(path))
             for path in (root / "posts").glob("*/index.md")]
    return sorted(posts, key=lambda post: (post[1]["date"], post[0]), reverse=True)


def post_tags(metadata: dict[str, str]) -> list[str]:
    """Normalize article tags identically for discovery and rendered pages."""
    return list(dict.fromkeys(tag.strip() for tag in metadata.get("tags", "").split(",") if tag.strip()))


def build_index(root: Path = ROOT) -> list[dict[str, object]]:
    """Read article metadata from the Markdown sources."""
    return [
        {
            "slug": slug,
            "title": metadata["title"],
            "date": metadata["date"],
            "tags": post_tags(metadata),
        }
        for slug, metadata, _ in read_posts(root)
    ]


def render_index(root: Path = ROOT) -> str:
    return json.dumps(build_index(root), ensure_ascii=False, indent=2) + "\n"


def write_index(root: Path = ROOT) -> None:
    (root / "BLOG_INDEX.json").write_text(render_index(root), encoding="utf-8")


def check_index(root: Path = ROOT) -> None:
    path = root / "BLOG_INDEX.json"
    if not path.is_file():
        raise ValueError("Missing BLOG_INDEX.json; run python scripts/blog_index.py --write")
    try:
        current = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"BLOG_INDEX.json contains invalid JSON: {error}") from error
    if current != build_index(root):
        raise ValueError("BLOG_INDEX.json is out of date; regenerate it with --write")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--write", action="store_true", help="Regenerate BLOG_INDEX.json")
    action.add_argument("--check", action="store_true", help="Check BLOG_INDEX.json against posts/")
    args = parser.parse_args()

    try:
        if args.write:
            write_index()
            print("Generated BLOG_INDEX.json")
        else:
            check_index()
            print("Verified BLOG_INDEX.json")
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
