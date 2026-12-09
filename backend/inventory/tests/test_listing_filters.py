"""Storefront listing filters, sorts and facets (ROADMAP.md §18 Phase 3).

Requests 2.4 (rating and popularity sorts), 2.5 (on sale), 2.6 (numeric facet
bounds), 2.7 (attribute facets without a category), 2.8 (disjunctive facet
counts), 2.9 (release year) and 2.15 (department).
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from authenticate.constants import AuthorityType
from core.nepal.calendar import nepal_today
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from inventory import services
from inventory.models import (
    Attribute,
    AttributeValue,
    Brand,
    Category,
    Department,
    Product,
    ProductAttributeValue,
    ProductImage,
    ProductType,
    ProductVariant,
    ProductViewDaily,
)
from inventory.tests.factories import make_product, make_taxonomy, make_user, uploaded_png


def _product_of_another_type(category: Category, actor: object, *, name: str, slug: str) -> Product:
    """A published product whose type has no attributes (no variant coordinates)."""
    product = services.create_product(
        actor=actor, name=name, slug=slug, brand=Brand.objects.get(slug="asus"), category=category
    )
    services.create_variant(actor=actor, product=product, sku=slug.upper(), price=Decimal("60000.00"))
    ProductImage.objects.create(product=product, image=uploaded_png(f"{slug}.png"), alt_text=name, is_primary=True)
    services.publish_product(actor=actor, product=product)
    return product


class ListingFilterBase(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("admin-listing", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()  # Computing > Laptops (type Laptop), brand Asus
        self.asus, self.asus_variant = make_product(
            self.taxonomy, self.admin, name="Zephyrus G14", slug="zephyrus-g14", sku="ZEP-16", price="250000.00"
        )
        self.lenovo_brand = Brand.objects.create(name="Lenovo", slug="lenovo")
        self.taxonomy["brand"] = self.lenovo_brand
        self.lenovo, self.lenovo_variant = make_product(
            self.taxonomy,
            self.admin,
            name="ThinkPad X1",
            slug="thinkpad-x1",
            sku="TPX1-32",
            price="180000.00",
            ram_value=self.taxonomy["ram_32"],
        )

    def _list(self, **params: str):
        return self.client.get(reverse("v1:inventory:public-product-list"), params)

    def _slugs(self, **params: str) -> list[str]:
        response = self._list(**params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return [row["slug"] for row in response.data["data"]]


class NewFilterTests(ListingFilterBase):
    def test_on_sale_means_an_active_variant_below_its_compare_at_price(self) -> None:
        ProductVariant.objects.filter(pk=self.asus_variant.pk).update(compare_at_price=Decimal("270000.00"))
        self.assertEqual(self._slugs(on_sale="true"), ["zephyrus-g14"])
        ProductVariant.objects.filter(pk=self.asus_variant.pk).update(is_active=False)
        self.assertEqual(self._slugs(on_sale="true"), [])

    def test_release_year_exact_and_minimum(self) -> None:
        Product.objects.filter(pk=self.asus.pk).update(release_year=2024)
        Product.objects.filter(pk=self.lenovo.pk).update(release_year=2026)
        self.assertEqual(self._slugs(release_year="2024"), ["zephyrus-g14"])
        self.assertEqual(self._slugs(release_year_min="2025"), ["thinkpad-x1"])

    def test_bad_year_and_unknown_department_are_validation_errors(self) -> None:
        response = self._list(release_year="24", department="nowhere")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(set(response.data["error"]["details"]), {"release_year", "department"})

    def test_department_lists_every_category_under_it(self) -> None:
        audio = Department.objects.create(name="Audio", slug="audio", display_order=2)
        headphones = Category.objects.create(
            department=audio,
            product_type=ProductType.objects.create(name="Headphones"),
            name="Headphones",
            slug="headphones",
        )
        _product_of_another_type(headphones, self.admin, name="WH-1000XM6", slug="wh-1000xm6")
        self.assertEqual(sorted(self._slugs(department="computing")), ["thinkpad-x1", "zephyrus-g14"])
        self.assertEqual(self._slugs(department="audio"), ["wh-1000xm6"])


class NewSortTests(ListingFilterBase):
    def test_rating_sort_puts_unrated_products_last(self) -> None:
        third, _ = make_product(self.taxonomy, self.admin, name="Legion 5", slug="legion-5", sku="LEG-5")
        Product.objects.filter(pk=self.asus.pk).update(rating_average=Decimal("4.00"), rating_count=10)
        Product.objects.filter(pk=self.lenovo.pk).update(rating_average=Decimal("4.00"), rating_count=30)
        self.assertEqual(self._slugs(ordering="rating"), ["thinkpad-x1", "zephyrus-g14", "legion-5"])

    def test_popular_sort_counts_the_last_thirty_days_only(self) -> None:
        today = nepal_today()
        ProductViewDaily.objects.create(product=self.asus, day=today, count=5)
        ProductViewDaily.objects.create(product=self.asus, day=today - timedelta(days=29), count=5)
        ProductViewDaily.objects.create(product=self.lenovo, day=today - timedelta(days=30), count=500)
        ProductViewDaily.objects.create(product=self.lenovo, day=today - timedelta(days=1), count=8)
        self.assertEqual(self._slugs(ordering="popular"), ["zephyrus-g14", "thinkpad-x1"])  # 10 vs 8

    def test_every_accepted_ordering_is_implemented(self) -> None:
        """The view's vocabulary and the selector's branches cannot drift
        (ROADMAP.md §11.6): an accepted value with no branch raises."""
        from inventory.constants import CURATED_ORDERING, PUBLIC_ORDERINGS

        for ordering in PUBLIC_ORDERINGS:
            if ordering == CURATED_ORDERING:
                continue  # needs ?collection=, covered by the collection tests
            with self.subTest(ordering=ordering):
                self.assertEqual(self._list(ordering=ordering).status_code, status.HTTP_200_OK)

    def test_unknown_ordering_lists_the_accepted_ones(self) -> None:
        response = self._list(ordering="cheapest")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("rating", response.data["error"]["details"]["ordering"][0])


class DisjunctiveFacetTests(ListingFilterBase):
    def _facets(self, **params: str) -> dict:
        response = self._list(include_facets="true", **params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return response.data["meta"]["facets"]

    def test_a_ticked_brand_keeps_its_siblings(self) -> None:
        facets = self._facets(category="laptops", brands="asus")
        self.assertEqual(self._slugs(category="laptops", brands="asus"), ["zephyrus-g14"])
        self.assertEqual({row["slug"]: row["product_count"] for row in facets["brands"]}, {"asus": 1, "lenovo": 1})

    def test_other_groups_still_narrow_the_brand_counts(self) -> None:
        facets = self._facets(category="laptops", values=str(self.taxonomy["ram_32"].id))
        self.assertEqual([row["slug"] for row in facets["brands"]], ["lenovo"])

    def test_a_ticked_value_keeps_the_other_values_of_its_attribute(self) -> None:
        facets = self._facets(category="laptops", values=str(self.taxonomy["ram_16"].id))
        ram = next(row for row in facets["attributes"] if row["code"] == "ram")
        self.assertEqual({row["value_text"]: row["product_count"] for row in ram["values"]}, {"16": 1, "32": 1})

    def test_numeric_attributes_report_their_bounds(self) -> None:
        facets = self._facets(category="laptops")
        ram = next(row for row in facets["attributes"] if row["code"] == "ram")
        self.assertEqual((ram["min"], ram["max"]), ("16.000", "32.000"))
        panel = next((row for row in facets["attributes"] if row["code"] == "panel"), None)
        self.assertTrue(panel is None or "min" not in panel)  # text attributes carry no bounds

    def test_price_bounds_ignore_the_price_filter(self) -> None:
        facets = self._facets(category="laptops", price_min="200000")
        self.assertEqual(facets["price"], {"min": "180000.00", "max": "250000.00"})

    def test_facet_queries_do_not_grow_with_filterable_attributes(self) -> None:
        """One grouped query counts every attribute the request does not filter
        on; only a filtered attribute adds its own (ROADMAP.md §3.6)."""

        def facet_queries(**params: str) -> int:
            with CaptureQueriesContext(connection) as captured:
                self._facets(category="laptops", **params)
            return len(captured)

        ram_filter = {"values": str(self.taxonomy["ram_16"].id)}
        before = facet_queries()
        filtered_before = facet_queries(**ram_filter)
        ram = self.taxonomy["ram_16"].attribute
        for index in range(6):
            extra = Attribute.objects.create(
                product_type=ram.product_type,
                name=f"Extra {index}",
                code=f"extra_{index}",
                value_type=ram.value_type,
                is_filterable=True,
                display_order=10 + index,
            )
            value = AttributeValue.objects.create(attribute=extra, value_text="1", value_number=Decimal("1"))
            ProductAttributeValue.objects.create(product=self.asus, attribute=extra, attribute_value=value)
        self.assertEqual(facet_queries(), before)
        facets = self._facets(category="laptops")
        self.assertEqual(len([row for row in facets["attributes"] if row["code"].startswith("extra_")]), 6)
        # A filtered attribute costs its own query, whatever else the type has.
        self.assertEqual(facet_queries(**ram_filter), filtered_before)

    def test_a_search_gets_attribute_facets_when_results_share_a_type(self) -> None:
        facets = self._facets(q="i")  # Zephyrus and ThinkPad, both Laptop
        self.assertIn("ram", [row["code"] for row in facets["attributes"]])

    def test_a_search_across_types_gets_no_attribute_facets(self) -> None:
        headphones = Category.objects.create(
            department=self.taxonomy["department"],
            product_type=ProductType.objects.create(name="Headphones"),
            name="Headphones",
            slug="headphones",
        )
        _product_of_another_type(headphones, self.admin, name="Pixel Buds", slug="pixel-buds")
        facets = self._facets(q="i")
        self.assertEqual(facets["attributes"], [])
        self.assertEqual(len(facets["brands"]), 2)
