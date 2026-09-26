"""Order lifecycle email, the billing address and "my orders" date filters (ROADMAP.md §17, Phase 4)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest import mock

from core.nepal.calendar import nepal_today
from customers.models import Customer
from customers.services import create_address
from customers.tests.factories import make_customer
from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from notifications.models import OutboundEmail
from rest_framework import status

from orders import mail as order_mail
from orders.constants import ErrorCode, LogActorType, OrderChannel, OrderStatus
from orders.models import Order
from orders.services import place_order_for_customer, record_payment, transition_order
from orders.tests.test_orders import OrdersBase


def run_worker() -> None:
    call_command("run_email_worker", "--once", stdout=StringIO(), stderr=StringIO())


def order_mail_events() -> list[str]:
    """The event part of each queued order email's idempotency key, oldest first."""
    keys = (
        OutboundEmail.objects.filter(entity_type="order")
        .order_by("created_at")
        .values_list("idempotency_key", flat=True)
    )
    return [key.split(":")[2] for key in keys]


class LifecycleMailTests(OrdersBase):
    def _place(self) -> Order:
        self._fill_cart(quantity=1)
        return Order.objects.get(pk=self._checkout().data["data"]["id"])

    def _staff(self, order: Order, to_status: str) -> Order:
        return transition_order(
            order=order, to_status=to_status, actor_type=LogActorType.STAFF, actor_label="staff", actor=self.staff
        )

    def test_placement_mail_shows_the_order_with_both_calendars(self) -> None:
        order = self._place()
        run_worker()
        message = mail.outbox[-1]
        self.assertEqual(message.to, [self.customer.email])
        self.assertEqual(message.subject, f"We received your order — order {order.order_number}")
        self.assertIn(order.order_number, message.body)
        self.assertIn(" BS)", message.body)
        self.assertIn(f"Rs. {order.grand_total}", message.body)
        self.assertIn(f"/account/orders/{order.id}", message.body)

    def test_each_customer_facing_step_mails_once_and_processing_does_not(self) -> None:
        order = self._place()
        for step in ("confirmed", "processing", "shipped", "delivered"):
            order = self._staff(order, step)
        self.assertEqual(order_mail_events(), ["placed", "confirmed", "shipped", "delivered"])

    def test_return_approved_and_declined(self) -> None:
        order = self._place()
        for step in ("confirmed", "processing", "shipped", "delivered"):
            order = self._staff(order, step)
        order = transition_order(
            order=order, to_status="return_requested", actor_type=LogActorType.CUSTOMER, actor_label="c"
        )
        order = self._staff(order, "delivered")  # declined
        order = transition_order(
            order=order, to_status="return_requested", actor_type=LogActorType.CUSTOMER, actor_label="c"
        )
        self._staff(order, "returned")
        self.assertEqual(
            order_mail_events()[-4:], ["return_requested", "return_rejected", "return_requested", "return_approved"]
        )

    def test_customer_cancel_mails_with_the_reason(self) -> None:
        order = self._place()
        self.client_c.post(
            reverse("v1:orders:my-order-cancel", args=[order.id]), {"reason": "Found it cheaper"}, format="json"
        )
        run_worker()
        self.assertIn("Found it cheaper", mail.outbox[-1].body)
        self.assertEqual(order_mail_events()[-1], "cancelled")

    def test_payment_receipt_and_refund(self) -> None:
        order = self._place()
        record_payment(actor=self.staff, order=order, amount=Decimal("1000.00"), method="cash", reference="R-1")
        record_payment(actor=self.staff, order=order, amount=Decimal("-200.00"), method="cash")
        self.assertEqual(order_mail_events()[-2:], ["payment_received", "refund_issued"])
        run_worker()
        receipt = next(m for m in mail.outbox if m.subject.startswith("Payment received"))
        self.assertIn("Rs. 1000.00", receipt.body)
        self.assertIn("Cash", receipt.body)
        self.assertIn("R-1", receipt.body)

    def test_a_rolled_back_change_sends_nothing(self) -> None:
        order = self._place()
        before = OutboundEmail.objects.count()
        with mock.patch("orders.services.restore_stock", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                self._staff(order, "cancelled")
        self.assertEqual(OutboundEmail.objects.count(), before)
        self.assertEqual(Order.objects.get(pk=order.pk).status, OrderStatus.PENDING)

    def test_the_same_event_never_mails_twice(self) -> None:
        order = self._place()
        order_mail.order_placed(order)
        self.assertEqual(order_mail_events().count("placed"), 1)

    def test_no_mail_to_unverified_deleted_or_walk_in(self) -> None:
        unverified = make_customer(email="unverified@example.com", verified=False)
        place_order_for_customer(
            actor=self.staff,
            customer=unverified,
            items=[(self.variant, 1)],
            shipping_address={
                "label": "H",
                "recipient_name": "U",
                "phone": "1",
                "street": "s",
                "city": "c",
                "district": "d",
            },
            channel=OrderChannel.PHONE,
        )
        place_order_for_customer(
            actor=self.staff,
            customer=None,
            items=[(self.variant, 1)],
            shipping_address={
                "label": "Counter",
                "recipient_name": "Walk-in",
                "phone": "",
                "street": "",
                "city": "",
                "district": "",
            },
            channel=OrderChannel.WALK_IN,
        )
        order = self._place()
        Customer.objects.filter(pk=self.customer.pk).update(deleted_at=timezone.now())
        order.refresh_from_db()
        self._staff(order, "confirmed")
        self.assertEqual(order_mail_events(), ["placed"])  # only the verified checkout before deletion

    def test_suppressed_block_queues_nothing(self) -> None:
        with order_mail.suppressed():
            self._place()
        self.assertEqual(order_mail_events(), [])

    def test_customer_name_is_escaped_and_cut_short(self) -> None:
        Customer.objects.filter(pk=self.customer.pk).update(name="<b>" + "x" * 60)
        self._place()
        run_worker()
        html = mail.outbox[-1].alternatives[0][0]
        self.assertIn("&lt;b&gt;", html)
        self.assertNotIn("x" * 45, html)


class BillingAndFilterTests(OrdersBase):
    def setUp(self) -> None:
        super().setUp()
        self.office = create_address(
            customer=self.customer,
            label="Office",
            recipient_name="Sita Sharma",
            phone="9800000001",
            street="Durbarmarg",
            city="Kathmandu",
            district="Kathmandu",
        )

    def test_billing_address_is_snapshotted_or_null_when_same(self) -> None:
        self._fill_cart(quantity=1)
        response = self._checkout(billing_address=str(self.office.id))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["data"]["billing_address"]["label"], "Office")
        self._fill_cart(quantity=1)
        same = self._checkout(billing_address=str(self.address.id))
        self.assertIsNone(same.data["data"]["billing_address"])

    def test_a_foreign_billing_address_is_refused(self) -> None:
        other = make_customer(email="ram@example.com", name="Ram")
        theirs = create_address(
            customer=other, label="X", recipient_name="R", phone="1", street="s", city="c", district="d"
        )
        self._fill_cart(quantity=1)
        response = self._checkout(billing_address=str(theirs.id))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.CHECKOUT_ADDRESS_INVALID)
        self.assertIn("billing_address", response.data["error"]["details"])

    def test_my_orders_date_filters(self) -> None:
        self._fill_cart(quantity=1)
        order = Order.objects.get(pk=self._checkout().data["data"]["id"])
        Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(days=40))
        self._fill_cart(quantity=1)
        self._checkout()
        url = reverse("v1:orders:my-orders")
        today = nepal_today().isoformat()  # the filters work on Nepal days
        self.assertEqual(self.client_c.get(url).data["meta"]["count"], 2)
        self.assertEqual(self.client_c.get(url, {"date_from": today}).data["meta"]["count"], 1)
        bad = self.client_c.get(url, {"date_from": "yesterday", "fiscal_year": "2082"})
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(bad.data["error"]["details"]), {"date_from", "fiscal_year"})
