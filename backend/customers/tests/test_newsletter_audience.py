"""The newsletter audience this app registers with notifications (``email_handlers``).

Notifications reads the announcement audience and unsubscribes only through
this provider; it must answer exactly what the customers selectors and the
consent service answer.
"""

from __future__ import annotations

from django.test import TestCase
from django.utils import timezone
from notifications.handlers import get_newsletter_audience

from customers.constants import ActivityEventType
from customers.email_handlers import CustomerNewsletterAudience
from customers.models import ActivityEvent, Customer
from customers.selectors import get_newsletter_recipients
from customers.tests.factories import make_customer


class CustomerNewsletterAudienceTests(TestCase):
    def setUp(self) -> None:
        self.fan = make_customer(email="fan@example.com", newsletter_opt_in=True)
        self.fan2 = make_customer(email="fan2@example.com", newsletter_opt_in=True)
        self.quiet = make_customer(email="quiet@example.com", newsletter_opt_in=False)
        make_customer(email="unverified@example.com", verified=False, newsletter_opt_in=True)
        gone = make_customer(email="gone@example.com", newsletter_opt_in=True)
        Customer.objects.filter(pk=gone.pk).update(deleted_at=timezone.now())

    def test_it_is_the_registered_audience(self) -> None:
        self.assertIsInstance(get_newsletter_audience(), CustomerNewsletterAudience)

    def test_it_answers_what_the_selectors_answer(self) -> None:
        audience = get_newsletter_audience()
        self.assertEqual(audience.count(), 2)
        self.assertTrue(audience.is_recipient(self.fan.pk))
        self.assertFalse(audience.is_recipient(self.quiet.pk))
        first = audience.recipients(after_pk=None, limit=1)
        self.assertEqual(first, get_newsletter_recipients(after_pk=None, limit=1))
        rest = audience.recipients(after_pk=first[-1].pk, limit=10)
        self.assertEqual({c.email for c in first + rest}, {"fan@example.com", "fan2@example.com"})

    def test_unsubscribe_records_the_consent_change(self) -> None:
        audience = get_newsletter_audience()
        self.assertTrue(audience.unsubscribe(account_id=str(self.fan.pk), ip_address="203.0.113.9"))
        self.fan.refresh_from_db()
        self.assertFalse(self.fan.newsletter_opt_in)
        event = (
            ActivityEvent.objects.filter(customer=self.fan, event_type=ActivityEventType.CONSENT_CHANGED)
            .order_by("created_at")
            .last()
        )
        self.assertEqual(event.metadata["via"], "unsubscribe_link")
        self.assertFalse(audience.unsubscribe(account_id=str(self.quiet.pk), ip_address=None))
