"""Read-only query logic for the company app (no side effects, §6)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from core.nepal.constants import NEPAL_TZ
from django.db.models import QuerySet
from django.utils import timezone

from company.models import BusinessHour, Company


def get_company() -> Company | None:
    """The singleton row if it exists — read-only (never creates it).

    Public GETs use this rather than ``services.get_or_create_company`` so an
    unauthenticated read can never write.
    """
    return Company.objects.first()


def get_business_hours() -> QuerySet[BusinessHour]:
    return BusinessHour.objects.all()


def is_open_now(hours: Iterable[BusinessHour] | None = None) -> bool | None:
    """Derived "open now" in NPT (§39.5) — never stored. None when hours are unset.

    ``hours`` is the week's rows when the caller has already loaded them (the
    public profile serializes them anyway); otherwise today's row is queried.
    """
    now_npt: datetime = timezone.now().astimezone(NEPAL_TZ)
    # Python weekday(): 0=Monday, matching BusinessHour.weekday.
    weekday = now_npt.weekday()
    if hours is None:
        row = BusinessHour.objects.filter(weekday=weekday).first()
    else:
        row = next((hour for hour in hours if hour.weekday == weekday), None)
    if row is None:
        return None
    if row.is_closed or row.opens_at is None or row.closes_at is None:
        return False
    return row.opens_at <= now_npt.time() < row.closes_at
