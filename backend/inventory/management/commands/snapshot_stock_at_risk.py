"""Record today's closing stock-at-risk count for the trading report's "yesterday" figure."""

from typing import Any

from django.core.management.base import BaseCommand

from inventory.services import snapshot_stock_at_risk


class Command(BaseCommand):
    help = (
        "Store the number of active, published variants at or below their low-stock "
        "threshold as today's (Nepal time) closing figure. Schedule it once a day late "
        "in the evening, around 23:55 NPT; the trading report reads it back as "
        "yesterday's stock at risk. A re-run on the same day overwrites that day."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            snapshot = snapshot_stock_at_risk()
        except Exception as exc:  # pragma: no cover - defensive CLI guard
            self.stderr.write(self.style.ERROR(f"Snapshot failed: {exc}"))
            raise SystemExit(1) from exc
        self.stdout.write(self.style.SUCCESS(f"Stock at risk on {snapshot.day}: {snapshot.count}."))
