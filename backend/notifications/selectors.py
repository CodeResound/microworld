"""Read-only query logic for the notifications app (no side effects, §6)."""

from __future__ import annotations

from datetime import date
from typing import Any

from core.querying import narrow_to_window
from django.db.models import Count, QuerySet

from notifications.models import OutboundEmail


def list_emails(
    *,
    status: str | None = None,
    category: str | None = None,
    template_key: str | None = None,
    recipient: str = "",
    date_from: date | None = None,
    date_to: date | None = None,
    fiscal_year: str | None = None,
) -> QuerySet[OutboundEmail]:
    """The delivery log, newest first. ``recipient`` matches part of the address."""
    queryset = OutboundEmail.objects.annotate(attempt_count=Count("delivery_attempts"))
    if status:
        queryset = queryset.filter(status=status)
    if category:
        queryset = queryset.filter(category=category)
    if template_key:
        queryset = queryset.filter(template_key=template_key)
    if recipient:
        queryset = queryset.filter(to_email__icontains=recipient)
    queryset = narrow_to_window(
        queryset, field="created_at", date_from=date_from, date_to=date_to, fiscal_year=fiscal_year
    )
    return queryset.order_by("-created_at")


def get_email(email_id: Any) -> OutboundEmail | None:
    return OutboundEmail.objects.prefetch_related("delivery_attempts").filter(pk=email_id).first()
