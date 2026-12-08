"""Core Policy Engine endpoint declarations for the notifications app (§35).

Run ``python manage.py sync_policy_registry`` after editing, then
``python manage.py validate_policy_engine``.
"""

from typing import Any

_CATEGORY = {"category_key": "email_delivery", "category_display_name": "Email Delivery"}
_REASON = (
    "First registration of the notifications app per concepts/notifications.txt "
    "(decided 2026-09-26, ROADMAP.md §17). New app, no prior consumers."
)


def _entry(
    *,
    endpoint_key: str,
    action: str,
    operation_type: str,
    display_name: str,
    description: str,
    http_method: str,
    route_pattern: str,
    view: str,
    risk_level: str,
    requires: str | None = None,
    requires_superadmin: bool = False,
    model_key: str = "outbound_email",
    model_display_name: str = "Outbound Email",
    category: dict[str, str] | None = None,
    reason: str = _REASON,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "app_key": "notifications",
        "app_display_name": "Notifications",
        "model_key": model_key,
        "model_display_name": model_display_name,
        "endpoint_key": endpoint_key,
        "permission_key": f"notifications.{model_key}.{action}",
        "operation_type": operation_type,
        "display_name": display_name,
        "description": description,
        "http_method": http_method,
        "route_pattern": route_pattern,
        "view_import_path": f"notifications.views.{view}",
        "risk_level": risk_level,
        "version": "1.0.0",
        "is_internal": False,
        "requires_superadmin": requires_superadmin,
        "change_summary": f"Initial registration of {display_name.lower()}.",
        "change_reason": reason,
        **(category or _CATEGORY),
    }
    if requires:
        entry["dependencies"] = [
            {
                "target_permission_key": requires,
                "direction": "forward",
                "dependency_type": "requires",
                "enforcement_mode": "strict",
                "reason": f"Meaningful only for a caller who can already use {requires}.",
            }
        ]
    else:
        entry["is_dependency_root"] = True
        entry["dependencies"] = []
    return entry


POLICY_ENDPOINTS: list[dict[str, Any]] = [
    _entry(
        endpoint_key="email-list",
        action="list",
        operation_type="list",
        display_name="Delivery Log",
        description="Outbound emails, newest first, filterable by status, category, template, recipient and date. Metadata only.",
        http_method="GET",
        route_pattern="/api/v1/notifications/admin/emails/",
        view="EmailLogView",
        risk_level="low",
    ),
    _entry(
        endpoint_key="email-read",
        action="read",
        operation_type="read",
        display_name="Delivery Log Entry",
        description="One outbound email with its delivery attempts. Metadata only; never the body.",
        http_method="GET",
        route_pattern="/api/v1/notifications/admin/emails/<pk>/",
        view="EmailDetailView",
        risk_level="low",
        requires="notifications.outbound_email.list",
    ),
    _entry(
        endpoint_key="email-retry",
        action="retry",
        operation_type="custom",
        display_name="Retry Email",
        description="Requeue a failed transactional or marketing email. Security email is never resent.",
        http_method="POST",
        route_pattern="/api/v1/notifications/admin/emails/<pk>/retry/",
        view="EmailRetryView",
        risk_level="medium",
        requires="notifications.outbound_email.read",
    ),
    _entry(
        endpoint_key="test-email",
        action="send_test",
        operation_type="custom",
        display_name="Send Test Email",
        description="Queue a test message to the requesting superadmin's own address (SUPERADMIN ONLY).",
        http_method="POST",
        route_pattern="/api/v1/notifications/admin/test-email/",
        view="TestEmailView",
        risk_level="medium",
        requires="notifications.outbound_email.list",
        requires_superadmin=True,
    ),
]


# --- Product announcements and one-click unsubscribe (ROADMAP.md §17, Phase 5) ---
_P5_REASON = (
    "Email and recovery track Phase 5 (ROADMAP.md §17; concepts/notifications.txt, decided 2026-09-26): "
    "staff-triggered announcements of published products to verified, newsletter-opted-in customers, "
    "with RFC 8058 one-click unsubscribe. New endpoints; no prior consumers."
)
_MARKETING = {"category_key": "marketing_email", "category_display_name": "Marketing Email"}
_ANNOUNCEMENT = {
    "model_key": "announcement",
    "model_display_name": "Announcement",
    "category": _MARKETING,
    "reason": _P5_REASON,
}
_NEWSLETTER = {
    "model_key": "newsletter",
    "model_display_name": "Newsletter Subscription",
    "category": _MARKETING,
    "reason": _P5_REASON,
}

POLICY_ENDPOINTS += [
    _entry(
        endpoint_key="announcement-list",
        action="list",
        operation_type="list",
        display_name="Announcements",
        description="Product announcements, newest first, with delivery counts.",
        http_method="GET",
        route_pattern="/api/v1/notifications/admin/announcements/",
        view="AnnouncementListCreateView",
        risk_level="low",
        **_ANNOUNCEMENT,
    ),
    _entry(
        endpoint_key="announcement-create",
        action="create",
        operation_type="create",
        display_name="Announce Products",
        description="Email 1–12 published products to every verified, newsletter-opted-in customer.",
        http_method="POST",
        route_pattern="/api/v1/notifications/admin/announcements/",
        view="AnnouncementListCreateView",
        risk_level="high",
        requires="notifications.announcement.list",
        **_ANNOUNCEMENT,
    ),
    _entry(
        endpoint_key="announcement-read",
        action="read",
        operation_type="read",
        display_name="Announcement",
        description="One announcement: its products, status and delivery progress.",
        http_method="GET",
        route_pattern="/api/v1/notifications/admin/announcements/<pk>/",
        view="AnnouncementDetailView",
        risk_level="low",
        requires="notifications.announcement.list",
        **_ANNOUNCEMENT,
    ),
    _entry(
        endpoint_key="announcement-cancel",
        action="cancel",
        operation_type="custom",
        display_name="Cancel Announcement",
        description="Stop an announcement: no further recipients, and its unsent emails are cancelled.",
        http_method="POST",
        route_pattern="/api/v1/notifications/admin/announcements/<pk>/cancel/",
        view="AnnouncementCancelView",
        risk_level="medium",
        requires="notifications.announcement.read",
        **_ANNOUNCEMENT,
    ),
    _entry(
        endpoint_key="unsubscribe-read",
        action="unsubscribe_read",
        operation_type="read",
        display_name="Unsubscribe Link (describe)",
        description="PUBLIC. Checks an unsubscribe link and describes it; changes nothing.",
        http_method="GET",
        route_pattern="/api/v1/notifications/unsubscribe/<token>/",
        view="UnsubscribeView",
        risk_level="low",
        **_NEWSLETTER,
    ),
    _entry(
        endpoint_key="unsubscribe",
        action="unsubscribe",
        operation_type="custom",
        display_name="Unsubscribe (one-click)",
        description="PUBLIC. Turns the newsletter off for the customer a signed link names (RFC 8058).",
        http_method="POST",
        route_pattern="/api/v1/notifications/unsubscribe/<token>/",
        view="UnsubscribeView",
        risk_level="medium",
        requires="notifications.newsletter.unsubscribe_read",
        **_NEWSLETTER,
    ),
]

# Storefront requests Phase 2 (ROADMAP.md §18): the ProductCard shape grew.
_SF2_REASON = (
    "Storefront requests Phase 2 (ROADMAP.md §18): inventory's ProductCard gained default_variant, "
    "price_min, price_max, rating_average and rating_count. Additive."
)
_SF2_REVISIONS: dict[str, tuple[str, str]] = {
    "notifications.announcement.create": (
        "1.1.0",
        "New announcements snapshot products in the larger ProductCard shape; earlier snapshots keep theirs.",
    ),
    "notifications.announcement.read": (
        "1.1.0",
        "products is each announcement's snapshot: newer ones carry the larger ProductCard shape.",
    ),
    "notifications.announcement.list": (
        "1.1.0",
        "products is each announcement's snapshot: newer ones carry the larger ProductCard shape.",
    ),
}
for _declaration in POLICY_ENDPOINTS:
    if _declaration["permission_key"] in _SF2_REVISIONS:
        _version, _summary = _SF2_REVISIONS[_declaration["permission_key"]]
        _declaration.update(version=_version, change_summary=_summary, change_reason=_SF2_REASON)

# Security and correctness hardening (2026-09-27 audit, Batch A).
_HARDEN_REASON = "Security and correctness hardening (2026-09-27 audit, Batch A): fixes defects found by a code audit; no response shape, route or error-code change except where stated (§22: new input bounds replace 500s with the documented 400)."
_HARDEN_REVISIONS: dict[str, tuple[str, str]] = {
    "notifications.announcement.create": (
        "1.1.1",
        "Fan-out is paced (pauses while two chunks of marketing mail are queued) and runs behind security and transactional mail; a recipient whose stored address is undeliverable is skipped, so queued_count can end below audience_size.",
    ),
    "notifications.announcement.read": (
        "1.1.1",
        "An email cancelled while being sent stays counted as cancelled (it was requeued or counted as sent).",
    ),
    "notifications.announcement.list": (
        "1.1.1",
        "An email cancelled while being sent stays counted as cancelled (it was requeued or counted as sent).",
    ),
}
for _declaration in POLICY_ENDPOINTS:
    if _declaration["permission_key"] in _HARDEN_REVISIONS:
        _version, _summary = _HARDEN_REVISIONS[_declaration["permission_key"]]
        _declaration.update(version=_version, change_summary=_summary, change_reason=_HARDEN_REASON)

# Remaining 2026-09-27 audit fixes.
_AUDIT_REST_REASON = "Remaining 2026-09-27 audit fixes (owner-approved, incl. owner decisions: 7-day return window, required expected_total, refund cap, revert-link lifetime). Globally, recorded once here: malformed bodies answer MALFORMED_REQUEST, unsupported media UNSUPPORTED_MEDIA_TYPE, unacceptable Accept NOT_ACCEPTABLE (were the undocumented code ERROR); ?fiscal_year= must name consecutive years. Pre-release, taken in place on /api/v1/."
_AUDIT_REST_REVISIONS: dict[str, tuple[str, str]] = {
    "notifications.outbound_email.list": ("1.0.1", "fiscal_year must name consecutive years."),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _AUDIT_REST_REVISIONS:
        _version, _summary = _AUDIT_REST_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_AUDIT_REST_REASON)

# Storefront requests, round 2, Phase 1 (ROADMAP.md §19): inventory's ProductCard gained swatches.
_R2_REASON = (
    "Storefront requests round 2, Phase 1 (ROADMAP.md §19, INV-3): inventory's ProductCard gained swatches. "
    "Additive; snapshots taken earlier keep their shape."
)
_R2_REVISIONS: dict[str, tuple[str, str]] = {
    "notifications.announcement.create": ("1.2.0", "New announcements snapshot cards that carry swatches."),
    "notifications.announcement.read": ("1.2.0", "products is the snapshot: newer ones carry swatches."),
    "notifications.announcement.list": ("1.2.0", "products is each snapshot: newer ones carry swatches."),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _R2_REVISIONS:
        _version, _summary = _R2_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_R2_REASON)

# Promotions Phase 1 (ROADMAP.md §20): inventory's ProductCard gained deal.
_PROMO1_REASON = (
    "Promotions Phase 1 (ROADMAP.md §20, PRO-1): inventory's ProductCard gained deal. Announcements snapshot cards, "
    "so a new snapshot carries the deal live when it was taken. Additive (§22)."
)
_PROMO1_REVISIONS: dict[str, tuple[str, str]] = {
    "notifications.announcement.create": ("1.3.0", "New announcements snapshot cards that carry deal."),
    "notifications.announcement.read": ("1.3.0", "products is the snapshot: newer ones carry deal."),
    "notifications.announcement.list": ("1.3.0", "products is each snapshot: newer ones carry deal."),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _PROMO1_REVISIONS:
        _version, _summary = _PROMO1_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_PROMO1_REASON)
