"""The trading report's history: the anonymous product-view counter and the daily stock-at-risk snapshot.

ROADMAP.md §17, Phase 6 (closes the two ROADMAP.md §16.3 deferrals).
"""

from __future__ import annotations

from datetime import date
from io import StringIO
from unittest import mock

from authenticate.constants import AuthorityType
from django.core.cache import cache
from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework.throttling import ScopedRateThrottle

from inventory import selectors, services
from inventory.models import ProductViewDaily, StockRiskSnapshot
from inventory.services import archive_product
from inventory.tests.factories import make_product, make_taxonomy, make_user

DAY = date(2026, 9, 20)


def on_day(day: date) -> mock._patch:
    return mock.patch("inventory.services.nepal_today", return_value=day)


class ProductViewBeaconTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adminv", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, _ = make_product(self.taxonomy, self.admin)
        self.draft, _ = make_product(
            self.taxonomy, self.admin, name="TUF A15", slug="tuf-a15", sku="TUF-A15", publish=False
        )

    def _view(self, slug: str = "zephyrus-g14"):
        return self.client.post(reverse("v1:inventory:public-product-view", args=[slug]))

    def test_anonymous_view_is_counted_in_the_standard_envelope(self) -> None:
        with on_day(DAY):
            response = self._view()
            self._view()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, {"success": True, "message": "View recorded.", "data": {}, "meta": {}})
        row = ProductViewDaily.objects.get()
        self.assertEqual((row.product_id, row.day, row.count), (self.product.id, DAY, 2))

    def test_each_nepal_day_gets_its_own_row(self) -> None:
        with on_day(date(2026, 9, 19)):
            self._view()
        with on_day(DAY):
            self._view()
            self._view()
        self.assertEqual(selectors.count_product_views(date_from=DAY, date_to=DAY), 2)
        self.assertEqual(selectors.count_product_views(date_from=date(2026, 9, 19), date_to=DAY), 3)
        self.assertEqual(selectors.count_product_views(date_from=date(2026, 9, 1), date_to=date(2026, 9, 2)), 0)

    def test_draft_archived_and_unknown_products_are_404_and_not_counted(self) -> None:
        archived, _ = make_product(self.taxonomy, self.admin, name="Old", slug="old-one", sku="OLD-1")
        archive_product(actor=self.admin, product=archived)
        for slug in ("tuf-a15", "old-one", "no-such-product"):
            response = self._view(slug)
            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, slug)
            self.assertFalse(response.data["success"])
            self.assertEqual(response.data["error"]["code"], "NOT_FOUND")
        self.assertFalse(ProductViewDaily.objects.exists())

    def test_a_signed_in_caller_is_counted_the_same_and_nothing_identifies_them(self) -> None:
        self.client.force_authenticate(self.admin)
        self.assertEqual(self._view().status_code, status.HTTP_200_OK)
        fields = {f.name for f in ProductViewDaily._meta.get_fields()}
        self.assertEqual(fields, {"id", "created_at", "updated_at", "product", "day", "count"})

    def test_only_post_is_allowed(self) -> None:
        response = self.client.get(reverse("v1:inventory:public-product-view", args=["zephyrus-g14"]))
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertFalse(response.data["success"])

    def test_the_beacon_is_throttled_per_ip(self) -> None:
        cache.clear()
        self.addCleanup(cache.clear)
        rates = {**ScopedRateThrottle.THROTTLE_RATES, "storefront_view": "2/minute"}
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", rates):
            self._view()
            self._view()
            response = self._view()
        self.assertEqual(response.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(response.data["error"]["code"], "RATE_LIMIT_EXCEEDED")
        self.assertEqual(ProductViewDaily.objects.get().count, 2)


class StockRiskSnapshotTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("admins", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        make_product(self.taxonomy, self.admin, stock=2)  # at or below the default threshold of 5
        make_product(self.taxonomy, self.admin, name="Plenty", slug="plenty", sku="PLENTY", stock=40)
        make_product(self.taxonomy, self.admin, name="Draft", slug="draft", sku="DRAFT", stock=1, publish=False)

    def test_snapshot_records_the_live_count_for_the_nepal_day(self) -> None:
        self.assertEqual(selectors.count_stock_at_risk(), selectors.list_low_stock_variants().count())
        with on_day(DAY):
            snapshot = services.snapshot_stock_at_risk()
        self.assertEqual((snapshot.day, snapshot.count), (DAY, 1))
        self.assertEqual(selectors.get_stock_risk_snapshot(DAY), 1)
        self.assertIsNone(selectors.get_stock_risk_snapshot(date(2026, 9, 19)))

    def test_a_rerun_on_the_same_day_overwrites_it(self) -> None:
        with on_day(DAY):
            services.snapshot_stock_at_risk()
            make_product(self.taxonomy, self.admin, name="Low", slug="low", sku="LOW", stock=3)
            services.snapshot_stock_at_risk()
        self.assertEqual(StockRiskSnapshot.objects.get().count, 2)

    def test_command_reports_the_figure(self) -> None:
        out = StringIO()
        with on_day(DAY):
            call_command("snapshot_stock_at_risk", stdout=out)
        self.assertIn("Stock at risk on 2026-09-20: 1.", out.getvalue())
