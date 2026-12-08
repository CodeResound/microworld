"""Storefront cards and detail carry what a card needs to act (ROADMAP.md §18 Phase 2).

Requests 2.1 (default variant), 2.2 (price range), 2.3 (rating copy), 2.11
(related products as cards) and 2.12 (category and brand landing content).
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from authenticate.constants import AuthorityType
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from inventory.models import Brand, Category, Product
from inventory.selectors import get_published_products_by_ids
from inventory.serializers import ProductCardSerializer
from inventory.services import create_variant, link_related, published_product_cards
from inventory.tests.factories import make_product, make_taxonomy, make_user


class StorefrontCardTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("admin-cards", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, self.default = make_product(self.taxonomy, self.admin, price="150000.00")
        self.dearer = create_variant(
            actor=self.admin,
            product=self.product,
            sku="ZEP-G14-32",
            price=Decimal("210000.00"),
            attribute_values=[self.taxonomy["ram_32"]],
        )
        self.cheaper = create_variant(
            actor=self.admin,
            product=self.product,
            sku="ZEP-G14-8",
            price=Decimal("120000.00"),
            attribute_values=[],
        )

    def _card(self) -> dict:
        response = self.client.get(reverse("v1:inventory:public-product-list"))
        return next(row for row in response.data["data"] if row["slug"] == self.product.slug)

    def test_card_names_the_default_variant_and_the_price_range(self) -> None:
        card = self._card()
        self.assertEqual(card["default_variant"], str(self.default.id))
        self.assertEqual(card["price"], "150000.00")  # the default variant's, unchanged
        self.assertEqual((card["price_min"], card["price_max"]), ("120000.00", "210000.00"))

    def test_price_range_ignores_inactive_variants(self) -> None:
        self.cheaper.is_active = False
        self.cheaper.save()
        card = self._card()
        self.assertEqual((card["price_min"], card["price_max"]), ("150000.00", "210000.00"))

    def test_card_rating_comes_from_the_copy_on_the_product(self) -> None:
        self.assertEqual((self._card()["rating_average"], self._card()["rating_count"]), (None, 0))
        Product.objects.filter(pk=self.product.pk).update(rating_average=Decimal("4.25"), rating_count=4)
        card = self._card()
        self.assertEqual((card["rating_average"], card["rating_count"]), (4.3, 4))  # halves round up

    def test_detail_marks_the_default_variant(self) -> None:
        response = self.client.get(reverse("v1:inventory:public-product-detail", args=[self.product.slug]))
        flags = {row["sku"]: row["is_default"] for row in response.data["data"]["variants"]}
        self.assertEqual(flags, {"ZEP-G14-16": True, "ZEP-G14-32": False, "ZEP-G14-8": False})
        self.assertEqual(response.data["data"]["rating_count"], 0)


class RelatedCardTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("admin-related", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, _ = make_product(self.taxonomy, self.admin)

    def _relate(self, count: int) -> None:
        start = Product.objects.count()
        for index in range(count):
            other, _ = make_product(
                self.taxonomy,
                self.admin,
                name=f"Hub {start + index}",
                slug=f"hub-{start + index}",
                sku=f"HUB-{start + index}",
            )
            link_related(actor=self.admin, from_product=self.product, to_product=other, relation="accessory")

    def _detail(self):
        return self.client.get(reverse("v1:inventory:public-product-detail", args=[self.product.slug]))

    def test_related_entries_are_full_cards(self) -> None:
        self._relate(1)
        related = self._detail().data["data"]["related"][0]
        for field in (
            "id",
            "product_id",
            "name",
            "slug",
            "brand_name",
            "relation",
            "primary_image",
            "price",
            "price_min",
            "availability",
            "default_variant",
        ):
            self.assertIn(field, related)
        self.assertEqual(related["id"], related["product_id"])
        self.assertIsNotNone(related["primary_image"])

    def test_related_cards_cost_no_query_per_card(self) -> None:
        self._relate(1)
        with CaptureQueriesContext(connection) as one:
            self._detail()
        self._relate(3)
        with CaptureQueriesContext(connection) as four:
            response = self._detail()
        self.assertEqual(len(response.data["data"]["related"]), 4)
        self.assertEqual(len(four), len(one))


class LandingContentTests(APITestCase):
    def setUp(self) -> None:
        self.taxonomy = make_taxonomy()
        Category.objects.filter(pk=self.taxonomy["category"].pk).update(description="Portable computers.")
        Brand.objects.filter(pk=self.taxonomy["brand"].pk).update(description="Taiwanese hardware maker.")

    def test_navigation_and_brand_list_carry_descriptions(self) -> None:
        nav = self.client.get(reverse("v1:inventory:public-navigation")).data["data"]
        self.assertEqual(nav[0]["categories"][0]["description"], "Portable computers.")
        brands = self.client.get(reverse("v1:inventory:public-brand-list")).data["data"]
        self.assertEqual(brands[0]["description"], "Taiwanese hardware maker.")

    def test_brand_detail_by_slug(self) -> None:
        response = self.client.get(reverse("v1:inventory:public-brand-detail", args=["asus"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        self.assertEqual(
            response.data["data"],
            {
                "id": str(self.taxonomy["brand"].id),
                "name": "Asus",
                "slug": "asus",
                "logo_url": None,
                "description": "Taiwanese hardware maker.",
                "meta_title": "",
                "meta_description": "",
            },
        )
        self.assertEqual(response["Cache-Control"], "public, max-age=60")

    def test_brand_detail_hides_unknown_and_inactive_brands(self) -> None:
        missing = self.client.get(reverse("v1:inventory:public-brand-detail", args=["nokia"]))
        self.assertEqual(missing.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(missing.data["error"]["code"], "NOT_FOUND")
        Brand.objects.filter(pk=self.taxonomy["brand"].pk).update(is_active=False)
        hidden = self.client.get(reverse("v1:inventory:public-brand-detail", args=["asus"]))
        self.assertEqual(hidden.status_code, status.HTTP_404_NOT_FOUND)

    def test_brand_detail_ignores_a_token(self) -> None:
        self.client.credentials(HTTP_AUTHORIZATION="Bearer not-a-jwt")
        response = self.client.get(reverse("v1:inventory:public-brand-detail", args=["asus"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class PublishedProductCardsServiceTests(APITestCase):
    """``services.published_product_cards``: the card shape other apps snapshot (notifications)."""

    def setUp(self) -> None:
        self.admin = make_user("admin-card-service", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.first, _ = make_product(self.taxonomy, self.admin)
        self.second, _ = make_product(self.taxonomy, self.admin, name="Blade 14", slug="blade-14", sku="BL-14")
        self.draft, _ = make_product(self.taxonomy, self.admin, name="Draft", slug="draft", sku="DR-1", publish=False)

    def test_cards_are_the_serializer_shape_in_the_order_given_without_unpublished_ids(self) -> None:
        unknown = str(uuid.uuid4())
        wanted = [str(self.second.pk), str(self.draft.pk), unknown, str(self.first.pk)]

        cards = published_product_cards(wanted)

        expected = ProductCardSerializer(get_published_products_by_ids(wanted), many=True).data
        self.assertEqual(cards, [dict(card) for card in expected])
        self.assertEqual([card["id"] for card in cards], [str(self.second.pk), str(self.first.pk)])
        self.assertTrue(all(type(card) is dict for card in cards))

    def test_query_count_does_not_grow_with_the_number_of_cards(self) -> None:
        with CaptureQueriesContext(connection) as one:
            published_product_cards([str(self.first.pk)])
        with CaptureQueriesContext(connection) as two:
            published_product_cards([str(self.first.pk), str(self.second.pk)])
        self.assertEqual(len(one), len(two))
