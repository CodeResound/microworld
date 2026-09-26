"""Queueing, rendering and the delivery worker (ROADMAP.md §17, Phase 1)."""

from __future__ import annotations

from datetime import timedelta
from io import StringIO
from unittest import mock

from company.services import get_or_create_company
from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from notifications import handlers, services
from notifications.constants import SECURITY_CAP_PER_HOUR, EmailCategory, EmailStatus, RecoveryStatus
from notifications.exceptions import DeliveryError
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
