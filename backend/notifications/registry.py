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
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "app_key": "notifications",
        "app_display_name": "Notifications",
        "model_key": "outbound_email",
        "model_display_name": "Outbound Email",
        "endpoint_key": endpoint_key,
        "permission_key": f"notifications.outbound_email.{action}",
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
        "change_reason": _REASON,
        **_CATEGORY,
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
