# FuTseYi — Architecture & Development Guide

**English** | [简体中文](GUIDE.zh-CN.md)

An open-source personal website built with vanilla HTML, CSS, JavaScript, and Python. **Source** (`FuTseYi/FuTseYi`) owns all source code, articles, configuration, and build scripts; builds produce a portable static `_site/` published to [FuTseYi/FuTseYi.github.io](https://github.com/FuTseYi/FuTseYi.github.io).

## Repository structure

```text
FuTseYi/
├── .github/workflows/    # PR validation, contribution refresh, deploy, profile README sync
├── assets/               # Stylesheets, scripts, fonts, icons, images
├── docs/                 # Project guides and editorial guidelines
├── posts/                # Markdown articles (posts/<slug>/index.md + assets/)
├── scripts/              # Build, index, sync, verify scripts & Published README template
├── tests/                # Unit tests and Playwright browser smoke suite
├── BLOG_INDEX.json       # Generated editorial index (via scripts/blog_index.py)
├── contributions.json    # Tracked public GitHub contribution snapshot
├── index.html            # Homepage and canonical site origin
├── preview.py            # Local preview server and single build entry point
├── robots.txt            # Base crawler rules (Sitemap appended at build time)
└── requirements*.txt     # Python build and test dependencies
```

## Tech stack

- **HTML / CSS / JavaScript**: Framework-free static pages, Swup navigation, theme switching, and WebGL atmosphere.
- **Python / Markdown**: Article rendering, homepage injection, RSS/Sitemap generation, and verification.
- **Pagefind**: Static search index generated at build time.
- **GitHub GraphQL + GitHub Actions + GitHub App**: Scheduled contribution refresh, Profile README sync, and cross-repo publishing.

## Local development

Requires Python 3.10+. From the repository root (use `py -3` instead of `python` on Windows if needed):

```sh
python preview.py               # Start local preview at http://127.0.0.1:8765/
python preview.py --port 8766   # Use a custom port
python preview.py --build-only  # Build and verify portable _site/ without serving
```

`preview.py` installs missing dependencies from `requirements.txt` into `.venv` on first run (requires Internet access). Saving source files triggers an atomic rebuild; a failed rebuild preserves the last good preview. Stop with `Ctrl+C`.

## Verification

```sh
python -m unittest discover -s tests -t . -p "test_*.py" -v
python preview.py --build-only
python scripts/blog_index.py --check
```

For UI changes, run the Playwright browser smoke tests (dependencies in `requirements-dev.txt`), matching [validate.yml](../.github/workflows/validate.yml):

```sh
python tests/browser_smoke.py
```

## Articles and indexes

- Article source lives at `posts/<slug>/index.md` with adjacent media in `posts/<slug>/assets/`.
- Editorial standards, metadata rules, and research policy live in [BLOG_GUIDELINES.md](BLOG_GUIDELINES.md).
- After adding, removing, or editing article metadata, regenerate and verify `BLOG_INDEX.json`:

```sh
python scripts/blog_index.py --write
python scripts/blog_index.py --check
```

`BLOG_INDEX.json` is an editorial discovery index, `contributions.json` is the tracked GitHub activity snapshot, and Pagefind's search index is generated during the build.

## Metadata and build pipeline

- **Single source of origin**: `index.html`'s `<link rel="canonical">` defines the public origin, parsed by `scripts/site_metadata.py`.
- **Shared metadata**: `<title>`, `meta description`, `html lang`, the portrait image, and the `rel="me"` X link in `index.html` supply shared OG/Twitter tags, RSS metadata, and blog title suffixes. Leave `SOCIAL-METADATA` markers empty in Source; the builder fills them in.
- **Build & verify**: `scripts/build.py` generates HTML, RSS, and Sitemap; `scripts/site_build.py` copies static files (including `scripts/PUBLISHED_README.md` as `README.md`), renders `contributions.json` via `scripts/contributions.py`, appends `Sitemap:` to `robots.txt`, versions CSS/JS assets, and builds Pagefind; `scripts/verify.py` validates SEO contracts, RSS/Sitemap, and local references.

## Automated publishing

```mermaid
sequenceDiagram
    autonumber
    actor Maintainer as Maintainer
    participant Source as Source main
    participant Refresh as Refresh Action
    participant API as GitHub GraphQL
    participant App as GitHub App
    participant Deploy as Publish Action
    participant Published as Published main
    participant Hosts as Static Hosts

    opt Scheduled (1st & 15th UTC 01:17) or manual
        Maintainer->>Refresh: schedule / workflow_dispatch
        Refresh->>App: Request Source write token
        App-->>Refresh: Installation token
        Refresh->>API: Query with GITHUB_TOKEN
        API-->>Refresh: Public contributions
        opt Snapshot changed
            Refresh->>Source: App Bot commits contributions.json
        end
    end
    opt Routine code or content update
        Maintainer->>Source: Push / merge
    end
    Source->>Deploy: Site-related change or manual run
    Note over Deploy: Test and build _site/ offline once
    Deploy->>App: Request Published write token
    App-->>Deploy: Installation token
    opt Static output changed
        Deploy->>Published: App Bot commits _site/
        Published->>Hosts: Deploy identical files
    end
```

- **[refresh-contributions.yml](../.github/workflows/refresh-contributions.yml)**: Runs on the 1st and 15th of each month (UTC 01:17) or manually; commits `contributions.json` to Source `main` only when data changes.
- **[deploy.yml](../.github/workflows/deploy.yml)**: Runs on site-related pushes to Source `main` (ignoring `README.md`, `AGENTS.md`, and `docs/**`) or manually. Runs unit tests, builds `_site/` offline, writes `build-info.json` and `vercel.json`, and pushes to Published `main` only when static files actually differ.
- **[sync-readme.yml](../.github/workflows/sync-readme.yml)**: Regenerates the root GitHub Profile `README.md` when `index.html`, `posts/**`, or sync scripts change. Shares the `source-main-writes` concurrency queue with contribution refresh.
- **[validate.yml](../.github/workflows/validate.yml)**: Runs unit tests, full offline build, and Chromium/WebKit smoke tests on pull requests without publishing.
- **Credentials**: GitHub App `FuTseYi Site Automation` is installed on Source and Published; `PUBLISH_APP_ID` (variable) and `PUBLISH_APP_PRIVATE_KEY` (secret) are stored only in Source.

## Related documents

- [AGENTS.md](../AGENTS.md): Repository engineering rules and verification boundaries
- [BLOG_GUIDELINES.md](BLOG_GUIDELINES.md): Editorial standards and archive workflow
- [LICENSING.md](../LICENSING.md): Code (MIT), content (CC BY 4.0), and third-party notices

**Every line of code should justify its existence. Define once. Reuse everywhere.**
