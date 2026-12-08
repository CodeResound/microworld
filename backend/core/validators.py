"""Field validators shared across two or more apps (§2).

App-specific validators stay in their owning app's ``validators.py``. This file
holds only rules that genuinely apply in more than one app — §3 forbids
duplicating a validator across apps. A rule lands here when its second caller
does, not before: the unused contact-number and currency validators were removed
on 2026-12-08 (ROADMAP.md §11.2).
"""

from __future__ import annotations

from django.core.exceptions import ValidationError

from core.nepal.calendar import fiscal_year_gregorian_range


def validate_fiscal_year_label(value: str) -> None:
    """A Nepali fiscal-year label must actually resolve to a Gregorian range.

    Matching ``YYYY/YY`` is not enough: a format-valid label like ``9999/00``
    still raises inside ``fiscal_year_gregorian_range``, and a selector is the
    wrong place for that to surface (it becomes a 500 instead of a 400). The
    helper also refuses a ``YY`` that is not the following year (``2082/99``),
    which it used to ignore and answer as ``2082/83``. Used by every list
    endpoint that accepts ``?fiscal_year=`` — §39.4.
    """
    try:
        fiscal_year_gregorian_range(value)
    except Exception as exc:
        raise ValidationError(
            "Must be a Nepali fiscal year as 'YYYY/YY', e.g. '2081/82'.",
            code="invalid_fiscal_year",
        ) from exc
