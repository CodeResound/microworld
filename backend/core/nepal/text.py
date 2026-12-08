"""
Text utilities for user-entered values.

Design rules:
- NFC normalization is applied to ALL user-entered text on write. Even in an
  English-only system this matters: accented characters in a transliterated
  name ("Bhattarai" vs a composed/decomposed "Bhattaraï") have multiple Unicode
  representations that look identical but compare and index differently.

This module previously also held Devanagari script detection and romanization,
which existed to support the bilingual `_np`/`_romanized` field pattern. Names
are now stored once, in English, so there is nothing to transliterate.
"""

from __future__ import annotations

import unicodedata
from typing import Any


def normalize_unicode(text: str) -> str:
    """NFC-normalize a string. Apply to all user-entered text on write.

    Empty values (``""``, ``None``) are returned as they are, so optional
    fields can be passed straight through."""
    if not text:
        return text
    return unicodedata.normalize("NFC", text)


class NormalizedTextMixin:
    """Serializer mixin: NFC-normalizes the fields named in ``normalized_fields``
    during ``validate()`` (§39.2). Shared by every app's serializers (§2)."""

    normalized_fields: tuple[str, ...] = ()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        for field in self.normalized_fields:
            if field in attrs and isinstance(attrs[field], str):
                attrs[field] = normalize_unicode(attrs[field])
        return super().validate(attrs)  # type: ignore[misc]
