"""Public storefront tests: navigation, listing filters, facets, detail, search, media."""

from __future__ import annotations

from decimal import Decimal

from authenticate.constants import AuthorityType
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from inventory.constants import StockMovementReason
from inventory.models import Department
from inventory.services import (
    create_variant,
    link_related,
    record_stock_movement,
    set_product_attribute_values,
)
from inventory.tests.factories import make_product, make_taxonomy, make_user


class PublicStorefrontTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adminw", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.published, self.variant = make_product(self.taxonomy, self.admin)
        self.draft, _ = make_product(
            self.taxonomy,
            self.admin,
            name="TUF A15",
            slug="tuf-a15",
            sku="TUF-A15",
            publish=False,
        )
        self.expensive, _ = make_product(
            self.taxonomy,
            self.admin,
            name="ProArt Studiobook",
            slug="proart-studiobook",
            sku="PROART-32",
            price="400000.00",
            ram_value=self.taxonomy["ram_32"],
        )

    def test_navigation_shows_only_active(self) -> None:
        Department.objects.create(name="Hidden", slug="hidden", is_active=False)
        response = self.client.get(reverse("v1:inventory:public-navigation"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        slugs = [row["slug"] for row in response.data["data"]]
        self.assertIn("computing", slugs)
        self.assertNotIn("hidden", slugs)

    def test_listing_excludes_drafts(self) -> None:
        response = self.client.get(reverse("v1:inventory:public-product-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        slugs = [row["slug"] for row in response.data["data"]]
        self.assertIn("zephyrus-g14", slugs)
        self.assertNotIn("tuf-a15", slugs)
        self.assertEqual(response.data["meta"]["count"], 2)

    def test_listing_card_shape(self) -> None:
        response = self.client.get(reverse("v1:inventory:public-product-list"))
        card = next(row for row in response.data["data"] if row["slug"] == "zephyrus-g14")
        self.assertEqual(card["price"], "250000.00")
        self.assertEqual(card["availability"], "in_stock")
        self.assertEqual(card["brand_name"], "Asus")
        self.assertTrue(card["primary_image"]["url"].endswith("/file/"))
        self.assertNotIn("cost_price", card)

    def test_price_range_filter(self) -> None:
        response = self.client.get(
            reverse("v1:inventory:public-product-list"), {"price_min": "300000", "price_max": "500000"}
        )
        slugs = [row["slug"] for row in response.data["data"]]
        self.assertEqual(slugs, ["proart-studiobook"])

    def test_price_filter_validation(self) -> None:
        response = self.client.get(reverse("v1:inventory:public-product-list"), {"price_min": "cheap"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("price_min", response.data["error"]["details"])

    def test_category_filter_includes_descendants(self) -> None:
        response = self.client.get(reverse("v1:inventory:public-product-list"), {"category": "laptops"})
        self.assertEqual(response.data["meta"]["count"], 2)
        response = self.client.get(reverse("v1:inventory:public-product-list"), {"category": "nope"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_attribute_value_filter(self) -> None:
        response = self.client.get(
            reverse("v1:inventory:public-product-list"), {"values": str(self.taxonomy["ram_32"].id)}
        )
        slugs = [row["slug"] for row in response.data["data"]]
        self.assertEqual(slugs, ["proart-studiobook"])

    def test_product_level_attribute_filter(self) -> None:
        set_product_attribute_values(
            actor=self.admin, product=self.published, attribute_values=[self.taxonomy["panel_ips"]]
        )
        response = self.client.get(
            reverse("v1:inventory:public-product-list"), {"values": str(self.taxonomy["panel_ips"].id)}
        )
        slugs = [row["slug"] for row in response.data["data"]]
        self.assertEqual(slugs, ["zephyrus-g14"])

    def test_search_query_matches_name_and_brand(self) -> None:
        response = self.client.get(reverse("v1:inventory:public-product-list"), {"q": "proart"})
        self.assertEqual(response.data["meta"]["count"], 1)
        response = self.client.get(reverse("v1:inventory:public-product-list"), {"q": "asus"})
        self.assertEqual(response.data["meta"]["count"], 2)

    def test_ordering_price_asc(self) -> None:
        response = self.client.get(reverse("v1:inventory:public-product-list"), {"ordering": "price_asc"})
        prices = [Decimal(row["price"]) for row in response.data["data"]]
        self.assertEqual(prices, sorted(prices))

    def test_facets_in_meta(self) -> None:
        response = self.client.get(
            reverse("v1:inventory:public-product-list"),
            {"category": "laptops", "include_facets": "true"},
        )
        facets = response.data["meta"]["facets"]
        self.assertEqual(facets["brands"][0]["slug"], "asus")
        self.assertEqual(facets["brands"][0]["product_count"], 2)
        self.assertEqual(facets["price"]["min"], "250000.00")
        ram_facet = next(f for f in facets["attributes"] if f["code"] == "ram")
        counts = {row["value_text"]: row["product_count"] for row in ram_facet["values"]}
        self.assertEqual(counts, {"16": 1, "32": 1})

    def test_detail_by_slug(self) -> None:
        other, _ = make_product(
            self.taxonomy, self.admin, name="Accessory Hub", slug="accessory-hub", sku="ACC-HUB", price="5000.00"
        )
        link_related(actor=self.admin, from_product=self.published, to_product=other, relation="accessory")
        response = self.client.get(reverse("v1:inventory:public-product-detail", args=["zephyrus-g14"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data["data"]
        self.assertEqual(data["variants"][0]["sku"], "ZEP-G14-16")
        self.assertNotIn("cost_price", data["variants"][0])
        self.assertNotIn("stock_cached", data["variants"][0])
        self.assertEqual(data["related"][0]["slug"], "accessory-hub")

    def test_detail_hides_unpublished(self) -> None:
        response = self.client.get(reverse("v1:inventory:public-product-detail", args=["tuf-a15"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(response.data["success"])

    def test_autocomplete_bounded_and_min_length(self) -> None:
        response = self.client.get(reverse("v1:inventory:public-autocomplete"), {"q": "z"})
        self.assertEqual(response.data["data"], {"products": [], "categories": [], "brands": []})
        response = self.client.get(reverse("v1:inventory:public-autocomplete"), {"q": "zeph"})
        suggestion = response.data["data"]["products"][0]
        self.assertEqual(set(suggestion), {"id", "name", "slug", "category_slug", "primary_image", "price"})
        self.assertEqual(
            (suggestion["name"], suggestion["slug"], suggestion["price"]),
            ("Zephyrus G14", "zephyrus-g14", "250000.00"),
        )
        self.assertEqual(
            suggestion["primary_image"]["url"], f"/api/v1/inventory/images/{self.published.images.first().id}/file/"
        )

    def test_autocomplete_suggests_active_categories_and_brands(self) -> None:
        response = self.client.get(reverse("v1:inventory:public-autocomplete"), {"q": "as"})
        self.assertEqual(response.data["data"]["brands"], [{"name": "Asus", "slug": "asus"}])
        response = self.client.get(reverse("v1:inventory:public-autocomplete"), {"q": "lapt"})
        self.assertEqual(response.data["data"]["categories"], [{"name": "Laptops", "slug": "laptops"}])
        self.taxonomy["category"].is_active = False
        self.taxonomy["category"].save()
        response = self.client.get(reverse("v1:inventory:public-autocomplete"), {"q": "lapt"})
        self.assertEqual(response.data["data"]["categories"], [])

    def test_image_file_streams_published_only(self) -> None:
        image = self.published.images.first()
        response = self.client.get(reverse("v1:inventory:image-file", args=[image.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Cache-Control"], "public, max-age=86400")
        draft_image = self.draft.images.first()
        response = self.client.get(reverse("v1:inventory:image-file", args=[draft_image.id]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_staff_can_preview_draft_images(self) -> None:
        from inventory.tests.factories import token_for

        draft_image = self.draft.images.first()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")
        response = self.client.get(reverse("v1:inventory:image-file", args=[draft_image.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.client.credentials()

    def test_public_detail_includes_seo_fields(self) -> None:
        response = self.client.get(reverse("v1:inventory:public-product-detail", args=["zephyrus-g14"]))
        self.assertIn("meta_title", response.data["data"])
        self.assertIn("meta_description", response.data["data"])

    def test_public_endpoints_require_no_auth(self) -> None:
        for name, args in (
            ("public-navigation", []),
            ("public-brand-list", []),
            ("public-product-list", []),
            ("public-autocomplete", []),
        ):
            response = self.client.get(reverse(f"v1:inventory:{name}", args=args))
            self.assertEqual(response.status_code, status.HTTP_200_OK, name)

    def test_archived_product_leaves_storefront(self) -> None:
        from inventory.services import archive_product

        archive_product(actor=self.admin, product=self.published)
        response = self.client.get(reverse("v1:inventory:public-product-list"))
        slugs = [row["slug"] for row in response.data["data"]]
        self.assertNotIn("zephyrus-g14", slugs)
        response = self.client.get(reverse("v1:inventory:public-product-detail", args=["zephyrus-g14"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_inactive_brand_or_category_hides_its_products(self) -> None:
        brand, category = self.taxonomy["brand"], self.taxonomy["category"]
        for record in (brand, category):
            with self.subTest(hidden=type(record).__name__):
                type(record).objects.filter(pk=record.pk).update(is_active=False)
                listing = self.client.get(reverse("v1:inventory:public-product-list"), {"include_facets": "1"})
                self.assertEqual(listing.data["data"], [])
                self.assertEqual(listing.data["meta"]["facets"]["brands"], [])
                detail = self.client.get(reverse("v1:inventory:public-product-detail", args=["zephyrus-g14"]))
                self.assertEqual(detail.status_code, status.HTTP_404_NOT_FOUND)
                beacon = self.client.post(reverse("v1:inventory:public-product-view", args=["zephyrus-g14"]))
                self.assertEqual(beacon.status_code, status.HTTP_404_NOT_FOUND)
                suggestions = self.client.get(reverse("v1:inventory:public-autocomplete"), {"q": "zeph"})
                self.assertEqual(suggestions.data["data"]["products"], [])
                type(record).objects.filter(pk=record.pk).update(is_active=True)


class MultiVariantFilterTests(APITestCase):
    """Price and availability must be satisfied by a single variant.

    Regression for the 2026-08-18 defect: ``price_min``, ``price_max`` and
    ``in_stock`` were three chained ``.filter()`` calls on the multi-valued
    ``variants`` relation, so each opened its own JOIN and the conditions could
    be met by three different variants of the same product. Every pre-existing
    listing test used single-variant products, where the bug is invisible.
    """

    def setUp(self) -> None:
        self.admin = make_user("adminmv", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        # One product straddling the range: a cheap variant and an expensive
        # one, with nothing in between. No single variant is priced 100k–200k.
        self.straddler, self.cheap_variant = make_product(
            self.taxonomy,
            self.admin,
            name="Straddler",
            slug="straddler",
            sku="STR-16",
            price="50000.00",
            stock=0,
            ram_value=self.taxonomy["ram_16"],
        )
        self.dear_variant = create_variant(
            actor=self.admin,
            product=self.straddler,
            sku="STR-32",
            price=Decimal("500000.00"),
            attribute_values=[self.taxonomy["ram_32"]],
        )
        record_stock_movement(
            actor=self.admin,
            variant=self.dear_variant,
            quantity=5,
            reason=StockMovementReason.INITIAL,
        )

    def _slugs(self, **params: str) -> list[str]:
        response = self.client.get(reverse("v1:inventory:public-product-list"), params)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return [row["slug"] for row in response.data["data"]]

    def test_range_spanning_two_variants_does_not_match(self) -> None:
        """50,000 + 500,000 must not satisfy a 100,000–200,000 filter."""
        self.assertNotIn("straddler", self._slugs(price_min="100000", price_max="200000"))

    def test_range_containing_one_variant_matches(self) -> None:
        self.assertIn("straddler", self._slugs(price_min="40000", price_max="60000"))
        self.assertIn("straddler", self._slugs(price_min="450000", price_max="550000"))

    def test_open_ended_bounds_still_match(self) -> None:
        self.assertIn("straddler", self._slugs(price_min="450000"))
        self.assertIn("straddler", self._slugs(price_max="60000"))

    def test_price_and_stock_must_hold_on_the_same_variant(self) -> None:
        """The cheap variant is out of stock; the in-stock one costs 500,000.

        Asking for "in stock under 60,000" must not be satisfied by pairing the
        cheap variant's price with the expensive variant's stock.
        """
        self.assertNotIn("straddler", self._slugs(price_max="60000", in_stock="true"))
        self.assertIn("straddler", self._slugs(price_min="450000", in_stock="true"))


class NumericRangeFilterTests(APITestCase):
    """``?attr.<code>_min=`` / ``_max=`` on numeric attributes (ROADMAP.md §17 Phase 7)."""

    def setUp(self) -> None:
        from inventory.constants import AttributeValueType
        from inventory.models import Attribute, AttributeValue

        self.admin = make_user("adminr", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.small, self.small_variant = make_product(self.taxonomy, self.admin)  # 16 GB
        self.big, _ = make_product(
            self.taxonomy, self.admin, name="ProArt", slug="proart", sku="PROART-32", ram_value=self.taxonomy["ram_32"]
        )
        weight = Attribute.objects.create(
            product_type=self.taxonomy["product_type"],
            name="Weight",
            code="weight_kg",
            value_type=AttributeValueType.DECIMAL,
            unit="kg",
            is_filterable=True,
            is_variant_axis=False,
        )
        light = AttributeValue.objects.create(attribute=weight, value_text="1.5", value_number=Decimal("1.5"))
        heavy = AttributeValue.objects.create(attribute=weight, value_text="2.4", value_number=Decimal("2.4"))
        set_product_attribute_values(actor=self.admin, product=self.small, attribute_values=[light])
        set_product_attribute_values(actor=self.admin, product=self.big, attribute_values=[heavy])

    def _slugs(self, **params: str) -> list[str]:
        response = self.client.get(reverse("v1:inventory:public-product-list"), params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return sorted(row["slug"] for row in response.data["data"])

    def _errors(self, **params: str) -> dict:
        response = self.client.get(reverse("v1:inventory:public-product-list"), params)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        return response.data["error"]["details"]

    def test_variant_axis_bounds_are_inclusive(self) -> None:
        self.assertEqual(self._slugs(**{"attr.ram_min": "20"}), ["proart"])
        self.assertEqual(self._slugs(**{"attr.ram_max": "16"}), ["zephyrus-g14"])
        self.assertEqual(self._slugs(**{"attr.ram_min": "16", "attr.ram_max": "32"}), ["proart", "zephyrus-g14"])

    def test_product_level_decimal_values_and_ranges_and_together(self) -> None:
        self.assertEqual(self._slugs(**{"attr.weight_kg_max": "2"}), ["zephyrus-g14"])
        self.assertEqual(self._slugs(**{"attr.weight_kg_min": "2", "attr.ram_max": "16"}), [])
        self.assertEqual(self._slugs(**{"attr.weight_kg_min": "2", "attr.ram_min": "32"}), ["proart"])

    def test_an_inactive_variant_does_not_match(self) -> None:
        extra = create_variant(
            actor=self.admin,
            product=self.small,
            sku="ZEP-G14-32",
            price=Decimal("300000.00"),
            attribute_values=[self.taxonomy["ram_32"]],
        )
        self.assertEqual(self._slugs(**{"attr.ram_min": "32"}), ["proart", "zephyrus-g14"])
        extra.is_active = False
        extra.save(update_fields=["is_active"])
        self.assertEqual(self._slugs(**{"attr.ram_min": "32"}), ["proart"])

    def test_scoped_to_a_category_and_combined_with_facets(self) -> None:
        response = self.client.get(
            reverse("v1:inventory:public-product-list"),
            {"category": "laptops", "attr.ram_min": "32", "include_facets": "true"},
        )
        self.assertEqual([row["slug"] for row in response.data["data"]], ["proart"])
        self.assertIn("facets", response.data["meta"])

    def test_invalid_ranges_are_validation_errors(self) -> None:
        self.assertEqual(set(self._errors(**{"attr.ram_min": "lots"})), {"attr.ram_min"})
        self.assertEqual(set(self._errors(**{"attr.ram_min": "NaN"})), {"attr.ram_min"})
        self.assertEqual(set(self._errors(**{"attr.ram_min": "32", "attr.ram_max": "16"})), {"attr.ram_min"})
        self.assertEqual(set(self._errors(**{"attr.panel_min": "1"})), {"attr.panel"})  # text attribute
        self.assertEqual(set(self._errors(**{"attr.gpu_cores_max": "8"})), {"attr.gpu_cores"})
        too_many = {f"attr.a{i}_min": "1" for i in range(11)}
        self.assertEqual(set(self._errors(**too_many)), {"attr"})

    def test_unrelated_params_are_ignored(self) -> None:
        self.assertEqual(self._slugs(**{"attr.RAM_min": "64", "attrs": "x"}), ["proart", "zephyrus-g14"])
