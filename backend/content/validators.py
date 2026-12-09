"""Field validators for the content app."""

from __future__ import annotations

import html
import re
from urllib.parse import parse_qs, urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

from content.constants import HEX_COLOR_PATTERN, SAFE_LINK_SCHEMES, YOUTUBE_HOSTS

# Page slugs are ASCII system identifiers (§39.7) used in storefront URLs:
# lowercase letters and digits in hyphen-separated groups (return-policy).
validate_page_slug = RegexValidator(
    regex=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    message="Use lowercase letters and digits, optionally in groups separated by single hyphens.",
    code="invalid_slug",
)

# Collection slugs follow the same rule: they are the storefront's
# /featured/<slug> segment.
validate_collection_slug = validate_page_slug

# Blog slugs too: the storefront's /blog/<slug> segment.
validate_blog_slug = validate_page_slug

# A collection's text and action colours: #RRGGBB, stored as entered.
validate_hex_color = RegexValidator(
    regex=HEX_COLOR_PATTERN,
    message="Use a hex colour in the form #RRGGBB.",
    code="invalid_color",
)

# An HTML start or end tag (<b>, </div>, <img src=x>), comment, declaration
# (<!DOCTYPE, <![CDATA[) or processing instruction (<?), as a browser
# reads one: the name follows "<" directly, so prose such as "a < b" is not a
# tag. A Markdown autolink such as <https://example.com> is not a tag either: a
# colon follows the name.
_HTML_TAG = re.compile(r"</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>]*)?/?>|<!--|<![A-Za-z\[]|<\?")
# Link and image targets: [text](target) and [text](<target>), reference
# definitions [id]: target, and autolinks <scheme:...>.
_INLINE_TARGET = re.compile(r"\]\(\s*([^\s)<][^\s)]*)")
_INLINE_ANGLE_TARGET = re.compile(r"\]\(\s*<([^>\n]*)>")
_REFERENCE_TARGET = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(?:<([^>\n]*)>|(\S+))", re.MULTILINE)
_AUTOLINK_TARGET = re.compile(r"<([A-Za-z][A-Za-z0-9+.-]*:[^<>\s]*)>")
_SCHEME = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*):")


def _link_targets(body: str) -> list[str]:
    references = [angle or bare for angle, bare in _REFERENCE_TARGET.findall(body)]
    return (
        _INLINE_TARGET.findall(body) + _INLINE_ANGLE_TARGET.findall(body) + references + _AUTOLINK_TARGET.findall(body)
    )


def body_safety_problems(body: str) -> list[str]:
    """Why a Markdown page body is unsafe to render, or ``[]`` when it is safe.

    The storefront renders bodies with raw HTML switched off; refusing tags on
    write as well keeps the legacy stored-XSS hole closed even for a renderer
    that is misconfigured (LEGACY_ANALYSIS.md §2). Link targets are limited to
    http, https, mailto, tel and relative paths."""
    problems: list[str] = []
    if _HTML_TAG.search(body):
        problems.append("HTML tags are not allowed; use Markdown.")
    for target in _link_targets(body):
        # Markdown decodes entities in a link target (javascript&#58;), and
        # browsers ignore whitespace and control characters inside a scheme.
        scheme = _SCHEME.match(re.sub(r"[\x00-\x20]", "", html.unescape(target)))
        if scheme and scheme.group(1).lower() not in SAFE_LINK_SCHEMES:
            problems.append(f"Links may use http, https, mailto or tel, or a relative path; not {scheme.group(1)}:.")
            break
    return problems


_YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YOUTUBE_PATH = re.compile(r"^/(?:shorts|embed|live)/([^/?#]+)/?$")


def youtube_video_id(url: str) -> str | None:
    """The 11-character video id of a YouTube watch, shorts, live, embed or
    youtu.be URL over https, or None for anything else."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    if parts.scheme.lower() != "https" or host not in YOUTUBE_HOSTS or parts.username or parts.password:
        return None
    if host == "youtu.be":
        candidate = parts.path.strip("/")
    elif parts.path in ("/watch", "/watch/"):
        candidate = (parse_qs(parts.query).get("v") or [""])[0]
    else:
        match = _YOUTUBE_PATH.match(parts.path)
        candidate = match.group(1) if match else ""
    return candidate if _YOUTUBE_ID.match(candidate) else None


def validate_youtube_url(value: str) -> None:
    if youtube_video_id(value) is None:
        raise ValidationError(
            "Use an https YouTube video link: youtube.com/watch?v=…, /shorts/…, /embed/…, /live/… or youtu.be/….",
            code="invalid_youtube_url",
        )
