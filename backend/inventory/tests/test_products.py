"""Product lifecycle, admin endpoints, and business-rule tests."""

from __future__ import annotations

from authenticate.constants import AuthorityType
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from inventory.constants import ErrorCode, ProductStatus
from inventory.exceptions import LifecycleError
from inventory.models import Category, Product
from inventory.services import (
    archive_product,
    create_product,
    delete_draft_product,
    publish_product,
)
from inventory.tests.factories import make_product, make_taxonomy, make_user, token_for, uploaded_png


class ProductAdminEndpointTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adminp", AuthorityType.ADMIN)
        self.superadmin = make_user("rootp", AuthorityType.SUPERADMIN)
        self.taxonomy = make_taxonomy()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")

    def test_create_product_copies_type_from_category(self) -> None:
        response = self.client.post(
            reverse("v1:inventory:product-list"),
            {
                "name": "ROG Ally",
                "slug": "rog-ally",
                "brand": str(self.taxonomy["brand"].id),
                "category": str(self.taxonomy["category"].id),
            },
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["data"]["status"], "draft")
        product = Product.objects.get(slug="rog-ally")
        self.assertEqual(product.product_type_id, self.taxonomy["product_type"].id)
        self.assertEqual(product.created_by_id, self.admin.id)

    def test_create_product_rejects_structural_category(self) -> None:
        structural = Category.objects.create(
            department=self.taxonomy["department"], name="Parent Only", slug="parent-only"
        )
        response = self.client.post(
            reverse("v1:inventory:product-list"),
            {
                "name": "Nowhere",
                "slug": "nowhere",
                "brand": str(self.taxonomy["brand"].id),
                "category": str(structural.id),
            },
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.PRODUCT_CATEGORY_INVALID)

    def test_create_product_validates_tags(self) -> None:
        response = self.client.post(
            reverse("v1:inventory:product-list"),
            {
                "name": "Tagged",
                "slug": "tagged",
                "brand": str(self.taxonomy["brand"].id),
                "category": str(self.taxonomy["category"].id),
                "tags": ["ok", ""],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("tags", response.data["error"]["details"])

    def test_admin_list_filters_by_status_and_search(self) -> None:
        make_product(self.taxonomy, self.admin)
        make_product(
            self.taxonomy,
            self.admin,
            name="TUF A15",
            slug="tuf-a15",
            sku="TUF-A15",
            publish=False,
            stock=0,
        )
        response = self.client.get(reverse("v1:inventory:product-list"), {"status": "draft"})
        self.assertEqual(response.data["meta"]["count"], 1)
        self.assertEqual(response.data["data"][0]["slug"], "tuf-a15")
        response = self.client.get(reverse("v1:inventory:product-list"), {"q": "zephyrus"})
        self.assertEqual(response.data["meta"]["count"], 1)

    def test_admin_surface_rejects_anonymous_and_admits_admin(self) -> None:
        """The staff tier was removed on 2026-08-18, so no authenticated authority is
        refused here any more — this asserts the two facts that remain: an
        anonymous caller is rejected, and an admin gets through. The tier that
        used to fail this gate is the one the store actually employs.
        """
        self.client.credentials()
        anonymous = self.client.get(reverse("v1:inventory:product-list"))
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")
        allowed = self.client.get(reverse("v1:inventory:product-list"))
        self.assertEqual(allowed.status_code, status.HTTP_200_OK)

    def test_publish_blocked_without_variant_and_image(self) -> None:
        product = create_product(
            actor=self.admin,
            name="Bare",
            slug="bare",
            brand=self.taxonomy["brand"],
            category=self.taxonomy["category"],
        )
        response = self.client.post(reverse("v1:inventory:product-publish", args=[product.id]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.PRODUCT_PUBLISH_BLOCKED)

    def test_publish_and_archive_flow(self) -> None:
        product, _ = make_product(self.taxonomy, self.admin, publish=False)
        response = self.client.post(reverse("v1:inventory:product-publish", args=[product.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["status"], ProductStatus.PUBLISHED)
        response = self.client.post(reverse("v1:inventory:product-archive", args=[product.id]))
        self.assertEqual(response.data["data"]["status"], ProductStatus.ARCHIVED)

    def test_double_publish_rejected(self) -> None:
        product, _ = make_product(self.taxonomy, self.admin)
        response = self.client.post(reverse("v1:inventory:product-publish", args=[product.id]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.PRODUCT_STATUS_INVALID)

    def test_delete_published_product_blocked(self) -> None:
        """Deleting structural catalogue records is superadmin-only since 2026-08-18
        (registry `requires_superadmin`), so this drives the endpoint as the owner.
        """
        product, _ = make_product(self.taxonomy, self.admin)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.superadmin)}")
        response = self.client.delete(reverse("v1:inventory:product-detail", args=[product.id]))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.PRODUCT_DELETE_BLOCKED)

    def test_delete_clean_draft_succeeds(self) -> None:
        product = create_product(
            actor=self.admin,
            name="Gone Soon",
            slug="gone-soon",
            brand=self.taxonomy["brand"],
            category=self.taxonomy["category"],
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.superadmin)}")
        response = self.client.delete(reverse("v1:inventory:product-detail", args=[product.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(Product.objects.filter(slug="gone-soon").exists())

    def test_specifications_bulk_set(self) -> None:
        product, _ = make_product(self.taxonomy, self.admin)
        rows = [
            {"group": "Display", "label": "Panel", "value": "14-inch IPS"},
            {"group": "Display", "label": "Refresh", "value": "120Hz"},
        ]
        response = self.client.put(
            reverse("v1:inventory:product-specifications", args=[product.id]), rows, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["data"]["specifications"]), 2)

    def test_specifications_duplicate_rows_rejected(self) -> None:
        product, _ = make_product(self.taxonomy, self.admin)
        rows = [
            {"group": "Display", "label": "Panel", "value": "IPS"},
            {"group": "Display", "label": "Panel", "value": "OLED"},
        ]
        response = self.client.put(
            reverse("v1:inventory:product-specifications", args=[product.id]), rows, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.PRODUCT_SPEC_DUPLICATE)

    def test_product_attribute_links_set_and_axis_rejected(self) -> None:
        product, _ = make_product(self.taxonomy, self.admin)
        response = self.client.put(
            reverse("v1:inventory:product-attributes", args=[product.id]),
            {"attribute_value_ids": [str(self.taxonomy["panel_ips"].id)]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["data"]["attribute_links"]), 1)
        response = self.client.put(
            reverse("v1:inventory:product-attributes", args=[product.id]),
            {"attribute_value_ids": [str(self.taxonomy["ram_16"].id)]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.VARIANT_COORDINATES_INVALID)

    def test_related_link_and_self_link_rejected(self) -> None:
        product, _ = make_product(self.taxonomy, self.admin)
        other, _ = make_product(self.taxonomy, self.admin, name="TUF A15", slug="tuf-a15", sku="TUF-A15")
        response = self.client.post(
            reverse("v1:inventory:related-create", args=[product.id]),
            {"to_product": str(other.id), "relation": "similar"},
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        response = self.client.post(
            reverse("v1:inventory:related-create", args=[product.id]),
            {"to_product": str(product.id), "relation": "similar"},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.RELATED_SELF_LINK)

    def test_unlinking_a_related_product(self) -> None:
        """ROADMAP.md §11.5: the unlink path had no test."""
        from audit.models import AuditEvent

        from inventory.models import RelatedProduct

        product, _ = make_product(self.taxonomy, self.admin)
        other, _ = make_product(self.taxonomy, self.admin, name="TUF A15", slug="tuf-a15", sku="TUF-A15")
        created = self.client.post(
            reverse("v1:inventory:related-create", args=[product.id]),
            {"to_product": str(other.id), "relation": "similar"},
        )
        url = reverse("v1:inventory:related-detail", args=[created.data["data"]["id"]])
        anonymous = self.client_class().delete(url)
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(anonymous.data["error"]["code"], "AUTHENTICATION_REQUIRED")
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(response.data["success"])
        self.assertFalse(RelatedProduct.objects.filter(from_product=product).exists())
        self.assertTrue(AuditEvent.objects.filter(action="related_unlinked").exists())
        again = self.client.delete(url)
        self.assertEqual(again.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(again.data["success"])

    def test_image_upload_and_content_validation(self) -> None:
        product, _ = make_product(self.taxonomy, self.admin, publish=False, stock=0)
        response = self.client.post(
            reverse("v1:inventory:image-create", args=[product.id]),
            {"image": uploaded_png("g14-side.png"), "alt_text": "Side view"},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        from django.core.files.uploadedfile import SimpleUploadedFile

        fake = SimpleUploadedFile("not-image.png", b"plainly not an image", content_type="image/png")
        response = self.client.post(
            reverse("v1:inventory:image-create", args=[product.id]),
            {"image": fake, "alt_text": "Nope"},
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("image", response.data["error"]["details"])


class ProductServiceRuleTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adminq", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()

    def test_archive_requires_published(self) -> None:
        product, _ = make_product(self.taxonomy, self.admin, publish=False)
        with self.assertRaises(LifecycleError):
            archive_product(actor=self.admin, product=product)

    def test_delete_draft_with_stock_history_blocked(self) -> None:
        product, _ = make_product(self.taxonomy, self.admin, publish=False, stock=5)
        with self.assertRaises(LifecycleError):
            delete_draft_product(actor=self.admin, product=product)

    def test_republish_after_archive(self) -> None:
        product, _ = make_product(self.taxonomy, self.admin)
        archive_product(actor=self.admin, product=product)
        publish_product(actor=self.admin, product=product)
        product.refresh_from_db()
        self.assertEqual(product.status, ProductStatus.PUBLISHED)

    def test_audit_events_emitted(self) -> None:
        from audit.models import AuditEvent

        make_product(self.taxonomy, self.admin, publish=False, stock=0)
        actions = set(AuditEvent.objects.values_list("action", flat=True))
        self.assertIn("product_created", actions)
        self.assertIn("variant_created", actions)
