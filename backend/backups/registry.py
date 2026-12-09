"""Core Policy Engine endpoint declarations for the backups app (§35).

Run ``python manage.py sync_policy_registry`` after editing, then
``python manage.py validate_policy_engine``.

Every endpoint is superadmin-only (ROADMAP.md §1.1, §21.1): ``requires_superadmin``
here, ``core.permissions.require_superadmin`` in the view, and
``core/policy_engine/tests/test_superadmin_enforcement.py`` holding them together.
"""

from typing import Any

_REASON = (
    "First registration of the backups app per concepts/backups.txt (owner decision 2026-12-08, "
    "ROADMAP.md §21 Phase 7): a superadmin-only, trigger-only database backup with its run history. "
    "New app, no prior consumers."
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
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "app_key": "backups",
        "app_display_name": "Backups",
        "model_key": "backup_run",
        "model_display_name": "Backup Run",
        "endpoint_key": endpoint_key,
        "permission_key": f"backups.backup_run.{action}",
        "operation_type": operation_type,
        "display_name": display_name,
        "description": description,
        "http_method": http_method,
        "route_pattern": route_pattern,
        "view_import_path": f"backups.views.{view}",
        "risk_level": risk_level,
        "version": "1.0.0",
        "is_internal": False,
        "requires_superadmin": True,
        "change_summary": f"Initial registration of {display_name.lower()}.",
        "change_reason": _REASON,
        "category_key": "data_protection",
        "category_display_name": "Data Protection",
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
        endpoint_key="backup-run-list",
        action="list",
        operation_type="list",
        display_name="Backup History",
        description="Database backup runs, newest first: status, requester, file name, size and checksum. "
        "Never the dump itself (SUPERADMIN ONLY).",
        http_method="GET",
        route_pattern="/api/v1/backups/admin/runs/",
        view="BackupRunListView",
        risk_level="medium",
    ),
    _entry(
        endpoint_key="backup-run-create",
        action="create",
        operation_type="create",
        display_name="Back Up Now",
        description="Queue an on-demand pg_dump of the database, written on the server and never downloadable. "
        "Refused while a run is open (SUPERADMIN ONLY).",
        http_method="POST",
        route_pattern="/api/v1/backups/admin/runs/",
        view="BackupRunListView",
        risk_level="high",
        requires="backups.backup_run.list",
    ),
    _entry(
        endpoint_key="backup-run-read",
        action="read",
        operation_type="read",
        display_name="Backup Run",
        description="One backup run, for polling until it ends (SUPERADMIN ONLY).",
        http_method="GET",
        route_pattern="/api/v1/backups/admin/runs/<pk>/",
        view="BackupRunDetailView",
        risk_level="low",
        requires="backups.backup_run.list",
    ),
]
