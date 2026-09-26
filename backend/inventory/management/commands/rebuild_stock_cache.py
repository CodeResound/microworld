"""Recompute every variant's cached stock level and ledger balances from the movement ledger."""

from typing import Any

from django.core.management.base import BaseCommand

from inventory.services import rebuild_stock_cache


class Command(BaseCommand):
    help = (
        "Recompute ProductVariant.stock_cached and each StockMovement.balance_after "
        "from the ledger quantities (the source of truth; DATA_CONTRACT 'Derived / "
        "cached values'). Each variant is repaired under its stock row lock, so it "
        "is safe to run while trading; only drifted values are written."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            updated = rebuild_stock_cache()
        except Exception as exc:  # pragma: no cover - defensive CLI guard
            self.stderr.write(self.style.ERROR(f"Rebuild failed: {exc}"))
            raise SystemExit(1) from exc
        self.stdout.write(self.style.SUCCESS(f"Stock cache rebuilt; {updated} variant(s) corrected."))
