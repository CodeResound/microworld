"""Field-level validators for the inventory app."""

from __future__ import annotations

import re
import uuid
import warnings
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from PIL import Image

from inventory.constants import IMAGE_ALLOWED_FORMATS, IMAGE_MAX_PIXELS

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


def validate_image_upload(uploaded_file: Any, *, max_bytes: int) -> str:
    """Content-validate an uploaded image; return its real format.

    Validates by decoding with Pillow — never by filename extension (the legacy
    system's extension-only check accepted ``.pdf`` on ImageFields;
    LEGACY_ANALYSIS.md §1.7). Raises ``ValidationError`` on oversize files,
    images over ``IMAGE_MAX_PIXELS``, undecodable bytes, or formats outside
    ``IMAGE_ALLOWED_FORMATS``.

    The pixel count is read from the header (``Image.open`` parses only that)
    before anything decodes the pixels, so a small, highly compressed file that
    expands to gigabytes (a decompression bomb) is refused up front. Pillow's
    own ``DecompressionBombWarning``/``DecompressionBombError`` count as
    invalid too.
    """
    if uploaded_file.size > max_bytes:
        raise ValidationError(
            f"Image exceeds the {max_bytes // (1024 * 1024)} MB limit.",
            code="image_too_large",
        )
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(uploaded_file) as probe:
                width, height = probe.size
                if width * height > IMAGE_MAX_PIXELS:
                    raise ValidationError(
                        f"Image exceeds the {IMAGE_MAX_PIXELS // 1_000_000} megapixel limit.",
                        code="image_too_large",
                    )
                probe.verify()
                image_format = probe.format or ""
    except ValidationError:
        raise
    except (Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise ValidationError(
            f"Image exceeds the {IMAGE_MAX_PIXELS // 1_000_000} megapixel limit.",
            code="image_too_large",
        ) from exc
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


# ---------------------------------------------------------------------------
# Query-parameter parsers (raise Django ``ValidationError``; views map the
# message onto ``error.details`` under the standard VALIDATION_ERROR envelope)
# ---------------------------------------------------------------------------


def validate_query_text(value: str, *, max_length: int | None = None) -> str:
    """A free-text or slug query parameter: no NUL character (PostgreSQL
    refuses one in a text value, so it would surface as a 500) and, when
    ``max_length`` is given, at most that many characters."""
    if "\x00" in value:
        raise ValidationError("Must not contain NUL characters.", code="nul_character")
    if max_length is not None and len(value) > max_length:
        raise ValidationError(f"Must be at most {max_length} characters.", code="too_long")
    return value


def parse_decimal_bound(raw: str, *, max_digits: int, decimal_places: int, allow_negative: bool = False) -> Decimal:
    """A numeric filter bound that the compared ``DecimalField`` can hold.

    Rejects non-numbers, ``NaN``/``Infinity`` (which Django refuses with its own
    ``ValidationError``, a 500 from a view), and magnitudes beyond the column's
    ``max_digits``/``decimal_places`` (a numeric overflow in the database).
    Negative values only with ``allow_negative``.
    """
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:
        raise ValidationError("Must be a number.", code="invalid") from exc
    if not value.is_finite():
        raise ValidationError("Must be a finite number.", code="invalid")
    if value < 0 and not allow_negative:
        raise ValidationError("Must be a non-negative number.", code="invalid")
    largest = Decimal(10) ** (max_digits - decimal_places) - Decimal(1).scaleb(-decimal_places)
    if abs(value) > largest:
        raise ValidationError(f"Must be at most {largest} in magnitude.", code="out_of_range")
    return value


def parse_uuid(value: Any) -> uuid.UUID:
    """A UUID given as a string (a query parameter or a JSON list item)."""
    if not isinstance(value, str):
        raise ValidationError("Must be a UUID string.", code="invalid_uuid")
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise ValidationError("Must be a valid UUID.", code="invalid_uuid") from exc
