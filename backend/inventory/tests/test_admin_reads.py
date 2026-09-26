"""Admin catalogue reads added for the admin portal (ROADMAP.md §16, items 2.4 and 3.1–3.11).

Variant list and detail, single-record taxonomy reads, the count fields on
brands/categories/attribute values, product-list ordering and row figures,
stock-ledger filters, and brand-logo removal.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from authenticate.constants import AuthorityType
from core.nepal.constants import NEPAL_TZ
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from inventory import services
from inventory.constants import ProductStatus, StockMovementReason
from inventory.models import Brand, Category, ProductVariant, StockMovement
from inventory.tests.factories import make_product, make_taxonomy, make_user, token_for, uploaded_png

ABSENT = "00000000-0000-4000-8000-000000000000"


class _AdminBase(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-reads", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")

    def _second_variant(self, product, *, sku: str, price: str, active: bool = True) -> ProductVariant:
        variant = services.create_variant(
            actor=self.admin,
            product=product,
            sku=sku,
            price=Decimal(price),
            attribute_values=[self.taxonomy["ram_32"]],
        )
        if not active:
            services.update_variant(actor=self.admin, variant=variant, attribute_values=None, is_active=False)
        return variant


class VariantListTests(_AdminBase):
    def setUp(self) -> None:
        super().setUp()
        self.laptop, self.laptop_16 = make_product(self.taxonomy, self.admin)
        self.laptop_32 = self._second_variant(self.laptop, sku="ZEP-G14-32", price="290000.00")
        self.draft, self.draft_v = make_product(
            self.taxonomy, self.admin, name="Vivobook 15", slug="vivobook-15", sku="VIVO-15", publish=False
        )
        services.update_variant(
            actor=self.admin, variant=self.laptop_32, attribute_values=None, compare_at_price=Decimal("300000.00")
        )
        self.url = reverse("v1:inventory:variant-list")

    def _skus(self, **params: str) -> list[str]:
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return [row["sku"] for row in response.data["data"]]

    def test_lists_every_variant_with_its_product_in_a_paginated_envelope(self) -> None:
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        self.assertEqual(response.data["meta"]["count"], 3)
        row = next(r for r in response.data["data"] if r["sku"] == "ZEP-G14-16")
        self.assertEqual(row["product_id"], str(self.laptop.id))
        self.assertEqual(row["product_name"], "Zephyrus G14")
        self.assertEqual(row["coordinates"][0]["value"], "16")

    def test_q_matches_sku_or_product_name(self) -> None:
        self.assertEqual(self._skus(q="vivo"), ["VIVO-15"])
        self.assertEqual(sorted(self._skus(q="g14-32")), ["ZEP-G14-32"])
        self.assertEqual(sorted(self._skus(q="zephyrus")), ["ZEP-G14-16", "ZEP-G14-32"])

    def test_on_offer_keeps_variants_with_a_compare_at_price(self) -> None:
        self.assertEqual(self._skus(on_offer="true"), ["ZEP-G14-32"])

    def test_product_status_and_active_filters(self) -> None:
        self.assertEqual(self._skus(product_status=ProductStatus.DRAFT), ["VIVO-15"])
        services.update_variant(actor=self.admin, variant=self.laptop_16, attribute_values=None, is_active=False)
        self.assertEqual(self._skus(active="false"), ["ZEP-G14-16"])
        self.assertNotIn("ZEP-G14-16", self._skus(active="true"))

    def test_invalid_filter_values_are_a_validation_error(self) -> None:
        response = self.client.get(self.url, {"active": "maybe", "product_status": "sold"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(set(response.data["error"]["details"]), {"active", "product_status"})

    def test_anonymous_is_401(self) -> None:
        self.client.credentials()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(response.data["success"])

    def test_query_count_does_not_grow_with_rows(self) -> None:
        with CaptureQueriesContext(connection) as small:
            self.client.get(self.url)
        for index in range(4):
            make_product(self.taxonomy, self.admin, name=f"Extra {index}", slug=f"extra-{index}", sku=f"EX-{index}")
        with CaptureQueriesContext(connection) as large:
            response = self.client.get(self.url)
        self.assertEqual(response.data["meta"]["count"], 7)
        self.assertEqual(len(large.captured_queries), len(small.captured_queries))


class VariantDetailReadTests(_AdminBase):
    def test_reads_one_variant(self) -> None:
        product, variant = make_product(self.taxonomy, self.admin)
        response = self.client.get(reverse("v1:inventory:variant-detail", args=[variant.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["product_name"], product.name)
        self.assertEqual(response.data["data"]["stock_cached"], 10)

    def test_absent_variant_is_404(self) -> None:
        response = self.client.get(reverse("v1:inventory:variant-detail", args=[ABSENT]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(response.data["success"])


class TaxonomyDetailReadTests(_AdminBase):
    def test_each_taxonomy_resource_reads_one_record(self) -> None:
        cases = {
            "department-detail": self.taxonomy["department"],
            "category-detail": self.taxonomy["category"],
            "brand-detail": self.taxonomy["brand"],
            "product-type-detail": self.taxonomy["product_type"],
            "attribute-detail": self.taxonomy["ram"],
            "attribute-value-detail": self.taxonomy["ram_16"],
        }
        for route, record in cases.items():
            with self.subTest(route=route):
                response = self.client.get(reverse(f"v1:inventory:{route}", args=[record.id]))
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(response.data["data"]["id"], str(record.id))
                missing = self.client.get(reverse(f"v1:inventory:{route}", args=[ABSENT]))
                self.assertEqual(missing.status_code, status.HTTP_404_NOT_FOUND)

    def test_anonymous_is_401(self) -> None:
        self.client.credentials()
        response = self.client.get(reverse("v1:inventory:brand-detail", args=[self.taxonomy["brand"].id]))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class CountFieldTests(_AdminBase):
    """`product_count`, `product_count_total` and `usage_count` count products, every status."""

    def setUp(self) -> None:
        super().setUp()
        self.leaf = self.taxonomy["category"]
        self.child = Category.objects.create(
            department=self.taxonomy["department"], parent=self.leaf, name="Gaming", slug="gaming"
        )
        self.grandchild = Category.objects.create(
            department=self.taxonomy["department"], parent=self.child, name="Thin", slug="thin"
        )
        self.a, _ = make_product(self.taxonomy, self.admin)
        self.b, _ = make_product(self.taxonomy, self.admin, name="Strix", slug="strix", sku="STRIX-1", publish=False)
        self.b.category = self.grandchild
        self.b.save(update_fields=["category"])
        # Two variants of one product carry RAM 32: still one product using the value.
        self._second_variant(self.a, sku="ZEP-G14-32", price="290000.00")
        services.set_product_attribute_values(
            actor=self.admin, product=self.a, attribute_values=[self.taxonomy["panel_ips"]]
        )

    def _by_id(self, route: str) -> dict[str, dict]:
        response = self.client.get(reverse(f"v1:inventory:{route}"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return {row["id"]: row for row in response.data["data"]}

    def test_category_direct_and_total_counts_follow_the_tree(self) -> None:
        rows = self._by_id("category-list")
        self.assertEqual(
            (rows[str(self.leaf.id)]["product_count"], rows[str(self.leaf.id)]["product_count_total"]), (1, 2)
        )
        self.assertEqual(
            (rows[str(self.child.id)]["product_count"], rows[str(self.child.id)]["product_count_total"]), (0, 1)
        )
        self.assertEqual(rows[str(self.grandchild.id)]["product_count"], 1)

    def test_category_total_matches_the_product_list_filter(self) -> None:
        response = self.client.get(reverse("v1:inventory:product-list"), {"category": str(self.leaf.id)})
        rows = self._by_id("category-list")
        self.assertEqual(response.data["meta"]["count"], rows[str(self.leaf.id)]["product_count_total"])

    def test_brand_counts_every_status(self) -> None:
        other = Brand.objects.create(name="Lenovo", slug="lenovo")
        rows = self._by_id("brand-list")
        self.assertEqual(rows[str(self.taxonomy["brand"].id)]["product_count"], 2)
        self.assertEqual(rows[str(other.id)]["product_count"], 0)

    def test_attribute_value_usage_counts_distinct_products(self) -> None:
        rows = self._by_id("attribute-value-list")
        self.assertEqual(rows[str(self.taxonomy["ram_16"].id)]["usage_count"], 2)
        self.assertEqual(rows[str(self.taxonomy["ram_32"].id)]["usage_count"], 1)
        self.assertEqual(rows[str(self.taxonomy["panel_ips"].id)]["usage_count"], 1)

    def test_detail_create_and_update_responses_carry_the_counts(self) -> None:
        detail = self.client.get(reverse("v1:inventory:brand-detail", args=[self.taxonomy["brand"].id]))
        self.assertEqual(detail.data["data"]["product_count"], 2)
        created = self.client.post(reverse("v1:inventory:brand-list"), {"name": "Acer", "slug": "acer"}, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.assertEqual(created.data["data"]["product_count"], 0)
        patched = self.client.patch(
            reverse("v1:inventory:category-detail", args=[self.leaf.id]), {"description": "x"}, format="json"
        )
        self.assertEqual(patched.status_code, status.HTTP_200_OK)
        self.assertEqual(patched.data["data"]["product_count_total"], 2)

    def test_count_queries_do_not_grow_with_rows(self) -> None:
        with CaptureQueriesContext(connection) as small:
            self.client.get(reverse("v1:inventory:category-list"))
        for index in range(4):
            Category.objects.create(department=self.taxonomy["department"], name=f"C{index}", slug=f"c-{index}")
        with CaptureQueriesContext(connection) as large:
            self.client.get(reverse("v1:inventory:category-list"))
        self.assertEqual(len(large.captured_queries), len(small.captured_queries))


class ProductListRowAndOrderingTests(_AdminBase):
    def setUp(self) -> None:
        super().setUp()
        self.alpha, _ = make_product(self.taxonomy, self.admin, name="Alpha", slug="alpha", sku="ALPHA-1")
        self.beta, _ = make_product(
            self.taxonomy, self.admin, name="Beta", slug="beta", sku="BETA-1", price="100000.00"
        )
        self._second_variant(self.beta, sku="BETA-2", price="150000.00")
        self.url = reverse("v1:inventory:product-list")

    def _names(self, **params: str) -> list[str]:
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return [row["name"] for row in response.data["data"]]

    def test_ordering_by_name_both_ways(self) -> None:
        self.assertEqual(self._names(ordering="name"), ["Alpha", "Beta"])
        self.assertEqual(self._names(ordering="-name"), ["Beta", "Alpha"])

    def test_default_ordering_is_newest_first(self) -> None:
        self.assertEqual(self._names(), ["Beta", "Alpha"])

    def test_unknown_ordering_is_a_validation_error(self) -> None:
        response = self.client.get(self.url, {"ordering": "price"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ordering", response.data["error"]["details"])

    def test_row_figures(self) -> None:
        rows = {row["name"]: row for row in self.client.get(self.url).data["data"]}
        beta = rows["Beta"]
        self.assertEqual((beta["price_min"], beta["price_max"]), ("100000.00", "150000.00"))
        self.assertEqual(beta["stock_total"], 10)
        self.assertEqual(beta["primary_image_url"], f"/api/v1/inventory/images/{self.beta.images.get().id}/file/")

    def test_price_range_ignores_inactive_variants_but_stock_counts_them(self) -> None:
        extra = self._second_variant(self.alpha, sku="ALPHA-2", price="999999.00", active=False)
        services.record_stock_movement(actor=self.admin, variant=extra, quantity=5, reason=StockMovementReason.INITIAL)
        row = next(r for r in self.client.get(self.url).data["data"] if r["name"] == "Alpha")
        self.assertEqual(row["price_max"], "250000.00")
        self.assertEqual(row["stock_total"], 15)

    def test_sku_search_does_not_inflate_the_row_figures(self) -> None:
        # Both Beta variants match "BETA-", which joins two variant rows for one product.
        row = self.client.get(self.url, {"q": "BETA-"}).data["data"][0]
        self.assertEqual(row["stock_total"], 10)
        self.assertEqual(row["variant_count"], 2)


class LowStockProductFieldsTests(_AdminBase):
    def test_low_stock_rows_carry_product_id_and_name_without_extra_queries(self) -> None:
        url = reverse("v1:inventory:variant-low-stock")
        make_product(self.taxonomy, self.admin, stock=1)
        with CaptureQueriesContext(connection) as small:
            response = self.client.get(url)
        self.assertEqual(response.data["data"][0]["product_name"], "Zephyrus G14")
        for index in range(3):
            make_product(
                self.taxonomy, self.admin, name=f"Low {index}", slug=f"low-{index}", sku=f"LOW-{index}", stock=1
            )
        with CaptureQueriesContext(connection) as large:
            self.client.get(url)
        self.assertEqual(len(large.captured_queries), len(small.captured_queries))


class StockLedgerFilterTests(_AdminBase):
    def setUp(self) -> None:
        super().setUp()
        _, self.variant = make_product(self.taxonomy, self.admin, stock=10)  # INITIAL at "now"
        services.record_stock_movement(
            actor=self.admin, variant=self.variant, quantity=-2, reason=StockMovementReason.DAMAGE
        )
        initial = StockMovement.objects.get(variant=self.variant, reason=StockMovementReason.INITIAL)
        StockMovement.objects.filter(pk=initial.pk).update(created_at=datetime(2026, 9, 1, 0, 30, tzinfo=NEPAL_TZ))
        self.url = reverse("v1:inventory:variant-stock-movements", args=[self.variant.id])

    def _reasons(self, **params: str) -> list[str]:
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return [row["reason"] for row in response.data["data"]]

    def test_reason_filter(self) -> None:
        self.assertEqual(self._reasons(reason=StockMovementReason.DAMAGE), ["damage"])

    def test_date_range_is_inclusive_npt_days(self) -> None:
        # 00:30 NPT on 1 Sep is 31 Aug in UTC; the NPT day must still include it.
        self.assertEqual(self._reasons(date_from="2026-09-01", date_to="2026-09-01"), ["initial"])
        self.assertEqual(self._reasons(date_to="2026-08-31"), [])

    def test_invalid_filters_are_validation_errors(self) -> None:
        response = self.client.get(self.url, {"reason": "theft", "date_from": "yesterday"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(response.data["error"]["details"]), {"reason", "date_from"})
        inverted = self.client.get(self.url, {"date_from": "2026-09-02", "date_to": "2026-09-01"})
        self.assertEqual(inverted.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("date_to", inverted.data["error"]["details"])


class BrandLogoRemovalTests(_AdminBase):
    def setUp(self) -> None:
        super().setUp()
        self.brand = self.taxonomy["brand"]
        self.brand.logo = uploaded_png("asus-logo.png")
        self.brand.save()
        self.old_name = self.brand.logo.name
        self.storage = self.brand.logo.storage
        self.url = reverse("v1:inventory:brand-detail", args=[self.brand.id])

    def test_null_removes_the_logo_and_purges_the_file(self) -> None:
        self.assertTrue(self.storage.exists(self.old_name))
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.patch(self.url, {"logo": None}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertIsNone(response.data["data"]["logo"])
        self.brand.refresh_from_db()
        self.assertFalse(self.brand.logo)
        self.assertFalse(self.storage.exists(self.old_name))

    def test_replacing_the_logo_purges_the_old_file(self) -> None:
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.patch(self.url, {"logo": uploaded_png("asus-new.png")}, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.brand.refresh_from_db()
        self.assertTrue(self.storage.exists(self.brand.logo.name))
        self.assertFalse(self.storage.exists(self.old_name))
        self.brand.logo.delete(save=False)

    def test_an_unrelated_edit_keeps_the_logo(self) -> None:
        with self.captureOnCommitCallbacks(execute=True):
            self.client.patch(self.url, {"description": "Taiwanese"}, format="json")
        self.assertTrue(self.storage.exists(self.old_name))
        self.brand.logo.delete(save=False)


class VersionedLogoUrlTests(_AdminBase):
    """`logo_url` changes when the logo does, so a 24h-cached image is never stale (item 5.3)."""

    def test_admin_and_public_logo_url_change_on_replacement(self) -> None:
        brand = self.taxonomy["brand"]
        detail_url = reverse("v1:inventory:brand-detail", args=[brand.id])
        with self.captureOnCommitCallbacks(execute=True):
            first = self.client.patch(detail_url, {"logo": uploaded_png("a.png")}, format="multipart")
        first_url = first.data["data"]["logo_url"]
        self.assertRegex(first_url, rf"^/api/v1/inventory/brands/{brand.id}/logo/\?v=\d+$")
        public = self.client_class().get(reverse("v1:inventory:public-brand-list"))
        self.assertEqual(public.data["data"][0]["logo_url"], first_url)
        self.assertEqual(self.client.get(first_url).status_code, status.HTTP_200_OK)
        with self.captureOnCommitCallbacks(execute=True):
            second = self.client.patch(detail_url, {"logo": uploaded_png("a.png")}, format="multipart")
        self.assertNotEqual(second.data["data"]["logo_url"], first_url)
        brand.refresh_from_db()
        brand.logo.delete(save=False)

    def test_no_logo_means_null_url(self) -> None:
        response = self.client.get(reverse("v1:inventory:brand-detail", args=[self.taxonomy["brand"].id]))
        self.assertIsNone(response.data["data"]["logo_url"])


class BrandDeletePurgesLogoTests(_AdminBase):
    """Deleting a brand deletes its logo file; a refused delete keeps it."""

    def setUp(self) -> None:
        super().setUp()
        self.superadmin = make_user("root-brand-del", AuthorityType.SUPERADMIN)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.superadmin)}")

    def _brand_with_logo(self, slug: str) -> Brand:
        brand = Brand.objects.create(name=slug.title(), slug=slug)
        brand.logo = uploaded_png(f"{slug}.png")
        brand.save()
        return brand

    def test_delete_removes_the_logo_file(self) -> None:
        brand = self._brand_with_logo("acer")
        name, storage = brand.logo.name, brand.logo.storage
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(reverse("v1:inventory:brand-detail", args=[brand.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(storage.exists(name))

    def test_refused_delete_keeps_the_file(self) -> None:
        brand = self.taxonomy["brand"]
        make_product(self.taxonomy, self.admin)  # the brand is now in use
        brand.logo = uploaded_png("asus-kept.png")
        brand.save()
        name, storage = brand.logo.name, brand.logo.storage
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(reverse("v1:inventory:brand-detail", args=[brand.id]))
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertTrue(storage.exists(name))
        brand.logo.delete(save=False)
