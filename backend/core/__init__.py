"""Core infrastructure package.

`__version__` is one of the four places the application version lives, and all
four must agree (`CLAUDE.md` §41.2): the repo-root `VERSION` file (canonical),
this attribute, the annotated git tag, and the `CHANGELOG.md` release heading.
`production.yml` asserts the equality on every `v*` tag push.

The file is read once at import rather than duplicated here, so a release only
ever edits `VERSION`. The fallback covers an installed-without-source layout
where the repo root is not on disk; it is deliberately a distinct value, so a
mismatch surfaces as a failed release rather than a silently wrong version.
"""

from pathlib import Path

_VERSION_FILE = Path(__file__).resolve().parent.parent.parent / "VERSION"

try:
    __version__: str = _VERSION_FILE.read_text(encoding="utf-8").strip()
except OSError:  # pragma: no cover - only hit when VERSION is not shipped
    __version__ = "0.0.0+unknown"
