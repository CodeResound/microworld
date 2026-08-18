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
