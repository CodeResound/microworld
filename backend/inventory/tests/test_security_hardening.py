"""Regression tests for the 2026-09-27 security-hardening audit (DEBUG_HISTORY.md).

I1 attribute facets joined once per group; I2 an inactive department's products
stayed public; I3 image uploads had no pixel cap; I4 public params that reached
the database as NUL bytes or unbounded numbers (500s); I5 staff-side 500s (SKU
case, empty coordinates, unvalidated UUID params).
"""

from __future__ import annotations

import io
import uuid
from decimal import Decimal
from unittest import mock

from authenticate.constants import AuthorityType
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from inventory import selectors, services
from inventory.constants import (
    IMAGE_MAX_BYTES,
    IMAGE_MAX_PIXELS,
    PUBLIC_QUERY_MAX_LENGTH,
    PUBLIC_VALUES_MAX,
    AttributeValueType,
    ErrorCode,
)
from inventory.exceptions import CoordinatesError
from inventory.models import (
    Attribute,
    AttributeValue,
    Brand,
    Department,
    Product,
    ProductImage,
    ProductVariant,
)
from inventory.tests.factories import make_product, make_taxonomy, make_user, token_for, uploaded_png
from inventory.validators import validate_image_upload


def _png_upload(width: int, height: int, *, mode: str = "1") -> SimpleUploadedFile:
    """A PNG of the given size; mode ``1`` keeps a many-megapixel image tiny on disk."""
    buffer = io.BytesIO()
    Image.new(mode, (width, height)).save(buffer, format="PNG")
    return SimpleUploadedFile("big.png", buffer.getvalue(), content_type="image/png")


# ---------------------------------------------------------------------------
# I1 — attribute facets: one Exists() per group, never a join per group
# ---------------------------------------------------------------------------


class AttributeFilterJoinTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-i1", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.gpu = Attribute.objects.create(
            product_type=self.taxonomy["product_type"],
            name="GPU",
            code="gpu",
            value_type=AttributeValueType.TEXT,
            is_filterable=True,
            is_variant_axis=False,
        )
        self.gpu_rtx = AttributeValue.objects.create(attribute=self.gpu, value_text="RTX")
        self.gpu_iris = AttributeValue.objects.create(attribute=self.gpu, value_text="Iris")
        self.asus, _ = make_product(self.taxonomy, self.admin, name="Zephyrus", slug="zephyrus", sku="ZEP-16")
        # A second active variant: two variant rows per product must still list it once.
        services.create_variant(
            actor=self.admin,
            product=self.asus,
            sku="ZEP-32",
            price=Decimal("300000.00"),
            attribute_values=[self.taxonomy["ram_32"]],
        )
        services.set_product_attribute_values(
            actor=self.admin, product=self.asus, attribute_values=[self.taxonomy["panel_ips"], self.gpu_rtx]
        )
        self.lenovo, _ = make_product(
            self.taxonomy,
            self.admin,
            name="ThinkPad",
            slug="thinkpad",
            sku="TP-32",
            ram_value=self.taxonomy["ram_32"],
        )
        services.set_product_attribute_values(
            actor=self.admin, product=self.lenovo, attribute_values=[self.taxonomy["panel_ips"], self.gpu_iris]
        )

    def _slugs(self, *values: AttributeValue) -> list[str]:
        response = self.client.get(
            reverse("v1:inventory:public-product-list"),
            {"values": ",".join(str(value.id) for value in values), "ordering": "name"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["meta"]["count"], len(response.data["data"]))
        return [row["slug"] for row in response.data["data"]]

    def test_three_groups_or_within_and_across(self) -> None:
        ram_16, ram_32, ips = self.taxonomy["ram_16"], self.taxonomy["ram_32"], self.taxonomy["panel_ips"]
        self.assertEqual(self._slugs(ram_16, ram_32, ips, self.gpu_rtx, self.gpu_iris), ["thinkpad", "zephyrus"])
        self.assertEqual(self._slugs(ram_32, ips, self.gpu_rtx), ["zephyrus"])  # via its second variant
        self.assertEqual(self._slugs(ram_16, ips, self.gpu_iris), [])
        # An inactive variant no longer carries its coordinate.
        ProductVariant.objects.filter(sku="ZEP-32").update(is_active=False)
        self.assertEqual(self._slugs(ram_32, ips, self.gpu_rtx), [])

    def test_attribute_groups_add_no_joins_to_the_outer_query(self) -> None:
        base = Product.objects.all()
        groups = {
            self.taxonomy["ram"].id: [self.taxonomy["ram_16"].id],
            self.taxonomy["panel"].id: [self.taxonomy["panel_ips"].id],
            self.gpu.id: [self.gpu_rtx.id],
        }
        one = selectors._filter_public_products(base, attribute_filters=dict(list(groups.items())[:1]))
        three = selectors._filter_public_products(base, attribute_filters=groups)
        # The outer query touches the product table alone, however many groups
        # (the chained-join version opened 6 aliases for one group).
        self.assertEqual(list(one.query.alias_map), [Product._meta.db_table])
        self.assertEqual(list(three.query.alias_map), [Product._meta.db_table])

    def test_values_over_the_cap_is_a_validation_error(self) -> None:
        too_many = ",".join(str(uuid.uuid4()) for _ in range(PUBLIC_VALUES_MAX + 1))
        response = self.client.get(reverse("v1:inventory:public-product-list"), {"values": too_many})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertIn("values", response.data["error"]["details"])


# ---------------------------------------------------------------------------
# I2 — an inactive department takes its products off the public surface
# ---------------------------------------------------------------------------


class DepartmentVisibilityTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-i2", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, _ = make_product(self.taxonomy, self.admin)
        self.image = ProductImage.objects.get(product=self.product)

    def _hide_department(self) -> None:
        Department.objects.filter(pk=self.taxonomy["department"].pk).update(is_active=False)

    def test_inactive_department_hides_listing_detail_beacon_and_autocomplete(self) -> None:
        self._hide_department()
        listing = self.client.get(reverse("v1:inventory:public-product-list"))
        self.assertEqual(listing.data["meta"]["count"], 0)
        detail = self.client.get(reverse("v1:inventory:public-product-detail", args=[self.product.slug]))
        self.assertEqual(detail.status_code, status.HTTP_404_NOT_FOUND)
        beacon = self.client.post(reverse("v1:inventory:public-product-view", args=[self.product.slug]))
        self.assertEqual(beacon.status_code, status.HTTP_404_NOT_FOUND)
        found = self.client.get(reverse("v1:inventory:public-autocomplete"), {"q": "Zephyrus"})
        self.assertEqual(found.data["data"]["products"], [])

    def test_image_stream_follows_the_visibility_rule(self) -> None:
        url = reverse("v1:inventory:image-file", args=[self.image.id])
        self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)
        self._hide_department()
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)
        Department.objects.filter(pk=self.taxonomy["department"].pk).update(is_active=True)
        Brand.objects.filter(pk=self.taxonomy["brand"].pk).update(is_active=False)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)
        # A staff session still previews it.
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")
        self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# I3 — decompression bombs: a pixel cap read from the header
# ---------------------------------------------------------------------------


class ImagePixelCapTests(APITestCase):
    def test_an_image_over_the_pixel_cap_is_rejected(self) -> None:
        upload = _png_upload(8000, 6000)  # 48 MP, a few KB on disk
        self.assertLess(upload.size, IMAGE_MAX_BYTES)
        self.assertGreater(8000 * 6000, IMAGE_MAX_PIXELS)
        with self.assertRaises(ValidationError) as caught:
            validate_image_upload(upload, max_bytes=IMAGE_MAX_BYTES)
        self.assertEqual(caught.exception.code, "image_too_large")

    def test_pillow_bomb_warning_is_treated_as_invalid(self) -> None:
        with mock.patch.object(Image, "MAX_IMAGE_PIXELS", 1000), self.assertRaises(ValidationError):
            validate_image_upload(_png_upload(40, 40, mode="RGB"), max_bytes=IMAGE_MAX_BYTES)

    def test_an_ordinary_image_still_passes(self) -> None:
        self.assertEqual(validate_image_upload(uploaded_png(), max_bytes=IMAGE_MAX_BYTES), "PNG")

    def test_the_upload_endpoint_answers_400(self) -> None:
        admin = make_user("adm-i3", AuthorityType.ADMIN)
        product, _ = make_product(make_taxonomy(), admin, publish=False, stock=0)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(admin)}")
        response = self.client.post(
            reverse("v1:inventory:image-create", args=[product.id]),
            {"image": _png_upload(8000, 6000), "alt_text": "Huge"},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertIn("image", response.data["error"]["details"])


# ---------------------------------------------------------------------------
# I4 — public params that used to reach the database raw
# ---------------------------------------------------------------------------


class PublicParamValidationTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-i4", AuthorityType.ADMIN)
        make_product(make_taxonomy(), self.admin)

    def _list(self, **params: str):
        return self.client.get(reverse("v1:inventory:public-product-list"), params)

    def _assert_rejected(self, response, field: str) -> None:
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, getattr(response, "data", None))
        self.assertEqual(response.data["success"], False)
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertIn(field, response.data["error"]["details"])

    def test_nul_in_text_params_is_rejected_before_any_lookup(self) -> None:
        with mock.patch.object(selectors, "get_category_by_slug_public") as category_lookup:
            self._assert_rejected(self._list(category="lap\x00tops"), "category")
            category_lookup.assert_not_called()
        with mock.patch.object(selectors, "get_department_by_slug_public") as department_lookup:
            self._assert_rejected(self._list(department="\x00"), "department")
            department_lookup.assert_not_called()
        self._assert_rejected(self._list(q="\x00"), "q")
        self._assert_rejected(self._list(brands="asus,\x00"), "brands")

    def test_q_over_the_length_cap_is_rejected(self) -> None:
        self._assert_rejected(self._list(q="a" * (PUBLIC_QUERY_MAX_LENGTH + 1)), "q")
        self.assertEqual(self._list(q="a" * PUBLIC_QUERY_MAX_LENGTH).status_code, status.HTTP_200_OK)

    def test_price_must_be_finite_and_fit_the_price_column(self) -> None:
        for raw in ("Infinity", "-Infinity", "NaN", "1e999999", "10000000000", "-1"):
            self._assert_rejected(self._list(price_min=raw), "price_min")
            self._assert_rejected(self._list(price_max=raw), "price_max")
        self.assertEqual(self._list(price_min="9999999999.99", price_max="0").status_code, status.HTTP_200_OK)

    def test_attribute_range_must_fit_the_value_column(self) -> None:
        for raw in ("1e999999", "1000000000"):
            self._assert_rejected(self._list(**{"attr.ram_min": raw}), "attr.ram_min")
        self.assertEqual(self._list(**{"attr.ram_min": "16"}).status_code, status.HTTP_200_OK)

    def test_autocomplete_rejects_nul_and_overlong_terms(self) -> None:
        url = reverse("v1:inventory:public-autocomplete")
        self._assert_rejected(self.client.get(url, {"q": "a\x00"}), "q")
        self._assert_rejected(self.client.get(url, {"q": "a" * (PUBLIC_QUERY_MAX_LENGTH + 1)}), "q")
        self.assertEqual(self.client.get(url, {"q": "Zeph"}).status_code, status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# I5 — staff-side 500s
# ---------------------------------------------------------------------------


class StaffInputTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-i5", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, self.variant = make_product(self.taxonomy, self.admin)  # SKU ZEP-G14-16
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")

    def _bare_product(self) -> Product:
        """A draft whose one variant has no coordinates (coordinates_key "")."""
        product = services.create_product(
            actor=self.admin,
            name="Bare",
            slug="bare",
            brand=self.taxonomy["brand"],
            category=self.taxonomy["category"],
        )
        services.create_variant(actor=self.admin, product=product, sku="BARE-1", price=Decimal("1000.00"))
        return product

    def test_a_lowercase_duplicate_sku_is_a_validation_error(self) -> None:
        response = self.client.post(
            reverse("v1:inventory:variant-create", args=[self.product.id]),
            {"sku": "zep-g14-16", "price": "1000.00", "attribute_value_ids": [str(self.taxonomy["ram_32"].id)]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertIn("sku", response.data["error"]["details"])
        other = self._bare_product().variants.get()
        response = self.client.patch(
            reverse("v1:inventory:variant-detail", args=[other.id]), {"sku": "zep-g14-16"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertIn("sku", response.data["error"]["details"])

    def test_a_second_variant_without_coordinates_is_coordinates_taken(self) -> None:
        product = self._bare_product()
        response = self.client.post(
            reverse("v1:inventory:variant-create", args=[product.id]),
            {"sku": "BARE-2", "price": "1200.00"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data["error"]["code"], ErrorCode.VARIANT_COORDINATES_TAKEN)
        with self.assertRaises(CoordinatesError):
            services.create_variant(actor=self.admin, product=product, sku="BARE-3", price=Decimal("1.00"))

    def test_a_variant_with_coordinates_beside_a_bare_one_is_created(self) -> None:
        product = self._bare_product()
        response = self.client.post(
            reverse("v1:inventory:variant-create", args=[product.id]),
            {"sku": "BARE-16", "price": "1200.00", "attribute_value_ids": [str(self.taxonomy["ram_16"].id)]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_non_uuid_query_params_are_validation_errors(self) -> None:
        cases = [
            ("v1:inventory:product-list", "brand"),
            ("v1:inventory:attribute-list", "product_type"),
            ("v1:inventory:attribute-value-list", "attribute"),
        ]
        for route, param in cases:
            with self.subTest(param=param):
                response = self.client.get(reverse(route), {param: "not-a-uuid"})
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
                self.assertIn(param, response.data["error"]["details"])

    def test_attribute_value_ids_must_be_uuids(self) -> None:
        url = reverse("v1:inventory:product-attributes", args=[self.product.id])
        for bad in (["not-a-uuid"], [{"id": 1}], [None]):
            with self.subTest(bad=bad):
                response = self.client.put(url, {"attribute_value_ids": bad}, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
                self.assertIn("attribute_value_ids", response.data["error"]["details"])
        response = self.client.put(url, {"attribute_value_ids": [str(self.taxonomy["panel_ips"].id)]}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
