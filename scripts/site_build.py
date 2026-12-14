"""Personal-site content pipeline; preview.py owns serving and atomic publication."""
import hashlib
import re
import shutil
import subprocess
import sys
from functools import cache
from pathlib import Path

if __package__:
    from .site_metadata import site_url
else:
    from site_metadata import site_url

SOURCE_FILES = ("contributions.json", "index.html", "robots.txt", "LICENSE", "LICENSE-CONTENT", "LICENSING.md", "PUBLISHED_README.md")
SOURCE_DIRS = ("posts",)  # Used by preview.py source-change watcher.
ASSET_REFERENCE = re.compile(r'(href|src)="((?:\.\./|\./|/)?(assets/(?:css|js)/[^"?#]+))(?:\?[^"\s]*)?"')

# Summarize routine build output; retain unrecognized messages.
SUMMARY_RULES = (
    (re.compile(r"^Blog: generated (\d+) article", re.MULTILINE), r"\1 篇文章 / articles"),
    (re.compile(r"^Verified (\d+) HTML pages", re.MULTILINE), r"\1 个页面检查通过 / pages verified"),
    (re.compile(r"^Rendered (\d+) public contribution repositories", re.MULTILINE), r"\1 个贡献仓库 / contribution repositories"),
)


def asset_versioner(root: Path):
    """Content-address local CSS/JS URLs, reusing file digests within one pass."""
    @cache
    def digest(path: str) -> str:
        return hashlib.sha256((root / path).read_bytes()).hexdigest()[:12]

    def replace(match):
        return f'{match[1]}="{match[2]}?v={digest(match[3])}"'

    return lambda html: ASSET_REFERENCE.sub(replace, html)


def summarize(log):
    """Condense build output into counts, returning those parts plus anything unrecognized."""
    parts = [match.expand(template) for pattern, template in SUMMARY_RULES
             if (match := pattern.search(log))]
    unexpected = [line.strip() for line in log.splitlines()
                  if line.strip()
                  and not any(pattern.search(line) for pattern, _ in SUMMARY_RULES)]
    return parts, unexpected


def run(root, script, *args):
    """Run a build step, reporting failures."""
    result = subprocess.run([sys.executable, str(root / "scripts" / script), *args],
                            cwd=root, capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode:
        sys.stderr.write(result.stdout + result.stderr)
        raise subprocess.CalledProcessError(result.returncode, script)
    return result.stdout


def assemble(root):
    """Reuse the deployment builders inside an isolated source copy, returning a one-line summary."""
    site = root / "_site"
    log = run(root, "build.py")
    for name in ("robots.txt", "sitemap.xml", "rss.xml", "LICENSE", "LICENSE-CONTENT", "LICENSING.md"):
        shutil.copy2(root / name, site / name)
    shutil.copy2(root / "PUBLISHED_README.md", site / "README.md")
    signature = (root / "assets/images/profile/signature.svg").read_text(encoding="utf-8").strip()
    for name in ("assets", "blog"):
        shutil.copytree(root / name, site / name)
    log += run(root, "contributions.py", "--render")
    origin = site_url(root)
    robots = site / "robots.txt"
    robot_rules = robots.read_text(encoding="utf-8").strip()
    if re.search(r"(?im)^\s*sitemap\s*:", robot_rules):
        raise ValueError("Source robots.txt must not declare a Sitemap; it is generated during build")
    robots.write_text(robot_rules + "\nSitemap: " + origin + "/sitemap.xml\n", encoding="utf-8")
    version_assets = asset_versioner(site)
    same_origin_link = re.compile(r'(<a\b[^>]*\shref=[\'"])' + re.escape(origin) + r'(?=/)')
    for page in site.rglob("*.html"):
        html = page.read_text(encoding="utf-8").replace("<!-- SIGNATURE -->", signature)
        html = same_origin_link.sub(r'\1', html)
        page.write_text(version_assets(html), encoding="utf-8")
    # Pagefind's banner and progress lines are noise on success; surface them on failure.
    result = subprocess.run([sys.executable, "-m", "pagefind", "--site", str(site), "--force-language", "zh"],
                            cwd=root, capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode:
        sys.stderr.write(result.stdout + result.stderr)
        raise subprocess.CalledProcessError(result.returncode, "pagefind")
    return summarize(log + run(root, "verify.py"))


def build(root, destination, options):  # Preserve preview.py build interface.
    candidate = destination.parent / "source"
    candidate.mkdir()
    for name in SOURCE_FILES:
        shutil.copy2(root / name, candidate / name)
    for name in ("assets", "posts", "scripts"):
        shutil.copytree(root / name, candidate / name,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    # The tracked source snapshot is the authoritative baseline for every build.
    summary = assemble(candidate)
    (candidate / "_site").rename(destination)
    return summary
