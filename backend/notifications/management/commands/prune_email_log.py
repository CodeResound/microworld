"""Delete delivery-log rows older than the retention window (default 12 months)."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand

from notifications.constants import LOG_RETENTION_DAYS
from notifications.services import prune_email_log


class Command(BaseCommand):
    help = (
        "Delete sent, failed and cancelled outbound emails (and resolved recovery "
        f"requests) older than --days (default {LOG_RETENTION_DAYS}). Queued mail is never touched. "
        "Intended to run daily from a timer."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--days", type=int, default=LOG_RETENTION_DAYS, help="Retention window in days.")

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            removed = prune_email_log(older_than_days=options["days"])
        except Exception as exc:  # pragma: no cover - defensive CLI guard
            self.stderr.write(self.style.ERROR(f"Prune failed: {exc}"))
            raise SystemExit(1) from exc
        self.stdout.write(self.style.SUCCESS(f"Removed {removed} email(s) older than {options['days']} days."))
