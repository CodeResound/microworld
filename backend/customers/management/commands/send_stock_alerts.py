"""Email the customers whose back-in-stock alerts can now be met (DATA_CONTRACT §10)."""

from typing import Any

from django.core.management.base import BaseCommand

from customers.services import send_stock_alerts


class Command(BaseCommand):
    help = (
        "Queue one email for every pending back-in-stock alert whose variant is active, in stock and on a "
        "product the storefront shows, then mark it notified. The notifications worker sends the mail. "
        "Safe to run at any time and repeatedly: an alert is emailed once. Intended for the half-hourly timer."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            sent = send_stock_alerts()
        except Exception as exc:  # pragma: no cover - defensive CLI guard
            self.stderr.write(self.style.ERROR(f"Stock alerts failed: {exc}"))
            raise SystemExit(1) from exc
        self.stdout.write(self.style.SUCCESS(f"Queued {sent} back-in-stock alert(s)."))
