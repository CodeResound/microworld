"""`StockMovement.balance_after`: written live, backfilled by migration 0002, repaired by rebuild.

Admin-portal request 3.7 (ROADMAP.md §16). The ledger's quantities stay the
source of truth; `balance_after` is the stock on hand right after each row.
"""

from __future__ import annotations

import importlib

from authenticate.constants import AuthorityType
from django.apps import apps as django_apps
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from inventory.constants import StockMovementReason
from inventory.exceptions import StockError
from inventory.models import ProductVariant, StockMovement
from inventory.services import (
    consume_stock_for_sale,
    rebuild_stock_cache,
    record_stock_movement,
    restore_stock,
)
from inventory.tests.factories import make_product, make_taxonomy, make_user, token_for

_MIGRATION = importlib.import_module("inventory.migrations.0002_stockmovement_balance_after")


def _balances(variant: ProductVariant) -> list[int | None]:
    return list(variant.stock_movements.order_by("created_at", "id").values_list("balance_after", flat=True))


class LiveWriteTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-bal", AuthorityType.ADMIN)
        _, self.variant = make_product(make_taxonomy(), self.admin, stock=10)

    def test_every_write_path_records_the_level_it_left(self) -> None:
        record_stock_movement(
            actor=self.admin, variant=self.variant, quantity=5, reason=StockMovementReason.GOODS_RECEIVED
        )
        consume_stock_for_sale(variant=self.variant, quantity=3, order_reference="MW-2026-000001")
        restore_stock(variant=self.variant, quantity=3, order_reference="MW-2026-000001")
        record_stock_movement(actor=self.admin, variant=self.variant, quantity=-2, reason=StockMovementReason.DAMAGE)
        self.assertEqual(_balances(self.variant), [10, 15, 12, 15, 13])
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_cached, 13)

    def test_ledger_endpoint_returns_balance_after(self) -> None:
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")
        record_stock_movement(actor=self.admin, variant=self.variant, quantity=-4, reason=StockMovementReason.DAMAGE)
        response = self.client.get(reverse("v1:inventory:variant-stock-movements", args=[self.variant.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([row["balance_after"] for row in response.data["data"]], [6, 10])

    def test_a_refused_movement_writes_no_row(self) -> None:
        with self.assertRaises(StockError):
            record_stock_movement(
                actor=self.admin, variant=self.variant, quantity=-99, reason=StockMovementReason.DAMAGE
            )
        self.assertEqual(_balances(self.variant), [10])


class RebuildRepairsBalanceTests(TestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-rebuild", AuthorityType.ADMIN)
        _, self.variant = make_product(make_taxonomy(), self.admin, stock=10)
        record_stock_movement(
            actor=self.admin, variant=self.variant, quantity=5, reason=StockMovementReason.GOODS_RECEIVED
        )

    def test_repairs_a_wrong_balance_and_a_drifted_cache_then_settles(self) -> None:
        StockMovement.objects.filter(variant=self.variant).update(balance_after=None)
        ProductVariant.objects.filter(pk=self.variant.pk).update(stock_cached=999)
        self.assertEqual(rebuild_stock_cache(), 1)
        self.assertEqual(_balances(self.variant), [10, 15])
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_cached, 15)
        self.assertEqual(rebuild_stock_cache(), 0, "a second rebuild must find nothing to correct")

    def test_a_consistent_ledger_is_left_alone(self) -> None:
        self.assertEqual(rebuild_stock_cache(variant=self.variant), 0)


class BackfillMigrationTests(TransactionTestCase):
    """Migration 0002 backfills existing rows and reverses cleanly."""

    def setUp(self) -> None:
        self.admin = make_user("adm-mig", AuthorityType.ADMIN)
        _, self.variant = make_product(make_taxonomy(), self.admin, stock=10)
        consume_stock_for_sale(variant=self.variant, quantity=4, order_reference="MW-2026-000002")
        record_stock_movement(
            actor=self.admin, variant=self.variant, quantity=7, reason=StockMovementReason.CORRECTION
        )

    def test_backfill_function_reproduces_the_running_balance(self) -> None:
        StockMovement.objects.update(balance_after=None)
        _MIGRATION.backfill_balance_after(django_apps, None)
        self.assertEqual(_balances(self.variant), [10, 6, 13])

    def test_migration_reverses_and_reapplies_with_the_same_result(self) -> None:
        # Leave the schema as found: later migrations' tables are dropped by the
        # rollback below, and the rest of the suite needs them back.
        self.addCleanup(self._migrate_to_latest)
        executor = MigrationExecutor(connection)
        executor.migrate([("inventory", "0001_initial")])
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate([("inventory", "0002_stockmovement_balance_after")])
        self.assertEqual(_balances(self.variant), [10, 6, 13])

    def _migrate_to_latest(self) -> None:
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())
