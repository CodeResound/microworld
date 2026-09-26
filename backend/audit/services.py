"""Business logic for the audit app.

The single write path for the central audit log. Other apps call
``record_event`` to append one immutable event; they never write the table
directly. No secrets or full record contents may be passed in (§17).
"""

from __future__ import annotations

import sys
from typing import Any

from audit.constants import ActorType
from audit.models import AuditEvent

# Frames from these packages are wrappers (``@transaction.atomic``), never the emitter.
_FRAMEWORK_PREFIXES = (__name__, "django.", "rest_framework.", "contextlib")
_SOURCE_SEARCH_DEPTH = 10


def _emitting_function() -> str:
    """Dotted path of the public function that emitted the event.

    Walks up from ``record_event``'s caller past private helpers (an app's
    ``_audit``) and framework wrappers to the first public function, e.g.
    ``inventory.services.publish_product``. Falls back to the caller's module.
    """
    frame = sys._getframe(2)  # 0: this function, 1: record_event, 2: its caller
    fallback = ""
    for _ in range(_SOURCE_SEARCH_DEPTH):
        if frame is None:
            break
        module = frame.f_globals.get("__name__", "")
        name = frame.f_code.co_name
        if not module.startswith(_FRAMEWORK_PREFIXES):
            fallback = fallback or module
            if not name.startswith(("_", "<")):
                return f"{module}.{name}"
        frame = frame.f_back
    return fallback


def record_event(
    *,
    app_label: str,
    action: str,
    actor_type: str = ActorType.SYSTEM,
    actor_id: str | None = None,
    actor_label: str = "",
    entity_type: str = "",
    entity_id: str | None = None,
    reason: str = "",
    source: str = "",
    ip_address: str | None = None,
    success: bool = True,
    summary: str = "",
    changes: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append one immutable audit event. Never pass secrets in any field.

    ``source`` defaults to the dotted path of the public function that emitted
    the event (see ``_emitting_function``); pass one only to override it.
    """
    source = source or _emitting_function()
    return AuditEvent.objects.create(
        app_label=app_label[:100],
        action=action[:100],
        actor_type=actor_type,
        actor_id=actor_id,
        actor_label=actor_label[:150],
        entity_type=entity_type[:100],
        entity_id=entity_id,
        reason=reason[:255],
        source=source[:100],
        ip_address=ip_address,
        success=success,
        summary=summary[:255],
        changes=changes or {},
        metadata=metadata or {},
    )
