"""Regression tests for the 2026-09-27 inventory integrity audit (DEBUG_HISTORY.md).

A1 category subtree depth and department moves; A2 variant/image deletes that
orphaned files, lost the primary image or emptied a published product, and
write races that reached a unique index as a 500; A3 media and search
throttles; A4 staff previews cached publicly; A5 upload hygiene (metadata,
extension, client filenames, the derivative pixel cap); A6 tag search matching
JSON punctuation; A7 attribute edits that left links inconsistent; A8 staff
list parameters; A9 the attribute-value usage count; A10 the Django admin
bypassing services; A11 request validation that lived in views.
"""

from __future__ import annotations

import io
import re
from decimal import Decimal
from io import StringIO
from typing import Any
from unittest import mock

from authenticate.constants import AuthorityType
from django.contrib import admin
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db.models import ProtectedError
from django.test import RequestFactory
from django.urls import reverse
from PIL import ExifTags, Image
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework.throttling import ScopedRateThrottle

from inventory import selectors, services
from inventory.constants import AttributeValueType, ErrorCode
from inventory.exceptions import InventoryError, LifecycleError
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
    VariantAttributeValue,
)
from inventory.tests.factories import make_product, make_taxonomy, make_user, png_bytes, token_for, uploaded_png

UUID_NAME = re.compile(r"[0-9a-f]{32}\.(png|jpg|webp)$")


def _png(width: int, height: int, name: str = "wide.png", color: str = "navy") -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class _StaffClientMixin:
    client: Any

    def _as(self, user: Any) -> None:
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(user)}")


# ---------------------------------------------------------------------------
# A1 — category tree: subtree height, department moves
# ---------------------------------------------------------------------------


class CategoryTreeIntegrityTests(_StaffClientMixin, APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-tree", AuthorityType.ADMIN)
        self._as(self.admin)
        self.dept = Department.objects.create(name="Computing", slug="computing")
        self.other_dept = Department.objects.create(name="Mobiles", slug="mobiles")
        self.root = Category.objects.create(department=self.dept, name="Laptops", slug="laptops")
        self.level_two = Category.objects.create(department=self.dept, parent=self.root, name="Gaming", slug="gaming")
        self.branch = Category.objects.create(department=self.dept, name="Parts", slug="parts")
        self.branch_child = Category.objects.create(department=self.dept, parent=self.branch, name="RAM", slug="ram")

    def _patch(self, category: Category, body: dict[str, Any]) -> Any:
        return self.client.patch(reverse("v1:inventory:category-detail", args=[category.id]), body, format="json")

    def test_moving_a_category_with_children_below_depth_two_is_refused(self) -> None:
        response = self._patch(self.branch, {"parent": str(self.level_two.id)})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data["error"]["code"], ErrorCode.CATEGORY_TREE_INVALID)
        self.branch.refresh_from_db()
        self.assertIsNone(self.branch.parent_id)

    def test_moving_a_leaf_to_depth_three_is_allowed(self) -> None:
        response = self._patch(self.branch_child, {"parent": str(self.level_two.id)})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_a_category_with_children_cannot_change_department(self) -> None:
        response = self._patch(self.branch, {"department": str(self.other_dept.id)})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data["error"]["code"], ErrorCode.CATEGORY_TREE_INVALID)
        self.branch_child.refresh_from_db()
        self.assertEqual(self.branch_child.department_id, self.dept.id)

    def test_a_childless_root_may_change_department(self) -> None:
        lone = Category.objects.create(department=self.dept, name="Misc", slug="misc")
        response = self._patch(lone, {"department": str(self.other_dept.id)})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)


# ---------------------------------------------------------------------------
# A2 — variant and image deletes, default/primary invariants, write races
# ---------------------------------------------------------------------------


class VariantDeleteIntegrityTests(_StaffClientMixin, APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-vdel", AuthorityType.ADMIN)
        self.superadmin = make_user("sup-vdel", AuthorityType.SUPERADMIN)
        self.taxonomy = make_taxonomy()
        # No stock: a variant with ledger history can never be deleted anyway.
        self.product, self.first = make_product(self.taxonomy, self.admin, stock=0, publish=False)
        self.second = services.create_variant(
            actor=self.admin,
            product=self.product,
            sku="ZEP-G14-32",
            price=Decimal("290000.00"),
            attribute_values=[self.taxonomy["ram_32"]],
        )
        self._as(self.superadmin)

    def _delete(self, variant: ProductVariant) -> Any:
        return self.client.delete(reverse("v1:inventory:variant-detail", args=[variant.id]))

    def _bind_primary_image_to(self, variant: ProductVariant) -> ProductImage:
        self.product.images.update(is_primary=False)
        return ProductImage.objects.create(
            product=self.product, variant=variant, image=uploaded_png("bound.png"), alt_text="Bound", is_primary=True
        )

    def test_deleting_a_variant_purges_its_images_and_reassigns_the_primary(self) -> None:
        bound = self._bind_primary_image_to(self.second)
        storage, name = bound.image.storage, bound.image.name
        with self.captureOnCommitCallbacks(execute=True):
            response = self._delete(self.second)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertFalse(ProductImage.objects.filter(pk=bound.pk).exists())
        self.assertFalse(storage.exists(name), "the bound image's file was orphaned")
        self.assertEqual(self.product.images.filter(is_primary=True).count(), 1)

    def test_a_delete_that_would_leave_a_published_product_without_images_is_refused(self) -> None:
        services.publish_product(actor=self.admin, product=self.product)
        self.product.images.exclude(variant=self.second).delete()
        self._bind_primary_image_to(self.second)
        response = self._delete(self.second)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data["error"]["code"], ErrorCode.PRODUCT_PUBLISH_BLOCKED)
        self.assertTrue(ProductVariant.objects.filter(pk=self.second.pk).exists())

    def test_deleting_the_last_active_variant_of_a_published_product_is_refused(self) -> None:
        services.publish_product(actor=self.admin, product=self.product)
        ProductVariant.objects.filter(pk=self.second.pk).update(is_active=False)
        response = self._delete(self.first)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data["error"]["code"], ErrorCode.PRODUCT_PUBLISH_BLOCKED)

    def test_deactivating_the_last_active_variant_of_a_published_product_is_refused(self) -> None:
        services.publish_product(actor=self.admin, product=self.product)
        ProductVariant.objects.filter(pk=self.second.pk).update(is_active=False)
        response = self.client.patch(
            reverse("v1:inventory:variant-detail", args=[self.first.id]), {"is_active": False}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data["error"]["code"], ErrorCode.PRODUCT_PUBLISH_BLOCKED)
        self.first.refresh_from_db()
        self.assertTrue(self.first.is_active)

    def test_deleting_the_default_variant_promotes_another(self) -> None:
        self.assertTrue(self.first.is_default)
        response = self._delete(self.first)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.second.refresh_from_db()
        self.assertTrue(self.second.is_default)

    def test_deactivating_the_default_variant_moves_the_default_to_an_active_one(self) -> None:
        response = self.client.patch(
            reverse("v1:inventory:variant-detail", args=[self.first.id]), {"is_active": False}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.first.refresh_from_db()
        self.second.refresh_from_db()
        self.assertFalse(self.first.is_default)
        self.assertTrue(self.second.is_default)


class FileDeletionTimingTests(APITestCase):
    """A file is removed only once the row's delete has committed."""

    def setUp(self) -> None:
        self.admin = make_user("adm-files", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, _ = make_product(self.taxonomy, self.admin, stock=0, publish=False)

    def test_image_delete_purges_the_file_after_commit(self) -> None:
        extra = ProductImage.objects.create(product=self.product, image=uploaded_png("x.png"), alt_text="X")
        storage, name = extra.image.storage, extra.image.name
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            services.delete_image(actor=self.admin, image=extra)
        self.assertTrue(storage.exists(name), "the file went before the delete committed")
        for callback in callbacks:
            callback()
        self.assertFalse(storage.exists(name))

    def test_draft_delete_purges_files_after_commit(self) -> None:
        image = self.product.images.get()
        storage, name = image.image.storage, image.image.name
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            services.delete_draft_product(actor=self.admin, product=self.product)
        self.assertTrue(storage.exists(name), "the file went before the delete committed")
        for callback in callbacks:
            callback()
        self.assertFalse(storage.exists(name))

    def test_a_protected_draft_delete_is_refused_and_keeps_its_files(self) -> None:
        image = self.product.images.get()
        storage, name = image.image.storage, image.image.name
        with mock.patch.object(Product, "delete", side_effect=ProtectedError("protected", set())):
            with self.captureOnCommitCallbacks(execute=True):
                with self.assertRaises(LifecycleError) as caught:
                    services.delete_draft_product(actor=self.admin, product=self.product)
        self.assertEqual(caught.exception.code, ErrorCode.PRODUCT_DELETE_BLOCKED)
        self.assertTrue(storage.exists(name))
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())


class WriteRaceMappingTests(APITestCase):
    """What a lost race reaches: a documented error, never an IntegrityError (500)."""

    def setUp(self) -> None:
        self.admin = make_user("adm-race-map", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, self.variant = make_product(self.taxonomy, self.admin, stock=0, publish=False)

    def test_a_duplicate_sku_past_the_validator_is_a_validation_error(self) -> None:
        other = services.create_product(
            actor=self.admin,
            name="Other",
            slug="other",
            brand=self.taxonomy["brand"],
            category=self.taxonomy["category"],
        )
        with self.assertRaises(InventoryError) as caught:
            services.create_variant(actor=self.admin, product=other, sku=self.variant.sku, price=Decimal("10.00"))
        self.assertEqual(caught.exception.code, "VALIDATION_ERROR")
        self.assertIn("sku", caught.exception.details)

    def test_a_duplicate_sku_on_update_is_a_validation_error(self) -> None:
        second = services.create_variant(
            actor=self.admin,
            product=self.product,
            sku="ZEP-G14-32",
            price=Decimal("10.00"),
            attribute_values=[self.taxonomy["ram_32"]],
        )
        with self.assertRaises(InventoryError) as caught:
            services.update_variant(actor=self.admin, variant=second, sku=self.variant.sku)
        self.assertEqual(caught.exception.code, "VALIDATION_ERROR")

    def test_a_taken_combination_past_the_pre_check_is_coordinates_taken(self) -> None:
        # The pre-check misses the combination (as when a concurrent request
        # commits it in between); the re-check after the unique violation sees it.
        with mock.patch.object(selectors, "variant_coordinates_taken", side_effect=[False, True]):
            with self.assertRaises(InventoryError) as caught:
                services.create_variant(
                    actor=self.admin,
                    product=self.product,
                    sku="ZEP-DUP",
                    price=Decimal("10.00"),
                    attribute_values=[self.taxonomy["ram_16"]],
                )
        self.assertEqual(caught.exception.code, ErrorCode.VARIANT_COORDINATES_TAKEN)


# ---------------------------------------------------------------------------
# A3 — throttles: media bucket, search bucket on the listing
# ---------------------------------------------------------------------------


class StorefrontThrottleTests(APITestCase):
    def setUp(self) -> None:
        cache.clear()
        self.addCleanup(cache.clear)
        self.admin = make_user("adm-throttle", AuthorityType.ADMIN)
        self.product, _ = make_product(make_taxonomy(), self.admin)

    def _rates(self, **rates: str | None) -> None:
        patcher = mock.patch.object(
            ScopedRateThrottle, "THROTTLE_RATES", {**ScopedRateThrottle.THROTTLE_RATES, **rates}
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_media_streams_use_their_own_bucket(self) -> None:
        self._rates(storefront_read="1/minute", storefront_media="3/minute")
        url = reverse("v1:inventory:image-file", args=[self.product.images.get().id])
        codes = [self.client.get(url).status_code for _ in range(4)]
        self.assertEqual(codes, [200, 200, 200, 429])

    def test_a_listing_search_also_counts_against_the_search_bucket(self) -> None:
        self._rates(storefront_read=None, storefront_search="1/minute")
        url = reverse("v1:inventory:public-product-list")
        self.assertEqual(self.client.get(url, {"q": "zephyrus"}).status_code, 200)
        self.assertEqual(self.client.get(url, {"q": "zephyrus"}).status_code, 429)
        self.assertEqual(self.client.get(url).status_code, 200, "a plain browse is not a search")


# ---------------------------------------------------------------------------
# A4 — staff previews are never publicly cacheable
# ---------------------------------------------------------------------------


class PreviewCacheHeaderTests(_StaffClientMixin, APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-preview", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.published, _ = make_product(self.taxonomy, self.admin)
        self.draft, _ = make_product(
            self.taxonomy, self.admin, name="Draft", slug="draft", sku="DRAFT-1", publish=False
        )
        self._as(self.admin)

    def test_a_draft_image_preview_is_private(self) -> None:
        response = self.client.get(reverse("v1:inventory:image-file", args=[self.draft.images.get().id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Cache-Control"], "private, no-store")

    def test_a_published_image_stays_public_for_staff_too(self) -> None:
        response = self.client.get(reverse("v1:inventory:image-file", args=[self.published.images.get().id]))
        self.assertEqual(response["Cache-Control"], "public, max-age=86400")

    def test_inactive_brand_logo_and_category_image_previews_are_private(self) -> None:
        brand = Brand.objects.create(name="Hidden", slug="hidden", logo=uploaded_png("h.png"), is_active=False)
        category = self.taxonomy["category"]
        category.image = uploaded_png("c.png")
        category.is_active = False
        category.save()
        for url in (
            reverse("v1:inventory:brand-logo", args=[brand.id]),
            reverse("v1:inventory:category-image", args=[category.id]),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(response["Cache-Control"], "private, no-store")


# ---------------------------------------------------------------------------
# A5 — upload hygiene
# ---------------------------------------------------------------------------


def _jpeg_with_exif() -> SimpleUploadedFile:
    """A 40 x 20 JPEG whose EXIF says "rotate 90°" and carries a GPS position."""
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6
    exif[ExifTags.Base.Make] = "SpyCam"
    gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
    gps[ExifTags.GPS.GPSLatitudeRef] = "N"
    gps[ExifTags.GPS.GPSLatitude] = (27.0, 42.0, 0.0)
    buffer = io.BytesIO()
    Image.new("RGB", (40, 20), "red").save(buffer, format="JPEG", exif=exif)
    return SimpleUploadedFile("holiday.jpg", buffer.getvalue(), content_type="image/jpeg")


class UploadHygieneTests(_StaffClientMixin, APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-hygiene", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, _ = make_product(self.taxonomy, self.admin, publish=False)
        self._as(self.admin)

    def _upload(self, upload: SimpleUploadedFile) -> ProductImage:
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("v1:inventory:image-create", args=[self.product.id]),
                {"image": upload, "alt_text": "Front"},
                format="multipart",
            )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return ProductImage.objects.get(pk=response.data["data"]["id"])

    def test_metadata_is_stripped_and_orientation_applied(self) -> None:
        image = self._upload(_jpeg_with_exif())
        with image.image.open("rb") as handle, Image.open(handle) as stored:
            self.assertEqual(stored.format, "JPEG")
            self.assertEqual(stored.size, (20, 40), "the EXIF rotation was not applied")
            exif = stored.getexif()
            self.assertNotIn(ExifTags.Base.Make, exif)
            self.assertNotIn(ExifTags.Base.Orientation, exif)
            self.assertEqual(dict(exif.get_ifd(ExifTags.IFD.GPSInfo)), {}, "the GPS position survived")

    def test_the_stored_extension_follows_the_detected_format(self) -> None:
        image = self._upload(SimpleUploadedFile("photo.jpg", png_bytes(), content_type="image/jpeg"))
        self.assertTrue(image.image.name.endswith(".png"), image.image.name)

    def test_brand_logos_and_category_images_get_generated_names(self) -> None:
        response = self.client.post(
            reverse("v1:inventory:brand-list"),
            {"name": "Acme", "slug": "acme", "logo": SimpleUploadedFile("acme-secret-plan.jpg", png_bytes())},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        logo_name = Brand.objects.get(slug="acme").logo.name
        self.assertNotIn("acme-secret-plan", logo_name)
        self.assertRegex(logo_name, UUID_NAME)
        self.assertTrue(logo_name.endswith(".png"))
        response = self.client.patch(
            reverse("v1:inventory:category-detail", args=[self.taxonomy["category"].id]),
            {"image": SimpleUploadedFile("my laptops banner.png", png_bytes())},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.taxonomy["category"].refresh_from_db()
        self.assertRegex(self.taxonomy["category"].image.name, UUID_NAME)

    def test_derivative_build_skips_images_over_the_pixel_cap(self) -> None:
        image = ProductImage.objects.create(product=self.product, image=_png(400, 10), alt_text="Wide")
        storage = image.image.storage
        out, err = StringIO(), StringIO()
        with mock.patch("inventory.services.IMAGE_MAX_PIXELS", 1000, create=True):
            call_command("build_image_derivatives", stdout=out, stderr=err)
        self.assertFalse(storage.exists(services.image_derivative_name(image.image.name, 320)))
        self.assertIn("1 skipped", out.getvalue())


# ---------------------------------------------------------------------------
# A6 — tag search matches tag text, never JSON punctuation
# ---------------------------------------------------------------------------


class TagSearchTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-tags", AuthorityType.ADMIN)
        self.product, _ = make_product(make_taxonomy(), self.admin)
        services.update_product(actor=self.admin, product=self.product, tags=["ultrabook"])

    def _count(self, query: str) -> int:
        response = self.client.get(reverse("v1:inventory:public-product-list"), {"q": query})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return response.data["meta"]["count"]

    def test_json_punctuation_matches_nothing(self) -> None:
        for query in ("[", '"', "[]", '", "', "\\"):
            with self.subTest(query=query):
                self.assertEqual(self._count(query), 0)

    def test_tag_text_still_matches(self) -> None:
        self.assertEqual(self._count("ultrab"), 1)


# ---------------------------------------------------------------------------
# A7 — attribute and attribute-value edits keep links consistent
# ---------------------------------------------------------------------------


class AttributeEditIntegrityTests(_StaffClientMixin, APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-attr", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, _ = make_product(self.taxonomy, self.admin, publish=False)
        services.set_product_attribute_values(
            actor=self.admin, product=self.product, attribute_values=[self.taxonomy["panel_ips"]]
        )
        self.other_type = ProductType.objects.create(name="Phone")
        self.colour = Attribute.objects.create(
            product_type=self.taxonomy["product_type"],
            name="Colour",
            code="colour",
            value_type=AttributeValueType.TEXT,
        )
        self.storage_attr = Attribute.objects.create(
            product_type=self.taxonomy["product_type"],
            name="Storage",
            code="storage",
            value_type=AttributeValueType.INTEGER,
        )
        self._as(self.admin)

    def _patch_attribute(self, attribute: Attribute, body: dict[str, Any]) -> Any:
        return self.client.patch(reverse("v1:inventory:attribute-detail", args=[attribute.id]), body, format="json")

    def _patch_value(self, value: AttributeValue, body: dict[str, Any]) -> Any:
        return self.client.patch(reverse("v1:inventory:attribute-value-detail", args=[value.id]), body, format="json")

    def test_an_attribute_in_use_cannot_change_product_type_or_axis(self) -> None:
        for attribute, body in (
            (self.taxonomy["ram"], {"product_type": str(self.other_type.id)}),
            (self.taxonomy["ram"], {"is_variant_axis": False}),
            (self.taxonomy["panel"], {"is_variant_axis": True}),
        ):
            with self.subTest(attribute=attribute.code, body=body):
                response = self._patch_attribute(attribute, body)
                self.assertEqual(response.status_code, status.HTTP_409_CONFLICT, response.data)
                self.assertEqual(response.data["error"]["code"], ErrorCode.ATTRIBUTE_IN_USE)

    def test_an_unused_attribute_may_change_axis_and_type(self) -> None:
        response = self._patch_attribute(
            self.colour, {"is_variant_axis": True, "product_type": str(self.other_type.id)}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_a_moved_value_is_validated_against_its_new_attribute(self) -> None:
        red = AttributeValue.objects.create(attribute=self.colour, value_text="abc")
        response = self._patch_value(red, {"attribute": str(self.storage_attr.id)})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data["error"]["code"], ErrorCode.ATTRIBUTE_VALUE_INVALID)
        response = self._patch_value(red, {"attribute": str(self.storage_attr.id), "value_text": "abc"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        response = self._patch_value(red, {"attribute": str(self.storage_attr.id), "value_text": "512"})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        red.refresh_from_db()
        self.assertEqual(red.value_number, Decimal("512"))

    def test_a_value_in_use_cannot_move_to_another_attribute(self) -> None:
        response = self._patch_value(self.taxonomy["panel_ips"], {"attribute": str(self.colour.id)})
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT, response.data)
        self.assertEqual(response.data["error"]["code"], ErrorCode.ATTRIBUTE_VALUE_IN_USE)

    def test_a_type_changing_category_move_drops_the_old_types_links(self) -> None:
        product = services.create_product(
            actor=self.admin,
            name="Bare",
            slug="bare",
            brand=self.taxonomy["brand"],
            category=self.taxonomy["category"],
        )
        services.set_product_attribute_values(
            actor=self.admin, product=product, attribute_values=[self.taxonomy["panel_ips"]]
        )
        phones = Category.objects.create(
            department=self.taxonomy["department"], product_type=self.other_type, name="Phones", slug="phones"
        )
        services.update_product(actor=self.admin, product=product, category=phones)
        self.assertFalse(ProductAttributeValue.objects.filter(product=product).exists())


# ---------------------------------------------------------------------------
# A8 — staff list parameters are validated
# ---------------------------------------------------------------------------


class StaffListParameterTests(_StaffClientMixin, APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-params", AuthorityType.ADMIN)
        make_product(make_taxonomy(), self.admin)
        self._as(self.admin)

    def _assert_invalid(self, route: str, params: dict[str, str], key: str) -> None:
        response = self.client.get(reverse(route), params)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertIn(key, response.data["error"]["details"])

    def test_bad_admin_product_params_are_validation_errors(self) -> None:
        self._assert_invalid("v1:inventory:product-list", {"q": "zep\x00"}, "q")
        self._assert_invalid("v1:inventory:product-list", {"status": "bogus"}, "status")
        self._assert_invalid("v1:inventory:product-list", {"featured": "yes"}, "featured")

    def test_bad_variant_list_query_is_a_validation_error(self) -> None:
        self._assert_invalid("v1:inventory:variant-list", {"q": "\x00"}, "q")

    def test_public_flags_reject_unrecognised_values(self) -> None:
        self.client.credentials()
        for key in ("in_stock", "featured", "on_sale", "include_facets"):
            with self.subTest(key=key):
                self._assert_invalid("v1:inventory:public-product-list", {key: "yes"}, key)

    def test_false_still_means_no_filter(self) -> None:
        response = self.client.get(reverse("v1:inventory:product-list"), {"featured": "false"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["meta"]["count"], 1)


# ---------------------------------------------------------------------------
# A9 — attribute-value usage count: same numbers, no OR join
# ---------------------------------------------------------------------------


class AttributeValueUsageCountTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-usage", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()

    def test_usage_count_counts_each_product_once_across_both_paths(self) -> None:
        taxonomy = self.taxonomy
        one, v_one = make_product(taxonomy, self.admin, name="One", slug="one", sku="ONE-16", stock=0, publish=False)
        two, _ = make_product(taxonomy, self.admin, name="Two", slug="two", sku="TWO-16", stock=0, publish=False)
        services.create_variant(
            actor=self.admin, product=two, sku="TWO-32", price=Decimal("1.00"), attribute_values=[taxonomy["ram_32"]]
        )
        services.set_product_attribute_values(actor=self.admin, product=one, attribute_values=[taxonomy["panel_ips"]])
        # Legacy shape the services no longer write: one product reaching the same
        # value through a product link AND a coordinate must still count once.
        ProductAttributeValue.objects.create(
            product=one, attribute=taxonomy["ram"], attribute_value=taxonomy["ram_16"]
        )
        rows = {value.id: value.usage_count for value in selectors.get_attribute_values_admin()}
        self.assertEqual(rows[taxonomy["ram_16"].id], 2)  # one (both paths) + two (coordinate)
        self.assertEqual(rows[taxonomy["ram_32"].id], 1)
        self.assertEqual(rows[taxonomy["panel_ips"].id], 1)
        self.assertTrue(VariantAttributeValue.objects.filter(variant=v_one).exists())

    def test_the_count_is_not_an_or_across_two_join_paths(self) -> None:
        sql = str(selectors.get_attribute_values_admin().query)
        self.assertNotIn(" OR ", sql)


# ---------------------------------------------------------------------------
# A10 — the Django admin never writes around the services
# ---------------------------------------------------------------------------


class DjangoAdminReadOnlyTests(APITestCase):
    def setUp(self) -> None:
        self.request = RequestFactory().get("/admin/")
        self.request.user = make_user("sup-admin-site", AuthorityType.SUPERADMIN)
        self.request.user.is_superuser = True

    def _model_admin(self, model: type) -> Any:
        return admin.site._registry[model]

    def test_invariant_fields_are_read_only(self) -> None:
        expectations = {
            Category: {"parent", "department", "product_type", "image"},
            Product: {"status", "category", "product_type"},
            ProductVariant: {"product", "sku", "is_default", "is_active", "coordinates_key", "stock_cached"},
            ProductImage: {"product", "variant", "image", "is_primary"},
            Brand: {"logo"},
            Attribute: {"product_type", "value_type", "is_variant_axis"},
            AttributeValue: {"attribute", "value_text", "value_number"},
        }
        for model, fields in expectations.items():
            with self.subTest(model=model.__name__):
                readonly = set(self._model_admin(model).get_readonly_fields(self.request, model()))
                self.assertLessEqual(fields, readonly)

    def test_service_owned_rows_cannot_be_added_or_deleted_here(self) -> None:
        for model in (Category, Product, ProductVariant, ProductImage, VariantAttributeValue, AttributeValue):
            with self.subTest(model=model.__name__):
                model_admin = self._model_admin(model)
                self.assertFalse(model_admin.has_add_permission(self.request))
        for model in (Category, Brand, Product, ProductVariant, ProductImage, VariantAttributeValue):
            with self.subTest(model=model.__name__):
                self.assertFalse(self._model_admin(model).has_delete_permission(self.request))
        self.assertFalse(self._model_admin(VariantAttributeValue).has_change_permission(self.request))


# ---------------------------------------------------------------------------
# A11 — request validation lives in serializers
# ---------------------------------------------------------------------------


class RelatedLinkValidationTests(_StaffClientMixin, APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-related-val", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, _ = make_product(self.taxonomy, self.admin)
        self._as(self.admin)

    def test_missing_or_malformed_target_is_a_validation_error(self) -> None:
        url = reverse("v1:inventory:related-create", args=[self.product.id])
        for body in ({}, {"to_product": "nope"}):
            with self.subTest(body=body):
                response = self.client.post(url, body, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
                self.assertIn("to_product", response.data["error"]["details"])

    def test_bad_relation_is_a_validation_error_and_unknown_target_a_404(self) -> None:
        url = reverse("v1:inventory:related-create", args=[self.product.id])
        response = self.client.post(url, {"to_product": str(self.product.id), "relation": "cousin"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("relation", response.data["error"]["details"])
        response = self.client.post(url, {"to_product": "00000000-0000-4000-8000-000000000000"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class FacetShapeTests(APITestCase):
    """The facet payload keeps its documented string shapes after moving into a serializer."""

    def setUp(self) -> None:
        self.admin = make_user("adm-facets-shape", AuthorityType.ADMIN)
        make_product(make_taxonomy(), self.admin)

    def test_facet_values_are_strings(self) -> None:
        response = self.client.get(
            reverse("v1:inventory:public-product-list"), {"category": "laptops", "include_facets": "true"}
        )
        facets = response.data["meta"]["facets"]
        self.assertEqual(facets["price"], {"min": "250000.00", "max": "250000.00"})
        self.assertIsInstance(facets["brands"][0]["id"], str)
        ram = next(entry for entry in facets["attributes"] if entry["code"] == "ram")
        self.assertIsInstance(ram["attribute_id"], str)
        self.assertEqual(ram["values"][0]["value_number"], "16.000")
        self.assertIsInstance(ram["values"][0]["id"], str)
        self.assertEqual((ram["min"], ram["max"]), ("16.000", "16.000"))
        self.assertEqual(ram["values"][0]["product_count"], 1)
