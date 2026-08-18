"""Recompute every variant's cached stock level from the movement ledger."""

from typing import Any

from django.core.management.base import BaseCommand

from inventory.services import rebuild_stock_cache


class Command(BaseCommand):
    help = (
        "Recompute ProductVariant.stock_cached from the StockMovement ledger "
        "(the source of truth; DATA_CONTRACT 'Derived / cached values'). Safe to "
        "run at any time; only rows whose cache drifted are written."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            updated = rebuild_stock_cache()
        except Exception as exc:  # pragma: no cover - defensive CLI guard
            self.stderr.write(self.style.ERROR(f"Rebuild failed: {exc}"))
            raise SystemExit(1) from exc
        self.stdout.write(self.style.SUCCESS(f"Stock cache rebuilt; {updated} variant(s) corrected."))
