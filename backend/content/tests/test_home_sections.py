"""Home Browse sections (owner request 2026-12-11): staff pin categories to
the storefront home; the public read shows each with its top products."""

from __future__ import annotations

from audit.models import AuditEvent
from core.nepal.calendar import nepal_today
from customers.tests.factories import customer_client, make_customer
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from inventory.models import Category, ProductViewDaily
from inventory.tests.factories import make_product, make_taxonomy, make_user, token_for
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from content import services
from content.constants import HOME_SECTION_PRODUCTS, HOME_SECTIONS_MAX, ErrorCode
from content.models import HomeCategorySection


class _Base(APITestCase):
    def setUp(self) -> None:
        self.staff = make_user("home-editor")
        self.client_s = APIClient()
        self.client_s.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.staff)}")
        self.taxonomy = make_taxonomy()
        self.category = self.taxonomy["category"]
        self.product, _ = make_product(self.taxonomy, self.staff)

    def assert_error(self, response, http_status: int, code: str) -> None:
        self.assertEqual(response.status_code, http_status, response.data)
        self.assertFalse(response.data["success"])
        self.assertEqual(response.data["error"]["code"], code)

    def _category(self, slug: str, *, parent: Category | None = None, **extra) -> Category:
        return Category.objects.create(
            department=self.taxonomy["department"],
            product_type=self.taxonomy["product_type"],
            parent=parent,
            name=slug.title(),
            slug=slug,
            **extra,
        )

    def _product(self, slug: str, category: Category | None = None, **extra):
        taxonomy = {**self.taxonomy, "category": category or self.category}
        product, _ = make_product(taxonomy, self.staff, name=slug.title(), slug=slug, sku=slug.upper(), **extra)
        return product

    def _section(self, category: Category | None = None, **overrides) -> HomeCategorySection:
        values = {"is_published": True, **overrides}
        return services.create_home_section(actor=self.staff, category_id=(category or self.category).id, **values)


class HomeSectionAdminTests(_Base):
    def _create(self, **overrides):
        payload = {"category": str(self.category.id), "heading": "  Laptops for every budget  "}
        payload.update(overrides)
        return self.client_s.post(reverse("v1:content:admin-home-sections"), payload, format="json")

    def test_create_success_envelope_and_audit(self) -> None:
        response = self._create()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(response.data["success"])
        data = response.data["data"]
        self.assertEqual(
            set(data),
            {"id", "category", "is_visible", "heading", "position", "is_published", "created_at", "updated_at"},
        )
        self.assertEqual(data["category"]["slug"], "laptops")
        self.assertTrue(data["is_visible"])
        self.assertEqual(data["heading"], "Laptops for every budget")
        self.assertFalse(data["is_published"])
        self.assertEqual(data["position"], 0)
        self.assertTrue(
            AuditEvent.objects.filter(
                app_label="content", action="home_section_created", entity_id=data["id"]
            ).exists()
        )

    def test_validation_failures(self) -> None:
        cases = {
            "category": {"category": "not-a-uuid"},
            "heading": {"heading": "x" * 81},
            "position": {"position": -1},
        }
        for field, overrides in cases.items():
            with self.subTest(field=field):
                response = self._create(**overrides)
                self.assert_error(response, status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR")
                self.assertIn(field, response.data["error"]["details"])
        missing = self.client_s.post(reverse("v1:content:admin-home-sections"), {}, format="json")
        self.assert_error(missing, status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR")

    def test_business_rule_failures(self) -> None:
        unknown = self._create(category="00000000-0000-0000-0000-000000000000")
        self.assert_error(unknown, status.HTTP_400_BAD_REQUEST, ErrorCode.HOME_SECTION_CATEGORY_INVALID)
        self.assertEqual(self._create().status_code, status.HTTP_201_CREATED)
        taken = self._create()
        self.assert_error(taken, status.HTTP_409_CONFLICT, ErrorCode.HOME_SECTION_CATEGORY_TAKEN)
        for index in range(HOME_SECTIONS_MAX - 1):
            self._section(self._category(f"extra-{index}"))
        full = self._create(category=str(self._category("one-too-many").id))
        self.assert_error(full, status.HTTP_400_BAD_REQUEST, ErrorCode.HOME_SECTIONS_FULL)

    def test_list_read_update_delete(self) -> None:
        first = self._section()
        other = self._category("tablets")
        second = self._section(other, is_published=False)
        listed = self.client_s.get(reverse("v1:content:admin-home-sections"))
        self.assertEqual([row["id"] for row in listed.data["data"]], [str(first.id), str(second.id)])
        self.assertEqual(listed.data["meta"]["count"], 2)

        url = reverse("v1:content:admin-home-section-detail", args=[second.id])
        self.assertEqual(self.client_s.get(url).data["data"]["category"]["slug"], "tablets")
        updated = self.client_s.patch(url, {"position": 0, "is_published": True, "heading": "Tabs"}, format="json")
        self.assertEqual(updated.status_code, status.HTTP_200_OK, updated.data)
        self.assertEqual((updated.data["data"]["position"], updated.data["data"]["heading"]), (0, "Tabs"))
        moved = self.client_s.patch(url, {"category": str(self.category.id)}, format="json")
        self.assert_error(moved, status.HTTP_409_CONFLICT, ErrorCode.HOME_SECTION_CATEGORY_TAKEN)
        third = self._category("phones")
        moved = self.client_s.patch(url, {"category": str(third.id)}, format="json")
        self.assertEqual(moved.data["data"]["category"]["slug"], "phones")
        self.assertTrue(AuditEvent.objects.filter(action="home_section_updated", entity_id=str(second.id)).exists())

        deleted = self.client_s.delete(url)
        self.assertEqual(deleted.status_code, status.HTTP_200_OK)
        self.assertTrue(deleted.data["success"])
        self.assertFalse(HomeCategorySection.objects.filter(pk=second.pk).exists())
        self.assertTrue(AuditEvent.objects.filter(action="home_section_deleted", entity_id=str(second.id)).exists())

    def test_hidden_category_is_flagged_not_visible(self) -> None:
        hidden = self._category("hidden", is_active=False)
        response = self._create(category=str(hidden.id))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertFalse(response.data["data"]["is_visible"])
        self.assertFalse(response.data["data"]["category"]["is_active"])

    def test_not_found(self) -> None:
        for pk in ("nope", "00000000-0000-0000-0000-000000000000"):
            response = self.client_s.get(reverse("v1:content:admin-home-section-detail", args=[pk]))
            self.assert_error(response, status.HTTP_404_NOT_FOUND, "NOT_FOUND")

    def test_auth_and_permission_failures(self) -> None:
        anonymous = APIClient().get(reverse("v1:content:admin-home-sections"))
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(anonymous.data["success"])
        shopper = customer_client(make_customer("home-shopper@example.com"))
        refused = shopper.post(reverse("v1:content:admin-home-sections"), {}, format="json")
        self.assertIn(refused.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
        self.assertFalse(refused.data["success"])

    def test_deleting_the_category_removes_its_section(self) -> None:
        empty = self._category("empty")
        section = self._section(empty)
        empty.delete()
        self.assertFalse(HomeCategorySection.objects.filter(pk=section.pk).exists())


class HomeSectionPublicTests(_Base):
    def _read(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")  # ignored, never refused
        response = client.get(reverse("v1:content:public-home-sections"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        return response

    def test_sections_in_order_with_header_and_cards(self) -> None:
        tablets = self._category("tablets")
        self._product("galaxy-tab", tablets)
        second = self._section(position=2, heading="")
        first = self._section(tablets, position=1, heading="Tablets on sale")
        response = self._read()
        rows = response.data["data"]
        self.assertEqual([row["id"] for row in rows], [str(first.id), str(second.id)])
        self.assertEqual(set(rows[0]), {"id", "heading", "category", "products"})
        self.assertEqual(rows[0]["heading"], "Tablets on sale")
        self.assertEqual(rows[1]["heading"], "Laptops")  # blank heading: the category's name
        self.assertEqual(set(rows[1]["category"]), {"id", "name", "slug", "image_url"})
        self.assertEqual(rows[1]["products"][0]["id"], str(self.product.id))
        self.assertIn("price_min", rows[1]["products"][0])  # the storefront ProductCard
        self.assertIn("public", response["Cache-Control"])

    def test_hidden_unpublished_and_empty_sections_are_left_out(self) -> None:
        self._section(is_published=False)
        inactive = self._category("inactive", is_active=False)
        self._section(inactive)
        self._section(self._category("nothing-listed"))
        drafts = self._category("drafts-only")
        self._product("draft", drafts, publish=False)
        self._section(drafts)
        self.assertEqual(self._read().data["data"], [])

    def test_ranking_featured_then_popular_then_newest_with_subcategories(self) -> None:
        child = self._category("gaming-laptops", parent=self.category)
        popular = self._product("popular")
        featured = self._product("featured")
        featured.is_featured = True
        featured.save(update_fields=["is_featured"])
        in_child = self._product("in-child", child)
        ProductViewDaily.objects.create(product=popular, day=nepal_today(), count=50)
        self._section()
        ids = [card["id"] for card in self._read().data["data"][0]["products"]]
        # Featured first, then by views; the rest newest first (in-child, then the setUp product).
        self.assertEqual(ids, [str(featured.id), str(popular.id), str(in_child.id), str(self.product.id)])

    def test_at_most_the_product_limit_per_section(self) -> None:
        for index in range(HOME_SECTION_PRODUCTS):
            self._product(f"extra-{index}")
        self._section()
        self.assertEqual(len(self._read().data["data"][0]["products"]), HOME_SECTION_PRODUCTS)

    def test_one_query_per_section_plus_a_fixed_card_read(self) -> None:
        self._section()
        with CaptureQueriesContext(connection) as one:
            self._read()
        tablets = self._category("tablets")
        for index in range(3):
            self._product(f"tab-{index}", tablets)
        self._section(tablets)
        with CaptureQueriesContext(connection) as two:
            response = self._read()
        self.assertEqual(len(response.data["data"]), 2)
        self.assertEqual(len(two), len(one) + 1)  # one ranking query for the extra section, nothing per product
