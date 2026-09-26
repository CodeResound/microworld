"""Staff delivery-log endpoints and the superadmin test email."""

from __future__ import annotations

from audit.models import AuditEvent
from authenticate.constants import AuthorityType
from django.core import mail
from django.urls import reverse
from django.utils import timezone
from inventory.tests.factories import make_user, token_for
from rest_framework import status
from rest_framework.test import APITestCase

from notifications import handlers, services
from notifications.constants import EmailCategory, EmailStatus
from notifications.models import OutboundEmail

ABSENT = "00000000-0000-4000-8000-000000000000"


def _queue(key: str, to: str = "sita@example.com") -> OutboundEmail:
    return services.queue_email(
        template_key="system_test",
        category=EmailCategory.TRANSACTIONAL,
        to_email=to,
        context={},
        idempotency_key=key,
    )


class _StaffBase(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-mail", AuthorityType.ADMIN)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")


class EmailLogTests(_StaffBase):
    def test_lists_metadata_only_newest_first(self) -> None:
        _queue("a")
        _queue("b", to="ram@example.com")
        response = self.client.get(reverse("v1:notifications:email-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["meta"]["count"], 2)
        row = response.data["data"][0]
        self.assertEqual(row["to_email"], "ram@example.com")
        self.assertNotIn("body_text", row)
        self.assertNotIn("body_html", row)

    def test_filters(self) -> None:
        _queue("a")
        sent = _queue("b", to="ram@example.com")
        OutboundEmail.objects.filter(pk=sent.pk).update(status=EmailStatus.SENT)
        url = reverse("v1:notifications:email-list")
        self.assertEqual(self.client.get(url, {"status": "sent"}).data["meta"]["count"], 1)
        self.assertEqual(self.client.get(url, {"recipient": "sita"}).data["meta"]["count"], 1)
        self.assertEqual(self.client.get(url, {"template": "system_test"}).data["meta"]["count"], 2)

    def test_invalid_filters_are_validation_errors(self) -> None:
        response = self.client.get(reverse("v1:notifications:email-list"), {"status": "lost", "date_from": "x"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(response.data["error"]["details"]), {"status", "date_from"})

    def test_detail_and_404(self) -> None:
        email = _queue("a")
        response = self.client.get(reverse("v1:notifications:email-detail", args=[email.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["delivery_attempts"], [])
        self.assertNotIn("body_text", response.data["data"])
        missing = self.client.get(reverse("v1:notifications:email-detail", args=[ABSENT]))
        self.assertEqual(missing.status_code, status.HTTP_404_NOT_FOUND)

    def test_anonymous_is_401(self) -> None:
        self.client.credentials()
        response = self.client.get(reverse("v1:notifications:email-list"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(response.data["success"])


class RetryTests(_StaffBase):
    def test_requeues_a_failed_transactional_email_and_audits(self) -> None:
        email = _queue("a")
        OutboundEmail.objects.filter(pk=email.pk).update(status=EmailStatus.FAILED, attempts=6)
        response = self.client.post(reverse("v1:notifications:email-retry", args=[email.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual((response.data["data"]["status"], response.data["data"]["attempts"]), ("queued", 0))
        self.assertTrue(AuditEvent.objects.filter(action="email_retried").exists())

    def test_security_or_unfailed_mail_cannot_be_retried(self) -> None:
        handlers.register_security_renderer("test.view", lambda email: None)
        security = services.queue_security_email(purpose="test.view", account_type="customer", account_id="1")
        OutboundEmail.objects.filter(pk=security.pk).update(status=EmailStatus.FAILED)
        queued = _queue("a")
        for email in (security, queued):
            with self.subTest(email=email.template_key):
                response = self.client.post(reverse("v1:notifications:email-retry", args=[email.id]))
                self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
                self.assertEqual(response.data["error"]["code"], "NOTIFICATIONS_EMAIL_NOT_RETRYABLE")


class TestEmailTests(APITestCase):
    def setUp(self) -> None:
        self.root = make_user("root-mail", AuthorityType.SUPERADMIN)
        self.root.email = "owner@example.com"
        self.root.email_verified_at = timezone.now()
        self.root.save(update_fields=["email", "email_verified_at"])
        self.url = reverse("v1:notifications:test-email")

    def test_superadmin_queues_a_test_to_their_own_address(self) -> None:
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.root)}")
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(response.data["data"]["to_email"], "owner@example.com")
        self.assertEqual(len(mail.outbox), 0)  # queued, not sent inline
        self.assertTrue(AuditEvent.objects.filter(action="test_email_queued").exists())

    def test_admin_is_refused_and_missing_address_is_400(self) -> None:
        admin = make_user("adm-test", AuthorityType.ADMIN)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(admin)}")
        self.assertEqual(self.client.post(self.url).status_code, status.HTTP_403_FORBIDDEN)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.root)}")
        for verified_at, email in ((None, "owner@example.com"), (timezone.now(), "")):
            with self.subTest(email=email, verified=verified_at is not None):
                self.root.email, self.root.email_verified_at = email, verified_at
                self.root.save(update_fields=["email", "email_verified_at"])
                response = self.client.post(self.url)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(response.data["error"]["code"], "NOTIFICATIONS_RECIPIENT_MISSING")
