"""Field-level validators for the inventory app."""

from __future__ import annotations

import re

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from PIL import Image

from inventory.constants import IMAGE_ALLOWED_FORMATS

# ASCII system identifiers (§39.7): slugs, attribute codes, SKUs.
validate_slug_format = RegexValidator(
    regex=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    message="Slug must be lowercase ASCII letters/digits separated by hyphens.",
    code="invalid_slug",
)

validate_attribute_code = RegexValidator(
    regex=r"^[a-z][a-z0-9_]*$",
    message="Code must be lowercase snake_case ASCII starting with a letter.",
    code="invalid_code",
)

_SKU_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def validate_sku_format(value: str) -> None:
    """SKUs are ASCII letters/digits with ``.``, ``_``, ``-`` (stored uppercase by the service)."""
    if not _SKU_RE.match(value):
        raise ValidationError(
            "SKU must be ASCII letters/digits (dot, underscore, hyphen allowed).",
            code="invalid_sku",
        )


def validate_image_upload(uploaded_file, *, max_bytes: int) -> str:
    """Content-validate an uploaded image; return its real format.

    Validates by decoding with Pillow — never by filename extension (the legacy
    system's extension-only check accepted ``.pdf`` on ImageFields;
    LEGACY_ANALYSIS.md §1.7). Raises ``ValidationError`` on oversize files,
    undecodable bytes, or formats outside ``IMAGE_ALLOWED_FORMATS``.
    """
    if uploaded_file.size > max_bytes:
        raise ValidationError(
            f"Image exceeds the {max_bytes // (1024 * 1024)} MB limit.",
            code="image_too_large",
        )
    try:
        with Image.open(uploaded_file) as probe:
            probe.verify()
            image_format = probe.format or ""
    except Exception as exc:  # Pillow raises many types for corrupt input
        raise ValidationError("File is not a decodable image.", code="image_undecodable") from exc
    finally:
        uploaded_file.seek(0)
    if image_format not in IMAGE_ALLOWED_FORMATS:
        raise ValidationError(
            f"Image format must be one of: {', '.join(IMAGE_ALLOWED_FORMATS)}.",
            code="image_format_unsupported",
        )
    return image_format
