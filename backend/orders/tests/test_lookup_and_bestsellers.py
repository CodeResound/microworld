"""Storefront requests, round 2 (ROADMAP.md §19 Phase 2).

ORD-5: a customer opens their own order by its number. INV-7: the public
bestseller strip — products ranked by units sold under the §16.1 rule, served
as inventory cards with no sales figure.
"""

from __future__ import annotations

from datetime import timedelta

from customers.tests.factories import customer_client, make_customer
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from inventory.constants import ProductStatus
from inventory.models import Product
from inventory.tests.factories import make_product
from rest_framework import status
from rest_framework.test import APIClient

from orders.constants import OrderStatus
from orders.tests.test_reports import TODAY, ReportBase, npt


class MyOrderByNumberTests(ReportBase):
    def setUp(self) -> None:
        super().setUp()
        self.order = self._order(at=npt(TODAY, 10), lines=[(self.mouse, 1)])

    def _get(self, client: APIClient, number: str):
        return client.get(reverse("v1:orders:my-order-by-number", args=[number]))

    def test_own_order_by_number(self) -> None:
        response = self._get(self.client_c, self.order.order_number)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        self.assertEqual(response.data["data"]["id"], str(self.order.id))
        self.assertEqual(response.data["data"]["order_number"], self.order.order_number)
        # Same shape as mine/<id>/.
        detail = self.client_c.get(reverse("v1:orders:my-order-detail", args=[self.order.id]))
        self.assertEqual(set(response.data["data"]), set(detail.data["data"]))

    def test_number_is_case_insensitive_and_trimmed(self) -> None:
        response = self._get(self.client_c, f" {self.order.order_number.lower()} ")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["id"], str(self.order.id))

    def test_another_customers_order_is_not_found(self) -> None:
        other = customer_client(make_customer(email="ram@example.com", name="Ram Thapa"))
        response = self._get(other, self.order.order_number)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(response.data["success"])
        self.assertEqual(response.data["error"]["code"], "NOT_FOUND")

    def test_unknown_number_is_not_found(self) -> None:
        response = self._get(self.client_c, "MW-2026-999999")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.data["error"]["code"], "NOT_FOUND")

    def test_needs_a_customer_token(self) -> None:
        response = self._get(APIClient(), self.order.order_number)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(response.data["error"]["code"], "AUTHENTICATION_REQUIRED")

    def test_a_staff_token_is_refused(self) -> None:
        response = self._get(self.client_s, self.order.order_number)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(response.data["success"])


class BestsellersTests(ReportBase):
    def setUp(self) -> None:
        super().setUp()
        # A second laptop variant so units group by product, not variant.
        self.keyboard_product, self.keyboard = make_product(
            self.taxonomy, self.staff, name="K380", slug="k380", sku="K380", price="4000.00", stock=50
        )

    def _get(self, client: APIClient | None = None, **params):
        return (client or APIClient()).get(reverse("v1:orders:public-bestsellers"), params)

    def _slugs(self, **params) -> list[str]:
        response = self._get(**params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return [card["slug"] for card in response.data["data"]]

    def test_ranks_products_by_units_then_revenue(self) -> None:
        self._order(at=npt(TODAY, 9), lines=[(self.mouse, 3)])  # 3 units, 3,000
        self._order(at=npt(TODAY, 10), lines=[(self.keyboard, 3)])  # 3 units, 12,000
        self._order(at=npt(TODAY, 11), lines=[(self.variant, 1)])  # 1 unit
        self.assertEqual(self._slugs(), ["k380", "g305", self.product.slug])

    def test_units_add_up_across_a_products_orders(self) -> None:
        self._order(at=npt(TODAY, 9), lines=[(self.keyboard, 2)])
        self._order(at=npt(TODAY, 10), lines=[(self.mouse, 1)])
        self._order(at=npt(TODAY, 11), lines=[(self.mouse, 2)])
        self.assertEqual(self._slugs()[0], "g305")

    def test_cancelled_and_returned_orders_do_not_count(self) -> None:
        self._order(at=npt(TODAY, 9), lines=[(self.mouse, 5)], end=OrderStatus.CANCELLED)
        self._order(at=npt(TODAY, 10), lines=[(self.keyboard, 1)])
        self.assertEqual(self._slugs(), ["k380"])

    def test_products_off_the_storefront_are_left_out(self) -> None:
        self._order(at=npt(TODAY, 9), lines=[(self.mouse, 5)])
        self._order(at=npt(TODAY, 10), lines=[(self.keyboard, 1)])
        Product.objects.filter(pk=self.mouse_product.pk).update(status=ProductStatus.ARCHIVED)
        self.assertEqual(self._slugs(), ["k380"])

    def test_a_hidden_top_seller_hands_its_place_to_the_next(self) -> None:
        self._order(at=npt(TODAY, 9), lines=[(self.mouse, 5)])
        self._order(at=npt(TODAY, 10), lines=[(self.keyboard, 1)])
        Product.objects.filter(pk=self.mouse_product.pk).update(status=ProductStatus.ARCHIVED)
        self.assertEqual(self._slugs(limit="1"), ["k380"])

    def test_empty_params_mean_the_defaults(self) -> None:
        self._order(at=npt(TODAY - timedelta(days=20), 9), lines=[(self.mouse, 1)])
        self.assertEqual(self._slugs(days="", limit=""), ["g305"])  # inside the default 30 days

    def test_window_and_limit(self) -> None:
        self._order(at=npt(TODAY - timedelta(days=10), 9), lines=[(self.mouse, 5)])
        self._order(at=npt(TODAY, 10), lines=[(self.keyboard, 1)])
        self._order(at=npt(TODAY, 11), lines=[(self.variant, 1)])
        # One unit each inside 7 days: the laptop's revenue puts it first.
        self.assertEqual(self._slugs(days="7"), [self.product.slug, "k380"])
        self.assertEqual(self._slugs(), ["g305", self.product.slug, "k380"])  # default 30 days
        self.assertEqual(self._slugs(limit="1"), ["g305"])

    def test_returns_cards_and_no_sales_figures(self) -> None:
        self._order(at=npt(TODAY, 9), lines=[(self.mouse, 2)])
        response = self._get()
        self.assertTrue(response.data["success"])
        card = response.data["data"][0]
        listing = self.client.get(reverse("v1:inventory:public-product-list")).data["data"]
        self.assertEqual(set(card), set(listing[0]))  # the inventory ProductCard, exactly
        self.assertNotIn("units", card)
        self.assertNotIn("revenue", card)

    def test_no_sales_is_an_empty_list(self) -> None:
        response = self._get()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"], [])

    def test_public_cached_and_ignores_a_token(self) -> None:
        self._order(at=npt(TODAY, 9), lines=[(self.mouse, 1)])
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer not-a-real-token")
        response = self._get(client)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Cache-Control"], "public, max-age=60")
        self.assertEqual(self._get(self.client_c).status_code, status.HTTP_200_OK)

    def test_days_and_limit_are_validated(self) -> None:
        for params in ({"days": "0"}, {"days": "91"}, {"days": "x"}, {"limit": "0"}, {"limit": "25"}):
            with self.subTest(**params):
                response = self._get(**params)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertFalse(response.data["success"])
                self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
                self.assertIn(next(iter(params)), response.data["error"]["details"])
                self.assertNotIn("Cache-Control", response)

    def test_query_count_does_not_grow_with_the_strip(self) -> None:
        self._order(at=npt(TODAY, 9), lines=[(self.mouse, 1)])
        with CaptureQueriesContext(connection) as one:
            self._get()
        self._order(at=npt(TODAY, 10), lines=[(self.keyboard, 1)])
        self._order(at=npt(TODAY, 11), lines=[(self.variant, 1)])
        with CaptureQueriesContext(connection) as three:
            self.assertEqual(len(self._get().data["data"]), 3)
        self.assertEqual(len(one), len(three))
