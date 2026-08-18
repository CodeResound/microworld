"""Enforce the customer activity log's retention policy (DATA_CONTRACT §6)."""

from typing import Any

from django.core.management.base import BaseCommand

from customers.constants import ACTIVITY_RETENTION_DAYS
from customers.services import prune_activity_events


class Command(BaseCommand):
    help = (
        "Delete ActivityEvent rows older than the retention window (default "
        f"{ACTIVITY_RETENTION_DAYS} days) — the one sanctioned delete path for "
        "the otherwise append-only customer activity log. Intended for cron."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--days",
            type=int,
            default=ACTIVITY_RETENTION_DAYS,
            help=f"Retention window in days (default {ACTIVITY_RETENTION_DAYS}).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        days = options["days"]
        if days < 30:
            self.stderr.write(self.style.ERROR("Refusing a retention window under 30 days."))
            raise SystemExit(1)
        try:
            deleted = prune_activity_events(older_than_days=days)
        except Exception as exc:  # pragma: no cover - defensive CLI guard
            self.stderr.write(self.style.ERROR(f"Prune failed: {exc}"))
            raise SystemExit(1) from exc
        self.stdout.write(self.style.SUCCESS(f"Pruned {deleted} activity event(s) older than {days} days."))
