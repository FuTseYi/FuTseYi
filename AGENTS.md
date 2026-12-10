# Repository Guide

Maintain a lightweight, portable static site.

## Ownership and boundaries

- **Source** (`FuTseYi/FuTseYi`) is authoritative for code, articles, configuration, and build logic.
- **Published** (`FuTseYi/FuTseYi.github.io`) contains only generated static output; never edit it directly. `scripts/PUBLISHED_README.md` becomes Published's `README.md`.
- `index.html` owns the homepage, shared page chrome, and canonical public origin (`scripts/site_metadata.py` maps URLs and shared social tags; leave `SOCIAL-METADATA` markers empty in Source).
- `preview.py` calls `scripts/site_build.py` to build and verify `_site/`. Do not commit `_site/`, `blog/`, `rss.xml`, or `sitemap.xml` to Source.
- Articles live in `posts/<slug>/index.md` with media in adjacent `assets/`. Empty Markdown alt text falls back to a readable filename stem; preserve authored alt text, including decorative `alt=""` in raw HTML.
- `contributions.json` is the tracked GitHub contribution snapshot. `BLOG_INDEX.json` is generated from Markdown metadata via `python scripts/blog_index.py --write` (verify with `--check`); never edit it by hand.

## Engineering principles

- Inspect the relevant implementation before editing. Fix the cause in the owning source and keep changes scoped.
- Reuse existing components and build paths; give shared data and behavior a single source.
- Respect existing behavior and user intent. Do not overwrite shared history or delete content without authorization.

## Verification

- Report the checks actually run.
- Unit tests: `python -m unittest discover -s tests -t . -p 'test_*.py' -v`
- Local build & verification: `python preview.py --build-only`
- UI changes: run `python tests/browser_smoke.py` (Chromium & WebKit).
- Add a focused regression test only when existing checks miss a concrete failure.
- Never publish secrets, private data, or unlicensed material.

## Documentation

- [docs/GUIDE.md](docs/GUIDE.md) ([简体中文](docs/GUIDE.zh-CN.md)): architecture, local development, verification, and automated publishing.
- [docs/BLOG_GUIDELINES.md](docs/BLOG_GUIDELINES.md): editorial standards, metadata, fact-checking, and archive workflow.
- [LICENSING.md](LICENSING.md): reuse rights and third-party attribution.

For article work, start with [docs/BLOG_GUIDELINES.md](docs/BLOG_GUIDELINES.md) and [BLOG_INDEX.json](BLOG_INDEX.json).
