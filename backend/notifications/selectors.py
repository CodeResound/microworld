"""Read-only query logic for the notifications app (no side effects, §6)."""

from __future__ import annotations

from datetime import date
from typing import Any

from core.querying import narrow_to_window
from django.db.models import Count, QuerySet

from notifications.constants import EmailCategory, EmailStatus
from notifications.models import Announcement, OutboundEmail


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
    # The rendered bodies and the template context are the heavy columns, and a
    # log row never shows them (OutboundEmailRowSerializer); the detail view
    # loads the row whole. ``attempts`` is a stored counter, so no aggregate.
    queryset = OutboundEmail.objects.defer("body_text", "body_html", "context")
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


def count_queued_marketing() -> int:
    """Marketing rows waiting in the queue (due now or waiting for a retry).

    The announcement fan-out reads it to pace itself against the worker. Uses the
    ``idx_email_due`` index's leading ``status`` column.
    """
    return OutboundEmail.objects.filter(status=EmailStatus.QUEUED, category=EmailCategory.MARKETING).count()


_COUNT_FIELDS = {
    EmailStatus.QUEUED: "pending_count",
    EmailStatus.SENDING: "pending_count",
    EmailStatus.SENT: "sent_count",
    EmailStatus.FAILED: "failed_count",
    EmailStatus.CANCELLED: "cancelled_count",
}


def attach_delivery_counts(announcements: list[Announcement]) -> list[Announcement]:
    """Set pending/sent/failed/cancelled counts on each announcement, in one grouped query.

    Outbox rows name their announcement by ``entity_id`` (a string, the
    announcement's UUID), so the tally is a GROUP BY over those rows.
    """
    by_id = {str(announcement.pk): announcement for announcement in announcements}
    for announcement in announcements:
        for field in set(_COUNT_FIELDS.values()):
            setattr(announcement, field, 0)
    rows = (
        OutboundEmail.objects.filter(entity_type="announcement", entity_id__in=list(by_id))
        .values("entity_id", "status")
        .annotate(total=Count("id"))
    )
    for row in rows:
        announcement = by_id[row["entity_id"]]
        field = _COUNT_FIELDS[row["status"]]
        setattr(announcement, field, getattr(announcement, field) + row["total"])
    return announcements


def list_announcements() -> QuerySet[Announcement]:
    """Announcements, newest first. Paginate, then ``attach_delivery_counts`` the page."""
    return Announcement.objects.select_related("created_by").order_by("-created_at")


def get_announcement(announcement_id: Any) -> Announcement | None:
    """One announcement with its delivery counts attached."""
    announcement = Announcement.objects.select_related("created_by").filter(pk=announcement_id).first()
    return attach_delivery_counts([announcement])[0] if announcement is not None else None
