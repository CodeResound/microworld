"""PostgreSQL-only regression tests for inventory's concurrent writes.

`rebuild_stock_cache` must not overwrite a concurrent movement; and (2026-09-27
integrity audit) the product row lock serializes the first-variant-is-default
and first-image-is-primary decisions and the published product's last-image
guard, while a SKU taken by a concurrent insert surfaces as a validation error.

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
from inventory.exceptions import InventoryError, LifecycleError
from inventory.models import ProductImage, ProductVariant, ProductViewDaily, StockMovement
from inventory.tests.factories import make_product, make_taxonomy, make_user, uploaded_png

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


def _run_together(*jobs: Any) -> list[BaseException]:
    """Start every job at once (a barrier), each on its own connection; return what they raised."""
    barrier = threading.Barrier(len(jobs))
    errors: list[BaseException] = []

    def run(job: Any) -> None:
        try:
            barrier.wait(timeout=10)
            job()
        except BaseException as exc:  # noqa: BLE001 — returned to the caller
            errors.append(exc)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=run, args=(job,)) for job in jobs]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    return errors


@requires_postgres
class ConcurrentFirstVariantAndImageTests(TransactionTestCase):
    """Two "first" variants or images used to both be made the default/primary: a 500."""

    def setUp(self) -> None:
        self.admin = make_user("adm-first", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product = services.create_product(
            actor=self.admin,
            name="Bare",
            slug="bare",
            brand=self.taxonomy["brand"],
            category=self.taxonomy["category"],
        )

    def test_parallel_first_variants_leave_exactly_one_default(self) -> None:
        def create(sku: str, values: list[Any]) -> Any:
            return lambda: services.create_variant(
                actor=self.admin, product=self.product, sku=sku, price=1, attribute_values=values
            )

        errors = _run_together(
            create("BARE-16", [self.taxonomy["ram_16"]]),
            create("BARE-32", [self.taxonomy["ram_32"]]),
            create("BARE-0", []),
        )
        self.assertEqual(errors, [])
        self.assertEqual(ProductVariant.objects.filter(product=self.product).count(), 3)
        self.assertEqual(ProductVariant.objects.filter(product=self.product, is_default=True).count(), 1)

    def test_parallel_first_images_leave_exactly_one_primary(self) -> None:
        def add(name: str) -> Any:
            return lambda: services.add_image(
                actor=self.admin, product=self.product, image=uploaded_png(name), alt_text=name
            )

        errors = _run_together(add("a.png"), add("b.png"), add("c.png"))
        self.assertEqual(errors, [])
        self.assertEqual(ProductImage.objects.filter(product=self.product, is_primary=True).count(), 1)


@requires_postgres
class ConcurrentSkuTests(TransactionTestCase):
    """The same SKU on two products at once: the loser gets VALIDATION_ERROR, not an IntegrityError."""

    def setUp(self) -> None:
        self.admin = make_user("adm-sku", AuthorityType.ADMIN)
        taxonomy = make_taxonomy()
        self.products = [
            services.create_product(
                actor=self.admin, name=name, slug=name, brand=taxonomy["brand"], category=taxonomy["category"]
            )
            for name in ("one", "two")
        ]

    def test_the_losing_insert_is_a_validation_error(self) -> None:
        errors = _run_together(
            *(
                (
                    lambda product=product: services.create_variant(
                        actor=self.admin, product=product, sku="SAME", price=1
                    )
                )
                for product in self.products
            )
        )
        self.assertEqual(len(errors), 1, errors)
        self.assertIsInstance(errors[0], InventoryError)
        self.assertEqual(errors[0].code, "VALIDATION_ERROR")
        self.assertEqual(ProductVariant.objects.filter(sku="SAME").count(), 1)


@requires_postgres
class ConcurrentLastImageDeleteTests(TransactionTestCase):
    """Deleting a published product's last two images at once used to leave it with none."""

    def setUp(self) -> None:
        self.admin = make_user("adm-last-image", AuthorityType.ADMIN)
        self.product, _ = make_product(make_taxonomy(), self.admin)
        ProductImage.objects.create(product=self.product, image=uploaded_png("second.png"), alt_text="Second")

    def test_one_delete_is_refused(self) -> None:
        images = list(ProductImage.objects.filter(product=self.product))
        errors = _run_together(
            *((lambda image=image: services.delete_image(actor=self.admin, image=image)) for image in images)
        )
        self.assertEqual(len(errors), 1, errors)
        self.assertIsInstance(errors[0], LifecycleError)
        self.assertEqual(ProductImage.objects.filter(product=self.product).count(), 1)
