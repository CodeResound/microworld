"""Delete dead one-time security records across the apps that keep them.

Orchestration only (§12): each app owns its own purge rule; this command runs
them in one daily timer. Staff (authenticate): expired email-link tokens.
Customers: expired links, old code challenges, expired trusted devices,
sessions more than 90 days past expiry, and accounts whose email was never
verified, never signed in to and older than 7 days (an address registered by
someone who could not prove it) unless another app still needs the row: its
registered guards name an open obligation, or a protected reference such as an
order keeps it.
"""

from __future__ import annotations

from typing import Any

from authenticate.services import purge_expired_tokens
from customers.services import purge_expired_security_records
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = (
        "Delete expired email-link tokens and login codes, expired trusted devices, customer "
        "sessions 90 days past expiry, and unverified customer accounts nobody ever signed in to "
        "(older than 7 days, not referenced by orders or open obligations). "
        "Idempotent; intended to run daily from a timer."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            staff_tokens = purge_expired_tokens()
            customer = purge_expired_security_records()
        except Exception as exc:  # pragma: no cover - defensive CLI guard
            self.stderr.write(self.style.ERROR(f"Purge failed: {type(exc).__name__}: {exc}"))
            raise SystemExit(1) from exc
        summary = ", ".join(f"{name}={count}" for name, count in customer.items())
        self.stdout.write(self.style.SUCCESS(f"Purged staff_tokens={staff_tokens}, {summary}."))
