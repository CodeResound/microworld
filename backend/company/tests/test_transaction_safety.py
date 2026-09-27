"""PostgreSQL-only regression tests for the company singleton under concurrency.

Until 2026-09-27 the one-row rule lived only in ``services.get_or_create_company``:
two concurrent first reads could each find no row and each insert one. And two
concurrent ``PUT`` of the business hours both deleted the old rows and inserted
seven new ones, so the second hit the unique weekday constraint (a 500).

Row locks and unique-index waits are what these exercise, and SQLite has
neither (``select_for_update()`` compiles to nothing there), so they run under
``core.settings.testing_postgres`` (``scripts/ci.sh test-postgres``) and skip
themselves on SQLite. See ``docs/DEBUG_HISTORY.md`` (2026-09-27).
"""

from __future__ import annotations

import threading
from datetime import time
from unittest import mock, skipUnless

from authenticate.constants import AuthorityType
from django.db import connection, connections
from django.test import TransactionTestCase
from inventory.tests.factories import make_user

from company import services
from company.models import BusinessHour, Company

requires_postgres = skipUnless(
    connection.vendor == "postgresql",
    "PostgreSQL-only semantics; run with --ds=core.settings.testing_postgres",
)


def _week(opens: time) -> list[dict]:
    return [{"weekday": day, "opens_at": opens, "closes_at": time(19, 0), "is_closed": False} for day in range(7)]


@requires_postgres
class ConcurrentSingletonTests(TransactionTestCase):
    def _blocked_backend_count(self) -> int:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
            )
            return cursor.fetchone()[0]

    def test_two_first_reads_create_one_row(self) -> None:
        barrier = threading.Barrier(2, timeout=10)
        real_get_company = services.selectors.get_company
        results: list[object] = []

        def synchronized_get_company() -> object:
            found = real_get_company()
            barrier.wait()  # both callers have seen "no row" before either inserts
            return found

        def first_read() -> None:
            try:
                results.append(services.get_or_create_company())
            except Exception as exc:  # noqa: BLE001 — asserted below
                results.append(exc)
            finally:
                connections.close_all()

        # Patched from the main thread (see orders' test_transaction_safety for why).
        with mock.patch.object(services.selectors, "get_company", synchronized_get_company):
            threads = [threading.Thread(target=first_read) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=15)

        self.assertEqual(len(results), 2)
        for result in results:
            self.assertIsInstance(result, Company, repr(result))
        self.assertEqual(Company.objects.count(), 1)
        self.assertEqual({result.pk for result in results}, {Company.objects.get().pk})

    def test_two_concurrent_hours_replacements_both_succeed(self) -> None:
        admin = make_user("adminhours", AuthorityType.ADMIN)
        services.get_or_create_company()
        first_inserted = threading.Event()
        release_first = threading.Event()
        results: dict[str, object] = {}
        real_audit = services._audit
        calls = {"n": 0}

        def paused_audit(*args: object, **kwargs: object) -> None:
            """Hold the first replacement open after its new rows are inserted."""
            calls["n"] += 1
            if calls["n"] == 1:
                first_inserted.set()
                release_first.wait(timeout=10)
            real_audit(*args, **kwargs)

        def replace(label: str, opens: time) -> None:
            try:
                results[label] = services.set_business_hours(actor=admin, rows=_week(opens))
            except Exception as exc:  # noqa: BLE001 — asserted below
                results[label] = exc
            finally:
                connections.close_all()

        patcher = mock.patch.object(services, "_audit", paused_audit)
        patcher.start()
        self.addCleanup(patcher.stop)

        first = threading.Thread(target=replace, args=("first", time(9, 0)))
        first.start()
        self.assertTrue(first_inserted.wait(timeout=10), "the first replacement never inserted its rows")
        second = threading.Thread(target=replace, args=("second", time(10, 0)))
        second.start()
        for _ in range(100):
            if self._blocked_backend_count() > 0:
                break
            second.join(timeout=0.1)
        else:
            release_first.set()
            first.join(timeout=10)
            second.join(timeout=10)
            self.fail("the second replacement never waited on the first")

        release_first.set()
        first.join(timeout=15)
        second.join(timeout=15)

        self.assertIsInstance(results.get("first"), list, repr(results.get("first")))
        self.assertIsInstance(results.get("second"), list, repr(results.get("second")))
        self.assertEqual(BusinessHour.objects.count(), 7)
        self.assertEqual(set(BusinessHour.objects.values_list("opens_at", flat=True)), {time(10, 0)})
