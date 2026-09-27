"""PostgreSQL-only regression test for the customer lockout counter.

``login_customer`` counted failed attempts with ``customer.failed_login_count
+= 1`` — a read-modify-write in Python. Every concurrent attempt loaded the same
starting value and wrote back the same +1, so N parallel wrong-password guesses
advanced the counter by one. The limiter that exists to stop credential
stuffing was defeated by the one thing a credential stuffer always does: send
the guesses in parallel. Fixed 2026-08-18 with a database-side ``F()``
increment.

Run under ``core.settings.testing_postgres`` (``scripts/ci.sh test-postgres``).
Threads need real, separate connections, which in-memory SQLite does not give
them; the test skips there rather than passing vacuously.
``test_auth.LoginTests.test_lockout_after_five_failures`` covers the sequential
behaviour on every backend.

See ``docs/DEBUG_HISTORY.md`` (2026-08-18).
"""

from __future__ import annotations

import functools
import threading
from unittest import mock, skipUnless

from django.contrib.auth.hashers import check_password as real_check_password
from django.db import connection, connections
from django.test import TransactionTestCase

from customers import services
from customers.exceptions import AuthError
from customers.models import Customer
from customers.tests.factories import make_customer

requires_postgres = skipUnless(
    connection.vendor == "postgresql",
    "PostgreSQL-only semantics; run with --ds=core.settings.testing_postgres",
)

PARALLEL_ATTEMPTS = 4  # below LOCKOUT_FAILURE_LIMIT (5), so no lockout intervenes


@requires_postgres
class ConcurrentLockoutCounterTests(TransactionTestCase):
    """N parallel wrong-password attempts must advance the counter by N."""

    def setUp(self) -> None:
        self.customer = make_customer(email="racer@example.com")

    def test_parallel_failures_each_count(self) -> None:
        # Every thread must have loaded its own copy of the customer row before
        # any of them writes. A barrier inside the password check guarantees
        # that interleaving deterministically: under the old read-modify-write
        # all four then held count=0 and all four wrote 1. A sleep here would
        # only make the race likely, not certain.
        barrier = threading.Barrier(PARALLEL_ATTEMPTS, timeout=10)

        def synchronized_check_password(raw: str, encoded: str) -> bool:
            result = real_check_password(raw, encoded)
            if not result:
                barrier.wait()
            return result

        errors: list[Exception] = []

        def attempt() -> None:
            try:
                services.login_customer(
                    email="racer@example.com",
                    password="wrong-passphrase",
                    device_id="dev-race",
                )
            except AuthError as exc:
                errors.append(exc)
            finally:
                connections.close_all()

        # Patch once, from the main thread. ``mock.patch`` rebinds a module
        # global; entering and exiting it concurrently in N threads makes the
        # restore race, and a thread can put the mock back as the "original" —
        # which leaked the barrier into the next test.
        with mock.patch.object(services, "check_password", synchronized_check_password):
            threads = [threading.Thread(target=attempt) for _ in range(PARALLEL_ATTEMPTS)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=15)

        self.assertEqual(len(errors), PARALLEL_ATTEMPTS, "every attempt should have been refused")
        self.customer.refresh_from_db()
        self.assertEqual(
            self.customer.failed_login_count,
            PARALLEL_ATTEMPTS,
            "parallel failures were collapsed into fewer increments — the limiter is bypassable",
        )
        self.assertIsNone(self.customer.lockout_until)

    def test_parallel_failures_still_engage_the_lockout(self) -> None:
        """Past the limit, the account locks — the counter is not merely counting."""
        Customer.objects.filter(pk=self.customer.pk).update(failed_login_count=4)

        with self.assertRaises(AuthError):
            services.login_customer(
                email="racer@example.com",
                password="wrong-passphrase",
                device_id="dev-race",
            )

        self.customer.refresh_from_db()
        self.assertIsNotNone(self.customer.lockout_until)
        self.assertEqual(self.customer.failed_login_count, 0)


@requires_postgres
class ConcurrentOneTimeSecretTests(TransactionTestCase):
    """A login code or a reset link presented twice at once works exactly once (ROADMAP.md §17).

    Both are read under ``SELECT ... FOR UPDATE`` and consumed conditionally; on
    SQLite neither is observable.
    """

    def _race(self, action) -> list[str]:
        outcomes: list[str] = []
        barrier = threading.Barrier(2)

        def run() -> None:
            try:
                barrier.wait(timeout=10)
                action()
                outcomes.append("ok")
            except Exception as exc:  # noqa: BLE001 — the losing side's error is the point
                outcomes.append(getattr(exc, "code", type(exc).__name__))
            finally:
                connections.close_all()

        threads = [threading.Thread(target=run) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)
        return sorted(outcomes)

    def test_a_login_code_confirmed_twice_at_once_opens_one_session(self) -> None:
        from customers.constants import ChallengePurpose
        from customers.models import CustomerSession

        customer = make_customer(email="racer2@example.com")
        challenge = services.open_challenge(customer=customer, purpose=ChallengePurpose.LOGIN, device_id="phone")
        code = services.mint_challenge_code(challenge)
        outcomes = self._race(
            lambda: services.verify_login_code(challenge_id=challenge.pk, code=code, device_id="phone")
        )
        self.assertEqual(outcomes, ["CUSTOMERS_CHALLENGE_INVALID", "ok"])
        self.assertEqual(CustomerSession.objects.filter(customer=customer, is_active=True).count(), 1)

    def test_a_reset_link_confirmed_twice_at_once_succeeds_once(self) -> None:
        from customers.constants import PASSWORD_RESET_TTL, TokenPurpose

        customer = make_customer(email="racer3@example.com")
        raw = services.mint_email_token(
            customer=customer, purpose=TokenPurpose.PASSWORD_RESET, target_email=customer.email, ttl=PASSWORD_RESET_TTL
        )
        outcomes = self._race(
            lambda: services.confirm_password_reset(raw_token=raw, new_password="Race-Winner-Phrase-58")
        )
        self.assertEqual(outcomes, ["CUSTOMERS_TOKEN_INVALID", "ok"])


@requires_postgres
class ConcurrentRatingCopyTests(TransactionTestCase):
    """Two moderations of one product committing together must both count
    (ROADMAP.md §18 Phase 2). ``refresh_product_rating`` locks the product row
    before it reads the summary, so the second waits and then sees the first's
    commit. Without the lock each reads only its own review and the last write
    leaves the count at 1.
    """

    def test_parallel_moderations_both_reach_the_copy(self) -> None:
        from authenticate.constants import AuthorityType
        from inventory.models import Product
        from inventory.services import refresh_product_rating as real_refresh
        from inventory.tests.factories import make_product, make_taxonomy
        from inventory.tests.factories import make_user as make_staff_user

        staff = make_staff_user("adm-rating-race", AuthorityType.ADMIN)
        product, _ = make_product(make_taxonomy(), staff)
        reviews = [
            services.submit_review(
                customer=make_customer(f"rater{index}@example.com", f"Rater {index}"),
                product=product,
                rating=4,
                body="Good",
            )
            for index in range(2)
        ]
        # Both reviews are saved (uncommitted) before either reads the summary.
        barrier = threading.Barrier(2, timeout=10)

        def synchronized_refresh(**kwargs: object) -> None:
            barrier.wait()
            real_refresh(**kwargs)

        errors: list[BaseException] = []

        def moderate(review: object) -> None:
            try:
                services.moderate_review(actor=staff, review=review, approve=True)
            except BaseException as exc:  # surfaced below, not swallowed
                errors.append(exc)
            finally:
                connections.close_all()

        with mock.patch.object(services, "refresh_product_rating", synchronized_refresh):
            threads = [threading.Thread(target=moderate, args=(review,)) for review in reviews]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=15)

        self.assertEqual(errors, [])
        product = Product.objects.get(pk=product.pk)
        self.assertEqual(product.rating_count, 2, "a concurrent moderation was lost from the copy")


@requires_postgres
class ConcurrentDuplicateInsertTests(TransactionTestCase):
    """Two identical wishlist saves or reviews at once: one succeeds, one is the
    duplicate error — never a 500 (2026-09-27).

    Both requests are held until each has passed the duplicate pre-check, so
    both reach the insert; the second waits on the unique index until the first
    commits, then fails. Before the fix that ``IntegrityError`` escaped as a
    500, and on PostgreSQL it also aborted the transaction it ran in.
    ``test_account_sessions_reviews.DuplicateInsertRaceTests`` simulates the
    same collision on every backend.
    """

    def _race(self, action) -> list[str]:
        from django.db.models import QuerySet

        real_exists = QuerySet.exists
        barrier = threading.Barrier(2, timeout=10)

        def exists_then_wait(queryset: QuerySet) -> bool:
            result = real_exists(queryset)
            barrier.wait()
            return result

        outcomes: list[str] = []

        def run() -> None:
            try:
                action()
                outcomes.append("ok")
            except Exception as exc:  # noqa: BLE001 — the losing side's error is the point
                outcomes.append(getattr(exc, "code", type(exc).__name__))
            finally:
                connections.close_all()

        with mock.patch.object(QuerySet, "exists", exists_then_wait):
            threads = [threading.Thread(target=run) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=20)
        return sorted(outcomes)

    def _product(self):
        from authenticate.constants import AuthorityType
        from inventory.tests.factories import make_product, make_taxonomy
        from inventory.tests.factories import make_user as make_staff_user

        staff = make_staff_user("adm-dup-race", AuthorityType.ADMIN)
        product, _ = make_product(make_taxonomy(), staff)
        return product

    def test_the_same_wishlist_save_twice_at_once(self) -> None:
        from customers.models import WishlistItem

        customer = make_customer(email="wish-racer@example.com")
        product = self._product()
        outcomes = self._race(lambda: services.add_to_wishlist(customer=customer, product=product))
        self.assertEqual(outcomes, ["CUSTOMERS_WISHLIST_DUPLICATE", "ok"])
        self.assertEqual(WishlistItem.objects.filter(customer=customer).count(), 1)

    def test_the_same_review_twice_at_once(self) -> None:
        from customers.models import Review

        customer = make_customer(email="review-racer@example.com")
        product = self._product()
        outcomes = self._race(
            lambda: services.submit_review(customer=customer, product=product, rating=5, body="Great")
        )
        self.assertEqual(outcomes, ["CUSTOMERS_REVIEW_DUPLICATE", "ok"])
        self.assertEqual(Review.objects.filter(customer=customer).count(), 1)


class _OnceThenWait:
    """Wrap a ``QuerySet`` method so each thread's first call waits for the other
    thread's first call — both have then read before either writes. A thread held
    elsewhere (behind a row lock) never arrives: the wait times out, the barrier
    breaks, and both carry on. That is the fixed code's serialization showing,
    not a failure."""

    def __init__(self, real, timeout: float = 3) -> None:
        self.real = real
        self.barrier = threading.Barrier(2, timeout=timeout)
        self.local = threading.local()

    def __get__(self, queryset, owner=None):
        # Patched onto ``QuerySet`` as a class attribute, an instance only binds
        # to the queryset it is looked up on if it is a descriptor like a function.
        if queryset is None:
            return self
        return functools.partial(self, queryset)

    def __call__(self, queryset, *args, **kwargs):
        result = self.real(queryset, *args, **kwargs)
        if not getattr(self.local, "waited", False):
            self.local.waited = True
            try:
                self.barrier.wait()
            except threading.BrokenBarrierError:
                pass
        return result


def _run_pair(action) -> list[str]:
    outcomes: list[str] = []

    def run() -> None:
        try:
            action()
            outcomes.append("ok")
        except Exception as exc:  # noqa: BLE001 — the losing side's error is the point
            outcomes.append(getattr(exc, "code", type(exc).__name__))
        finally:
            connections.close_all()

    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return sorted(outcomes)


@requires_postgres
class ConcurrentAddressTests(TransactionTestCase):
    """Two address writes for one customer at once (2026-09-27 audit).

    Before the customer row lock both requests could read "no addresses yet"
    and both claim the defaults — the second insert then broke the
    one-default constraint (a 500) — or both pass the 10-address limit.
    """

    _ADDRESS = {"label": "H", "recipient_name": "S", "phone": "1", "street": "s", "city": "c", "district": "d"}

    def _race(self, customer: Customer) -> list[str]:
        from django.db.models import QuerySet

        with mock.patch.object(QuerySet, "count", _OnceThenWait(QuerySet.count)):
            return _run_pair(lambda: services.create_address(customer=customer, **self._ADDRESS))

    def test_two_first_addresses_at_once(self) -> None:
        from customers.models import Address

        customer = make_customer(email="address-racer@example.com")
        self.assertEqual(self._race(customer), ["ok", "ok"])
        self.assertEqual(Address.objects.filter(customer=customer, is_default_shipping=True).count(), 1)
        self.assertEqual(Address.objects.filter(customer=customer, is_default_billing=True).count(), 1)

    def test_two_addresses_at_the_limit(self) -> None:
        from customers.constants import MAX_ADDRESSES_PER_CUSTOMER
        from customers.models import Address

        customer = make_customer(email="limit-racer@example.com")
        for _ in range(MAX_ADDRESSES_PER_CUSTOMER - 1):
            services.create_address(customer=customer, **self._ADDRESS)
        self.assertEqual(self._race(customer), ["CUSTOMERS_ADDRESS_LIMIT_REACHED", "ok"])
        self.assertEqual(Address.objects.filter(customer=customer).count(), MAX_ADDRESSES_PER_CUSTOMER)


@requires_postgres
class ConcurrentSameDeviceSessionTests(TransactionTestCase):
    """Two sign-ins on one device at once (2026-09-27 audit): both miss the other's
    new session and the second insert hits the per-device constraint. It is now
    retried as a replacement instead of escaping as a 500."""

    def test_the_later_session_replaces_the_earlier(self) -> None:
        from django.db.models import QuerySet

        from customers.models import CustomerSession

        customer = make_customer(email="device-racer@example.com")
        with mock.patch.object(QuerySet, "first", _OnceThenWait(QuerySet.first)):
            outcomes = _run_pair(lambda: services.issue_customer_session(customer=customer, device_id="phone"))
        self.assertEqual(outcomes, ["ok", "ok"])
        self.assertEqual(CustomerSession.objects.filter(customer=customer, is_active=True).count(), 1)


@requires_postgres
class DeletionVersusCheckoutTests(TransactionTestCase):
    """An order placed while a deletion is being confirmed must block it (2026-09-27 audit).

    The "checkout" here takes ``lock_customer_for_update`` — the lock orders'
    checkout is to take — writes its obligation and commits a moment later.
    The deletion's guards now run after it has the same lock, so they see the
    committed obligation; before, they ran first, saw nothing, and the account
    was anonymized under an open order.
    """

    def test_an_obligation_committed_under_the_lock_blocks_the_deletion(self) -> None:
        import time

        from django.db import transaction

        from customers.constants import ChallengePurpose
        from customers.exceptions import DeletionBlockedError
        from customers.models import Address
        from customers.selectors import lock_customer_for_update

        customer = make_customer(email="delete-racer@example.com")
        challenge = services.open_challenge(customer=customer, purpose=ChallengePurpose.DELETE_ACCOUNT)
        code = services.mint_challenge_code(challenge)
        locked = threading.Event()
        outcome: list[str] = []

        def guard(target: Customer) -> list[str]:
            # Stands in for orders' guard: reads committed rows.
            return ["MW-2026-000001"] if Address.objects.filter(customer=target, label="ORDER").exists() else []

        def checkout() -> None:
            try:
                with transaction.atomic():
                    lock_customer_for_update(customer.pk)
                    locked.set()
                    time.sleep(1.5)  # the deletion arrives meanwhile and waits
                    Address.objects.create(
                        customer=customer,
                        label="ORDER",
                        recipient_name="S",
                        phone="1",
                        street="s",
                        city="c",
                        district="d",
                    )
            finally:
                connections.close_all()

        def delete() -> None:
            locked.wait(timeout=10)
            try:
                services.confirm_account_deletion(customer=customer, challenge_id=challenge.pk, code=code)
                outcome.append("deleted")
            except DeletionBlockedError:
                outcome.append("blocked")
            finally:
                connections.close_all()

        with mock.patch.object(services, "_DELETION_GUARDS", [guard]):
            threads = [threading.Thread(target=checkout), threading.Thread(target=delete)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=30)
        self.assertEqual(outcome, ["blocked"])
        self.assertIsNone(Customer.objects.get(pk=customer.pk).deleted_at)
