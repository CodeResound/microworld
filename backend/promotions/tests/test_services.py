"""The deal rules (concepts/promotions.txt, pricing rules 1 and 2) at the service
and provider level, and the deal on cards, variants, cart lines and orders."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from inventory.models import ProductVariant
from inventory.selectors import live_deals
from inventory.tests.factories import make_product
from orders.models import OrderItem
from orders.tests.test_orders import OrdersBase
from rest_framework import status
from rest_framework.test import APIClient

from promotions.constants import CampaignState
from promotions.models import Campaign, CampaignItem
from promotions.selectors import campaign_state


def _campaign(code: str, *, start, end, published: bool = True) -> Campaign:
    return Campaign.objects.create(
        name=f"Campaign {code}", code=code, starts_at=start, ends_at=end, is_published=published
    )


class DealRuleTests(OrdersBase):
    def setUp(self) -> None:
        super().setUp()
        self.now = timezone.now()
        self.live = _campaign("LIVE-ONE", start=self.now - timedelta(hours=1), end=self.now + timedelta(days=1))
        CampaignItem.objects.create(campaign=self.live, variant=self.variant, deal_price=Decimal("229000.00"))

    def test_window_start_inclusive_end_exclusive(self) -> None:
        self.assertIn(self.variant.id, live_deals([self.variant.id], at=self.live.starts_at))
        self.assertNotIn(self.variant.id, live_deals([self.variant.id], at=self.live.ends_at))
        self.assertEqual(campaign_state(self.live, self.live.ends_at), CampaignState.ENDED)
        self.assertEqual(
            campaign_state(self.live, self.live.starts_at - timedelta(seconds=1)), CampaignState.SCHEDULED
        )

    def test_unpublished_campaign_prices_nothing(self) -> None:
        Campaign.objects.filter(pk=self.live.pk).update(is_published=False)
        self.assertEqual(live_deals([self.variant.id]), {})

    def test_lowest_deal_wins_an_overlap(self) -> None:
        # Two published campaigns on one variant (a write race the API refuses).
        other = _campaign("AAA-OTHER", start=self.now - timedelta(hours=1), end=self.now + timedelta(days=2))
        CampaignItem.objects.create(campaign=other, variant=self.variant, deal_price=Decimal("219000.00"))
        self.assertEqual(live_deals([self.variant.id])[self.variant.id].campaign_code, "AAA-OTHER")

    def test_a_deal_at_or_above_the_regular_price_does_not_apply(self) -> None:
        ProductVariant.objects.filter(pk=self.variant.pk).update(price=Decimal("229000.00"))
        response = APIClient().get(reverse("v1:inventory:public-product-detail", args=[self.product.slug]))
        self.assertIsNone(response.data["data"]["deal"])
        self.assertIsNone(response.data["data"]["variants"][0]["deal"])

    def test_card_and_variant_carry_the_deal(self) -> None:
        response = APIClient().get(reverse("v1:inventory:public-product-detail", args=[self.product.slug]))
        data = response.data["data"]
        self.assertEqual(data["price"], "250000.00")  # the regular price stays the card's price
        deal = data["deal"]
        self.assertEqual(deal["price"], "229000.00")
        self.assertEqual(deal["code"], "LIVE-ONE")
        self.assertEqual(deal["campaign"], "Campaign LIVE-ONE")
        self.assertTrue(deal["ends_at"].endswith("Z"))
        self.assertIn("display", deal["ends_at_bs"])
        self.assertEqual(data["variants"][0]["deal"], deal)

    def test_listing_reads_deals_once(self) -> None:
        url = reverse("v1:inventory:public-product-list")
        with CaptureQueriesContext(connection) as one:
            first = APIClient().get(url)
        self.assertEqual(first.data["data"][0]["deal"]["price"], "229000.00")
        for index in range(3):
            _product, variant = make_product(
                self.taxonomy, self.staff, name=f"P{index}", slug=f"p-{index}", sku=f"P-{index}", price="5000.00"
            )
            CampaignItem.objects.create(campaign=self.live, variant=variant, deal_price=Decimal("4000.00"))
        with CaptureQueriesContext(connection) as four:
            rows = APIClient().get(url).data["data"]
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(row["deal"] for row in rows))
        self.assertEqual(len(one), len(four))

    def test_cart_charges_the_deal_and_checkout_snapshots_it(self) -> None:
        self._fill_cart(quantity=2)
        cart = self.client_c.get(reverse("v1:orders:cart")).data["data"]
        line = cart["items"][0]
        self.assertEqual(line["unit_price"], "229000.00")
        self.assertEqual(line["regular_price"], "250000.00")
        self.assertEqual(line["line_total"], "458000.00")
        self.assertEqual(line["deal"]["code"], "LIVE-ONE")
        self.assertEqual(cart["total"], "458000.00")
        self.assertEqual(cart["orderable_total"], "458000.00")
        response = self._checkout()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        order = response.data["data"]
        self.assertEqual(order["subtotal"], "458000.00")
        item = order["items"][0]
        self.assertEqual(item["unit_price"], "229000.00")
        self.assertEqual(item["regular_unit_price"], "250000.00")
        self.assertEqual(item["campaign_code"], "LIVE-ONE")
        self.assertEqual(item["campaign_name"], "Campaign LIVE-ONE")

    def test_checkout_refuses_a_total_from_before_the_deal_ended(self) -> None:
        self._fill_cart(quantity=1)
        shown = self.client_c.get(reverse("v1:orders:cart")).data["data"]["orderable_total"]
        Campaign.objects.filter(pk=self.live.pk).update(ends_at=self.now - timedelta(seconds=1))
        response = self._checkout(expected_total=shown)
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], "ORDERS_CHECKOUT_PRICE_CHANGED")
        self.assertEqual(response.data["error"]["details"]["current_total"], ["250000.00"])

    def test_staff_placed_order_charges_the_deal(self) -> None:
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
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        line = OrderItem.objects.get(order_id=response.data["data"]["id"])
        self.assertEqual((line.unit_price, line.regular_unit_price), (Decimal("229000.00"), Decimal("250000.00")))
        self.assertEqual(line.campaign_code, "LIVE-ONE")

    def test_order_without_a_deal_has_a_blank_snapshot(self) -> None:
        Campaign.objects.filter(pk=self.live.pk).update(is_published=False)
        self._fill_cart(quantity=1)
        item = self._checkout().data["data"]["items"][0]
        self.assertEqual(item["unit_price"], item["regular_unit_price"])
        self.assertEqual((item["campaign_code"], item["campaign_name"]), ("", ""))
