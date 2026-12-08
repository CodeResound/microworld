"""Field-level validators for the inventory app."""

from __future__ import annotations

import re
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

# The image validator and sanitizer are shared by inventory, content and
# company, so they live in core (§2); imported here for this app's callers.
from core.media import sanitized_image_upload, validate_image_upload  # noqa: F401
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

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

# A swatch colour: "#" and six hex digits (stored uppercase by the serializer).
validate_swatch_hex = RegexValidator(
    regex=r"^#[0-9A-Fa-f]{6}$",
    message="Must be a colour in the form #RRGGBB.",
    code="invalid_swatch_hex",
)

_SKU_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def validate_sku_format(value: str) -> None:
    """SKUs are ASCII letters/digits with ``.``, ``_``, ``-`` (stored uppercase by the service)."""
    if not _SKU_RE.match(value):
        raise ValidationError(
            "SKU must be ASCII letters/digits (dot, underscore, hyphen allowed).",
            code="invalid_sku",
        )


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
