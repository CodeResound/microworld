"""Regression tests for the 2026-09-27 audit fixes and owner decisions.

- Returns only within ``RETURN_WINDOW_DAYS`` of delivery (owner decision D-a).
- ``expected_total`` is required at checkout (D-b).
- Payment rules: an unlinked refund cannot exceed the net paid; no positive
  payment on a cancelled or returned order (D-c).
- Checkout empties only the lines it ordered; cart writes lock the cart row;
  a quantity change on a line checkout already removed is a 404, not a 500.
- Staff cannot place orders for blocked or deleted customers.
- Orderability follows the storefront rule (active brand, category, department).
- The Django admin cannot edit an order's money or notes, nor delete its lines.
- ``seed_demo_orders --remove`` survives linked refunds.
- The summary's money owed is set-based.

See ``docs/DEBUG_HISTORY.md`` (2026-09-27).
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest import mock

from customers.tests.factories import make_customer
from django.contrib.admin.sites import AdminSite
from django.core.management import call_command
from django.db import connection
from django.test import RequestFactory, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from inventory.tests.factories import make_product
from rest_framework import status

from orders import services
from orders.admin import OrderAdmin, OrderItemInline
from orders.constants import CartLineUnavailableReason, ErrorCode, LogActorType, OrderChannel, OrderStatus
from orders.exceptions import CartItemGoneError
from orders.models import CartItem, Order, PaymentRecord
from orders.selectors import get_cart_item, orders_summary
from orders.tests.test_admin_console import ADDRESS, ConsoleBase


def _staff_walk(order: Order, staff, *steps: str) -> Order:
    for step in steps:
        order = services.transition_order(
            order=order, to_status=step, actor_type=LogActorType.STAFF, actor_label=staff.username, actor=staff
        )
    return order


class ReturnWindowTests(ConsoleBase):
    """A shopper may ask for a return only within 3 days of delivery."""

    def setUp(self) -> None:
        super().setUp()
        self._fill_cart(quantity=1)
        self.order = Order.objects.get(pk=self._checkout().data["data"]["id"])
        _staff_walk(self.order, self.staff, "confirmed", "processing", "shipped", "delivered")
        self.url = reverse("v1:orders:my-order-return", args=[self.order.id])

    def _delivered_days_ago(self, days: float) -> None:
        Order.objects.filter(pk=self.order.pk).update(delivered_at=timezone.now() - timedelta(days=days))

    def test_a_return_inside_the_window_is_accepted(self) -> None:
        self._delivered_days_ago(2.9)
        response = self.client_c.post(self.url, {"reason": "Wrong colour"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["data"]["status"], OrderStatus.RETURN_REQUESTED)

    def test_a_return_after_the_window_is_refused(self) -> None:
        self._delivered_days_ago(3.1)
        response = self.client_c.post(self.url, {"reason": "Wrong colour"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.RETURN_WINDOW_CLOSED)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.DELIVERED)

    def test_staff_may_still_record_a_late_return_request(self) -> None:
        self._delivered_days_ago(30)
        response = self.client_s.post(
            reverse("v1:orders:admin-transition", args=[self.order.id]),
            {"to_status": OrderStatus.RETURN_REQUESTED, "note": "Phoned in; owner agreed"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)


class ExpectedTotalRequiredTests(ConsoleBase):
    def test_checkout_without_expected_total_is_refused(self) -> None:
        self._fill_cart(quantity=1)
        for payload in ({"address": str(self.address.id)}, {"address": str(self.address.id), "expected_total": None}):
            with self.subTest(payload=payload):
                response = self.client_c.post(reverse("v1:orders:checkout"), payload, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
                self.assertIn("expected_total", response.data["error"]["details"])
        self.assertFalse(Order.objects.exists())

    def test_staff_placement_needs_no_expected_total(self) -> None:
        response = self.client_s.post(
            reverse("v1:orders:admin-list"),
            {
                "customer": str(self.customer.id),
                "channel": OrderChannel.PHONE,
                "items": [{"variant": str(self.variant.id), "quantity": 1}],
                "shipping_address": ADDRESS,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)


class PaymentRuleTests(ConsoleBase):
    def setUp(self) -> None:
        super().setUp()
        self.order = self._place()
        self.url = reverse("v1:orders:admin-payments", args=[self.order.id])

    def _pay(self, amount: str, method: str = "cash"):
        return self.client_s.post(self.url, {"amount": amount, "method": method}, format="json")

    def test_an_unlinked_refund_may_not_exceed_the_net_paid(self) -> None:
        self.assertEqual(self._pay("1000.00").status_code, status.HTTP_201_CREATED)
        self.assertEqual(self._pay("-300.00").status_code, status.HTTP_201_CREATED)
        over = self._pay("-700.01")
        self.assertEqual(over.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(over.data["error"]["code"], ErrorCode.PAYMENT_AMOUNT_INVALID)
        self.assertIn("amount", over.data["error"]["details"])
        self.assertEqual(self._pay("-700.00").status_code, status.HTTP_201_CREATED)

    def test_an_unlinked_refund_with_nothing_paid_is_refused(self) -> None:
        response = self._pay("-1.00")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.PAYMENT_AMOUNT_INVALID)
        self.assertFalse(PaymentRecord.objects.exists())

    def test_no_positive_payment_on_a_cancelled_or_returned_order(self) -> None:
        self._pay("1000.00")
        returned = _staff_walk(self._place(), self.staff, "confirmed", "processing", "shipped", "delivered")
        _staff_walk(returned, self.staff, "return_requested", "returned")
        _staff_walk(self.order, self.staff, "cancelled")
        for order in (self.order, returned):
            with self.subTest(status=order.status):
                response = self.client_s.post(
                    reverse("v1:orders:admin-payments", args=[order.id]),
                    {"amount": "10.00", "method": "cash"},
                    format="json",
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(response.data["error"]["code"], ErrorCode.PAYMENT_AMOUNT_INVALID)
        # The refund of what was paid is still accepted on the cancelled order.
        self.assertEqual(self._pay("-1000.00").status_code, status.HTTP_201_CREATED)


class CheckoutCartRaceTests(ConsoleBase):
    def test_checkout_keeps_a_line_added_after_it_read_the_cart(self) -> None:
        _product, other_variant = make_product(
            self.taxonomy, self.staff, name="Other", slug="other", sku="OTH-1", ram_value=self.taxonomy["ram_32"]
        )
        self._fill_cart(quantity=1)
        cart = services.get_or_create_cart(self.customer)
        real_build_order = services._build_order

        def build_while_another_tab_adds(**kwargs):
            # Another tab adds a line after checkout has read the cart.
            CartItem.objects.create(cart=cart, variant=other_variant, quantity=1)
            return real_build_order(**kwargs)

        with mock.patch.object(services, "_build_order", build_while_another_tab_adds):
            response = self._checkout(expected_total="250000.00")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(
            list(CartItem.objects.filter(cart=cart).values_list("variant_id", flat=True)), [other_variant.id]
        )

    def test_update_of_a_line_that_checkout_removed_is_not_found(self) -> None:
        item_id = self._fill_cart(quantity=1).data["data"]["id"]
        stale = get_cart_item(self.customer, item_id)
        CartItem.objects.filter(pk=item_id).delete()  # checkout committed in another tab
        with self.assertRaises(CartItemGoneError):
            services.update_cart_item(item=stale, quantity=2)
        with mock.patch("orders.views.selectors.get_cart_item", return_value=stale):
            response = self.client_c.patch(
                reverse("v1:orders:cart-item-detail", args=[item_id]), {"quantity": 2}, format="json"
            )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.data["error"]["code"], "NOT_FOUND")


class InactiveCustomerPlacementTests(ConsoleBase):
    def _place_via_api(self):
        return self.client_s.post(
            reverse("v1:orders:admin-list"),
            {
                "customer": str(self.customer.id),
                "channel": OrderChannel.PHONE,
                "items": [{"variant": str(self.variant.id), "quantity": 1}],
                "shipping_address": ADDRESS,
            },
            format="json",
        )

    def test_a_blocked_customer_cannot_be_ordered_for(self) -> None:
        self.customer.is_active = False
        self.customer.save(update_fields=["is_active"])
        response = self._place_via_api()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.PLACE_CUSTOMER_INACTIVE)
        self.assertIn("customer", response.data["error"]["details"])
        self.assertFalse(Order.objects.exists())

    def test_a_deleted_customer_cannot_be_ordered_for(self) -> None:
        self.customer.deleted_at = timezone.now()
        self.customer.save(update_fields=["deleted_at"])
        response = self._place_via_api()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.PLACE_CUSTOMER_INACTIVE)
        self.assertFalse(Order.objects.exists())


class CheckoutDeletedAccountTests(ConsoleBase):
    """Checkout reads the customer under the row lock account deletion takes.

    The request authenticates, then the account's deletion commits, then checkout
    runs with the customer loaded before it. Checkout must see the committed
    deletion (the locked row), not place an order on an anonymized account.
    """

    def test_checkout_refuses_an_account_deleted_after_the_request_began(self) -> None:
        from orders.exceptions import CheckoutError

        self._fill_cart(quantity=1)
        stale = type(self.customer).objects.get(pk=self.customer.pk)
        type(self.customer).objects.filter(pk=self.customer.pk).update(deleted_at=timezone.now(), is_active=False)
        with self.assertRaises(CheckoutError) as caught:
            services.checkout(customer=stale, address=self.address, expected_total=Decimal("250000.00"))
        self.assertEqual(caught.exception.code, ErrorCode.PLACE_CUSTOMER_INACTIVE)
        self.assertFalse(Order.objects.exists())


class StorefrontOrderabilityTests(ConsoleBase):
    """A product off the storefront (inactive brand, category or department) is not orderable."""

    def _hide(self, part: str) -> None:
        row = self.taxonomy[part]
        row.is_active = False
        row.save(update_fields=["is_active"])

    def test_add_to_cart_refused_under_an_inactive_brand(self) -> None:
        self._hide("brand")
        response = self._fill_cart(quantity=1)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.CART_ITEM_UNAVAILABLE)

    def test_cart_line_flags_an_inactive_department_and_checkout_refuses_it(self) -> None:
        self._fill_cart(quantity=1)
        self._hide("department")
        cart = self.client_c.get(reverse("v1:orders:cart")).data["data"]
        line = cart["items"][0]
        self.assertEqual((line["is_available"], line["unavailable_reason"]), (False, "unpublished"))
        self.assertEqual(cart["orderable_total"], "0.00")
        response = self._checkout(expected_total="250000.00")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.CART_ITEM_UNAVAILABLE)
        self.assertFalse(Order.objects.exists())

    def test_staff_placement_refuses_an_inactive_category(self) -> None:
        self._hide("category")
        response = self.client_s.post(
            reverse("v1:orders:admin-list"),
            {
                "customer": str(self.customer.id),
                "channel": OrderChannel.PHONE,
                "items": [{"variant": str(self.variant.id), "quantity": 1}],
                "shipping_address": ADDRESS,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.CART_ITEM_UNAVAILABLE)

    def test_reorder_skips_a_line_under_an_inactive_brand(self) -> None:
        order = self._place()
        self._hide("brand")
        response = self.client_c.post(reverse("v1:orders:my-order-reorder", args=[order.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["items"], [])
        self.assertEqual(response.data["data"]["skipped"][0]["reason"], CartLineUnavailableReason.UNPUBLISHED)


class AdminLockdownTests(ConsoleBase):
    def test_order_admin_edits_nothing_and_lines_cannot_be_deleted(self) -> None:
        order = self._place()
        request = RequestFactory().get("/")
        request.user = self.staff
        model_admin = OrderAdmin(Order, AdminSite())
        editable = {field.name for field in Order._meta.fields if field.editable}
        self.assertLessEqual(editable, set(model_admin.get_readonly_fields(request, order)))
        self.assertFalse(model_admin.has_add_permission(request))
        self.assertFalse(model_admin.has_delete_permission(request, order))
        inline = OrderItemInline(Order, AdminSite())
        self.assertFalse(inline.has_delete_permission(request, order))
        self.assertFalse(inline.has_add_permission(request, order))


@override_settings(DEBUG=True)  # the seed is development-only
class SeedRemoveTests(ConsoleBase):
    def test_remove_deletes_a_demo_order_holding_a_linked_refund(self) -> None:
        shopper = make_customer(email="linked.refund@demo.microworld.test", name="Demo")
        order = self._place(customer=shopper)
        payment = services.record_payment(actor=self.staff, order=order, amount=Decimal("500.00"), method="cash")
        services.record_payment(
            actor=self.staff, order=order, amount=Decimal("-200.00"), method="cash", reverses=payment
        )
        call_command("seed_demo_orders", "--remove", stdout=StringIO())
        self.assertFalse(Order.objects.filter(pk=order.pk).exists())
        self.assertFalse(PaymentRecord.objects.exists())


class SummaryOwedTests(ConsoleBase):
    def test_owed_is_grand_totals_less_net_payments_in_constant_queries(self) -> None:
        first = self._place(quantity=1)  # 250000.00
        second = self._place(quantity=2)  # 500000.00
        services.record_payment(actor=self.staff, order=first, amount=Decimal("100000.00"), method="cash")
        services.record_payment(actor=self.staff, order=second, amount=Decimal("600000.00"), method="cash")
        services.record_payment(actor=self.staff, order=second, amount=Decimal("-100000.00"), method="cash")
        paid_in_full = self._place(quantity=1)
        services.record_payment(actor=self.staff, order=paid_in_full, amount=Decimal("250000.00"), method="cash")
        cancelled = _staff_walk(self._place(quantity=1), self.staff, "cancelled")
        self.assertEqual(cancelled.status, OrderStatus.CANCELLED)
        with CaptureQueriesContext(connection) as queries:
            summary = orders_summary()
        # first owes 150000.00; second is paid (net 500000.00); cancelled is excluded.
        self.assertEqual(summary["owed_total"], Decimal("150000.00"))
        self.assertEqual(summary["owed_orders"], 1)
        self.assertLessEqual(len(queries), 4)
