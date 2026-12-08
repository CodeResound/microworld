"""PostgreSQL-only regression test for concurrent checkout.

``services.checkout`` reads the cart, places the order, then empties the cart.
Until 2026-08-18 it did that without locking the cart row, so two concurrent
calls — a double-clicked button, or a client retry after a slow response — both
read the same items and both placed a full order, consuming stock twice. The
customer paid once and was billed twice; the store shipped twice.

The whole failure mode lives in row-level locking, which SQLite does not have:
``select_for_update()`` compiles to nothing there, so a two-thread race passes
just as happily against the unlocked code the lock was added to fix. This runs
under ``core.settings.testing_postgres`` (``scripts/ci.sh test-postgres``) and
skips itself under the default SQLite run rather than passing vacuously — the
same posture as ``authenticate/tests/test_transaction_safety.py``.

See ``docs/DEBUG_HISTORY.md`` (2026-08-18).
"""

from __future__ import annotations

import threading
from datetime import timedelta
from decimal import Decimal
from unittest import mock, skipUnless

from authenticate.constants import AuthorityType
from customers.services import create_address
from customers.tests.factories import make_customer
from django.db import connection, connections
from django.test import TransactionTestCase
from django.utils import timezone
from inventory.models import ProductVariant, StockMovement
from inventory.tests.factories import make_product, make_taxonomy
from inventory.tests.factories import make_user as make_staff_user

from orders import services
from orders.constants import ErrorCode, LogActorType
from orders.exceptions import CartItemGoneError, CheckoutError, TransitionError
from orders.models import CartItem, Order, OrderItem, PaymentRecord

requires_postgres = skipUnless(
    connection.vendor == "postgresql",
    "PostgreSQL-only semantics; run with --ds=core.settings.testing_postgres",
)


@requires_postgres
class ConcurrentCheckoutTests(TransactionTestCase):
    """Two simultaneous checkouts of one cart must produce exactly one order."""

    def setUp(self) -> None:
        self.customer = make_customer()
        self.staff = make_staff_user("adminrace", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, self.variant = make_product(self.taxonomy, self.staff, stock=10)
        self.address = create_address(
            customer=self.customer,
            label="Home",
            recipient_name="Sita Sharma",
            phone="9800000000",
            street="Baluwatar-4",
            city="Kathmandu",
            district="Kathmandu",
        )
        services.add_cart_item(customer=self.customer, variant=self.variant, quantity=2)

    def _blocked_backend_count(self) -> int:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
            )
            return cursor.fetchone()[0]

    def test_second_concurrent_checkout_waits_and_finds_an_empty_cart(self) -> None:
        holder_has_lock = threading.Event()
        release_holder = threading.Event()
        results: dict[str, object] = {}
        real_build_order = services._build_order

        def paused_build_order(**kwargs: object) -> object:
            """Hold the cart's row lock open so the second checkout must queue.

            ``_build_order`` runs after the lock is taken and inside the same
            transaction, so pausing here keeps the lock held.
            """
            holder_has_lock.set()
            release_holder.wait(timeout=10)
            return real_build_order(**kwargs)

        def first_checkout() -> None:
            try:
                results["first"] = services.checkout(
                    customer=self.customer, address=self.address, expected_total=Decimal("500000.00")
                )
            except Exception as exc:  # noqa: BLE001 — recorded, asserted on below
                results["first"] = exc
            finally:
                connections.close_all()

        def second_checkout() -> None:
            try:
                results["second"] = services.checkout(
                    customer=self.customer, address=self.address, expected_total=Decimal("500000.00")
                )
            except Exception as exc:  # noqa: BLE001 — recorded, asserted on below
                results["second"] = exc
            finally:
                connections.close_all()

        # Patched from the main thread: ``mock.patch`` rebinds a module global,
        # so entering it inside one thread while another runs is a race on the
        # restore. The second checkout never reaches ``_build_order`` anyway —
        # it is refused at the emptied cart first.
        patcher = mock.patch.object(services, "_build_order", paused_build_order)
        patcher.start()
        self.addCleanup(patcher.stop)

        first = threading.Thread(target=first_checkout)
        first.start()
        self.assertTrue(holder_has_lock.wait(timeout=10), "first checkout never reached placement")

        second = threading.Thread(target=second_checkout)
        second.start()

        # Assert the lock is doing real work: the second backend must actually
        # park on it. Polling pg_stat_activity is what makes this deterministic —
        # a sleep would only mean "probably queued by now".
        for _ in range(100):
            if self._blocked_backend_count() > 0:
                break
            second.join(timeout=0.1)
        else:
            release_holder.set()
            first.join(timeout=10)
            second.join(timeout=10)
            self.fail("second checkout never blocked on the cart row lock")

        release_holder.set()
        first.join(timeout=10)
        second.join(timeout=10)

        self.assertIsInstance(results.get("first"), Order, f"first checkout failed: {results.get('first')!r}")
        second_result = results.get("second")
        self.assertIsInstance(
            second_result,
            CheckoutError,
            f"expected the queued checkout to be refused, got {second_result!r}",
        )
        self.assertEqual(second_result.code, ErrorCode.CART_EMPTY)

        # The three facts that made this a money bug: one order, one stock
        # consumption, and the cart emptied exactly once.
        self.assertEqual(Order.objects.filter(customer=self.customer).count(), 1)
        self.assertEqual(ProductVariant.objects.get(pk=self.variant.pk).stock_cached, 8)
        self.assertEqual(
            StockMovement.objects.filter(variant=self.variant, quantity__lt=0).count(),
            1,
            "stock was consumed more than once",
        )


@requires_postgres
class ConcurrentReversalTests(TransactionTestCase):
    """Two simultaneous reversals of one payment must not together exceed it.

    `_check_reversal` sums the payment's existing reversals and compares. Without
    the order row lock, both calls would read "nothing reversed yet" and both
    would pass, reversing 1,200 of a 1,000 payment.
    """

    def setUp(self) -> None:
        self.customer = make_customer()
        self.staff = make_staff_user("adminrev", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, self.variant = make_product(self.taxonomy, self.staff, stock=10)
        self.order = services.place_order_for_customer(
            actor=self.staff,
            customer=self.customer,
            items=[(self.variant, 1)],
            shipping_address={
                "recipient_name": "Sita Sharma",
                "phone": "9800000000",
                "street": "Baluwatar-4",
                "city": "Kathmandu",
                "district": "Kathmandu",
            },
            channel="phone",
        )
        self.payment = services.record_payment(
            actor=self.staff, order=self.order, amount=Decimal("1000.00"), method="cash"
        )

    def _blocked_backend_count(self) -> int:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
            )
            return cursor.fetchone()[0]

    def test_the_second_reversal_waits_and_is_refused(self) -> None:
        first_holds_lock = threading.Event()
        release_first = threading.Event()
        results: dict[str, object] = {}
        real_check = services._check_reversal
        calls = {"n": 0}

        def paused_check(**kwargs: object) -> None:
            calls["n"] += 1
            if calls["n"] == 1:
                first_holds_lock.set()
                release_first.wait(timeout=10)
            real_check(**kwargs)

        def reverse(label: str) -> None:
            try:
                results[label] = services.record_payment(
                    actor=self.staff,
                    order=self.order,
                    amount=Decimal("-600.00"),
                    method="cash",
                    reverses=self.payment,
                )
            except Exception as exc:  # noqa: BLE001 — asserted below
                results[label] = exc
            finally:
                connections.close_all()

        patcher = mock.patch.object(services, "_check_reversal", paused_check)
        patcher.start()
        self.addCleanup(patcher.stop)

        first = threading.Thread(target=reverse, args=("first",))
        first.start()
        self.assertTrue(first_holds_lock.wait(timeout=10), "first reversal never reached its check")
        second = threading.Thread(target=reverse, args=("second",))
        second.start()
        for _ in range(100):
            if self._blocked_backend_count() > 0:
                break
            second.join(timeout=0.1)
        else:
            release_first.set()
            first.join(timeout=10)
            second.join(timeout=10)
            self.fail("the second reversal never waited on the order row lock")

        release_first.set()
        first.join(timeout=10)
        second.join(timeout=10)

        self.assertIsInstance(results.get("first"), PaymentRecord, repr(results.get("first")))
        second_result = results.get("second")
        self.assertIsInstance(second_result, TransitionError, repr(second_result))
        self.assertEqual(second_result.code, ErrorCode.PAYMENT_REVERSAL_INVALID)
        self.assertEqual(PaymentRecord.objects.filter(reverses=self.payment).count(), 1)


@requires_postgres
class ConcurrentCartIncrementTests(TransactionTestCase):
    """Two tabs adding the same variant with ``mode=increment`` must both count
    (ROADMAP.md §18 Phase 4, storefront 4.7). The carted row is locked before
    its quantity is read; without the lock both read 1 and both write 2."""

    def test_parallel_increments_both_count(self) -> None:
        from orders.constants import CartAddMode
        from orders.models import CartItem

        customer = make_customer(email="tabs@example.com")
        staff = make_staff_user("adm-cart-race", AuthorityType.ADMIN)
        _product, variant = make_product(make_taxonomy(), staff, stock=10)
        services.add_cart_item(customer=customer, variant=variant, quantity=1)

        barrier = threading.Barrier(2, timeout=10)
        real_get_or_create_cart = services.get_or_create_cart

        def synchronized_get_or_create_cart(customer_arg: object) -> object:
            cart = real_get_or_create_cart(customer_arg)
            barrier.wait()  # both tabs hold the cart before either reads the line
            return cart

        errors: list[BaseException] = []

        def add() -> None:
            try:
                services.add_cart_item(customer=customer, variant=variant, quantity=1, mode=CartAddMode.INCREMENT)
            except BaseException as exc:  # surfaced below
                errors.append(exc)
            finally:
                connections.close_all()

        with mock.patch.object(services, "get_or_create_cart", synchronized_get_or_create_cart):
            threads = [threading.Thread(target=add) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=15)

        self.assertEqual(errors, [])
        self.assertEqual(CartItem.objects.get(cart__customer=customer, variant=variant).quantity, 3)


@requires_postgres
class ConcurrentCancelAndCheckoutTests(TransactionTestCase):
    """A cancel restocking two variants and a placement consuming the same two
    must not deadlock (2026-09-27, ``docs/DEBUG_HISTORY.md``).

    Placement locks variant rows in ``variant_lock_key`` order. The cancel
    restock used to walk the order's items in cart order, so with an order
    carted B-then-A the cancel held B and wanted A while the placement held A
    and wanted B: PostgreSQL aborted one of them with a deadlock (a 500). Both
    now lock in the same order, so the placement simply queues behind the cancel.
    """

    def setUp(self) -> None:
        self.customer = make_customer()
        self.staff = make_staff_user("adminlockorder", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        _p1, first = make_product(self.taxonomy, self.staff, stock=10)
        _p2, second = make_product(self.taxonomy, self.staff, name="Strix", slug="strix", sku="STRIX-1", stock=10)
        self.low, self.high = sorted([first, second], key=lambda variant: str(variant.id))
        self.shipping = {
            "recipient_name": "Sita Sharma",
            "phone": "9800000000",
            "street": "Baluwatar-4",
            "city": "Kathmandu",
            "district": "Kathmandu",
        }
        # Carted high-then-low: the cart order is the reverse of the lock order.
        self.order = services.place_order_for_customer(
            actor=self.staff,
            customer=self.customer,
            items=[(self.high, 1), (self.low, 1)],
            shipping_address=self.shipping,
            channel="phone",
        )
        base = timezone.now()
        OrderItem.objects.filter(order=self.order, variant=self.high).update(created_at=base)
        OrderItem.objects.filter(order=self.order, variant=self.low).update(created_at=base + timedelta(seconds=1))

    def _blocked_backend_count(self) -> int:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
            )
            return cursor.fetchone()[0]

    def test_cancel_and_checkout_over_the_same_variants_both_succeed(self) -> None:
        cancel_holds_first_lock = threading.Event()
        release_cancel = threading.Event()
        results: dict[str, object] = {}
        real_restore = services.restore_stock
        calls = {"n": 0}

        def paused_restore(**kwargs: object) -> object:
            """Hold the cancel open after its first variant lock is taken."""
            movement = real_restore(**kwargs)
            calls["n"] += 1
            if calls["n"] == 1:
                cancel_holds_first_lock.set()
                release_cancel.wait(timeout=10)
            return movement

        def cancel() -> None:
            try:
                results["cancel"] = services.transition_order(
                    order=self.order,
                    to_status="cancelled",
                    actor_type=LogActorType.STAFF,
                    actor_label="t",
                    actor=self.staff,
                )
            except Exception as exc:  # noqa: BLE001 — asserted below
                results["cancel"] = exc
            finally:
                connections.close_all()

        def place() -> None:
            try:
                results["place"] = services.place_order_for_customer(
                    actor=self.staff,
                    customer=self.customer,
                    items=[(self.low, 1), (self.high, 1)],
                    shipping_address=self.shipping,
                    channel="phone",
                )
            except Exception as exc:  # noqa: BLE001 — asserted below
                results["place"] = exc
            finally:
                connections.close_all()

        # Only the cancel calls restore_stock; patched from the main thread (see
        # ConcurrentCheckoutTests for why).
        patcher = mock.patch.object(services, "restore_stock", paused_restore)
        patcher.start()
        self.addCleanup(patcher.stop)

        canceller = threading.Thread(target=cancel)
        canceller.start()
        self.assertTrue(cancel_holds_first_lock.wait(timeout=10), "cancel never restocked its first variant")

        placer = threading.Thread(target=place)
        placer.start()
        for _ in range(100):
            if self._blocked_backend_count() > 0:
                break
            placer.join(timeout=0.1)
        else:
            release_cancel.set()
            canceller.join(timeout=10)
            placer.join(timeout=10)
            self.fail("the placement never waited on a variant row lock")

        release_cancel.set()
        canceller.join(timeout=15)
        placer.join(timeout=15)

        self.assertIsInstance(results.get("cancel"), Order, f"cancel failed: {results.get('cancel')!r}")
        self.assertIsInstance(results.get("place"), Order, f"placement failed: {results.get('place')!r}")
        # 10 stocked, 1 consumed by the first order, restored by its cancel, 1 consumed by the second.
        for variant in (self.low, self.high):
            self.assertEqual(ProductVariant.objects.get(pk=variant.pk).stock_cached, 9)


@requires_postgres
class CartWritesDuringCheckoutTests(TransactionTestCase):
    """Cart writes queue behind a running checkout (2026-09-27, ``docs/DEBUG_HISTORY.md``).

    Checkout locks the cart row, reads its lines, places the order, then removes
    the lines. Add and quantity-update did not take that lock: a line added from
    another tab in between was deleted unordered, and a quantity change to a line
    checkout had just removed failed its save (a 500). Both now lock the cart
    row first, so they wait for the checkout and then act on the emptied cart.
    """

    def setUp(self) -> None:
        self.customer = make_customer()
        self.staff = make_staff_user("admincartlock", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        _p1, self.variant = make_product(self.taxonomy, self.staff, stock=10)
        _p2, self.other = make_product(self.taxonomy, self.staff, name="Strix", slug="strix", sku="STRIX-1", stock=10)
        self.address = create_address(
            customer=self.customer,
            label="Home",
            recipient_name="Sita Sharma",
            phone="9800000000",
            street="Baluwatar-4",
            city="Kathmandu",
            district="Kathmandu",
        )
        self.line = services.add_cart_item(customer=self.customer, variant=self.variant, quantity=1)

    def _blocked_backend_count(self) -> int:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
            )
            return cursor.fetchone()[0]

    def _race(self, cart_write: object) -> dict[str, object]:
        """Run ``cart_write`` while a checkout holds the cart lock; return both results."""
        holder_has_lock = threading.Event()
        release_holder = threading.Event()
        results: dict[str, object] = {}
        real_build_order = services._build_order

        def paused_build_order(**kwargs: object) -> object:
            holder_has_lock.set()
            release_holder.wait(timeout=10)
            return real_build_order(**kwargs)

        def run(label: str, call: object) -> None:
            try:
                results[label] = call()
            except Exception as exc:  # noqa: BLE001 — asserted by the caller
                results[label] = exc
            finally:
                connections.close_all()

        patcher = mock.patch.object(services, "_build_order", paused_build_order)
        patcher.start()
        self.addCleanup(patcher.stop)

        checkout = threading.Thread(
            target=run,
            args=(
                "checkout",
                lambda: services.checkout(
                    customer=self.customer, address=self.address, expected_total=Decimal("250000.00")
                ),
            ),
        )
        checkout.start()
        self.assertTrue(holder_has_lock.wait(timeout=10), "checkout never reached placement")
        writer = threading.Thread(target=run, args=("write", cart_write))
        writer.start()
        for _ in range(100):
            if self._blocked_backend_count() > 0:
                break
            writer.join(timeout=0.1)
        else:
            release_holder.set()
            checkout.join(timeout=10)
            writer.join(timeout=10)
            self.fail("the cart write never waited on the cart row lock")
        release_holder.set()
        checkout.join(timeout=15)
        writer.join(timeout=15)
        self.assertIsInstance(results.get("checkout"), Order, repr(results.get("checkout")))
        return results

    def test_a_line_added_during_checkout_stays_in_the_cart(self) -> None:
        results = self._race(lambda: services.add_cart_item(customer=self.customer, variant=self.other, quantity=1))
        self.assertIsInstance(results.get("write"), CartItem, repr(results.get("write")))
        order = results["checkout"]
        self.assertEqual(
            list(OrderItem.objects.filter(order=order).values_list("variant_id", flat=True)), [self.variant.id]
        )
        self.assertEqual(
            list(CartItem.objects.filter(cart__customer=self.customer).values_list("variant_id", flat=True)),
            [self.other.id],
        )

    def test_a_quantity_change_to_a_line_checkout_ordered_is_not_found(self) -> None:
        results = self._race(lambda: services.update_cart_item(item=self.line, quantity=3))
        self.assertIsInstance(results.get("write"), CartItemGoneError, repr(results.get("write")))
        self.assertFalse(CartItem.objects.filter(cart__customer=self.customer).exists())


@requires_postgres
class ConcurrentCouponLastUseTests(TransactionTestCase):
    """Two shoppers racing for the last use of a limited coupon: exactly one gets
    it (concepts/promotions.txt pricing rule 8). Checkout evaluates the coupon
    with its row locked, so the second waits, then finds it used up and is
    refused with the total it would now pay."""

    def setUp(self) -> None:
        from promotions.constants import CouponKind
        from promotions.models import Coupon

        self.staff = make_staff_user("admincoupon", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, self.variant = make_product(self.taxonomy, self.staff, stock=10)
        Coupon.objects.create(
            code="LASTONE", kind=CouponKind.PERCENT, value=Decimal("10"), usage_limit=1, is_published=True
        )
        self.shoppers = []
        for email in ("sita@example.com", "ram@example.com"):
            customer = make_customer(email=email)
            address = create_address(
                customer=customer,
                label="Home",
                recipient_name="Sita Sharma",
                phone="9800000000",
                street="Baluwatar-4",
                city="Kathmandu",
                district="Kathmandu",
            )
            services.add_cart_item(customer=customer, variant=self.variant, quantity=1)
            services.apply_coupon(customer=customer, code="LASTONE")
            self.shoppers.append((customer, address))

    def _blocked_backend_count(self) -> int:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
            )
            return cursor.fetchone()[0]

    def test_the_second_shopper_waits_and_is_told_the_new_total(self) -> None:
        from promotions.models import CouponRedemption

        holder_has_lock = threading.Event()
        release_holder = threading.Event()
        results: dict[str, object] = {}
        real_build_order = services._build_order

        def paused_build_order(**kwargs: object) -> object:
            # Runs after the coupon row is locked, inside the same transaction.
            if not holder_has_lock.is_set():
                holder_has_lock.set()
                release_holder.wait(timeout=10)
            return real_build_order(**kwargs)

        def checkout(name: str, index: int) -> None:
            customer, address = self.shoppers[index]
            try:
                results[name] = services.checkout(
                    customer=customer, address=address, expected_total=Decimal("225000.00")
                )
            except Exception as exc:  # noqa: BLE001 — recorded, asserted on below
                results[name] = exc
            finally:
                connections.close_all()

        patcher = mock.patch.object(services, "_build_order", paused_build_order)
        patcher.start()
        self.addCleanup(patcher.stop)

        first = threading.Thread(target=checkout, args=("first", 0))
        first.start()
        self.assertTrue(holder_has_lock.wait(timeout=10), "first checkout never reached placement")
        second = threading.Thread(target=checkout, args=("second", 1))
        second.start()
        for _ in range(100):
            if self._blocked_backend_count() > 0:
                break
            second.join(timeout=0.1)
        else:
            release_holder.set()
            first.join(timeout=10)
            second.join(timeout=10)
            self.fail("second checkout never blocked on the coupon row lock")
        release_holder.set()
        first.join(timeout=10)
        second.join(timeout=10)

        self.assertIsInstance(results.get("first"), Order, f"first checkout failed: {results.get('first')!r}")
        refused = results.get("second")
        self.assertIsInstance(refused, CheckoutError, f"expected a refusal, got {refused!r}")
        self.assertEqual(refused.code, ErrorCode.CHECKOUT_PRICE_CHANGED)
        self.assertEqual(refused.details["current_total"], ["250000.00"])
        self.assertEqual(CouponRedemption.objects.count(), 1)
        self.assertEqual(Order.objects.count(), 1)


@requires_postgres
class OrderCounterNotHeldWhileWaitingTests(TransactionTestCase):
    """A checkout waiting for a busy stock row must not hold the order counter.

    Every placement in a year shares one ``OrderCounter`` row lock, held until
    commit. Until 2026-12-08 placement took it first and only then the variant
    rows, so one checkout parked on a busy variant made every other checkout
    in the system queue behind it (ROADMAP.md §3.5). Placement now locks its
    variants first and allocates the number last.
    """

    def setUp(self) -> None:
        self.staff = make_staff_user("admincounter", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        _p, self.busy_variant = make_product(self.taxonomy, self.staff, stock=10)
        _q, self.free_variant = make_product(
            self.taxonomy, self.staff, name="Swift Go 14", slug="swift-go-14", sku="SWIFT-GO-14", stock=10
        )
        self.waiting = self._shopper("waiting@example.com", self.busy_variant)
        self.passing = self._shopper("passing@example.com", self.free_variant)

    def _shopper(self, email: str, variant: ProductVariant) -> tuple[object, object]:
        customer = make_customer(email)
        address = create_address(
            customer=customer,
            label="Home",
            recipient_name="Sita Sharma",
            phone="9800000000",
            street="Baluwatar-4",
            city="Kathmandu",
            district="Kathmandu",
        )
        services.add_cart_item(customer=customer, variant=variant, quantity=1)
        return customer, address

    def _blocked_backend_count(self) -> int:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
            )
            return cursor.fetchone()[0]

    def test_a_checkout_on_another_variant_finishes_while_one_waits(self) -> None:
        from django.db import transaction

        holding = threading.Event()
        release = threading.Event()
        results: dict[str, object] = {}

        def hold_busy_variant() -> None:
            try:
                with transaction.atomic():
                    list(ProductVariant.objects.select_for_update().filter(pk=self.busy_variant.pk))
                    holding.set()
                    release.wait(timeout=20)
            finally:
                connections.close_all()

        def checkout(name: str, shopper: tuple[object, object]) -> None:
            customer, address = shopper
            try:
                results[name] = services.checkout(
                    customer=customer, address=address, expected_total=Decimal("250000.00")
                )
            except Exception as exc:  # noqa: BLE001 — recorded, asserted on below
                results[name] = exc
            finally:
                connections.close_all()

        holder = threading.Thread(target=hold_busy_variant)
        holder.start()
        self.assertTrue(holding.wait(timeout=10), "holder never locked the variant")

        waiting = threading.Thread(target=checkout, args=("waiting", self.waiting))
        waiting.start()
        for _ in range(100):
            if self._blocked_backend_count() > 0:
                break
            waiting.join(timeout=0.1)
        else:
            release.set()
            holder.join(timeout=10)
            waiting.join(timeout=10)
            self.fail("the first checkout never blocked on the busy variant")

        passing = threading.Thread(target=checkout, args=("passing", self.passing))
        passing.start()
        passing.join(timeout=10)
        finished_while_waiting = not passing.is_alive()

        release.set()
        holder.join(timeout=10)
        waiting.join(timeout=10)
        passing.join(timeout=10)

        self.assertTrue(finished_while_waiting, "the second checkout queued behind the first one's counter lock")
        self.assertIsInstance(results.get("passing"), Order, repr(results.get("passing")))
        self.assertIsInstance(results.get("waiting"), Order, repr(results.get("waiting")))
        # The one that did not wait took the earlier number.
        self.assertLess(results["passing"].order_number, results["waiting"].order_number)
