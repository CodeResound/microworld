"""Taxonomy endpoint + service tests: departments, categories, brands, attributes."""

from __future__ import annotations

from authenticate.constants import AuthorityType
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from inventory.constants import AttributeValueType, ErrorCode
from inventory.exceptions import InventoryError, LifecycleError, TreeInvalidError
from inventory.models import Category, Department
from inventory.services import (
    create_attribute_value,
    create_category,
    update_category,
    update_taxonomy_record,
)
from inventory.tests.factories import make_taxonomy, make_user, token_for


class TaxonomyEndpointTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adminx", AuthorityType.ADMIN)
        self.superadmin = make_user("rootx", AuthorityType.SUPERADMIN)
        self.taxonomy = make_taxonomy()

    def _auth(self, user) -> None:
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(user)}")

    def test_department_list_requires_auth(self) -> None:
        response = self.client.get(reverse("v1:inventory:department-list"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(response.data["success"])
        self.assertIn("code", response.data["error"])

    def test_department_list_admits_admin(self) -> None:
        """The staff tier was removed on 2026-08-18, so no authenticated authority is
        refused here any more — this asserts the two facts that remain: an
        anonymous caller is rejected, and an admin gets through. The tier that
        used to fail this gate is the one the store actually employs.
        """
        self._auth(self.admin)
        response = self.client.get(reverse("v1:inventory:department-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_department_create_success_envelope(self) -> None:
        self._auth(self.admin)
        response = self.client.post(
            reverse("v1:inventory:department-list"),
            {"name": "Mobiles", "slug": "mobiles", "display_order": 2},
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["success"])
        self.assertEqual(response.data["data"]["slug"], "mobiles")
        self.assertIn("meta", response.data)

    def test_department_create_rejects_bad_slug(self) -> None:
        self._auth(self.admin)
        response = self.client.post(reverse("v1:inventory:department-list"), {"name": "Bad", "slug": "Bad Slug!"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertIn("slug", response.data["error"]["details"])

    def test_department_delete_in_use_conflict(self) -> None:
        """Deleting structural catalogue records is superadmin-only since 2026-08-18
        (registry `requires_superadmin`), so this drives the endpoint as the owner.
        """
        self._auth(self.superadmin)
        response = self.client.delete(reverse("v1:inventory:department-detail", args=[self.taxonomy["department"].id]))
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], ErrorCode.DEPARTMENT_IN_USE)

    def test_department_delete_unused_succeeds(self) -> None:
        self._auth(self.superadmin)
        empty = Department.objects.create(name="Empty", slug="empty")
        response = self.client.delete(reverse("v1:inventory:department-detail", args=[empty.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(Department.objects.filter(pk=empty.id).exists())

    def test_admin_may_update_but_not_delete_a_department(self) -> None:
        """The split the owner asked for: admin edits the catalogue, owner deletes from it."""
        self._auth(self.admin)
        refused = self.client.delete(reverse("v1:inventory:department-detail", args=[self.taxonomy["department"].id]))
        self.assertEqual(refused.status_code, status.HTTP_403_FORBIDDEN)

    def test_department_patch_updates(self) -> None:
        self._auth(self.admin)
        response = self.client.patch(
            reverse("v1:inventory:department-detail", args=[self.taxonomy["department"].id]),
            {"display_order": 9},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["display_order"], 9)

    def test_department_detail_not_found(self) -> None:
        self._auth(self.admin)
        response = self.client.patch(
            reverse("v1:inventory:department-detail", args=["00000000-0000-0000-0000-000000000000"]),
            {"display_order": 1},
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.data["error"]["code"], "NOT_FOUND")

    def test_attribute_value_create_sets_numeric_twin(self) -> None:
        self._auth(self.admin)
        response = self.client.post(
            reverse("v1:inventory:attribute-value-list"),
            {"attribute": str(self.taxonomy["ram"].id), "value_text": "64"},
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["data"]["value_number"], "64.000")

    def test_attribute_value_rejects_non_numeric_for_integer(self) -> None:
        self._auth(self.admin)
        response = self.client.post(
            reverse("v1:inventory:attribute-value-list"),
            {"attribute": str(self.taxonomy["ram"].id), "value_text": "lots"},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.ATTRIBUTE_VALUE_INVALID)

    def test_attribute_value_list_filters_by_attribute(self) -> None:
        self._auth(self.admin)
        response = self.client.get(
            reverse("v1:inventory:attribute-value-list"), {"attribute": str(self.taxonomy["ram"].id)}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["data"]), 2)


class CategoryServiceTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adminy", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()

    def test_child_department_must_match_parent(self) -> None:
        other = Department.objects.create(name="Audio", slug="audio")
        with self.assertRaises(TreeInvalidError):
            create_category(
                actor=self.admin,
                department=other,
                parent=self.taxonomy["category"],
                name="Bad",
                slug="bad-child",
            )

    def test_depth_limit_enforced(self) -> None:
        level2 = create_category(
            actor=self.admin,
            department=self.taxonomy["department"],
            parent=self.taxonomy["category"],
            name="Gaming",
            slug="gaming-laptops",
        )
        level3 = create_category(
            actor=self.admin,
            department=self.taxonomy["department"],
            parent=level2,
            name="Extreme",
            slug="extreme-gaming",
        )
        with self.assertRaises(TreeInvalidError):
            create_category(
                actor=self.admin,
                department=self.taxonomy["department"],
                parent=level3,
                name="Too Deep",
                slug="too-deep",
            )

    def test_category_cannot_be_own_parent(self) -> None:
        with self.assertRaises(TreeInvalidError):
            update_category(actor=self.admin, category=self.taxonomy["category"], parent=self.taxonomy["category"])

    def test_product_type_locked_while_products_exist(self) -> None:
        from inventory.tests.factories import make_product

        make_product(self.taxonomy, self.admin, publish=False, stock=0)
        with self.assertRaises(LifecycleError):
            update_category(actor=self.admin, category=self.taxonomy["category"], product_type=None)

    def test_attribute_value_type_locked_once_values_exist(self) -> None:
        with self.assertRaises(InventoryError):
            update_taxonomy_record(
                actor=self.admin,
                instance=self.taxonomy["ram"],
                entity_type="attribute",
                value_type=AttributeValueType.TEXT,
            )

    def test_boolean_attribute_value_validated(self) -> None:
        from inventory.models import Attribute

        flag = Attribute.objects.create(
            product_type=self.taxonomy["product_type"],
            name="Backlit",
            code="backlit",
            value_type=AttributeValueType.BOOLEAN,
        )
        with self.assertRaises(InventoryError):
            create_attribute_value(actor=self.admin, attribute=flag, value_text="yes")
        value = create_attribute_value(actor=self.admin, attribute=flag, value_text="true")
        self.assertIsNone(value.value_number)

    def test_unique_sibling_names(self) -> None:
        Category.objects.create(
            department=self.taxonomy["department"],
            parent=self.taxonomy["category"],
            name="Gaming",
            slug="gaming-a",
        )
        from django.db import IntegrityError

        with self.assertRaises(IntegrityError):
            Category.objects.create(
                department=self.taxonomy["department"],
                parent=self.taxonomy["category"],
                name="Gaming",
                slug="gaming-b",
            )
