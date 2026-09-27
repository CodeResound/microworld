"""The newsletter audience registry (``handlers.register_newsletter_audience``).

Notifications reads who gets an announcement, and turns the newsletter off on a
one-click unsubscribe, only through the provider the owning app registers — it
never imports customers. These tests swap in a fake provider to prove that, and
remove it to prove a missing provider fails loudly instead of sending to nobody.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from unittest import mock

from authenticate.constants import AuthorityType
from django.core.exceptions import ImproperlyConfigured
from django.test import TestCase
from inventory.tests.factories import make_product, make_taxonomy, make_user

from notifications import handlers, services
from notifications.constants import AnnouncementStatus, EmailCategory
from notifications.models import Announcement, OutboundEmail


@dataclass
class _Recipient:
    pk: Any
    email: str


@dataclass
class _FakeAudience:
    members: list[_Recipient]
    unsubscribed: list[tuple[Any, str | None]] = field(default_factory=list)

    def is_recipient(self, account_id: Any) -> bool:
        return any(str(member.pk) == str(account_id) for member in self.members)

    def count(self) -> int:
        return len(self.members)

    def recipients(self, *, after_pk: Any, limit: int) -> list[_Recipient]:
        after = -1 if after_pk is None else int(after_pk)
        return [member for member in self.members if member.pk > after][:limit]

    def unsubscribe(self, *, account_id: Any, ip_address: str | None) -> bool:
        self.unsubscribed.append((account_id, ip_address))
        return True


class NewsletterAudienceRegistryTests(TestCase):
    def setUp(self) -> None:
        self.staff = make_user("adm-audience", AuthorityType.ADMIN)
        self.product, _ = make_product(make_taxonomy(), self.staff)

    def test_the_installed_customers_app_registers_the_audience(self) -> None:
        audience = handlers.get_newsletter_audience()
        for method in ("is_recipient", "count", "recipients", "unsubscribe"):
            self.assertTrue(callable(getattr(audience, method)), method)

    def test_announcements_and_unsubscribe_go_through_the_registered_audience(self) -> None:
        fake = _FakeAudience(members=[_Recipient(1, "one@example.com"), _Recipient(2, "two@example.com")])
        with mock.patch.object(handlers, "_newsletter_audience", fake):
            announcement = services.create_announcement(actor=self.staff, product_ids=[self.product.pk])
            self.assertEqual(announcement.audience_size, 2)
            self.assertEqual(services.expand_announcements(chunk=5), 2)
            services.unsubscribe(token=services.unsubscribe_token(2), ip_address="203.0.113.9")

        rows = OutboundEmail.objects.filter(category=EmailCategory.MARKETING).order_by("account_id")
        self.assertEqual(
            [(row.account_id, row.to_email) for row in rows], [("1", "one@example.com"), ("2", "two@example.com")]
        )
        announcement.refresh_from_db()
        self.assertEqual((announcement.status, announcement.cursor), (AnnouncementStatus.COMPLETED, "2"))
        self.assertEqual(fake.unsubscribed, [("2", "203.0.113.9")])

    def test_a_missing_audience_fails_loudly(self) -> None:
        announcement = Announcement.objects.create(subject="s", products=[], audience_size=0)
        with mock.patch.object(handlers, "_newsletter_audience", None):
            with self.assertRaisesMessage(ImproperlyConfigured, "No newsletter audience is registered"):
                handlers.get_newsletter_audience()
            with self.assertRaises(ImproperlyConfigured):
                services.create_announcement(actor=self.staff, product_ids=[self.product.pk])
            with self.assertRaises(ImproperlyConfigured):
                services.expand_announcements()
            with self.assertRaises(ImproperlyConfigured):
                services.unsubscribe(token=services.unsubscribe_token(1), ip_address=None)

        # Nothing was recorded as sent to an empty audience.
        self.assertEqual(Announcement.objects.count(), 1)
        announcement.refresh_from_db()
        self.assertEqual((announcement.status, announcement.queued_count), (AnnouncementStatus.QUEUED, 0))

    def test_a_forged_unsubscribe_token_is_refused_before_the_audience_is_asked(self) -> None:
        from notifications.exceptions import NotificationsError

        fake = _FakeAudience(members=[])
        with mock.patch.object(handlers, "_newsletter_audience", fake):
            with self.assertRaises(NotificationsError):
                services.unsubscribe(token="eyJjIjoiMSJ9:forged", ip_address=None)
        self.assertEqual(fake.unsubscribed, [])
