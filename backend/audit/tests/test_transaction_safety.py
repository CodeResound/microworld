"""PostgreSQL-only: the database itself refuses UPDATE and DELETE on the audit log.

``AuditEvent.save()``/``delete()`` and the QuerySet guard stop the ORM, but raw
SQL and ``_base_manager`` (a plain ``Manager``) go around them. Migration
``audit.0003_append_only_trigger`` installs a row-level trigger that refuses
both. It is a no-op on SQLite, so this runs only under
core.settings.testing_postgres, like the other test_transaction_safety.py files.
TRUNCATE is deliberately not blocked: the test runner flushes tables with it.
"""

from __future__ import annotations

from unittest import skipUnless

from django.db import DatabaseError, connection, transaction
from django.test import TestCase

from audit import services as audit_services
from audit.models import AuditEvent

requires_postgres = skipUnless(
    connection.vendor == "postgresql",
    "PostgreSQL-only semantics; run with --ds=core.settings.testing_postgres",
)


@requires_postgres
class AppendOnlyTriggerTests(TestCase):
    def setUp(self) -> None:
        self.event = audit_services.record_event(app_label="audit", action="trigger_test", summary="original")

    def test_raw_update_is_refused(self) -> None:
        with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("UPDATE audit_auditevent SET summary = 'rewritten' WHERE id = %s", [self.event.pk])
        self.assertEqual(AuditEvent.objects.get(pk=self.event.pk).summary, "original")

    def test_raw_delete_is_refused(self) -> None:
        with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("DELETE FROM audit_auditevent WHERE id = %s", [self.event.pk])
        self.assertTrue(AuditEvent.objects.filter(pk=self.event.pk).exists())

    def test_the_base_manager_cannot_update_or_delete(self) -> None:
        with self.assertRaises(DatabaseError), transaction.atomic():
            AuditEvent._base_manager.filter(pk=self.event.pk).update(summary="rewritten")
        with self.assertRaises(DatabaseError), transaction.atomic():
            AuditEvent._base_manager.filter(pk=self.event.pk).delete()
        self.assertEqual(AuditEvent.objects.get(pk=self.event.pk).summary, "original")

    def test_inserts_still_work(self) -> None:
        audit_services.record_event(app_label="audit", action="trigger_test_2")
        self.assertEqual(AuditEvent.objects.filter(action__startswith="trigger_test").count(), 2)
