"""PostgreSQL-only regression tests for the transaction-sensitive auth paths.

Two of the defects in this app's 2026-08-01 audit were fixed with the fix
unprovable by the suite, because the suite runs on in-memory SQLite and both
failure modes only exist on PostgreSQL:

* ``_emit_to_central_audit`` runs inline inside five ``@transaction.atomic``
  callers and swallows every exception. On PostgreSQL a failed statement aborts
  the *enclosing* transaction, so catching the exception is not enough — the
  caller's COMMIT silently degrades to a ROLLBACK and the endpoint answers 201
  for an account that was never created. The fix is a savepoint. SQLite absorbs
  the failed statement cleanly, so it cannot tell the two apart.
* ``refresh_session`` rotates under ``SELECT ... FOR UPDATE``. On SQLite that
  compiles to nothing, so a two-thread race passes just as happily against the
  unlocked code the lock was added to fix.

These run under ``core.settings.testing_postgres`` (``scripts/ci.sh
test-postgres``) and skip themselves under the default SQLite run rather than
passing vacuously. See ``docs/DEBUG_HISTORY.md`` for both original entries.
"""

from __future__ import annotations

import threading
from unittest import mock, skipUnless

from django.db import DatabaseError, connection, connections, transaction
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from authenticate import services
from authenticate.constants import AuthorityType
from authenticate.exceptions import RefreshTokenReuseError
from authenticate.models import AuthSession, User

STRONG_PW = "Str0ng-Passphrase-17"

requires_postgres = skipUnless(
    connection.vendor == "postgresql",
    "PostgreSQL-only semantics; run with --ds=core.settings.testing_postgres",
)


def make(username: str, authority: str) -> User:
    return services.create_account(
        username=username,
        password=STRONG_PW,
        authority_type=authority,
        provisioned_via="admin_created",
        must_change_password=False,
        display_name="U",
    )


def _failing_record_event(**kwargs: object) -> None:
    """Stand-in for ``audit.services.record_event`` that fails at the database.

    A Python-level ``raise`` would not reproduce the bug: the damage comes from
    a *statement* failing, which is what puts PostgreSQL's transaction into the
    aborted state that only a savepoint rollback clears. Referencing a table
    that does not exist is the cheapest way to fail one statement for real
    without depending on any model's constraints.
    """
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM audit_table_that_does_not_exist")


@requires_postgres
class CentralAuditEmitSavepointTests(TestCase):
    """A failing central-audit emit must not take its caller's write down with it."""

    def setUp(self) -> None:
        self.superadmin = make("root", AuthorityType.SUPERADMIN)
        # The acting authority is superadmin: since the staff tier was removed an
        # admin manages no one, so an admin actor would be refused before the
        # audit-emit path these tests exist to exercise was ever reached.
        self.admin = self.superadmin
        self.staff = make("adminx", AuthorityType.ADMIN)

    def test_a_failed_statement_poisons_an_unsavepointed_transaction(self) -> None:
        """Control: the abort semantics this whole class depends on are live here.

        Without this, every assertion below could pass because the injected
        failure never actually aborted anything. It asserts the *database's*
        behaviour, not the app's: a caught statement error leaves the
        transaction unusable until something rolls back to a savepoint.
        """
        with transaction.atomic():
            try:
                _failing_record_event()
            except DatabaseError:
                pass
            with self.assertRaises(DatabaseError):
                User.objects.count()
            transaction.set_rollback(True)

        # And the savepoint form — what the fix does — leaves it usable.
        with transaction.atomic():
            try:
                with transaction.atomic():
                    _failing_record_event()
            except DatabaseError:
                pass
            self.assertGreater(User.objects.count(), 0)

    def _with_failing_audit(self):
        return mock.patch("audit.services.record_event", _failing_record_event)

    def test_create_managed_account_commits(self) -> None:
        with self._with_failing_audit():
            user, temp_password = services.create_managed_account(
                actor=self.admin,
                username="newadmin",
                authority_type=AuthorityType.ADMIN,
            )

        self.assertIsNotNone(temp_password)
        self.assertTrue(User.objects.filter(username="newadmin").exists())
        self.assertEqual(User.objects.get(pk=user.pk).authority_type, AuthorityType.ADMIN)

    def test_update_managed_account_commits(self) -> None:
        with self._with_failing_audit():
            services.update_managed_account(
                actor=self.admin,
                target=self.staff,
                fields={"display_name": "Renamed"},
            )

        self.staff.refresh_from_db()
        self.assertEqual(self.staff.display_name, "Renamed")

    def test_block_account_commits(self) -> None:
        with self._with_failing_audit():
            services.block_account(actor=self.admin, target=self.staff, reason="probe")

        self.staff.refresh_from_db()
        self.assertFalse(self.staff.is_active)
        self.assertIsNotNone(self.staff.security_state.blocked_at)

    def test_restore_account_commits(self) -> None:
        services.block_account(actor=self.admin, target=self.staff, reason="probe")

        with self._with_failing_audit():
            services.restore_account(actor=self.admin, target=self.staff)

        self.staff.refresh_from_db()
        self.assertTrue(self.staff.is_active)
        self.assertIsNone(self.staff.security_state.blocked_at)

    def test_admin_reset_password_commits(self) -> None:
        old_hash = self.staff.password

        with self._with_failing_audit():
            temp_password = services.admin_reset_password(actor=self.admin, target=self.staff)

        self.assertIsNotNone(temp_password)
        self.staff.refresh_from_db()
        self.assertNotEqual(self.staff.password, old_hash)
        self.assertTrue(self.staff.security_state.must_change_password)

    def test_the_emit_failure_is_swallowed_not_raised(self) -> None:
        """The docstring's promise, asserted directly rather than inferred."""
        with self._with_failing_audit(), self.assertLogs("authenticate", level="WARNING") as logs:
            services.record_auth_event(
                event_type="login_success",
                subject=self.staff,
                subject_username=self.staff.username,
                success=True,
            )

        self.assertTrue(any("central audit" in line for line in logs.output))
        self.assertGreater(User.objects.count(), 0)


@requires_postgres
class ConcurrentRefreshRotationTests(TransactionTestCase):
    """Two refreshes of one token must serialize on the row lock, not collide.

    ``test_session_hardening.RefreshRotationLockTests`` asserts the lock reaches
    the compiled SQL — all it can do on SQLite. This runs the actual race: the
    unlocked code inserted a second replacement session, violating
    ``uniq_active_session_per_device`` and surfacing as a 500 while the caller's
    token had already been rotated away.
    """

    def _blocked_backend_count(self) -> int:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
            )
            return cursor.fetchone()[0]

    def test_second_concurrent_refresh_waits_and_is_refused_as_reuse(self) -> None:
        user = make("racer", AuthorityType.ADMIN)
        _, raw = services.issue_session(user=user, device_id="dev-race")

        holder_has_lock = threading.Event()
        release_holder = threading.Event()
        results: dict[str, object] = {}
        real_rotate = services._rotate_locked_session

        def paused_rotate(session, **kwargs):
            """Hold the row lock open so the second refresh is forced to queue."""
            holder_has_lock.set()
            release_holder.wait(timeout=10)
            return real_rotate(session, **kwargs)

        def first_refresh() -> None:
            try:
                with mock.patch.object(services, "_rotate_locked_session", paused_rotate):
                    results["first"] = services.refresh_session(raw_token=raw)
            except Exception as exc:  # noqa: BLE001 — recorded, asserted on below
                results["first"] = exc
            finally:
                connections.close_all()

        def second_refresh() -> None:
            try:
                results["second"] = services.refresh_session(raw_token=raw)
            except Exception as exc:  # noqa: BLE001 — recorded, asserted on below
                results["second"] = exc
            finally:
                connections.close_all()

        first = threading.Thread(target=first_refresh)
        first.start()
        self.assertTrue(holder_has_lock.wait(timeout=10), "first refresh never reached the rotation")

        second = threading.Thread(target=second_refresh)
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
            self.fail("second refresh never blocked on the row lock")

        release_holder.set()
        first.join(timeout=10)
        second.join(timeout=10)

        self.assertIsInstance(results.get("first"), dict, f"first refresh failed: {results.get('first')!r}")
        self.assertIsInstance(
            results.get("second"),
            RefreshTokenReuseError,
            f"expected the queued refresh to be refused as reuse, got {results.get('second')!r}",
        )
        # Reuse kills the family, so nothing survives active — but exactly one
        # replacement row must ever have been inserted. The unlocked code
        # inserted a second one, which is what tripped the unique constraint.
        self.assertEqual(AuthSession.objects.filter(user=user).count(), 2)
        self.assertEqual(AuthSession.objects.filter(user=user, is_active=True).count(), 0)


@requires_postgres
class ConcurrentOneTimeCredentialTests(TransactionTestCase):
    """An emailed link or a backup code presented twice at once works exactly once.

    Both are consumed by ``UPDATE ... WHERE used_at IS NULL``; the reset link is
    also read under ``SELECT ... FOR UPDATE``. On SQLite neither is observable.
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
                outcomes.append(type(exc).__name__)
            finally:
                connections.close_all()

        threads = [threading.Thread(target=run) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)
        return sorted(outcomes)

    def test_a_reset_link_confirmed_twice_at_once_succeeds_once(self) -> None:
        from django.utils import timezone
        from django_otp.plugins.otp_totp.models import TOTPDevice

        from authenticate.constants import PASSWORD_RESET_TTL, TokenPurpose

        user = make("racer", AuthorityType.ADMIN)
        User.objects.filter(pk=user.pk).update(email="racer@example.com", email_verified_at=timezone.now())
        user.refresh_from_db()
        TOTPDevice.objects.create(user=user, name="default", confirmed=True)
        raw = services.mint_email_token(
            user=user, purpose=TokenPurpose.PASSWORD_RESET, target_email=user.email, ttl=PASSWORD_RESET_TTL
        )
        outcomes = self._race(
            lambda: services.confirm_password_reset(raw_token=raw, new_password="Race-Winner-Phrase-58")
        )
        self.assertEqual(outcomes, ["TokenInvalidError", "ok"])

    def test_a_backup_code_spent_twice_at_once_succeeds_once(self) -> None:
        user = make("spender", AuthorityType.ADMIN)
        code = services.issue_backup_codes(user)[0]
        results: list[bool] = []
        outcomes = self._race(lambda: results.append(services.use_backup_code(user, code)))
        self.assertEqual(outcomes, ["ok", "ok"])
        self.assertEqual(sorted(results), [False, True])


class _HeldLockRace:
    """Run ``holder`` until it reaches a pause point, then ``contender``, then release.

    ``pause_in(module, name)`` wraps one function so the holder thread stops
    inside it (while whatever lock it has taken is still held); every other
    thread calls straight through. ``run`` asserts the contender actually
    parks on a lock (polling ``pg_stat_activity``, never a sleep) before the
    holder is released, so a pass cannot come from a lucky interleaving.
    """

    def __init__(self, test: TransactionTestCase, module: object, name: str) -> None:
        self.test = test
        self.module = module
        self.name = name
        self.holder_paused = threading.Event()
        self.release = threading.Event()
        self.results: dict[str, object] = {}

    def _blocked_backend_count(self) -> int:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
            )
            return cursor.fetchone()[0]

    def run(self, holder, contender) -> dict[str, object]:
        real = getattr(self.module, self.name)

        def paused(*args, **kwargs):
            if threading.current_thread().name == "holder":
                self.holder_paused.set()
                self.release.wait(timeout=10)
            return real(*args, **kwargs)

        def call(key: str, action) -> None:
            try:
                self.results[key] = action()
            except Exception as exc:  # noqa: BLE001 — recorded, asserted on by the caller
                self.results[key] = exc
            finally:
                connections.close_all()

        with mock.patch.object(self.module, self.name, paused):
            first = threading.Thread(target=call, args=("holder", holder), name="holder")
            first.start()
            self.test.assertTrue(self.holder_paused.wait(timeout=10), "holder never reached the pause point")
            second = threading.Thread(target=call, args=("contender", contender), name="contender")
            second.start()
            for _ in range(100):
                if self._blocked_backend_count() > 0:
                    break
                second.join(timeout=0.1)
            else:
                self.release.set()
                first.join(timeout=10)
                second.join(timeout=10)
                self.test.fail(f"contender never blocked on the lock: {self.results!r}")
            self.release.set()
            first.join(timeout=10)
            second.join(timeout=10)
        return self.results


@requires_postgres
class ConcurrentSecondFactorLockTests(TransactionTestCase):
    """The second-factor limit holds against parallel requests (2026-09-27).

    ``mfa_locked_until`` was read before any lock was taken, and only the
    failure counter was locked. Requests arriving together all read "unlocked"
    and all got a guess — so the limit of five was really five per wave of
    parallel requests, and backup codes have no other limit.
    """

    def test_a_request_queued_behind_the_locking_failure_is_refused_even_with_a_right_code(self) -> None:
        from authenticate.exceptions import MfaLockedError
        from authenticate.models import UserSecurityState

        user = make("guesser", AuthorityType.ADMIN)
        codes = services.issue_backup_codes(user)
        # One wrong code away from the lock.
        UserSecurityState.objects.filter(user=user).update(mfa_failures=4, mfa_failures_since=timezone.now())

        race = _HeldLockRace(self, services, "use_backup_code")
        results = race.run(
            holder=lambda: services.check_second_factor(user, backup_code="aaaaa-aaaaa", allow_backup=True),
            contender=lambda: services.check_second_factor(user, backup_code=codes[0], allow_backup=True),
        )

        self.assertIsInstance(results["holder"], services.MfaInvalidError, results)
        self.assertIsInstance(results["contender"], MfaLockedError, results)
        self.assertEqual(services.backup_codes_remaining(user), 10)  # the right code was never tried


@requires_postgres
class ConcurrentLoginSessionTests(TransactionTestCase):
    """``issue_session`` serializes per user on the security-state row (2026-09-27).

    It locked only the user's *existing* session rows, which is nothing to lock
    on a first login, so two logins at once both passed the device count and
    both inserted — past ``AUTH_MAX_ACTIVE_DEVICES``, or, from one device, into
    ``uniq_active_session_per_device`` as an ``IntegrityError`` (a 500).
    """

    def test_two_new_devices_at_once_cannot_exceed_the_device_limit(self) -> None:
        from django.test import override_settings

        from authenticate.exceptions import DeviceLimitError

        user = make("twodevices", AuthorityType.ADMIN)
        with override_settings(AUTH_MAX_ACTIVE_DEVICES=1):
            race = _HeldLockRace(self, services, "generate_refresh_token")
            results = race.run(
                holder=lambda: services.issue_session(user=user, device_id="dev-a"),
                contender=lambda: services.issue_session(user=user, device_id="dev-b"),
            )
        self.assertIsInstance(results["holder"], tuple, results)
        self.assertIsInstance(results["contender"], DeviceLimitError, results)
        self.assertEqual(AuthSession.objects.filter(user=user, is_active=True).count(), 1)

    def test_two_first_logins_from_one_device_do_not_collide(self) -> None:
        user = make("onedevice", AuthorityType.ADMIN)
        race = _HeldLockRace(self, services, "generate_refresh_token")
        results = race.run(
            holder=lambda: services.issue_session(user=user, device_id="dev-a"),
            contender=lambda: services.issue_session(user=user, device_id="dev-a"),
        )
        self.assertIsInstance(results["holder"], tuple, results)
        self.assertIsInstance(results["contender"], tuple, results)  # was IntegrityError
        self.assertEqual(AuthSession.objects.filter(user=user, is_active=True).count(), 1)
        survivor = AuthSession.objects.get(user=user, is_active=True)
        self.assertEqual(survivor.pk, results["contender"][0].pk)


@requires_postgres
class EmailLookupIndexTests(TestCase):
    """The staff email lookups can be served by ``uniq_user_email_ci`` (2026-09-27).

    The index is on ``LOWER(email) WHERE NOT (email = '')``; a lookup on
    ``email = %s`` cannot use it. Sequential scans are switched off for the
    ``EXPLAIN`` so the planner shows whether the index is usable at all, which
    a small test table would otherwise hide.
    """

    def _plan_for(self, action) -> str:
        from django.test.utils import CaptureQueriesContext

        with CaptureQueriesContext(connection) as captured:
            action()
        # The first query is the email lookup (the reset identifier lookup
        # falls back to a username query when no email matches).
        query = captured.captured_queries[0]
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SET LOCAL enable_seqscan = off")
            cursor.execute("EXPLAIN " + query["sql"])
            return "\n".join(row[0] for row in cursor.fetchall())

    def test_email_in_use_uses_the_index(self) -> None:
        from authenticate.selectors import email_in_use

        make("holder", AuthorityType.ADMIN)
        self.assertIn("uniq_user_email_ci", self._plan_for(lambda: email_in_use("someone@example.com")))

    def test_the_reset_identifier_lookup_repeats_the_index_expression(self) -> None:
        # Not an EXPLAIN: with the join to the security state and no table
        # statistics, the planner's pick between this index and the primary key
        # is a tie that differed between runs. What decides whether the index is
        # usable is the query repeating its expression and predicate, which
        # test_email_in_use_uses_the_index proves on the same helper.
        from django.test.utils import CaptureQueriesContext

        from authenticate.selectors import get_user_by_login_identifier

        make("holder", AuthorityType.ADMIN)
        with CaptureQueriesContext(connection) as captured:
            get_user_by_login_identifier("someone@example.com")
        sql = captured.captured_queries[0]["sql"]
        self.assertIn('LOWER("authenticate_user"."email")', sql)
        self.assertIn('NOT ("authenticate_user"."email" = \'\')', sql)
        self.assertNotIn(" OR ", sql)
        self.assertNotIn("ORDER BY", sql)
