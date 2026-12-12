"""Query-shape regressions for the public catalogue (2026-12-11 performance pass).

The listing no longer aggregates variant prices over a join or de-duplicates
with ``DISTINCT``; the price orderings use a correlated subquery instead, the
category filter is an inline subquery, and the image stream reads its
visibility gate with the image row. These tests pin the behaviour those
changes must keep and the query costs they bought.
"""

from __future__ import annotations

from decimal import Decimal

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework import status

from inventory import services
from inventory.models import Category, ProductImage, ProductVariant
from inventory.tests.factories import uploaded_png
from inventory.tests.test_listing_filters import ListingFilterBase


class ListingQueryPathTests(ListingFilterBase):
    def _add_second_variant(self, price: str) -> ProductVariant:
        return services.create_variant(
            actor=self.admin,
            product=self.asus,
            sku="ZEP-32",
            price=Decimal(price),
            attribute_values=[self.taxonomy["ram_32"]],
        )

    def test_a_product_matching_through_several_variants_is_listed_once(self) -> None:
        """No ``DISTINCT`` is needed: every multi-valued filter is an Exists()."""
        self._add_second_variant("260000.00")
        ram_values = f"{self.taxonomy['ram_16'].id},{self.taxonomy['ram_32'].id}"
        response = self._list(q="zephyrus", values=ram_values, price_min="100000", in_stock="false")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        slugs = [row["slug"] for row in response.data["data"]]
        self.assertEqual(slugs, ["zephyrus-g14"])
        self.assertEqual(response.data["meta"]["count"], 1)

    def test_every_listed_product_appears_once_across_pages(self) -> None:
        self._add_second_variant("260000.00")
        response = self._list(page_size="100")
        slugs = [row["slug"] for row in response.data["data"]]
        self.assertEqual(len(slugs), len(set(slugs)))
        self.assertEqual(response.data["meta"]["count"], len(slugs))

    def test_price_orderings_use_the_lowest_active_variant(self) -> None:
        # Asus: 250000 and 150000 → lowest 150000, below Lenovo's 180000.
        self._add_second_variant("150000.00")
        self.assertEqual(self._slugs(ordering="price_asc"), ["zephyrus-g14", "thinkpad-x1"])
        self.assertEqual(self._slugs(ordering="price_desc"), ["thinkpad-x1", "zephyrus-g14"])

    def test_an_inactive_variant_does_not_set_the_price_order(self) -> None:
        cheap = self._add_second_variant("1000.00")
        ProductVariant.objects.filter(pk=cheap.pk).update(is_active=False)
        # Asus is priced by its active 250000 variant, above Lenovo's 180000.
        self.assertEqual(self._slugs(ordering="price_asc"), ["thinkpad-x1", "zephyrus-g14"])

    def test_the_category_subtree_costs_no_query_of_its_own(self) -> None:
        """Facets apply the category filter once per group; it used to look the
        category's children and grandchildren up again every time."""

        def facet_queries() -> int:
            with CaptureQueriesContext(connection) as captured:
                response = self._list(category="laptops", include_facets="true")
            self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
            return len(captured)

        before = facet_queries()
        laptops = self.taxonomy["category"]
        child = Category.objects.create(
            department=laptops.department,
            product_type=laptops.product_type,
            parent=laptops,
            name="Gaming",
            slug="gaming",
        )
        Category.objects.create(
            department=laptops.department, product_type=laptops.product_type, parent=child, name="Thin", slug="thin"
        )
        self.assertEqual(facet_queries(), before)

    def test_a_product_in_a_grandchild_category_is_listed_under_the_root(self) -> None:
        laptops = self.taxonomy["category"]
        child = Category.objects.create(
            department=laptops.department,
            product_type=laptops.product_type,
            parent=laptops,
            name="Gaming",
            slug="gaming",
        )
        grandchild = Category.objects.create(
            department=laptops.department, product_type=laptops.product_type, parent=child, name="Thin", slug="thin"
        )
        self.lenovo.category = grandchild
        self.lenovo.save(update_fields=["category"])
        self.assertCountEqual(self._slugs(category="laptops"), ["zephyrus-g14", "thinkpad-x1"])
        self.assertEqual(self._slugs(category="thin"), ["thinkpad-x1"])


class ProductImageStreamQueryTests(ListingFilterBase):
    def _image_url(self, product) -> str:
        image = ProductImage.objects.get(product=product, is_primary=True)
        return reverse("v1:inventory:image-file", kwargs={"pk": image.pk})

    def test_a_public_image_costs_one_query(self) -> None:
        url = self._image_url(self.asus)
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(captured), 1, [query["sql"] for query in captured])

    def test_a_draft_products_image_is_absent_to_the_public(self) -> None:
        draft = services.create_product(
            actor=self.admin,
            name="Draft",
            slug="draft",
            brand=self.taxonomy["brand"],
            category=self.taxonomy["category"],
        )
        image = ProductImage.objects.create(
            product=draft, image=uploaded_png("draft.png"), alt_text="d", is_primary=True
        )
        response = self.client.get(reverse("v1:inventory:image-file", kwargs={"pk": image.pk}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
