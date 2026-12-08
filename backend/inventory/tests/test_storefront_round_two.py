"""Storefront requests, round 2 (ROADMAP.md §19 Phase 1).

INV-3 (colour swatches), INV-5 (on sale as the card shows it, discount sort),
INV-9 (release-year list filter and facet) and INV-13 (units on variant
coordinates).
"""

from __future__ import annotations

from decimal import Decimal

from authenticate.constants import AuthorityType
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from inventory import services
from inventory.constants import AttributeDisplay, AttributeValueType, StockMovementReason
from inventory.models import Attribute, AttributeValue, Product, ProductVariant
from inventory.tests.factories import make_product, make_taxonomy, make_user, token_for


def _colour_axis(taxonomy: dict) -> dict[str, AttributeValue]:
    """A swatch-displayed Colour axis on the taxonomy's Laptop type, with three values."""
    colour = Attribute.objects.create(
        product_type=taxonomy["product_type"],
        name="Colour",
        code="colour",
        value_type=AttributeValueType.TEXT,
        is_filterable=True,
        is_variant_axis=True,
        display_as=AttributeDisplay.SWATCH,
        display_order=5,
    )
    return {
        "black": AttributeValue.objects.create(
            attribute=colour, value_text="Black", swatch_hex="#111111", display_order=1
        ),
        "white": AttributeValue.objects.create(
            attribute=colour, value_text="White", swatch_hex="#FAFAFA", display_order=2
        ),
        "gold": AttributeValue.objects.create(attribute=colour, value_text="Gold", display_order=3),
    }


class _Base(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("admin-round-two", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()  # Computing > Laptops (type Laptop, RAM axis in GB), brand Asus

    def _list(self, **params: str):
        return self.client.get(reverse("v1:inventory:public-product-list"), params)

    def _slugs(self, **params: str) -> list[str]:
        response = self._list(**params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return [row["slug"] for row in response.data["data"]]

    def _add_variant(self, product: Product, *, sku: str, price: str, values: list, stock: int = 5) -> ProductVariant:
        variant = services.create_variant(
            actor=self.admin, product=product, sku=sku, price=Decimal(price), attribute_values=values
        )
        if stock:
            services.record_stock_movement(
                actor=self.admin, variant=variant, quantity=stock, reason=StockMovementReason.INITIAL
            )
        variant.refresh_from_db()
        return variant


class SwatchTests(_Base):
    def setUp(self) -> None:
        super().setUp()
        self.colours = _colour_axis(self.taxonomy)
        self.product, self.default = make_product(self.taxonomy, self.admin, name="Zenbook 14", slug="zenbook-14")
        # The default variant is RAM 16 only; three colour variants beside it.
        self._add_variant(self.product, sku="ZB-WHITE", price="160000.00", values=[self.colours["white"]])
        self._add_variant(self.product, sku="ZB-BLACK", price="160000.00", values=[self.colours["black"]])
        self.gold = self._add_variant(self.product, sku="ZB-GOLD", price="165000.00", values=[self.colours["gold"]])

    def _card(self) -> dict:
        return next(row for row in self._list().data["data"] if row["slug"] == "zenbook-14")

    def test_card_lists_swatches_in_display_order_with_blank_hex_for_an_unset_colour(self) -> None:
        self.assertEqual(
            self._card()["swatches"],
            [
                {"id": str(self.colours["black"].pk), "code": "colour", "value": "Black", "swatch_hex": "#111111"},
                {"id": str(self.colours["white"].pk), "code": "colour", "value": "White", "swatch_hex": "#FAFAFA"},
                {"id": str(self.colours["gold"].pk), "code": "colour", "value": "Gold", "swatch_hex": ""},
            ],
        )

    def test_an_out_of_stock_active_variant_still_adds_its_swatch(self) -> None:
        services.record_stock_movement(
            actor=self.admin, variant=self.gold, quantity=-5, reason=StockMovementReason.DAMAGE
        )
        self.assertIn("Gold", [swatch["value"] for swatch in self._card()["swatches"]])

    def test_facets_carry_display_as_and_swatch_hex(self) -> None:
        response = self._list(category="laptops", include_facets="true")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        facets = {facet["code"]: facet for facet in response.data["meta"]["facets"]["attributes"]}
        self.assertEqual(facets["colour"]["display_as"], "swatch")
        self.assertEqual(
            {row["value_text"]: row["swatch_hex"] for row in facets["colour"]["values"]},
            {"Black": "#111111", "White": "#FAFAFA", "Gold": ""},
        )
        self.assertEqual(facets["ram"]["display_as"], "text")

    def test_a_hex_on_a_text_attribute_is_blank_in_facets(self) -> None:
        AttributeValue.objects.filter(pk=self.taxonomy["ram_16"].pk).update(swatch_hex="#123456")
        response = self._list(category="laptops", include_facets="true")
        facets = {facet["code"]: facet for facet in response.data["meta"]["facets"]["attributes"]}
        self.assertEqual({row["swatch_hex"] for row in facets["ram"]["values"]}, {""})

    def test_inactive_variants_and_non_swatch_axes_add_no_swatch(self) -> None:
        ProductVariant.objects.filter(pk=self.gold.pk).update(is_active=False)
        values = [swatch["value"] for swatch in self._card()["swatches"]]
        self.assertEqual(values, ["Black", "White"])  # RAM is an axis, but not a swatch axis

    def test_card_lists_at_most_six_swatches(self) -> None:
        colour = Attribute.objects.get(code="colour")
        for index in range(6):
            value = AttributeValue.objects.create(
                attribute=colour, value_text=f"Tone {index}", display_order=10 + index
            )
            self._add_variant(self.product, sku=f"ZB-TONE-{index}", price="160000.00", values=[value])
        self.assertEqual(len(self._card()["swatches"]), 6)

    def test_product_without_a_swatch_axis_has_an_empty_list(self) -> None:
        make_product(self.taxonomy, self.admin, name="Vivobook 15", slug="vivobook-15", sku="VB-15")
        card = next(row for row in self._list().data["data"] if row["slug"] == "vivobook-15")
        self.assertEqual(card["swatches"], [])

    def test_detail_coordinates_carry_unit_display_and_swatch(self) -> None:
        response = self.client.get(reverse("v1:inventory:public-product-detail", args=["zenbook-14"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        by_sku = {row["sku"]: row["coordinates"] for row in response.data["data"]["variants"]}
        self.assertEqual(
            by_sku["ZEP-G14-16"],
            [{"attribute": "RAM", "code": "ram", "value": "16", "unit": "GB", "display_as": "text", "swatch_hex": ""}],
        )
        self.assertEqual(
            by_sku["ZB-BLACK"],
            [
                {
                    "attribute": "Colour",
                    "code": "colour",
                    "value": "Black",
                    "unit": "",
                    "display_as": "swatch",
                    "swatch_hex": "#111111",
                }
            ],
        )
        self.assertEqual(len(response.data["data"]["swatches"]), 3)

    def test_a_hex_on_a_text_attribute_is_not_shown(self) -> None:
        AttributeValue.objects.filter(pk=self.taxonomy["ram_16"].pk).update(swatch_hex="#123456")
        response = self.client.get(reverse("v1:inventory:public-product-detail", args=["zenbook-14"]))
        by_sku = {row["sku"]: row["coordinates"] for row in response.data["data"]["variants"]}
        self.assertEqual(by_sku["ZEP-G14-16"][0]["swatch_hex"], "")

    def test_listing_swatches_cost_no_query_per_card(self) -> None:
        with CaptureQueriesContext(connection) as one:
            self._list()
        for index in range(3):
            product, _ = make_product(
                self.taxonomy, self.admin, name=f"Zenbook {index}", slug=f"zenbook-{index}", sku=f"ZB{index}-16"
            )
            self._add_variant(product, sku=f"ZB{index}-BLACK", price="160000.00", values=[self.colours["black"]])
        with CaptureQueriesContext(connection) as four:
            response = self._list()
        self.assertEqual(len(response.data["data"]), 4)
        self.assertEqual(len(four), len(one))


class SwatchAdminTests(_Base):
    def setUp(self) -> None:
        super().setUp()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")

    def test_attribute_display_as_is_writable_and_validated(self) -> None:
        url = reverse("v1:inventory:attribute-detail", args=[self.taxonomy["panel"].pk])
        response = self.client.patch(url, {"display_as": "swatch"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(response.data["success"])
        self.assertEqual(response.data["data"]["display_as"], "swatch")
        response = self.client.patch(url, {"display_as": "dots"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data["success"])
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertIn("display_as", response.data["error"]["details"])

    def test_swatch_hex_is_stored_uppercase_and_validated(self) -> None:
        url = reverse("v1:inventory:attribute-value-list")
        payload = {"attribute": str(self.taxonomy["panel"].pk), "value_text": "OLED", "swatch_hex": "#a1b2c3"}
        response = self.client.post(url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["data"]["swatch_hex"], "#A1B2C3")
        for bad in ("a1b2c3", "#abc", "#GGGGGG", "#a1b2c3d", "rgb(1,2,3)", None):
            payload = {"attribute": str(self.taxonomy["panel"].pk), "value_text": f"Mini {bad}", "swatch_hex": bad}
            response = self.client.post(url, payload, format="json")
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, bad)
            self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
            self.assertIn("swatch_hex", response.data["error"]["details"])

    def test_swatch_hex_can_be_cleared(self) -> None:
        value = AttributeValue.objects.create(attribute=self.taxonomy["panel"], value_text="VA", swatch_hex="#000000")
        url = reverse("v1:inventory:attribute-value-detail", args=[value.pk])
        response = self.client.patch(url, {"swatch_hex": ""}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["data"]["swatch_hex"], "")

    def test_writes_need_a_staff_token(self) -> None:
        self.client.credentials()
        url = reverse("v1:inventory:attribute-detail", args=[self.taxonomy["panel"].pk])
        response = self.client.patch(url, {"display_as": "swatch"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(response.data["success"])


class OnSaleAndDiscountTests(_Base):
    def setUp(self) -> None:
        super().setUp()
        # 20% off on the card's (default) variant.
        self.twenty, self.twenty_default = make_product(
            self.taxonomy, self.admin, name="Twenty Off", slug="twenty-off", sku="TW-16", price="80000.00"
        )
        ProductVariant.objects.filter(pk=self.twenty_default.pk).update(compare_at_price=Decimal("100000.00"))
        # 50% off on the card's variant.
        self.half, self.half_default = make_product(
            self.taxonomy, self.admin, name="Half Off", slug="half-off", sku="HF-16", price="50000.00"
        )
        ProductVariant.objects.filter(pk=self.half_default.pk).update(compare_at_price=Decimal("100000.00"))
        # No discount at all.
        self.full, _ = make_product(
            self.taxonomy, self.admin, name="Full Price", slug="full-price", sku="FP-16", price="90000.00"
        )

    def test_on_sale_lists_products_whose_card_shows_a_discount(self) -> None:
        self.assertEqual(sorted(self._slugs(on_sale="true")), ["half-off", "twenty-off"])
        for row in self._list(on_sale="true").data["data"]:
            self.assertGreater(Decimal(row["compare_at_price"]), Decimal(row["price"]))

    def test_a_discount_on_a_variant_the_card_does_not_show_is_not_on_sale(self) -> None:
        self._add_variant(self.full, sku="FP-32", price="85000.00", values=[self.taxonomy["ram_32"]])
        ProductVariant.objects.filter(sku="FP-32").update(compare_at_price=Decimal("95000.00"))
        self.assertNotIn("full-price", self._slugs(on_sale="true"))

    def test_an_out_of_stock_card_variant_is_not_on_sale(self) -> None:
        ProductVariant.objects.filter(pk=self.half_default.pk).update(stock_cached=0)
        self.assertEqual(self._slugs(on_sale="true"), ["twenty-off"])

    def test_without_a_default_the_first_active_variant_is_the_card(self) -> None:
        ProductVariant.objects.filter(product=self.full).update(is_default=False, name_suffix="B")
        self._add_variant(self.full, sku="FP-A", price="70000.00", values=[self.taxonomy["ram_32"]])
        ProductVariant.objects.filter(sku="FP-A").update(name_suffix="A", compare_at_price=Decimal("90000.00"))
        card = next(row for row in self._list().data["data"] if row["slug"] == "full-price")
        self.assertEqual(card["compare_at_price"], "90000.00")  # the serializer agrees with the filter
        self.assertIn("full-price", self._slugs(on_sale="true"))

    def test_discount_ordering_puts_the_largest_cut_first_and_undiscounted_last(self) -> None:
        self.assertEqual(self._slugs(ordering="discount"), ["half-off", "twenty-off", "full-price"])

    def test_discount_combines_with_on_sale(self) -> None:
        self.assertEqual(self._slugs(on_sale="true", ordering="discount"), ["half-off", "twenty-off"])

    def test_unknown_ordering_is_a_validation_error(self) -> None:
        response = self._list(ordering="cheapest")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertIn("discount", response.data["error"]["details"]["ordering"][0])


class ReleaseYearTests(_Base):
    def setUp(self) -> None:
        super().setUp()
        for slug, year in (("y2024-a", 2024), ("y2024-b", 2024), ("y2025", 2025), ("y2026", 2026), ("undated", None)):
            product, _ = make_product(
                self.taxonomy, self.admin, name=slug.title(), slug=slug, sku=f"{slug.upper()}-16"
            )
            Product.objects.filter(pk=product.pk).update(release_year=year)

    def test_release_years_is_an_or_list(self) -> None:
        self.assertEqual(sorted(self._slugs(release_years="2024,2026")), ["y2024-a", "y2024-b", "y2026"])

    def test_release_years_combines_with_release_year_min(self) -> None:
        self.assertEqual(self._slugs(release_years="2024,2026", release_year_min="2025"), ["y2026"])

    def test_bad_or_too_many_years_are_validation_errors(self) -> None:
        for raw in ("2024,24", "abcd", "2024,3000"):
            response = self._list(release_years=raw)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, raw)
            self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
            self.assertIn("release_years", response.data["error"]["details"])
        response = self._list(release_years=",".join(str(year) for year in range(2010, 2021)))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_facet_counts_years_disjunctively_newest_first(self) -> None:
        response = self._list(release_years="2024", include_facets="true")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["data"]), 2)
        self.assertEqual(
            response.data["meta"]["facets"]["release_years"],
            [
                {"year": 2026, "product_count": 1},
                {"year": 2025, "product_count": 1},
                {"year": 2024, "product_count": 2},
            ],
        )

    def test_facet_follows_the_other_filters(self) -> None:
        response = self._list(q="y2024", include_facets="true")
        self.assertEqual(response.data["meta"]["facets"]["release_years"], [{"year": 2024, "product_count": 2}])
