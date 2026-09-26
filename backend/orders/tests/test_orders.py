"""Cart, checkout atomicity, the status machine, stock integration, and payments."""

from __future__ import annotations

from decimal import Decimal

from authenticate.constants import AuthorityType
from customers.models import ActivityEvent
from customers.services import create_address
from customers.tests.factories import customer_client, make_customer
from django.urls import reverse
from inventory.models import StockMovement
from inventory.tests.factories import make_product, make_taxonomy
from inventory.tests.factories import make_user as make_staff_user
from inventory.tests.factories import token_for as staff_token
from rest_framework import status
from rest_framework.test import APITestCase

from orders.constants import ErrorCode, LogActorType, OrderStatus, PaymentStatus
from orders.models import Order
from orders.services import record_payment, transition_order


class OrdersBase(APITestCase):
    def setUp(self) -> None:
        self.customer = make_customer()
        self.client_c = customer_client(self.customer)
        self.staff = make_staff_user("adminf", AuthorityType.ADMIN)
        self.client_s = self.client_class()
        self.client_s.credentials(HTTP_AUTHORIZATION=f"Bearer {staff_token(self.staff)}")
        self.taxonomy = make_taxonomy()
        self.product, self.variant = make_product(self.taxonomy, self.staff, stock=10)
        self.address = create_address(
            customer=self.customer,
            label="Home",
            recipient_name="Sita Sharma",
            phone="9800000000",
            street="Baluwatar-4",
            city="Kathmandu",
            district="Kathmandu",
        )

    def _fill_cart(self, quantity: int = 2):
        return self.client_c.post(
            reverse("v1:orders:cart-items"),
            {"variant": str(self.variant.id), "quantity": quantity},
            format="json",
        )

    def _checkout(self, **overrides):
        payload = {"address": str(self.address.id)}
        payload.update(overrides)
        return self.client_c.post(reverse("v1:orders:checkout"), payload, format="json")


class CartTests(OrdersBase):
    def test_add_view_update_remove(self) -> None:
        response = self._fill_cart()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        item_id = response.data["data"]["id"]
        cart = self.client_c.get(reverse("v1:orders:cart"))
        self.assertEqual(cart.data["data"]["total"], "500000.00")
        self.assertTrue(cart.data["data"]["items"][0]["is_available"])
        updated = self.client_c.patch(
            reverse("v1:orders:cart-item-detail", args=[item_id]), {"quantity": 1}, format="json"
        )
        self.assertEqual(updated.data["data"]["quantity"], 1)
        removed = self.client_c.delete(reverse("v1:orders:cart-item-detail", args=[item_id]))
        self.assertEqual(removed.status_code, status.HTTP_200_OK)

    def test_empty_cart_total_has_two_places(self) -> None:
        cart = self.client_c.get(reverse("v1:orders:cart"))
        self.assertEqual(cart.data["data"], {"items": [], "total": "0.00", "orderable_total": "0.00"})

    def test_quantity_cap(self) -> None:
        response = self._fill_cart(quantity=21)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.CART_QUANTITY_INVALID)

    def test_cart_requires_customer_token(self) -> None:
        response = self.client_s.get(reverse("v1:orders:cart"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class CheckoutTests(OrdersBase):
    def test_checkout_places_order_and_consumes_stock(self) -> None:
        self._fill_cart(quantity=2)
        response = self._checkout(customer_note="Ring the bell")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        data = response.data["data"]
        self.assertTrue(data["order_number"].startswith("MW-"))
        self.assertEqual(data["status"], OrderStatus.PENDING)
        self.assertEqual(data["subtotal"], "500000.00")
        self.assertEqual(data["grand_total"], "500000.00")
        self.assertIn("placed_at_bs", data)
        self.assertEqual(data["shipping_address"]["recipient_name"], "Sita Sharma")
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_cached, 8)
        movement = StockMovement.objects.filter(reason="sale").first()
        self.assertEqual(movement.reference, data["order_number"])
        # cart cleared; activity logged
        cart = self.client_c.get(reverse("v1:orders:cart"))
        self.assertEqual(cart.data["data"]["items"], [])
        self.assertTrue(ActivityEvent.objects.filter(customer=self.customer, event_type="order_placed").exists())

    def test_empty_cart_rejected(self) -> None:
        response = self._checkout()
        self.assertEqual(response.data["error"]["code"], ErrorCode.CART_EMPTY)

    def test_oversell_aborts_whole_placement(self) -> None:
        self._fill_cart(quantity=11)  # only 10 on hand
        response = self._checkout()
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], ErrorCode.CHECKOUT_STOCK_INSUFFICIENT)
        self.assertEqual(Order.objects.count(), 0)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_cached, 10)  # nothing consumed

    def test_price_drift_guard(self) -> None:
        self._fill_cart(quantity=1)
        response = self._checkout(expected_total="199999.00")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], ErrorCode.CHECKOUT_PRICE_CHANGED)
        self.assertEqual(response.data["error"]["details"]["current_total"], ["250000.00"])

    def test_foreign_address_rejected(self) -> None:
        other = make_customer(email="ram@example.com", name="Ram")
        other_address = create_address(
            customer=other,
            label="X",
            recipient_name="Ram",
            phone="98",
            street="S",
            city="C",
            district="D",
        )
        self._fill_cart(quantity=1)
        response = self._checkout(address=str(other_address.id))
        self.assertEqual(response.data["error"]["code"], ErrorCode.CHECKOUT_ADDRESS_INVALID)

    def test_vat_extracted_not_added(self) -> None:
        self._fill_cart(quantity=1)
        response = self._checkout()
        data = response.data["data"]
        self.assertEqual(data["grand_total"], data["subtotal"])  # inclusive pricing
        self.assertEqual(Decimal(data["vat_amount"]), Decimal("28761.06"))

    def test_sequential_order_numbers(self) -> None:
        self._fill_cart(quantity=1)
        first = self._checkout().data["data"]["order_number"]
        self._fill_cart(quantity=1)
        second = self._checkout().data["data"]["order_number"]
        self.assertEqual(int(second.rsplit("-", 1)[1]) - int(first.rsplit("-", 1)[1]), 1)


class StatusMachineTests(OrdersBase):
    def setUp(self) -> None:
        super().setUp()
        self._fill_cart(quantity=2)
        self.order_id = self._checkout().data["data"]["id"]

    def _transition(self, to_status: str, note: str = ""):
        return self.client_s.post(
            reverse("v1:orders:admin-transition", args=[self.order_id]),
            {"to_status": to_status, "note": note},
            format="json",
        )

    def test_happy_path_to_delivered(self) -> None:
        for step in ("confirmed", "processing", "shipped", "delivered"):
            response = self._transition(step)
            self.assertEqual(response.status_code, status.HTTP_200_OK, step)
        data = response.data["data"]
        self.assertEqual(data["status"], OrderStatus.DELIVERED)
        self.assertIsNotNone(data["delivered_at"])
        self.assertEqual(len(data["timeline"]), 5)  # placement + 4 transitions

    def test_customer_timeline_names_the_store_not_the_staff_user(self) -> None:
        self._transition("confirmed")
        mine = self.client_c.get(reverse("v1:orders:my-order-detail", args=[self.order_id]))
        confirmed = mine.data["data"]["timeline"][-1]
        self.assertEqual((confirmed["actor_type"], confirmed["actor_label"]), (LogActorType.STAFF, "Store"))
        self.assertNotEqual(mine.data["data"]["timeline"][0]["actor_label"], "Store")  # the customer's own step
        admin = self.client_s.get(reverse("v1:orders:admin-detail", args=[self.order_id]))
        self.assertEqual(admin.data["data"]["timeline"][-1]["actor_label"], self.staff.username)

    def test_illegal_edge_rejected(self) -> None:
        response = self._transition("shipped")  # pending → shipped is not an edge
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.ORDER_TRANSITION_INVALID)

    def test_customer_cancel_restores_stock(self) -> None:
        response = self.client_c.post(
            reverse("v1:orders:my-order-cancel", args=[self.order_id]),
            {"reason": "changed my mind"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["status"], OrderStatus.CANCELLED)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_cached, 10)

    def test_cancel_reason_over_length_is_rejected_not_truncated(self) -> None:
        """Regression: `reason` used to be read raw and sliced to 255 silently."""
        response = self.client_c.post(
            reverse("v1:orders:my-order-cancel", args=[self.order_id]),
            {"reason": "x" * 300},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertIn("reason", response.data["error"]["details"])
        self.assertEqual(Order.objects.get(pk=self.order_id).status, OrderStatus.PENDING)

    def test_cancel_reason_is_unicode_normalized(self) -> None:
        # "é" as e + combining acute (NFD) must be stored as the composed NFC form.
        response = self.client_c.post(
            reverse("v1:orders:my-order-cancel", args=[self.order_id]),
            {"reason": "Cafe\u0301 order"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        note = Order.objects.get(pk=self.order_id).status_logs.order_by("-created_at").first().note
        self.assertEqual(note, "Caf\u00e9 order")

    def test_cancel_without_reason_still_works(self) -> None:
        response = self.client_c.post(reverse("v1:orders:my-order-cancel", args=[self.order_id]), {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_customer_cannot_drive_staff_edge(self) -> None:
        order = Order.objects.get(pk=self.order_id)
        with self.assertRaises(Exception) as caught:
            transition_order(order=order, to_status=OrderStatus.CONFIRMED, actor_type="customer", actor_label="x")
        self.assertEqual(caught.exception.code, ErrorCode.ORDER_TRANSITION_FORBIDDEN)

    def test_customer_cancel_blocked_after_processing(self) -> None:
        self._transition("confirmed")
        self._transition("processing")
        response = self.client_c.post(reverse("v1:orders:my-order-cancel", args=[self.order_id]), {}, format="json")
        # processing → cancelled exists but is a staff-only edge: forbidden, not invalid.
        self.assertEqual(response.data["error"]["code"], ErrorCode.ORDER_TRANSITION_FORBIDDEN)

    def test_return_flow_restores_stock(self) -> None:
        for step in ("confirmed", "processing", "shipped", "delivered"):
            self._transition(step)
        response = self.client_c.post(
            reverse("v1:orders:my-order-return", args=[self.order_id]), {"reason": "dead pixel"}, format="json"
        )
        self.assertEqual(response.data["data"]["status"], OrderStatus.RETURN_REQUESTED)
        response = self._transition("returned")
        self.assertEqual(response.data["data"]["status"], OrderStatus.RETURNED)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_cached, 10)

    def test_return_rejection_reenters_delivered(self) -> None:
        for step in ("confirmed", "processing", "shipped", "delivered"):
            self._transition(step)
        delivered_at = Order.objects.get(pk=self.order_id).delivered_at
        self.client_c.post(reverse("v1:orders:my-order-return", args=[self.order_id]), {}, format="json")
        response = self._transition("delivered", note="No defect found on inspection.")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        order = Order.objects.get(pk=self.order_id)
        self.assertEqual(order.status, OrderStatus.DELIVERED)
        self.assertEqual(order.delivered_at, delivered_at)  # not re-stamped
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_cached, 8)  # no stock restored

    def test_delivery_fee_set_and_locked(self) -> None:
        response = self.client_s.patch(
            reverse("v1:orders:admin-detail", args=[self.order_id]),
            {"delivery_fee": "300.00"},
            format="json",
        )
        self.assertEqual(response.data["data"]["delivery_fee"], "300.00")
        self.assertEqual(response.data["data"]["grand_total"], "500300.00")
        self._transition("confirmed")
        self._transition("processing")
        response = self.client_s.patch(
            reverse("v1:orders:admin-detail", args=[self.order_id]),
            {"delivery_fee": "500.00"},
            format="json",
        )
        self.assertEqual(response.data["error"]["code"], ErrorCode.ORDER_FEE_LOCKED)


class PaymentTests(OrdersBase):
    def setUp(self) -> None:
        super().setUp()
        self._fill_cart(quantity=1)
        self.order_id = self._checkout().data["data"]["id"]

    def _pay(self, amount: str, method: str = "bank_transfer"):
        return self.client_s.post(
            reverse("v1:orders:admin-payments", args=[self.order_id]),
            {"amount": amount, "method": method},
            format="json",
        )

    def test_partial_then_paid(self) -> None:
        self._pay("100000.00")
        order = Order.objects.get(pk=self.order_id)
        self.assertEqual(order.payment_status, PaymentStatus.PARTIAL)
        self._pay("150000.00")
        order.refresh_from_db()
        self.assertEqual(order.payment_status, PaymentStatus.PAID)

    def test_zero_amount_rejected(self) -> None:
        response = self._pay("0.00")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_refund_on_returned_order(self) -> None:
        self._pay("250000.00")
        order = Order.objects.get(pk=self.order_id)
        for step in ("confirmed", "processing", "shipped", "delivered"):
            transition_order(order=order, to_status=step, actor_type="staff", actor_label="a", actor=self.staff)
            order.refresh_from_db()
        transition_order(order=order, to_status="return_requested", actor_type="customer", actor_label="c")
        order.refresh_from_db()
        transition_order(order=order, to_status="returned", actor_type="staff", actor_label="a", actor=self.staff)
        record_payment(actor=self.staff, order=order, amount=Decimal("-250000.00"), method="bank_transfer")
        order.refresh_from_db()
        self.assertEqual(order.payment_status, PaymentStatus.REFUNDED)

    def test_customer_detail_hides_staff_note_shows_paid(self) -> None:
        self._pay("100000.00")
        response = self.client_c.get(reverse("v1:orders:my-order-detail", args=[self.order_id]))
        self.assertEqual(response.data["data"]["amount_paid"], "100000.00")
        self.assertNotIn("staff_note", response.data["data"])
        self.assertNotIn("payments", response.data["data"])


class OwnershipAndAdminTests(OrdersBase):
    def setUp(self) -> None:
        super().setUp()
        self._fill_cart(quantity=1)
        self.order_id = self._checkout().data["data"]["id"]

    def test_other_customer_sees_404(self) -> None:
        other = make_customer(email="ram@example.com", name="Ram")
        other_client = customer_client(other)
        response = other_client.get(reverse("v1:orders:my-order-detail", args=[self.order_id]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_admin_queue_filters(self) -> None:
        response = self.client_s.get(reverse("v1:orders:admin-list"), {"status": "pending"})
        self.assertEqual(response.data["meta"]["count"], 1)
        response = self.client_s.get(reverse("v1:orders:admin-list"), {"status": "bogus"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        response = self.client_s.get(reverse("v1:orders:admin-list"), {"q": "sita"})
        self.assertEqual(response.data["meta"]["count"], 1)

    def test_staff_place_order_for_customer(self) -> None:
        response = self.client_s.post(
            reverse("v1:orders:admin-list"),
            {
                "customer": str(self.customer.id),
                "channel": "phone",
                "items": [{"variant": str(self.variant.id), "quantity": 1}],
                "shipping_address": {
                    "recipient_name": "Sita Sharma",
                    "phone": "9800000000",
                    "street": "Baluwatar-4",
                    "city": "Kathmandu",
                    "district": "Kathmandu",
                },
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["data"]["channel"], "phone")
        self.assertEqual(response.data["data"]["placed_by_username"], "adminf")

    def test_admin_surface_rejects_anonymous_and_admits_admin(self) -> None:
        """The staff tier was removed on 2026-08-18, so no authenticated authority is
        refused here any more — this asserts the two facts that remain: an
        anonymous caller is rejected, and an admin gets through. The tier that
        used to fail this gate is the one the store actually employs.
        """
        anonymous = self.client_class().get(reverse("v1:orders:admin-list"))
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)
        allowed = self.client_s.get(reverse("v1:orders:admin-list"))
        self.assertEqual(allowed.status_code, status.HTTP_200_OK)

    def test_audit_events_for_staff_actions(self) -> None:
        from audit.models import AuditEvent

        self.client_s.post(
            reverse("v1:orders:admin-transition", args=[self.order_id]),
            {"to_status": "confirmed"},
            format="json",
        )
        actions = set(AuditEvent.objects.values_list("action", flat=True))
        self.assertIn("order_transitioned", actions)


class EmailGateAndDeletionGuardTests(OrdersBase):
    """ROADMAP.md §17, Phase 3: checkout needs a verified email; open orders block deletion."""

    def test_unverified_customer_cannot_check_out(self) -> None:
        from customers.models import Customer

        Customer.objects.filter(pk=self.customer.pk).update(email_verified_at=None)
        self._fill_cart()
        response = self._checkout()
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.data["error"]["code"], ErrorCode.CHECKOUT_EMAIL_UNVERIFIED)
        self.assertFalse(Order.objects.exists())

    def test_what_counts_as_an_open_obligation(self) -> None:
        from customers.services import open_obligations

        from orders.selectors import open_order_numbers_for_customer

        self._fill_cart(quantity=1)
        order = Order.objects.get(pk=self._checkout().data["data"]["id"])
        self.assertEqual(open_order_numbers_for_customer(self.customer), [order.order_number])  # pending
        self.assertEqual(open_obligations(self.customer), [order.order_number])  # the registered guard
        for step in ("confirmed", "processing", "shipped", "delivered"):
            order = transition_order(
                order=order, to_status=step, actor_type=LogActorType.STAFF, actor_label="t", actor=self.staff
            )
        self.assertEqual(open_order_numbers_for_customer(self.customer), [order.order_number])  # unpaid
        record_payment(actor=self.staff, order=order, amount=order.grand_total, method="cash")
        self.assertEqual(open_order_numbers_for_customer(self.customer), [])  # delivered and settled

    def test_a_cancelled_order_blocks_only_while_money_is_held(self) -> None:
        from orders.selectors import open_order_numbers_for_customer

        self._fill_cart(quantity=1)
        order = Order.objects.get(pk=self._checkout().data["data"]["id"])
        record_payment(actor=self.staff, order=order, amount=Decimal("1000.00"), method="cash")
        order = transition_order(
            order=order, to_status="cancelled", actor_type=LogActorType.STAFF, actor_label="t", actor=self.staff
        )
        self.assertEqual(open_order_numbers_for_customer(self.customer), [order.order_number])  # refund due
        record_payment(actor=self.staff, order=order, amount=Decimal("-1000.00"), method="cash")
        self.assertEqual(open_order_numbers_for_customer(self.customer), [])
