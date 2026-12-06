"""Content-address local CSS/JavaScript URLs without changing published routes."""
import hashlib
import re
from functools import cache
from pathlib import Path


ASSET_REFERENCE = re.compile(
    r'(href|src)="((?:\.\./|\./|/)?(assets/(?:css|js)/[^"?#]+))(?:\?[^"\s]*)?"'
)


def asset_versioner(root: Path):
    """Reuse file digests across pages within one build or verification pass."""
    @cache
    def digest(path: str) -> str:
        return hashlib.sha256((root / path).read_bytes()).hexdigest()[:12]

    def replace(match):
        return f'{match[1]}="{match[2]}?v={digest(match[3])}"'

    def version_assets(html: str) -> str:
        return ASSET_REFERENCE.sub(replace, html)

    return version_assets
