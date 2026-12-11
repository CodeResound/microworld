"""Product announcements and one-click unsubscribe (ROADMAP.md §17, Phase 5)."""

from __future__ import annotations

import json
from io import StringIO
from unittest import mock

from authenticate.constants import AuthorityType
from company.selectors import get_company
from customers.constants import ActivityEventType
from customers.models import ActivityEvent, Customer
from customers.tests.factories import customer_client, make_customer
from django.core import mail
from django.core.management import call_command
from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from inventory.constants import ProductStatus
from inventory.models import Product
from inventory.tests.factories import make_product, make_taxonomy, make_user, token_for
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from notifications import services
from notifications.constants import ANNOUNCEMENT_BACKLOG_CHUNKS, AnnouncementStatus, EmailCategory, EmailStatus
from notifications.models import Announcement, OutboundEmail


def run_worker() -> None:
    call_command("run_email_worker", "--once", stdout=StringIO(), stderr=StringIO())


class _Base(APITestCase):
    def setUp(self) -> None:
        self.staff = make_user("adm-news", AuthorityType.ADMIN)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.staff)}")
        taxonomy = make_taxonomy()
        self.product, _ = make_product(taxonomy, self.staff)
        self.draft, _ = make_product(taxonomy, self.staff, name="Draft", slug="draft", sku="DR-1", publish=False)
        self.fan = make_customer(email="fan@example.com", newsletter_opt_in=True)
        self.fan2 = make_customer(email="fan2@example.com", newsletter_opt_in=True)
        make_customer(email="quiet@example.com", newsletter_opt_in=False)
        make_customer(email="unverified@example.com", verified=False, newsletter_opt_in=True)
        blocked = make_customer(email="blocked@example.com", newsletter_opt_in=True)
        Customer.objects.filter(pk=blocked.pk).update(is_active=False)
        deleted = make_customer(email="gone@example.com", newsletter_opt_in=True)
        Customer.objects.filter(pk=deleted.pk).update(deleted_at=timezone.now())

    def announce(self, **payload):
        body = {"product_ids": [str(self.product.pk)], **payload}
        return self.client.post(reverse("v1:notifications:announcement-list"), body, format="json")


class AnnounceTests(_Base):
    def test_only_verified_opted_in_active_customers_are_mailed(self) -> None:
        response = self.announce(subject="Just in", intro="Fresh <stock> this week")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["data"]["audience_size"], 2)
        self.assertEqual(response.data["data"]["products"][0]["slug"], self.product.slug)
        run_worker()  # expands and sends in one cycle
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["fan2@example.com", "fan@example.com"])
        message = mail.outbox[0]
        self.assertEqual(message.subject, "Just in")
        self.assertIn(f"https://shop.example.test/products/{self.product.slug}", message.body)
        self.assertIn("https://shop.example.test/unsubscribe#token=", message.body)
        self.assertTrue(
            message.extra_headers["List-Unsubscribe"].startswith(
                "<https://api.example.test/api/v1/notifications/unsubscribe/"
            )
        )
        self.assertEqual(message.extra_headers["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")
        self.assertNotIn("Auto-Submitted", message.extra_headers)
        self.assertIn("Fresh &lt;stock&gt;", message.alternatives[0][0])
        detail = self.client.get(reverse("v1:notifications:announcement-detail", args=[response.data["data"]["id"]]))
        self.assertEqual((detail.data["data"]["status"], detail.data["data"]["sent_count"]), ("completed", 2))

    def test_default_subject_and_product_rules(self) -> None:
        self.assertEqual(self.announce().data["data"]["subject"], "New at Microworld")
        refused = self.announce(product_ids=[str(self.product.pk), str(self.draft.pk)])
        self.assertEqual(refused.data["error"]["code"], "NOTIFICATIONS_ANNOUNCEMENT_PRODUCTS_INVALID")
        self.assertEqual(refused.data["error"]["details"], {"product_ids": [str(self.draft.pk)]})
        too_many = self.announce(product_ids=[str(self.product.pk)] * 13)
        self.assertEqual(too_many.data["error"]["code"], "VALIDATION_ERROR")

    def test_the_snapshot_is_inventorys_product_card_payload(self) -> None:
        # The cards come from inventory.services.published_product_cards; they
        # must be exactly what ProductCardSerializer rendered when notifications
        # imported it directly (before 2026-09-27), so stored snapshots and the
        # emails rendered from them do not change.
        from inventory.selectors import get_published_products_by_ids
        from inventory.serializers import ProductCardSerializer

        announcement = services.create_announcement(actor=self.staff, product_ids=[self.product.pk])
        products = get_published_products_by_ids([str(self.product.pk)])
        expected = [dict(card) for card in ProductCardSerializer(products, many=True).data]
        announcement.refresh_from_db()
        self.assertEqual(announcement.products, json.loads(json.dumps(expected, cls=DjangoJSONEncoder)))
        self.assertTrue(announcement.products[0]["primary_image"]["url"])

    def test_the_audience_is_expanded_in_chunks(self) -> None:
        announcement = services.create_announcement(actor=self.staff, product_ids=[self.product.pk])
        services.expand_announcements(chunk=1)
        announcement.refresh_from_db()
        self.assertEqual((announcement.status, announcement.queued_count), (AnnouncementStatus.SENDING, 1))
        services.expand_announcements(chunk=1)
        # Fan-out pauses while ANNOUNCEMENT_BACKLOG_CHUNKS chunks of marketing mail
        # are queued (FanOutPacingTests); send them, as the worker would, to go on.
        for email_id in services.claim_due(100):
            services.deliver(email_id)
        services.expand_announcements(chunk=1)
        announcement.refresh_from_db()
        self.assertEqual((announcement.status, announcement.queued_count), (AnnouncementStatus.COMPLETED, 2))
        self.assertEqual(OutboundEmail.objects.filter(category=EmailCategory.MARKETING).count(), 2)

    def test_cancel_stops_unsent_mail(self) -> None:
        announcement = services.create_announcement(actor=self.staff, product_ids=[self.product.pk])
        services.expand_announcements(chunk=1)
        url = reverse("v1:notifications:announcement-cancel", args=[announcement.pk])
        self.assertEqual(self.client.post(url).data["data"]["status"], "cancelled")
        services.expand_announcements()
        self.assertEqual(OutboundEmail.objects.filter(status=EmailStatus.QUEUED).count(), 0)
        again = self.client.post(url)
        self.assertEqual(again.status_code, status.HTTP_409_CONFLICT)

    def test_a_failed_announcement_email_is_not_resent_after_opt_out_or_cancel(self) -> None:
        announcement = services.create_announcement(actor=self.staff, product_ids=[self.product.pk])
        services.expand_announcements()
        rows = OutboundEmail.objects.filter(category=EmailCategory.MARKETING)
        rows.update(status=EmailStatus.FAILED)
        fan_row = rows.get(account_id=str(self.fan.pk))
        Customer.objects.filter(pk=self.fan.pk).update(newsletter_opt_in=False)
        refused = self.client.post(reverse("v1:notifications:email-retry", args=[fan_row.pk]))
        self.assertEqual(refused.data["error"]["code"], "NOTIFICATIONS_EMAIL_NOT_RETRYABLE")
        fan2_row = rows.get(account_id=str(self.fan2.pk))
        Announcement.objects.filter(pk=announcement.pk).update(status=AnnouncementStatus.CANCELLED)
        refused = self.client.post(reverse("v1:notifications:email-retry", args=[fan2_row.pk]))
        self.assertEqual(refused.data["error"]["code"], "NOTIFICATIONS_EMAIL_NOT_RETRYABLE")
        Announcement.objects.filter(pk=announcement.pk).update(status=AnnouncementStatus.COMPLETED)
        allowed = self.client.post(reverse("v1:notifications:email-retry", args=[fan2_row.pk]))
        self.assertEqual(allowed.status_code, status.HTTP_200_OK)

    def test_an_empty_audience_completes_without_email(self) -> None:
        Customer.objects.update(newsletter_opt_in=False)
        response = self.announce()
        self.assertEqual(response.data["data"]["audience_size"], 0)
        run_worker()
        detail = self.client.get(reverse("v1:notifications:announcement-detail", args=[response.data["data"]["id"]]))
        self.assertEqual((detail.data["data"]["status"], detail.data["data"]["queued_count"]), ("completed", 0))

    def test_list_carries_counts(self) -> None:
        self.announce()
        run_worker()
        row = self.client.get(reverse("v1:notifications:announcement-list")).data["data"][0]
        self.assertEqual((row["sent_count"], row["pending_count"], row["failed_count"]), (2, 0, 0))

    def test_staff_only(self) -> None:
        response = customer_client(self.fan).get(reverse("v1:notifications:announcement-list"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class UnsubscribeTests(_Base):
    def _url(self, customer: Customer) -> str:
        return reverse("v1:notifications:unsubscribe", args=[services.unsubscribe_token(customer.pk)])

    def test_get_describes_and_changes_nothing(self) -> None:
        response = APIClient().get(self._url(self.fan))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.fan.refresh_from_db()
        self.assertTrue(self.fan.newsletter_opt_in)

    def test_one_click_post_unsubscribes_records_provenance_and_cancels_queued_mail(self) -> None:
        services.create_announcement(actor=self.staff, product_ids=[self.product.pk])
        services.expand_announcements()
        response = APIClient().post(
            self._url(self.fan), "List-Unsubscribe=One-Click", content_type="application/x-www-form-urlencoded"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.fan.refresh_from_db()
        self.assertFalse(self.fan.newsletter_opt_in)
        event = (
            ActivityEvent.objects.filter(customer=self.fan, event_type=ActivityEventType.CONSENT_CHANGED)
            .order_by("created_at")
            .last()
        )
        self.assertEqual(event.metadata["via"], "unsubscribe_link")
        self.assertEqual(
            OutboundEmail.objects.get(account_id=str(self.fan.pk), category=EmailCategory.MARKETING).status,
            EmailStatus.CANCELLED,
        )

    def test_same_answer_for_gone_or_already_unsubscribed_but_forgery_refused(self) -> None:
        gone = Customer.objects.get(email="gone@example.com")
        quiet = Customer.objects.get(email="quiet@example.com")
        answers = {str(APIClient().post(self._url(c)).data) for c in (self.fan, gone, quiet)}
        self.assertEqual(len(answers), 1)
        forged = APIClient().post(reverse("v1:notifications:unsubscribe", args=["eyJjIjoiMSJ9:forged"]))
        self.assertEqual(forged.data["error"]["code"], "NOTIFICATIONS_UNSUBSCRIBE_INVALID")

    def test_links_survive_a_secret_key_rotation(self) -> None:
        from django.conf import settings

        url = self._url(self.fan)
        with override_settings(SECRET_KEY="a-brand-new-key-" * 4, SECRET_KEY_FALLBACKS=[settings.SECRET_KEY]):
            self.assertEqual(APIClient().post(url).status_code, status.HTTP_200_OK)

    def test_opting_out_in_the_profile_also_cancels_queued_announcements(self) -> None:
        services.create_announcement(actor=self.staff, product_ids=[self.product.pk])
        services.expand_announcements()
        customer_client(self.fan2).patch(reverse("v1:customers:me"), {"newsletter_opt_in": False}, format="json")
        self.assertEqual(
            OutboundEmail.objects.get(account_id=str(self.fan2.pk), category=EmailCategory.MARKETING).status,
            EmailStatus.CANCELLED,
        )


class ArchivedProductTests(_Base):
    def test_a_product_archived_after_announcing_still_renders_from_the_snapshot(self) -> None:
        announcement = services.create_announcement(actor=self.staff, product_ids=[self.product.pk])
        Product.objects.filter(pk=self.product.pk).update(status=ProductStatus.ARCHIVED)
        services.expand_announcements()
        self.assertEqual(Announcement.objects.get(pk=announcement.pk).products[0]["name"], self.product.name)
        self.assertEqual(OutboundEmail.objects.filter(category=EmailCategory.MARKETING).count(), 2)


class FanOutPacingTests(_Base):
    """N2: fan-out is paced by the marketing backlog and survives one bad address."""

    def _marketing_backlog(self, size: int) -> None:
        for index in range(size):
            services.queue_email(
                template_key="system_test",
                category=EmailCategory.MARKETING,
                to_email=f"backlog{index}@example.com",
                context={},
                idempotency_key=f"backlog-{index}",
            )

    def test_fan_out_pauses_while_the_marketing_backlog_is_full(self) -> None:
        announcement = services.create_announcement(actor=self.staff, product_ids=[self.product.pk])
        self._marketing_backlog(ANNOUNCEMENT_BACKLOG_CHUNKS)  # a full backlog for chunk=1
        self.assertEqual(services.expand_announcements(chunk=1), 0)
        announcement.refresh_from_db()
        self.assertEqual((announcement.status, announcement.cursor), (AnnouncementStatus.QUEUED, ""))
        OutboundEmail.objects.filter(category=EmailCategory.MARKETING).update(status=EmailStatus.SENT)
        self.assertEqual(services.expand_announcements(chunk=1), 1)  # drained: fan-out resumes

    def test_a_malformed_address_skips_that_recipient_only(self) -> None:
        Customer.objects.filter(pk=self.fan.pk).update(email="not an address")
        announcement = services.create_announcement(actor=self.staff, product_ids=[self.product.pk])
        with self.assertLogs("notifications.services", level="WARNING") as logs:
            self.assertEqual(services.expand_announcements(), 1)
        announcement.refresh_from_db()
        self.assertEqual((announcement.status, announcement.queued_count), (AnnouncementStatus.COMPLETED, 1))
        self.assertEqual(list(OutboundEmail.objects.values_list("to_email", flat=True)), ["fan2@example.com"])
        self.assertNotIn("not an address", "\n".join(logs.output))  # the address is never logged

    def test_the_store_profile_is_read_once_per_chunk(self) -> None:
        services.create_announcement(actor=self.staff, product_ids=[self.product.pk])
        with mock.patch("company.selectors.get_company", wraps=get_company) as spy:
            self.assertEqual(services.expand_announcements(), 2)
        self.assertEqual(spy.call_count, 1)


class FanOutQueryCostTests(_Base):
    """The fan-out is set-based (2026-12-11): one read of the keys already
    queued and one insert per chunk, not a savepoint, an existence check and an
    insert per recipient (about six queries each)."""

    def _expand_queries(self) -> int:
        services.create_announcement(actor=self.staff, product_ids=[self.product.pk])
        with CaptureQueriesContext(connection) as captured:
            services.expand_announcements()
        return len(captured)

    def test_a_chunk_costs_the_same_queries_for_any_audience_size(self) -> None:
        small = self._expand_queries()  # the two opted-in customers
        for index in range(8):
            make_customer(email=f"extra{index}@example.com", newsletter_opt_in=True)
        self.assertEqual(self._expand_queries(), small)  # ten recipients
        self.assertEqual(OutboundEmail.objects.filter(category=EmailCategory.MARKETING).count(), 12)

    def test_a_repeated_chunk_queues_nothing_twice(self) -> None:
        announcement = services.create_announcement(actor=self.staff, product_ids=[self.product.pk])
        self.assertEqual(services.expand_announcements(), 2)
        # A crash after the insert but before the cursor saved: the chunk runs again.
        Announcement.objects.filter(pk=announcement.pk).update(status=AnnouncementStatus.QUEUED, cursor="")
        self.assertEqual(services.expand_announcements(), 0)
        announcement.refresh_from_db()
        self.assertEqual((announcement.status, announcement.queued_count), (AnnouncementStatus.COMPLETED, 2))
        self.assertEqual(OutboundEmail.objects.filter(category=EmailCategory.MARKETING).count(), 2)
