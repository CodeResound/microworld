"""Business logic for the company app.

The Company row is an enforced singleton: every path goes through
``get_or_create_company``; no create/list/delete endpoint exists. Admin
writes emit central audit events.
"""

from __future__ import annotations

from typing import Any

from audit.services import record_event
from core.nepal.text import normalize_unicode
from django.db import transaction

from company.constants import DEFAULT_COMPANY_NAME, ErrorCode
from company.exceptions import CompanyError
from company.models import BusinessHour, Company

_IMAGE_FIELDS = ("logo_light", "logo_dark", "hero_image")


def _audit(actor: Any, action: str, company: Company, summary: str) -> None:
    record_event(
        app_label="company",
        action=action,
        entity_type="company",
        entity_id=str(company.id),
        actor_type="admin",
        actor_id=getattr(actor, "id", None),
        actor_label=getattr(actor, "username", ""),
        summary=summary,
    )


def get_or_create_company() -> Company:
    """The singleton accessor — the only way any code obtains the row."""
    company = Company.objects.first()
    if company is None:
        company = Company.objects.create(name=DEFAULT_COMPANY_NAME)
    return company


@transaction.atomic
def update_company(*, actor: Any, **data: Any) -> Company:
    company = get_or_create_company()
    # Mirror the serializer's normalization so a direct service caller cannot
    # bypass it (§39.2).
    for field in ("name", "tagline", "description", "address", "traffic_note"):
        if isinstance(data.get(field), str):
            data[field] = normalize_unicode(data[field])
    previous = {field: getattr(company, field).name for field in _IMAGE_FIELDS if field in data}
    for field, value in data.items():
        setattr(company, field, value)
    company.save()
    for field, old_name in previous.items():
        current = getattr(company, field)
        if old_name and old_name != (current.name if current else None):
            # A cleared (``null``) or replaced image is purged from storage after
            # commit, so a rolled-back update never points at a deleted file.
            storage = current.storage
            transaction.on_commit(lambda name=old_name, storage=storage: storage.delete(name))
    _audit(actor, "company_updated", company, "Updated the store profile.")
    return company


@transaction.atomic
def set_business_hours(*, actor: Any, rows: list[dict[str, Any]]) -> list[BusinessHour]:
    """Replace the weekly hours wholesale (exactly one row per weekday 0-6)."""
    weekdays = sorted(row["weekday"] for row in rows)
    if weekdays != list(range(7)):
        raise CompanyError("Exactly one row per weekday (0-6) is required.", code=ErrorCode.HOURS_INVALID)
    for row in rows:
        if row.get("is_closed"):
            row["opens_at"] = None
            row["closes_at"] = None
        elif not row.get("opens_at") or not row.get("closes_at"):
            raise CompanyError(
                f"Weekday {row['weekday']}: opens_at and closes_at are required unless closed.",
                code=ErrorCode.HOURS_INVALID,
            )
        elif row["closes_at"] <= row["opens_at"]:
            raise CompanyError(
                f"Weekday {row['weekday']}: closes_at must be after opens_at.",
                code=ErrorCode.HOURS_INVALID,
            )
    BusinessHour.objects.all().delete()
    hours = BusinessHour.objects.bulk_create(BusinessHour(**row) for row in rows)
    _audit(actor, "hours_updated", get_or_create_company(), "Updated the business hours.")
    return hours
