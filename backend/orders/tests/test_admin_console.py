"""The admin order console additions (ROADMAP.md §16, items 2.7, 4.1–4.3, 4.6, 4.8, 4.10–4.12).

Order-number lookup, queue filters and money columns, the staff note, walk-in
sales without a customer, and payment reversals linked to their payment.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from unittest import mock

from audit.models import AuditEvent
from core.nepal.constants import NEPAL_TZ
from customers.models import ActivityEvent
from django.db import IntegrityError, connection, transaction
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from inventory.tests.factories import make_product
from rest_framework import status

from orders import services
from orders.constants import ErrorCode, LogActorType, OrderChannel, OrderStatus
from orders.exceptions import CheckoutError
from orders.models import Order, PaymentRecord
from orders.tests.test_orders import OrdersBase

ADDRESS = {
    "recipient_name": "Counter",
    "phone": "9800000000",
    "street": "New Road",
    "city": "Kathmandu",
    "district": "Kathmandu",
}


class ConsoleBase(OrdersBase):
    def _place(
        self, *, variant=None, quantity: int = 1, customer="default", channel: str = OrderChannel.PHONE
    ) -> Order:
        return services.place_order_for_customer(
            actor=self.staff,
            customer=self.customer if customer == "default" else customer,
            items=[(variant or self.variant, quantity)],
            shipping_address=dict(ADDRESS),
            channel=channel,
        )

    def _rows(self, **params: str) -> list[dict]:
        response = self.client_s.get(reverse("v1:orders:admin-list"), params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return response.data["data"]


class OrderNumberLookupTests(ConsoleBase):
    def test_reads_the_admin_detail_by_number_case_insensitively(self) -> None:
        order = self._place()
        response = self.client_s.get(reverse("v1:orders:admin-by-number", args=[order.order_number.lower()]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["id"], str(order.id))
        self.assertIn("staff_note", response.data["data"])

    def test_unknown_number_is_404_and_anonymous_is_401(self) -> None:
        missing = self.client_s.get(reverse("v1:orders:admin-by-number", args=["MW-2026-999999"]))
        self.assertEqual(missing.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(missing.data["success"])
        anonymous = self.client_class().get(reverse("v1:orders:admin-by-number", args=["MW-2026-000001"]))
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)


class QueueFilterTests(ConsoleBase):
    def setUp(self) -> None:
        super().setUp()
        self.other_product, self.other_variant = make_product(
            self.taxonomy, self.staff, name="Strix", slug="strix", sku="STRIX-1", stock=10
        )
        self.laptop_order = self._place()
        self.strix_order = self._place(variant=self.other_variant)

    def test_variant_and_product_filters(self) -> None:
        by_variant = self._rows(variant=str(self.other_variant.id))
        self.assertEqual([row["id"] for row in by_variant], [str(self.strix_order.id)])
        by_product = self._rows(product=str(self.product.id))
        self.assertEqual([row["id"] for row in by_product], [str(self.laptop_order.id)])

    def test_an_order_with_two_matching_lines_appears_once(self) -> None:
        both = services.place_order_for_customer(
            actor=self.staff,
            customer=self.customer,
            items=[(self.variant, 1), (self.other_variant, 1)],
            shipping_address=dict(ADDRESS),
            channel=OrderChannel.PHONE,
        )
        ids = [row["id"] for row in self._rows(product=str(self.product.id))]
        self.assertEqual(ids.count(str(both.id)), 1)

    def test_placement_date_window_uses_nepal_days(self) -> None:
        # 00:20 NPT on 1 Sep is still 31 Aug in UTC; it belongs to 1 Sep.
        Order.objects.filter(pk=self.laptop_order.pk).update(created_at=datetime(2026, 9, 1, 0, 20, tzinfo=NEPAL_TZ))
        Order.objects.filter(pk=self.strix_order.pk).update(created_at=datetime(2026, 8, 31, 23, 50, tzinfo=NEPAL_TZ))
        ids = [row["id"] for row in self._rows(date_from="2026-09-01", date_to="2026-09-01")]
        self.assertEqual(ids, [str(self.laptop_order.id)])

    def test_fiscal_year_filter(self) -> None:
        Order.objects.filter(pk=self.laptop_order.pk).update(created_at=datetime(2026, 7, 16, 23, 0, tzinfo=NEPAL_TZ))
        ids = {row["id"] for row in self._rows(fiscal_year="2082/83")}
        self.assertIn(str(self.laptop_order.id), ids)  # Ashadh 32, 2083: the year's last day
        self.assertNotIn(str(self.laptop_order.id), {row["id"] for row in self._rows(fiscal_year="2083/84")})

    def test_invalid_filters_are_validation_errors(self) -> None:
        response = self.client_s.get(
            reverse("v1:orders:admin-list"), {"variant": "nope", "fiscal_year": "9999/99", "date_to": "soon"}
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(set(response.data["error"]["details"]), {"variant", "fiscal_year", "date_to"})


class QueueRowMoneyAndDeliveryTests(ConsoleBase):
    def test_amount_paid_and_balance_due_net_of_refunds(self) -> None:
        order = self._place()  # 250000.00
        services.record_payment(actor=self.staff, order=order, amount=Decimal("100000.00"), method="cash")
        services.record_payment(actor=self.staff, order=order, amount=Decimal("-10000.00"), method="cash")
        row = self._rows()[0]
        self.assertEqual((row["amount_paid"], row["balance_due"]), ("90000.00", "160000.00"))

    def test_unpaid_row_and_delivered_at(self) -> None:
        order = self._place()
        for step in (OrderStatus.CONFIRMED, OrderStatus.PROCESSING, OrderStatus.SHIPPED, OrderStatus.DELIVERED):
            services.transition_order(order=order, to_status=step, actor_type=LogActorType.STAFF, actor_label="x")
        row = self._rows()[0]
        self.assertEqual((row["amount_paid"], row["balance_due"]), ("0.00", "250000.00"))
        self.assertIsNotNone(row["delivered_at"])
        self.assertEqual(set(row["delivered_at_bs"]), {"year", "month", "day", "month_name", "display"})

    def test_query_count_does_not_grow_with_rows(self) -> None:
        self._place()
        with CaptureQueriesContext(connection) as small:
            self._rows()
        for _ in range(4):
            order = self._place()
            services.record_payment(actor=self.staff, order=order, amount=Decimal("5000.00"), method="cash")
        with CaptureQueriesContext(connection) as large:
            self._rows()
        self.assertEqual(len(large.captured_queries), len(small.captured_queries))


class DetailFieldsTests(ConsoleBase):
    def test_customer_phone_and_line_product_on_admin_detail(self) -> None:
        self.customer.phone = "9811111111"
        self.customer.save(update_fields=["phone"])
        order = self._place()
        data = self.client_s.get(reverse("v1:orders:admin-detail", args=[order.id])).data["data"]
        self.assertEqual(data["customer_phone"], "9811111111")
        self.assertEqual(data["items"][0]["product"], str(self.product.id))

    def test_customer_detail_carries_the_line_product_too(self) -> None:
        self._fill_cart()
        order_id = self._checkout().data["data"]["id"]
        data = self.client_c.get(reverse("v1:orders:my-order-detail", args=[order_id])).data["data"]
        self.assertEqual(data["items"][0]["product"], str(self.product.id))
        self.assertNotIn("customer_phone", data)


class StaffNoteTests(ConsoleBase):
    def setUp(self) -> None:
        super().setUp()
        self.order = self._place()
        self.url = reverse("v1:orders:admin-staff-note", args=[self.order.id])

    def test_overwrites_and_audits_old_and_new_text(self) -> None:
        self.client_s.patch(self.url, {"staff_note": "Call before delivery"}, format="json")
        response = self.client_s.patch(self.url, {"staff_note": "Customer collects at the counter"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["staff_note"], "Customer collects at the counter")
        event = AuditEvent.objects.filter(action="order_staff_note_set").order_by("-created_at").first()
        self.assertEqual(
            event.changes, {"staff_note": {"from": "Call before delivery", "to": "Customer collects at the counter"}}
        )

    def test_editable_after_the_order_is_closed_and_clearable(self) -> None:
        services.transition_order(
            order=self.order, to_status=OrderStatus.CANCELLED, actor_type=LogActorType.STAFF, actor_label="x"
        )
        self.client_s.patch(self.url, {"staff_note": "Refund pending"}, format="json")
        response = self.client_s.patch(self.url, {"staff_note": ""}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["staff_note"], "")

    def test_an_unchanged_note_writes_no_audit_event(self) -> None:
        self.client_s.patch(self.url, {"staff_note": "Same"}, format="json")
        before = AuditEvent.objects.filter(action="order_staff_note_set").count()
        self.client_s.patch(self.url, {"staff_note": "Same"}, format="json")
        self.assertEqual(AuditEvent.objects.filter(action="order_staff_note_set").count(), before)

    def test_validation_404_and_401(self) -> None:
        too_long = self.client_s.patch(self.url, {"staff_note": "x" * 501}, format="json")
        self.assertEqual(too_long.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("staff_note", too_long.data["error"]["details"])
        missing = self.client_s.patch(self.url, {}, format="json")
        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)
        absent = self.client_s.patch(
            reverse("v1:orders:admin-staff-note", args=["00000000-0000-4000-8000-000000000000"]),
            {"staff_note": "x"},
            format="json",
        )
        self.assertEqual(absent.status_code, status.HTTP_404_NOT_FOUND)
        anonymous = self.client_class().patch(self.url, {"staff_note": "x"}, format="json")
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_customer_never_sees_the_note(self) -> None:
        self._fill_cart()
        order_id = self._checkout().data["data"]["id"]
        self.client_s.patch(
            reverse("v1:orders:admin-staff-note", args=[order_id]), {"staff_note": "VIP"}, format="json"
        )
        data = self.client_c.get(reverse("v1:orders:my-order-detail", args=[order_id])).data["data"]
        self.assertNotIn("staff_note", data)


class WalkInWithoutCustomerTests(ConsoleBase):
    def _post(self, **overrides):
        payload = {
            "channel": "walk_in",
            "items": [{"variant": str(self.variant.id), "quantity": 1}],
            "shipping_address": ADDRESS,
        }
        payload.update(overrides)
        return self.client_s.post(reverse("v1:orders:admin-list"), payload, format="json")

    def test_walk_in_sale_needs_no_customer(self) -> None:
        activity_before = ActivityEvent.objects.count()
        response = self._post()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        data = response.data["data"]
        self.assertIsNone(data["customer"])
        self.assertIsNone(data["customer_email"])
        self.assertIsNone(data["customer_phone"])
        self.assertEqual(ActivityEvent.objects.count(), activity_before)
        row = self._rows()[0]
        self.assertIsNone(row["customer_name"])

    def test_explicit_null_customer_is_accepted_for_walk_in(self) -> None:
        self.assertEqual(self._post(customer=None).status_code, status.HTTP_201_CREATED)

    def test_phone_order_still_requires_a_customer(self) -> None:
        response = self._post(channel="phone")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertIn("customer", response.data["error"]["details"])

    def test_service_refuses_a_customerless_non_walk_in_order(self) -> None:
        with self.assertRaises(CheckoutError) as caught:
            self._place(customer=None, channel=OrderChannel.PHONE)
        self.assertEqual(caught.exception.code, ErrorCode.PLACE_CUSTOMER_REQUIRED)

    def test_database_refuses_a_customerless_non_walk_in_order(self) -> None:
        order = self._place()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Order.objects.filter(pk=order.pk).update(customer=None)

    def test_customer_orders_list_never_contains_walk_in_sales(self) -> None:
        self._post()
        response = self.client_c.get(reverse("v1:orders:my-orders"))
        self.assertEqual(response.data["meta"]["count"], 0)


class PaymentReversalTests(ConsoleBase):
    def setUp(self) -> None:
        super().setUp()
        self.order = self._place()
        self.url = reverse("v1:orders:admin-payments", args=[self.order.id])
        self.payment = services.record_payment(
            actor=self.staff, order=self.order, amount=Decimal("1000.00"), method="bank_transfer", reference="ES-1"
        )

    def _reverse(self, amount: str, **overrides):
        payload = {
            "amount": amount,
            "method": "bank_transfer",
            "reverses": str(self.payment.id),
            "note": "Duplicate charge",
        }
        payload.update(overrides)
        return self.client_s.post(self.url, payload, format="json")

    def test_a_linked_reversal_returns_its_link_and_note(self) -> None:
        response = self._reverse("-400.00")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(str(response.data["data"]["reverses"]), str(self.payment.id))
        self.assertEqual(response.data["data"]["note"], "Duplicate charge")
        detail = self.client_s.get(reverse("v1:orders:admin-detail", args=[self.order.id])).data["data"]
        self.assertEqual(str(detail["payments"][1]["reverses"]), str(self.payment.id))

    def test_reversals_may_not_exceed_the_original(self) -> None:
        self.assertEqual(self._reverse("-600.00").status_code, status.HTTP_201_CREATED)
        over = self._reverse("-500.00")
        self.assertEqual(over.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(over.data["error"]["code"], ErrorCode.PAYMENT_REVERSAL_INVALID)
        self.assertEqual(self._reverse("-400.00").status_code, status.HTTP_201_CREATED)

    def test_rule_violations_are_refused(self) -> None:
        refund = services.record_payment(
            actor=self.staff, order=self.order, amount=Decimal("-50.00"), method="bank_transfer"
        )
        cases = {
            "positive amount": {"amount": "100.00"},
            "different method": {"amount": "-100.00", "method": "cash"},
            "reversing a refund": {"amount": "-10.00", "reverses": str(refund.id)},
        }
        for label, overrides in cases.items():
            with self.subTest(label):
                response = self._reverse(overrides.pop("amount"), **overrides)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(response.data["error"]["code"], ErrorCode.PAYMENT_REVERSAL_INVALID)

    def test_a_payment_of_another_order_cannot_be_reversed_here(self) -> None:
        other = self._place()
        foreign = services.record_payment(
            actor=self.staff, order=other, amount=Decimal("500.00"), method="bank_transfer"
        )
        response = self._reverse("-100.00", reverses=str(foreign.id))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.PAYMENT_REVERSAL_INVALID)
        self.assertIn("reverses", response.data["error"]["details"])

    def test_an_unlinked_refund_is_still_accepted(self) -> None:
        response = self.client_s.post(self.url, {"amount": "-20.00", "method": "cash"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(response.data["data"]["reverses"])
        self.assertEqual(PaymentRecord.objects.filter(order=self.order).count(), 2)


class OrderNumberYearTests(ConsoleBase):
    """The order-number year is the Gregorian year in Nepal time, not UTC."""

    def test_new_years_day_in_nepal_numbers_the_new_year(self) -> None:
        # 00:15 NPT on 1 Jan 2027 is still 31 Dec 2026 in UTC.
        with mock.patch("orders.services.nepal_today", return_value=date(2027, 1, 1)):
            order = self._place()
        self.assertTrue(order.order_number.startswith("MW-2027-"), order.order_number)

    def test_each_year_has_its_own_sequence(self) -> None:
        with mock.patch("orders.services.nepal_today", return_value=date(2027, 1, 1)):
            first = self._place()
            second = self._place()
        self.assertEqual((first.order_number, second.order_number), ("MW-2027-000001", "MW-2027-000002"))
