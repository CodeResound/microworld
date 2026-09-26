"""PostgreSQL-only regression test: `rebuild_stock_cache` must not overwrite a concurrent movement.

The repair tool used to read a variant's ledger sum and write `stock_cached`
with no lock. A movement committed between the read and the write was then
overwritten by the repair itself, so the tool meant to fix drift could cause it
(ROADMAP.md §3.7). Now each variant is repaired under the same row lock
`record_stock_movement` takes, and a concurrent movement must wait for it.

Row locks compile to nothing on SQLite, so this runs only under
`core.settings.testing_postgres` (`scripts/ci.sh test-postgres`) and skips
itself elsewhere, like the other `test_transaction_safety.py` files.
"""

from __future__ import annotations

import threading
from typing import Any
from unittest import mock, skipUnless

from authenticate.constants import AuthorityType
from django.db import connection, connections
from django.test import TransactionTestCase

from inventory import services
from inventory.constants import StockMovementReason
from inventory.models import ProductVariant, ProductViewDaily, StockMovement
from inventory.tests.factories import make_product, make_taxonomy, make_user

requires_postgres = skipUnless(
    connection.vendor == "postgresql",
    "PostgreSQL-only semantics; run with --ds=core.settings.testing_postgres",
)


@requires_postgres
class RebuildVersusConcurrentMovementTests(TransactionTestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-race", AuthorityType.ADMIN)
        _, self.variant = make_product(make_taxonomy(), self.admin, stock=10)
        # Give the rebuild something to repair on both paths: a stale balance
        # (so it reaches bulk_update, where it is paused) and a drifted cache (so
        # it writes stock_cached, the write that used to clobber a movement).
        StockMovement.objects.filter(variant=self.variant).update(balance_after=None)
        ProductVariant.objects.filter(pk=self.variant.pk).update(stock_cached=999)

    def _blocked_backend_count(self) -> int:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
            )
            return cursor.fetchone()[0]

    def test_a_movement_during_a_rebuild_waits_and_survives_it(self) -> None:
        rebuild_holds_lock = threading.Event()
        release_rebuild = threading.Event()
        errors: list[BaseException] = []
        real_bulk_update = StockMovement.objects.bulk_update

        def paused_bulk_update(*args: Any, **kwargs: Any) -> Any:
            rebuild_holds_lock.set()
            release_rebuild.wait(timeout=10)
            return real_bulk_update(*args, **kwargs)

        def run_rebuild() -> None:
            try:
                services.rebuild_stock_cache(variant=self.variant)
            except BaseException as exc:  # noqa: BLE001 — asserted below
                errors.append(exc)
            finally:
                connections.close_all()

        def run_movement() -> None:
            try:
                services.record_stock_movement(
                    actor=self.admin, variant=self.variant, quantity=5, reason=StockMovementReason.GOODS_RECEIVED
                )
            except BaseException as exc:  # noqa: BLE001 — asserted below
                errors.append(exc)
            finally:
                connections.close_all()

        patcher = mock.patch.object(StockMovement.objects, "bulk_update", paused_bulk_update)
        patcher.start()
        self.addCleanup(patcher.stop)

        rebuild = threading.Thread(target=run_rebuild)
        rebuild.start()
        self.assertTrue(rebuild_holds_lock.wait(timeout=10), "rebuild never reached its repair step")

        movement = threading.Thread(target=run_movement)
        movement.start()
        for _ in range(100):
            if self._blocked_backend_count() > 0:
                break
            movement.join(timeout=0.1)
        else:
            release_rebuild.set()
            rebuild.join(timeout=10)
            movement.join(timeout=10)
            self.fail("the movement never waited on the variant row lock held by the rebuild")

        release_rebuild.set()
        rebuild.join(timeout=10)
        movement.join(timeout=10)
        self.assertEqual(errors, [])

        self.variant.refresh_from_db()
        ledger = list(
            self.variant.stock_movements.order_by("created_at", "id").values_list("quantity", "balance_after")
        )
        self.assertEqual(ledger, [(10, 10), (5, 15)])
        self.assertEqual(self.variant.stock_cached, 15, "the rebuild overwrote a concurrent movement")


@requires_postgres
class ConcurrentFirstViewTests(TransactionTestCase):
    """The day's first views race to insert the counter row; every one must still count."""

    def setUp(self) -> None:
        self.admin = make_user("adm-views", AuthorityType.ADMIN)
        self.product, _ = make_product(make_taxonomy(), self.admin)

    def test_parallel_first_views_all_count(self) -> None:
        workers = 8
        barrier = threading.Barrier(workers)
        errors: list[BaseException] = []

        def view() -> None:
            try:
                barrier.wait(timeout=10)
                services.record_product_view(product_id=self.product.id)
            except BaseException as exc:  # noqa: BLE001 — asserted below
                errors.append(exc)
            finally:
                connections.close_all()

        threads = [threading.Thread(target=view) for _ in range(workers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)
        self.assertEqual(errors, [])
        self.assertEqual(ProductViewDaily.objects.get(product=self.product).count, workers)
