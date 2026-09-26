"""PostgreSQL-only: two workers claiming at once never take the same message.

The worker claims due rows with SELECT … FOR UPDATE SKIP LOCKED. SQLite has no
row locks, so this runs only under core.settings.testing_postgres, like the
other test_transaction_safety.py files.
"""

from __future__ import annotations

import threading
from unittest import skipUnless

from django.db import connection, connections
from django.test import TransactionTestCase

from notifications import services
from notifications.constants import EmailCategory

requires_postgres = skipUnless(
    connection.vendor == "postgresql",
    "PostgreSQL-only semantics; run with --ds=core.settings.testing_postgres",
)


@requires_postgres
class ConcurrentClaimTests(TransactionTestCase):
    def test_two_workers_claim_disjoint_rows(self) -> None:
        for index in range(40):
            services.queue_email(
                template_key="system_test",
                category=EmailCategory.TRANSACTIONAL,
                to_email=f"person{index}@example.com",
                context={},
                idempotency_key=f"race-{index}",
            )
        claimed: dict[str, list] = {}
        barrier = threading.Barrier(2)

        def worker(name: str) -> None:
            try:
                barrier.wait(timeout=10)
                claimed[name] = services.claim_due(30)
            finally:
                connections.close_all()

        threads = [threading.Thread(target=worker, args=(name,)) for name in ("a", "b")]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)
        self.assertEqual(set(claimed["a"]) & set(claimed["b"]), set())
        self.assertEqual(len(claimed["a"]) + len(claimed["b"]), 40)
