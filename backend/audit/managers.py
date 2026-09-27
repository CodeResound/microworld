"""Model managers for the audit app."""

from __future__ import annotations

from django.db import models

from audit.exceptions import ImmutabilityError


class AuditEventQuerySet(models.QuerySet):
    """Append-only QuerySet: bulk update and bulk deletion are blocked.

    Mirrors ``core.policy_engine.models.AppendOnlyQuerySet`` (not imported: that
    one raises the policy engine's own exception). ``AuditEvent.save()`` blocks the
    per-instance path. ``bulk_update()`` is refused up front as well: Django's own
    runs ``update()`` inside ``atomic(savepoint=False)``, which would also mark the
    caller's enclosing transaction as needing rollback.

    ``reset_dev_data`` detects that ``delete`` differs from the base QuerySet's
    and preserves the table rather than clearing it.
    """

    def update(self, **kwargs: object) -> int:
        raise ImmutabilityError("AuditEvent is append-only; bulk update is not allowed.")

    def bulk_update(self, objs: object, fields: object, batch_size: int | None = None) -> int:
        raise ImmutabilityError("AuditEvent is append-only; bulk update is not allowed.")

    def delete(self) -> None:  # type: ignore[override]
        raise ImmutabilityError("AuditEvent is append-only; bulk delete is not allowed.")
