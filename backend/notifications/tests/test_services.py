"""Queueing, rendering and the delivery worker (ROADMAP.md §17, Phase 1)."""

from __future__ import annotations

from datetime import timedelta
from io import StringIO
from unittest import mock

from company.services import get_or_create_company
from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from notifications import handlers, services
from notifications.constants import SECURITY_CAP_PER_HOUR, EmailCategory, EmailStatus, RecoveryStatus
from notifications.exceptions import DeliveryError, UndeliverableAddressError
from notifications.handlers import RenderedEmail
from notifications.models import DeliveryAttempt, OutboundEmail

PURPOSE = "test.security"


def _queue(key: str = "k1", to: str = "sita@example.com") -> OutboundEmail | None:
    return services.queue_email(
        template_key="system_test",
        category=EmailCategory.TRANSACTIONAL,
        to_email=to,
        context={},
        idempotency_key=key,
        account_type="customer",
        account_id="42",
    )


def _deliver_all() -> None:
    for email_id in services.claim_due(100):
        services.deliver(email_id)


class QueueTests(TestCase):
    def test_renders_with_the_store_name_and_is_idempotent(self) -> None:
        company = get_or_create_company()
        company.name = "Micro & World"
        company.save()
        email = _queue()
        self.assertEqual(email.subject, "Test email from Micro & World")
        self.assertIn("Micro & World", email.body_text)  # text is not HTML-escaped
        self.assertIn("Micro &amp; World", email.body_html)  # HTML is
        self.assertIsNone(_queue())
        self.assertEqual(OutboundEmail.objects.count(), 1)

    def test_refuses_security_category_and_bad_addresses(self) -> None:
        with self.assertRaises(ValueError):
            services.queue_email(
                template_key="system_test",
                category=EmailCategory.SECURITY,
                to_email="a@example.com",
                context={},
                idempotency_key="x",
            )
        with self.assertRaises(ValueError):
            _queue(to="not an address\nBcc: evil@example.com")

    def test_a_refused_address_is_not_repeated_in_the_error(self) -> None:
        # The message reaches logs and tracebacks; the address is personal data.
        with self.assertRaises(UndeliverableAddressError) as caught:
            _queue(to="sita.sharma@@example.com")
        self.assertNotIn("sita.sharma", str(caught.exception))
        self.assertNotIn("sita.sharma", repr(caught.exception.args))

    def test_security_rows_store_no_body_and_need_a_renderer(self) -> None:
        with self.assertRaises(ValueError):
            services.queue_security_email(purpose="unregistered", account_type="customer", account_id="1")
        handlers.register_security_renderer(PURPOSE, lambda email: None)
        email = services.queue_security_email(purpose=PURPOSE, account_type="customer", account_id="1")
        self.assertEqual((email.subject, email.body_text, email.body_html, email.to_email), ("", "", "", ""))
        self.assertIsNotNone(email.expires_at)

    def test_cancel_queued_for_account(self) -> None:
        _queue("a")
        _queue("b", to="other@example.com")
        self.assertEqual(services.cancel_queued_for_account(account_type="customer", account_id="42"), 2)
        self.assertEqual(OutboundEmail.objects.filter(status=EmailStatus.CANCELLED).count(), 2)


class DeliveryTests(TestCase):
    def test_sends_and_records_the_attempt(self) -> None:
        email = _queue()
        _deliver_all()
        email.refresh_from_db()
        self.assertEqual(email.status, EmailStatus.SENT)
        self.assertIsNotNone(email.sent_at)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].extra_headers["Auto-Submitted"], "auto-generated")
        self.assertEqual(email.delivery_attempts.get().outcome, "sent")

    def test_retryable_failure_backs_off_then_fails_after_six_tries(self) -> None:
        email = _queue()
        with mock.patch(
            "notifications.services.smtp.send", side_effect=DeliveryError("SMTPServerDisconnected", retryable=True)
        ):
            for attempt in range(1, 7):
                OutboundEmail.objects.filter(pk=email.pk).update(next_attempt_at=timezone.now())
                _deliver_all()
                email.refresh_from_db()
                expected = EmailStatus.QUEUED if attempt < 6 else EmailStatus.FAILED
                self.assertEqual(email.status, expected, attempt)
        self.assertEqual(email.attempts, 6)
        self.assertEqual(DeliveryAttempt.objects.filter(email=email).count(), 6)

    def test_first_retry_waits_a_minute(self) -> None:
        email = _queue()
        with mock.patch("notifications.services.smtp.send", side_effect=DeliveryError("timeout", retryable=True)):
            _deliver_all()
        email.refresh_from_db()
        self.assertGreater(email.next_attempt_at, timezone.now() + timedelta(seconds=50))
        self.assertEqual(services.claim_due(10), [])  # not due yet

    def test_permanent_failure_is_final(self) -> None:
        email = _queue()
        with mock.patch(
            "notifications.services.smtp.send", side_effect=DeliveryError("SMTPRecipientsRefused", retryable=False)
        ):
            _deliver_all()
        email.refresh_from_db()
        self.assertEqual((email.status, email.last_error), (EmailStatus.FAILED, "SMTPRecipientsRefused"))

    def test_stuck_rows_are_requeued(self) -> None:
        email = _queue()
        OutboundEmail.objects.filter(pk=email.pk).update(
            status=EmailStatus.SENDING, claimed_at=timezone.now() - timedelta(minutes=11)
        )
        self.assertEqual(services.requeue_stuck(), 1)
        email.refresh_from_db()
        self.assertEqual(email.status, EmailStatus.QUEUED)

    def test_worker_command_once(self) -> None:
        _queue()
        call_command("run_email_worker", "--once", stdout=StringIO(), stderr=StringIO())
        self.assertEqual(len(mail.outbox), 1)


@override_settings(EMAIL_DELIVERY_ENABLED=False)
class DeliveryOffTests(TestCase):
    """No EMAIL_HOST in staging or production: mail is kept, never sent (owner decision 2026-12-09)."""

    def test_nothing_is_claimed_and_the_message_stays_queued(self) -> None:
        email = _queue()
        self.assertEqual(services.claim_due(10), [])
        email.refresh_from_db()
        self.assertEqual((email.status, email.attempts), (EmailStatus.QUEUED, 0))

    def test_worker_sends_nothing_and_says_why(self) -> None:
        email = _queue()
        with self.assertLogs("notifications.management.commands.run_email_worker", level="WARNING") as logs:
            call_command("run_email_worker", "--once", stdout=StringIO(), stderr=StringIO())
        self.assertIn("Email delivery is off", logs.output[0])
        self.assertEqual(len(mail.outbox), 0)
        email.refresh_from_db()
        self.assertEqual(email.status, EmailStatus.QUEUED)
        self.assertFalse(DeliveryAttempt.objects.exists())

    def test_turning_delivery_on_sends_what_waited(self) -> None:
        email = _queue()
        self.assertEqual(services.claim_due(10), [])
        with self.settings(EMAIL_DELIVERY_ENABLED=True):
            _deliver_all()
        email.refresh_from_db()
        self.assertEqual(email.status, EmailStatus.SENT)


class SecurityDeliveryTests(TestCase):
    def setUp(self) -> None:
        self.calls: list[str] = []

        def renderer(email: OutboundEmail) -> RenderedEmail | None:
            self.calls.append(str(email.id))
            if email.context.get("skip"):
                return None
            return RenderedEmail("owner@example.com", "Your code", "Code: 123456", "<p>Code: 123456</p>")

        handlers.register_security_renderer(PURPOSE, renderer)

    def _security(self, **context) -> OutboundEmail:
        return services.queue_security_email(purpose=PURPOSE, account_type="customer", account_id="7", context=context)

    def test_the_secret_is_minted_at_send_time_and_never_stored(self) -> None:
        email = self._security()
        self.assertEqual(self.calls, [])  # nothing minted at queue time
        _deliver_all()
        email.refresh_from_db()
        self.assertEqual(self.calls, [str(email.id)])
        self.assertEqual((email.status, email.to_email), (EmailStatus.SENT, "owner@example.com"))
        self.assertEqual((email.subject, email.body_text, email.body_html), ("", "", ""))
        self.assertIn("123456", mail.outbox[0].body)

    def test_renderer_can_skip(self) -> None:
        email = self._security(skip=True)
        _deliver_all()
        email.refresh_from_db()
        self.assertEqual(email.status, EmailStatus.CANCELLED)
        self.assertEqual(len(mail.outbox), 0)

    def test_expired_security_mail_is_cancelled_not_sent_late(self) -> None:
        email = self._security()
        OutboundEmail.objects.filter(pk=email.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        _deliver_all()
        email.refresh_from_db()
        self.assertEqual(email.status, EmailStatus.CANCELLED)
        self.assertEqual(self.calls, [])

    def test_security_failures_are_not_retried(self) -> None:
        email = self._security()
        with mock.patch("notifications.services.smtp.send", side_effect=DeliveryError("timeout", retryable=True)):
            _deliver_all()
        email.refresh_from_db()
        self.assertEqual(email.status, EmailStatus.FAILED)

    def test_deleted_addresses_are_never_mailed(self) -> None:
        handlers.register_security_renderer(
            "test.deleted", lambda email: RenderedEmail("deleted-7@invalid", "x", "x", "")
        )
        email = services.queue_security_email(purpose="test.deleted", account_type="customer", account_id="7")
        _deliver_all()
        email.refresh_from_db()
        self.assertEqual(email.status, EmailStatus.CANCELLED)
        self.assertEqual(len(mail.outbox), 0)

    def test_per_recipient_cap_stops_mail_bombing(self) -> None:
        for _ in range(SECURITY_CAP_PER_HOUR + 2):
            self._security()
        _deliver_all()
        self.assertEqual(len(mail.outbox), SECURITY_CAP_PER_HOUR)
        self.assertEqual(OutboundEmail.objects.filter(status=EmailStatus.CANCELLED).count(), 2)


class RecoveryRequestTests(TestCase):
    def test_worker_resolves_then_forgets_the_identifier(self) -> None:
        seen: list[str] = []
        handlers.register_recovery_resolver("test.reset", lambda request: seen.append(request.identifier))
        request = services.record_recovery_request(
            kind="test.reset", identifier="  Sita@Example.com ", ip_address="10.0.0.1"
        )
        self.assertEqual(request.identifier, "sita@example.com")
        call_command("run_email_worker", "--once", stdout=StringIO(), stderr=StringIO())
        request.refresh_from_db()
        self.assertEqual(seen, ["sita@example.com"])
        self.assertEqual((request.status, request.identifier), (RecoveryStatus.RESOLVED, ""))
        self.assertEqual(request.identifier_hmac, services.identifier_hmac("sita@example.com"))

    def test_unknown_kind_resolves_quietly(self) -> None:
        services.record_recovery_request(kind="nobody.handles.this", identifier="x", ip_address=None)
        self.assertEqual(services.resolve_recovery_requests(), 1)


class PruneTests(TestCase):
    def test_prunes_old_finished_mail_only(self) -> None:
        old = _queue("old")
        fresh_queued = _queue("fresh")
        OutboundEmail.objects.filter(pk=old.pk).update(
            status=EmailStatus.SENT, created_at=timezone.now() - timedelta(days=400)
        )
        OutboundEmail.objects.filter(pk=fresh_queued.pk).update(created_at=timezone.now() - timedelta(days=400))
        call_command("prune_email_log", stdout=StringIO())
        self.assertEqual(list(OutboundEmail.objects.values_list("idempotency_key", flat=True)), ["fresh"])


class ClaimPriorityTests(TestCase):
    """N1: security and transactional mail must not queue behind a marketing backlog."""

    def test_security_then_transactional_are_claimed_before_an_older_marketing_backlog(self) -> None:
        handlers.register_security_renderer(PURPOSE, lambda email: None)
        earlier = timezone.now() - timedelta(minutes=5)
        for index in range(3):
            row = services.queue_email(
                template_key="system_test",
                category=EmailCategory.MARKETING,
                to_email=f"fan{index}@example.com",
                context={},
                idempotency_key=f"m{index}",
            )
            OutboundEmail.objects.filter(pk=row.pk).update(next_attempt_at=earlier)
        transactional = _queue("t1")
        security = services.queue_security_email(purpose=PURPOSE, account_type="customer", account_id="1")
        self.assertEqual(services.claim_due(2), [security.pk, transactional.pk])


class CancelledDuringSendTests(TestCase):
    """N3: a row cancelled while its SMTP send was in flight must stay cancelled."""

    def _claimed(self) -> OutboundEmail:
        email = _queue()
        self.assertEqual(services.claim_due(10), [email.pk])
        return email

    @staticmethod
    def _cancel_then(error: DeliveryError | None):
        def send(message: RenderedEmail, headers: dict[str, str]) -> None:
            services.cancel_queued_for_account(account_type="customer", account_id="42")
            if error is not None:
                raise error

        return send

    def test_a_retryable_failure_does_not_requeue_a_row_cancelled_mid_send(self) -> None:
        email = self._claimed()
        failure = DeliveryError("timeout", retryable=True)
        with mock.patch("notifications.services.smtp.send", side_effect=self._cancel_then(failure)):
            self.assertEqual(services.deliver(email.pk), EmailStatus.CANCELLED)
        email.refresh_from_db()
        self.assertEqual(email.status, EmailStatus.CANCELLED)
        OutboundEmail.objects.filter(pk=email.pk).update(next_attempt_at=timezone.now() - timedelta(hours=1))
        self.assertEqual(services.claim_due(10), [])  # never resent
        self.assertEqual(email.delivery_attempts.get().outcome, "retry")  # the try itself is still logged

    def test_a_send_that_raced_a_cancel_is_logged_but_the_row_stays_cancelled(self) -> None:
        email = self._claimed()
        with mock.patch("notifications.services.smtp.send", side_effect=self._cancel_then(None)):
            self.assertEqual(services.deliver(email.pk), EmailStatus.CANCELLED)
        email.refresh_from_db()
        self.assertEqual((email.status, email.sent_at), (EmailStatus.CANCELLED, None))
        self.assertEqual(email.delivery_attempts.get().outcome, "sent")


class ReclaimedDuringSendTests(TestCase):
    """A slow send whose row was requeued and re-claimed must not overwrite the new claim.

    Worker A claims a row and its SMTP send stalls past ``STUCK_AFTER``;
    ``requeue_stuck`` hands the row back and worker B claims it (a new
    ``claimed_at``). When A's send finally returns, the row is still ``sending``,
    so a status-only guard let A record its outcome over B's claim.
    """

    def _reclaim_then(self, error: DeliveryError | None):
        def send(message: RenderedEmail, headers: dict[str, str]) -> None:
            later = timezone.now() + services.STUCK_AFTER + timedelta(minutes=1)
            with mock.patch("notifications.services.timezone.now", return_value=later):
                self.assertEqual(services.requeue_stuck(), 1)
                OutboundEmail.objects.filter(pk=self.email.pk).update(next_attempt_at=later)
                self.assertEqual(services.claim_due(10), [self.email.pk])  # worker B
            self.b_claimed_at = OutboundEmail.objects.get(pk=self.email.pk).claimed_at
            if error is not None:
                raise error

        return send

    def setUp(self) -> None:
        self.email = _queue()
        self.assertEqual(services.claim_due(10), [self.email.pk])  # worker A

    def _assert_b_still_holds_the_row(self) -> None:
        self.email.refresh_from_db()
        self.assertEqual((self.email.status, self.email.claimed_at), (EmailStatus.SENDING, self.b_claimed_at))
        self.assertIsNone(self.email.sent_at)

    def test_a_late_success_does_not_mark_the_other_workers_row_sent(self) -> None:
        with mock.patch("notifications.services.smtp.send", side_effect=self._reclaim_then(None)):
            services.deliver(self.email.pk)
        self._assert_b_still_holds_the_row()
        self.assertEqual(self.email.delivery_attempts.get().outcome, "sent")  # A's try is still logged

    def test_a_late_failure_does_not_requeue_the_other_workers_row(self) -> None:
        failure = DeliveryError("timeout", retryable=True)
        with mock.patch("notifications.services.smtp.send", side_effect=self._reclaim_then(failure)):
            services.deliver(self.email.pk)
        self._assert_b_still_holds_the_row()


class WorkerLoopTests(TestCase):
    """N4: one failing step must not stop delivery; a stop hands claimed rows back."""

    LOGGER = "notifications.management.commands.run_email_worker"

    def test_a_failing_step_is_logged_and_mail_still_goes_out(self) -> None:
        _queue()
        with (
            mock.patch("notifications.services.resolve_recovery_requests", side_effect=RuntimeError("boom")),
            mock.patch("notifications.services.expand_announcements", side_effect=RuntimeError("boom")),
            self.assertLogs(self.LOGGER, level="ERROR") as logs,
        ):
            call_command("run_email_worker", "--once", stdout=StringIO(), stderr=StringIO())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(len(logs.records), 2)
        self.assertTrue(all(record.exc_info for record in logs.records))  # tracebacks are kept

    def test_rows_claimed_but_not_sent_are_released_when_stopping(self) -> None:
        from notifications.management.commands import run_email_worker

        for index in range(3):
            _queue(f"k{index}", to=f"p{index}@example.com")
        command = run_email_worker.Command()
        real_deliver = services.deliver

        def deliver_then_stop(email_id: object) -> str:
            result = real_deliver(email_id)
            command._stop()  # as if SIGTERM arrived during this send
            return result

        with mock.patch("notifications.services.deliver", side_effect=deliver_then_stop):
            call_command(command, "--once", stdout=StringIO(), stderr=StringIO())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(OutboundEmail.objects.filter(status=EmailStatus.SENDING).count(), 0)
        self.assertEqual(OutboundEmail.objects.filter(status=EmailStatus.QUEUED, claimed_at=None).count(), 2)

    def test_releasing_claims_never_resurrects_a_cancelled_row(self) -> None:
        kept = _queue("a")
        cancelled = _queue("b", to="other@example.com")
        ids = services.claim_due(10)
        OutboundEmail.objects.filter(pk=cancelled.pk).update(status=EmailStatus.CANCELLED)
        self.assertEqual(services.release_claims(ids), 1)
        kept.refresh_from_db()
        cancelled.refresh_from_db()
        self.assertEqual((kept.status, kept.claimed_at), (EmailStatus.QUEUED, None))
        self.assertEqual(cancelled.status, EmailStatus.CANCELLED)
