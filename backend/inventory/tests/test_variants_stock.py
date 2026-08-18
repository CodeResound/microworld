"""Variant coordinates, SKU rules, and the append-only stock ledger."""

from __future__ import annotations

from decimal import Decimal

from authenticate.constants import AuthorityType
from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from inventory.constants import ErrorCode, StockMovementReason
from inventory.exceptions import CoordinatesError, StockError
from inventory.models import ProductVariant, StockMovement
from inventory.services import (
    consume_stock_for_sale,
    create_variant,
    record_stock_movement,
    restore_stock,
)
from inventory.tests.factories import make_product, make_taxonomy, make_user, token_for


class VariantTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adminv", AuthorityType.ADMIN)
        self.superadmin = make_user("rootv", AuthorityType.SUPERADMIN)
        self.taxonomy = make_taxonomy()
        self.product, self.variant = make_product(self.taxonomy, self.admin)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")

    def test_first_variant_is_default_and_sku_uppercased(self) -> None:
        self.assertTrue(self.variant.is_default)
        self.assertEqual(self.variant.sku, "ZEP-G14-16")

    def test_create_second_variant_endpoint(self) -> None:
        response = self.client.post(
            reverse("v1:inventory:variant-create", args=[self.product.id]),
            {
                "sku": "zep-g14-32",
                "price": "290000.00",
                "attribute_value_ids": [str(self.taxonomy["ram_32"].id)],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["data"]["sku"], "ZEP-G14-32")
        self.assertFalse(response.data["data"]["is_default"])
        self.assertEqual(response.data["data"]["coordinates"][0]["value"], "32")

    def test_duplicate_coordinates_rejected(self) -> None:
        response = self.client.post(
            reverse("v1:inventory:variant-create", args=[self.product.id]),
            {
                "sku": "ZEP-G14-16B",
                "price": "260000.00",
                "attribute_value_ids": [str(self.taxonomy["ram_16"].id)],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.VARIANT_COORDINATES_TAKEN)

    def test_non_axis_attribute_rejected_as_coordinate(self) -> None:
        with self.assertRaises(CoordinatesError):
            create_variant(
                actor=self.admin,
                product=self.product,
                sku="ZEP-BAD",
                price=Decimal("100.00"),
                attribute_values=[self.taxonomy["panel_ips"]],
            )

    def test_compare_at_price_must_exceed_price(self) -> None:
        response = self.client.patch(
            reverse("v1:inventory:variant-detail", args=[self.variant.id]),
            {"compare_at_price": "1000.00"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("compare_at_price", response.data["error"]["details"])

    def test_default_flag_moves(self) -> None:
        second = create_variant(
            actor=self.admin,
            product=self.product,
            sku="ZEP-G14-32",
            price=Decimal("290000.00"),
            attribute_values=[self.taxonomy["ram_32"]],
        )
        response = self.client.patch(
            reverse("v1:inventory:variant-detail", args=[second.id]),
            {"is_default": True},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.variant.refresh_from_db()
        self.assertFalse(self.variant.is_default)

    def test_delete_variant_with_history_blocked(self) -> None:
        """Variant delete is superadmin-only since 2026-08-18 (registry `requires_superadmin`)."""
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.superadmin)}")
        response = self.client.delete(reverse("v1:inventory:variant-detail", args=[self.variant.id]))
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], ErrorCode.VARIANT_DELETE_BLOCKED)

    def test_delete_clean_variant_succeeds(self) -> None:
        clean = create_variant(
            actor=self.admin,
            product=self.product,
            sku="ZEP-G14-32",
            price=Decimal("290000.00"),
            attribute_values=[self.taxonomy["ram_32"]],
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.superadmin)}")
        response = self.client.delete(reverse("v1:inventory:variant-detail", args=[clean.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(ProductVariant.objects.filter(pk=clean.id).exists())


class StockLedgerTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("admins", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, self.variant = make_product(self.taxonomy, self.admin, stock=10)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")

    def test_movement_updates_cache(self) -> None:
        response = self.client.post(
            reverse("v1:inventory:variant-stock-movements", args=[self.variant.id]),
            {"quantity": 5, "reason": "goods_received", "note": "Shipment #42"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_cached, 15)

    def test_oversell_guard_conflict(self) -> None:
        response = self.client.post(
            reverse("v1:inventory:variant-stock-movements", args=[self.variant.id]),
            {"quantity": -11, "reason": "correction"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], ErrorCode.STOCK_INSUFFICIENT)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_cached, 10)

    def test_zero_quantity_rejected(self) -> None:
        response = self.client.post(
            reverse("v1:inventory:variant-stock-movements", args=[self.variant.id]),
            {"quantity": 0, "reason": "correction"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_order_reasons_rejected_on_endpoint(self) -> None:
        response = self.client.post(
            reverse("v1:inventory:variant-stock-movements", args=[self.variant.id]),
            {"quantity": -1, "reason": "sale"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("reason", response.data["error"]["details"])

    def test_movement_list_paginated_newest_first(self) -> None:
        record_stock_movement(
            actor=self.admin,
            variant=self.variant,
            quantity=2,
            reason=StockMovementReason.GOODS_RECEIVED,
        )
        response = self.client.get(reverse("v1:inventory:variant-stock-movements", args=[self.variant.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["meta"]["count"], 2)
        self.assertEqual(response.data["data"][0]["reason"], "goods_received")

    def test_order_hooks_consume_and_restore(self) -> None:
        consume_stock_for_sale(variant=self.variant, quantity=3, order_reference="MW-2026-000001")
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_cached, 7)
        restore_stock(variant=self.variant, quantity=3, order_reference="MW-2026-000001")
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_cached, 10)
        references = set(StockMovement.objects.values_list("reference", flat=True))
        self.assertIn("MW-2026-000001", references)

    def test_oversell_guard_in_service(self) -> None:
        with self.assertRaises(StockError):
            consume_stock_for_sale(variant=self.variant, quantity=99, order_reference="MW-X")

    def test_rebuild_stock_cache_command(self) -> None:
        ProductVariant.objects.filter(pk=self.variant.pk).update(stock_cached=999)
        call_command("rebuild_stock_cache")
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_cached, 10)

    def test_low_stock_listing(self) -> None:
        record_stock_movement(
            actor=self.admin,
            variant=self.variant,
            quantity=-6,
            reason=StockMovementReason.CORRECTION,
        )
        response = self.client.get(reverse("v1:inventory:variant-low-stock"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["meta"]["count"], 1)
        self.assertEqual(response.data["data"][0]["availability"], "low_stock")
