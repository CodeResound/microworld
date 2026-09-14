"""`sync_policy_registry` must be idempotent.

The registry's changelog is its audit spine (§35 items 11–12): every row is
supposed to mean "a declaration actually changed". A registry service function
that rewrites a row it has already reconciled turns that spine into noise — and
because sync runs on every deploy, the noise never stops.

This is not hypothetical. `register_category()` re-pointed the `application`
back-reference of any category declared by more than one app, so every sync
rewrote `storefront` and `customer_shopping` and appended five changelog rows,
forever, with no registry change at all (`docs/DEBUG_HISTORY.md`, 2026-08-18).
The same shape had been observed once before on `register_model()` in another
codebase and written off as un-isolated.

The check is deliberately end-to-end — it syncs the **real** registries from
INSTALLED_APPS rather than a fixture — because the bug only appears when two
different declarers claim one globally-keyed row, which is exactly what a
hand-built fixture tends not to reproduce.
"""

from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from core.policy_engine.models import PolicyChangeLog


class SyncPolicyRegistryIdempotencyTest(TestCase):
    def test_second_sync_of_an_unchanged_registry_writes_nothing(self):
        call_command("sync_policy_registry", stdout=StringIO(), stderr=StringIO())
        settled = set(PolicyChangeLog.objects.values_list("pk", flat=True))

        call_command("sync_policy_registry", stdout=StringIO(), stderr=StringIO())
        written_by_second_sync = PolicyChangeLog.objects.exclude(pk__in=settled)

        if written_by_second_sync.exists():
            culprits = "\n".join(
                f"    {row.change_type} {row.object_type} '{row.object_key}' — {row.summary}"
                for row in written_by_second_sync.order_by("object_type", "object_key")[:20]
            )
            self.fail(
                f"Re-syncing an unchanged registry wrote {written_by_second_sync.count()} changelog "
                f"row(s), so sync is not idempotent:\n{culprits}\n\n"
                "A register_* service function is rewriting a row it has already reconciled. The "
                "usual cause is a globally-keyed row carrying an owner/parent back-reference that "
                "more than one declarer claims — last-writer-wins can never converge there. See "
                "core/policy_engine/docs/DEBUG_HISTORY.md (2026-08-18)."
            )

    def test_registry_still_converges_after_repeated_syncs(self):
        """Guards the weaker failure where syncs alternate instead of settling."""
        for _ in range(3):
            call_command("sync_policy_registry", stdout=StringIO(), stderr=StringIO())
        settled = PolicyChangeLog.objects.count()

        call_command("sync_policy_registry", stdout=StringIO(), stderr=StringIO())

        self.assertEqual(
            PolicyChangeLog.objects.count(),
            settled,
            "the changelog is still growing after four syncs — reconciliation oscillates",
        )
