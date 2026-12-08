"""Field validators for the content app."""

from __future__ import annotations

import html
import re

from django.core.validators import RegexValidator

from content.constants import HEX_COLOR_PATTERN, SAFE_LINK_SCHEMES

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
