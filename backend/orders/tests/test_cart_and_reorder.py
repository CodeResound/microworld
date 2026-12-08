"""Cart and my-orders additions for the storefront (ROADMAP.md §18 Phase 4).

Requests 4.3 (line images), 4.4 (why a line is unavailable), 4.5 (orderable
total), 4.6 (clear the cart), 4.7 (increment on add), 5.3 (delivery-fee
email), 5.4 (order line links and images), 5.5 (status filter), 5.7 (reorder).
"""

from __future__ import annotations

from decimal import Decimal

from customers.tests.factories import customer_client, make_customer
from django.urls import reverse
from inventory.constants import ProductStatus
from inventory.models import Product, ProductVariant
from inventory.tests.factories import make_product
from notifications.models import OutboundEmail
from rest_framework import status

from orders.constants import ErrorCode, OrderStatus
from orders.models import CartItem, Order
from orders.services import set_delivery_fee
from orders.tests.test_orders import OrdersBase


class CartLineTests(OrdersBase):
    def _cart(self) -> dict:
        response = self.client_c.get(reverse("v1:orders:cart"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response.data["data"]

    def test_a_line_carries_its_image_and_category(self) -> None:
        self._fill_cart(quantity=1)
        line = self._cart()["items"][0]
        self.assertEqual(line["category_slug"], "laptops")
        self.assertEqual(
            line["primary_image"]["url"], f"/api/v1/inventory/images/{self.product.images.first().id}/file/"
        )

    def test_an_orderable_line_has_no_reason_and_no_stock_count(self) -> None:
        self._fill_cart(quantity=2)
        line = self._cart()["items"][0]
        self.assertEqual(
            (line["is_available"], line["unavailable_reason"], line["available_quantity"]), (True, None, None)
        )

    def test_a_line_asking_for_too_many_says_how_many_are_left(self) -> None:
        self._fill_cart(quantity=12)  # stock is 10
        line = self._cart()["items"][0]
        self.assertEqual(
            (line["is_available"], line["unavailable_reason"], line["available_quantity"]),
            (False, "insufficient_stock", 10),
        )

    def test_withdrawn_and_unpublished_lines_name_their_cause(self) -> None:
        self._fill_cart(quantity=1)
        ProductVariant.objects.filter(pk=self.variant.pk).update(is_active=False)
        self.assertEqual(self._cart()["items"][0]["unavailable_reason"], "inactive")
        ProductVariant.objects.filter(pk=self.variant.pk).update(is_active=True)
        Product.objects.filter(pk=self.product.pk).update(status=ProductStatus.ARCHIVED)
        line = self._cart()["items"][0]
        self.assertEqual((line["unavailable_reason"], line["available_quantity"]), ("unpublished", None))

    def test_orderable_total_leaves_out_unavailable_lines(self) -> None:
        other, other_variant = make_product(
            self.taxonomy, self.staff, name="Hub", slug="hub", sku="HUB", price="5000.00", stock=1
        )
        self._fill_cart(quantity=1)  # 250000.00, available
        self.client_c.post(
            reverse("v1:orders:cart-items"), {"variant": str(other_variant.id), "quantity": 3}, format="json"
        )
        cart = self._cart()
        self.assertEqual((cart["total"], cart["orderable_total"]), ("265000.00", "250000.00"))


class AddModeTests(OrdersBase):
    def _add(self, quantity: int, **extra: str):
        return self.client_c.post(
            reverse("v1:orders:cart-items"),
            {"variant": str(self.variant.id), "quantity": quantity, **extra},
            format="json",
        )

    def test_set_is_still_the_default(self) -> None:
        self._add(2)
        self.assertEqual(self._add(3).data["data"]["quantity"], 3)

    def test_increment_adds_to_the_carted_quantity(self) -> None:
        self._add(2)
        response = self._add(3, mode="increment")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["data"]["quantity"], 5)

    def test_increment_on_an_empty_cart_starts_the_line(self) -> None:
        self.assertEqual(self._add(2, mode="increment").data["data"]["quantity"], 2)

    def test_increment_past_the_cap_is_refused_and_changes_nothing(self) -> None:
        self._add(18)
        response = self._add(3, mode="increment")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.CART_QUANTITY_INVALID)
        self.assertEqual(CartItem.objects.get(variant=self.variant).quantity, 18)

    def test_an_unknown_mode_is_a_validation_error(self) -> None:
        response = self._add(1, mode="double")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("mode", response.data["error"]["details"])


class ClearCartTests(OrdersBase):
    def test_clearing_empties_only_the_callers_cart(self) -> None:
        self._fill_cart(quantity=1)
        other = make_customer("ram@example.com", "Ram")
        other_client = customer_client(other)
        other_client.post(
            reverse("v1:orders:cart-items"), {"variant": str(self.variant.id), "quantity": 1}, format="json"
        )
        response = self.client_c.delete(reverse("v1:orders:cart-items"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        self.assertEqual(
            response.data["data"],
            {
                "items": [],
                "total": "0.00",
                "orderable_total": "0.00",
                "coupon": None,
                "discount": "0.00",
                "payable_total": "0.00",
            },
        )
        self.assertEqual(CartItem.objects.filter(cart__customer=other).count(), 1)

    def test_clearing_an_empty_or_missing_cart_is_fine(self) -> None:
        self.assertEqual(self.client_c.delete(reverse("v1:orders:cart-items")).status_code, status.HTTP_200_OK)

    def test_clearing_needs_a_customer_token(self) -> None:
        self.assertEqual(self.client.delete(reverse("v1:orders:cart-items")).status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(
            self.client_s.delete(reverse("v1:orders:cart-items")).status_code, status.HTTP_401_UNAUTHORIZED
        )


class MyOrderTests(OrdersBase):
    def _place(self, quantity: int = 1) -> str:
        self._fill_cart(quantity=quantity)
        return self._checkout().data["data"]["id"]

    def test_order_lines_link_to_their_product(self) -> None:
        order_id = self._place()
        item = self.client_c.get(reverse("v1:orders:my-order-detail", args=[order_id])).data["data"]["items"][0]
        self.assertEqual(item["product_slug"], "zephyrus-g14")
        self.assertIsNotNone(item["primary_image"])

    def test_status_filter(self) -> None:
        first = self._place()
        self._place()
        self.client_c.post(reverse("v1:orders:my-order-cancel", args=[first]), {}, format="json")
        rows = self.client_c.get(reverse("v1:orders:my-orders"), {"status": "cancelled"}).data["data"]
        self.assertEqual([row["id"] for row in rows], [first])
        bad = self.client_c.get(reverse("v1:orders:my-orders"), {"status": "lost"})
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("status", bad.data["error"]["details"])


class ReorderTests(OrdersBase):
    def setUp(self) -> None:
        super().setUp()
        self._fill_cart(quantity=2)
        self.hub, self.hub_variant = make_product(
            self.taxonomy, self.staff, name="Hub", slug="hub", sku="HUB", price="5000.00", stock=5
        )
        self.client_c.post(
            reverse("v1:orders:cart-items"), {"variant": str(self.hub_variant.id), "quantity": 1}, format="json"
        )
        self.order_id = self._checkout().data["data"]["id"]  # empties the cart

    def _reorder(self, client=None):
        return (client or self.client_c).post(reverse("v1:orders:my-order-reorder", args=[self.order_id]))

    def test_every_orderable_line_goes_back_in_the_cart(self) -> None:
        response = self._reorder()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        quantities = {row["sku"]: row["quantity"] for row in response.data["data"]["items"]}
        self.assertEqual(quantities, {"ZEP-G14-16": 2, "HUB": 1})
        self.assertEqual(response.data["data"]["skipped"], [])

    def test_quantities_add_to_the_cart_and_stop_at_the_cap(self) -> None:
        self.client_c.post(
            reverse("v1:orders:cart-items"), {"variant": str(self.hub_variant.id), "quantity": 19}, format="json"
        )
        quantities = {row["sku"]: row["quantity"] for row in self._reorder().data["data"]["items"]}
        self.assertEqual(quantities["HUB"], 20)

    def test_a_withdrawn_line_is_reported_not_added(self) -> None:
        Product.objects.filter(pk=self.hub.pk).update(status=ProductStatus.ARCHIVED)
        data = self._reorder().data["data"]
        self.assertEqual([row["sku"] for row in data["items"]], ["ZEP-G14-16"])
        self.assertEqual(
            data["skipped"], [{"variant": str(self.hub_variant.id), "product_name": "Hub", "reason": "unpublished"}]
        )

    def test_another_customers_order_is_not_found(self) -> None:
        other_client = customer_client(make_customer("ram@example.com", "Ram"))
        self.assertEqual(self._reorder(other_client).status_code, status.HTTP_404_NOT_FOUND)

    def test_reorder_needs_a_customer_token(self) -> None:
        self.assertEqual(self._reorder(self.client).status_code, status.HTTP_401_UNAUTHORIZED)


class DeliveryFeeMailTests(OrdersBase):
    def _fee_mails(self, order: Order) -> int:
        return OutboundEmail.objects.filter(
            entity_id=str(order.id), idempotency_key__contains=":delivery_fee_set:"
        ).count()

    def test_a_changed_fee_emails_the_customer_once(self) -> None:
        self._fill_cart(quantity=1)
        order = Order.objects.get(pk=self._checkout().data["data"]["id"])
        set_delivery_fee(actor=self.staff, order=order, delivery_fee=Decimal("150"))
        self.assertEqual(self._fee_mails(order), 1)
        set_delivery_fee(actor=self.staff, order=order, delivery_fee=Decimal("150.00"))  # unchanged
        self.assertEqual(self._fee_mails(order), 1)
        set_delivery_fee(actor=self.staff, order=order, delivery_fee=Decimal("200"))
        self.assertEqual(self._fee_mails(order), 2)
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.PENDING)
