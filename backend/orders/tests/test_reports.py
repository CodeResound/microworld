"""Sales reports (ROADMAP.md §16, items 2.1–2.6 and 4.5).

Revenue = line totals of orders not cancelled/returned, bucketed by the NPT day
of placement (the owner's definition). "Today" is pinned so day bucketing is
deterministic; orders are backdated onto chosen NPT instants.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from unittest import mock

from customers.tests.factories import make_customer
from django.urls import reverse
from inventory.models import Brand, ProductViewDaily, StockRiskSnapshot
from inventory.tests.factories import make_product
from rest_framework import status

from orders import services
from orders.constants import LogActorType, OrderChannel, OrderStatus
from orders.models import Order
from orders.tests.test_orders import OrdersBase

TODAY = date(2026, 9, 20)
ADDRESS = {"recipient_name": "R", "phone": "9800000000", "street": "S", "city": "Kathmandu", "district": "Kathmandu"}


def npt(day: date, hour: int, minute: int = 0) -> datetime:
    from core.nepal.constants import NEPAL_TZ

    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=NEPAL_TZ)


class ReportBase(OrdersBase):
    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch("orders.selectors.nepal_today", return_value=TODAY)
        patcher.start()
        self.addCleanup(patcher.stop)
        # Laptop 250000.00 (self.variant, brand Asus). Mouse 1000.00, brand Logitech.
        self.logitech = Brand.objects.create(name="Logitech", slug="logitech")
        self.mouse_product, self.mouse = make_product(
            self.taxonomy, self.staff, name="G305", slug="g305", sku="G305", price="1000.00", stock=50
        )
        self.mouse_product.brand = self.logitech
        self.mouse_product.save(update_fields=["brand"])

    def _order(self, *, at: datetime, lines, channel: str = OrderChannel.PHONE, customer="default", end=None) -> Order:
        order = services.place_order_for_customer(
            actor=self.staff,
            customer=self.customer if customer == "default" else customer,
            items=lines,
            shipping_address=dict(ADDRESS),
            channel=channel,
        )
        if end:
            services.transition_order(order=order, to_status=end, actor_type=LogActorType.STAFF, actor_label="x")
        Order.objects.filter(pk=order.pk).update(created_at=at)
        return order

    def _get(self, name: str, *args, **params):
        response = self.client_s.get(reverse(f"v1:orders:{name}", args=args), params)
        return response


class TradingReportTests(ReportBase):
    def setUp(self) -> None:
        super().setUp()
        yesterday = date(2026, 9, 19)
        # Today at 00:30 NPT is still 19 Sep in UTC; it must count for today.
        self._order(at=npt(TODAY, 0, 30), lines=[(self.variant, 1)])
        self._order(at=npt(TODAY, 15), lines=[(self.mouse, 2)], channel=OrderChannel.WALK_IN)
        self._order(at=npt(yesterday, 23, 50), lines=[(self.mouse, 1)])
        # Cancelled today: excluded from every figure.
        self._order(at=npt(TODAY, 11), lines=[(self.variant, 1)], end=OrderStatus.CANCELLED)
        # Anonymous page opens, counted per product per Nepal day by inventory.
        ProductViewDaily.objects.create(product=self.product, day=TODAY, count=3)
        ProductViewDaily.objects.create(product=self.mouse_product, day=TODAY, count=2)
        ProductViewDaily.objects.create(product=self.mouse_product, day=yesterday, count=7)

    def test_series_is_zero_filled_and_buckets_by_npt_day(self) -> None:
        data = self._get("report-trading", days=3).data["data"]
        self.assertEqual([p["date"] for p in data["series"]], ["2026-09-18", "2026-09-19", "2026-09-20"])
        self.assertEqual(data["series"][0], {**data["series"][0], "revenue": "0.00", "orders": 0, "units": 0})
        self.assertEqual((data["series"][1]["revenue"], data["series"][1]["orders"]), ("1000.00", 1))
        self.assertEqual(
            (data["series"][2]["revenue"], data["series"][2]["orders"], data["series"][2]["units"]),
            ("252000.00", 2, 3),
        )
        self.assertEqual(set(data["series"][2]["date_bs"]), {"year", "month", "day", "month_name", "display"})

    def test_today_against_yesterday(self) -> None:
        data = self._get("report-trading", days=14).data["data"]
        today, yesterday = data["today"], data["yesterday"]
        self.assertEqual((today["revenue"], today["orders"], today["average_order"]), ("252000.00", 2, "126000.00"))
        self.assertEqual((today["product_views"], yesterday["product_views"]), (5, 7))
        self.assertIsInstance(today["stock_at_risk"], int)
        self.assertEqual((yesterday["revenue"], yesterday["orders"]), ("1000.00", 1))
        # No snapshot was taken for yesterday, so there is nothing to compare with.
        self.assertIsNone(yesterday["stock_at_risk"])

    def test_yesterday_stock_at_risk_reads_the_closing_snapshot(self) -> None:
        StockRiskSnapshot.objects.create(day=date(2026, 9, 19), count=4)
        StockRiskSnapshot.objects.create(day=date(2026, 9, 18), count=9)
        self.assertEqual(self._get("report-trading", days=7).data["data"]["yesterday"]["stock_at_risk"], 4)

    def test_today_and_yesterday_agree_inside_and_outside_the_window(self) -> None:
        """Inside the window the two days reuse the series rows; with ``days=1``
        yesterday lies outside it and is aggregated on its own. Both paths must
        give the same figures (2026-12-11 performance pass)."""
        one_day = self._get("report-trading", days=1).data["data"]
        two_weeks = self._get("report-trading", days=14).data["data"]
        self.assertEqual(one_day["today"], two_weeks["today"])
        self.assertEqual(one_day["yesterday"], two_weeks["yesterday"])
        self.assertEqual((one_day["yesterday"]["revenue"], one_day["yesterday"]["orders"]), ("1000.00", 1))
        self.assertEqual([point["date"] for point in one_day["series"]], ["2026-09-20"])

    def test_by_channel_lists_every_channel(self) -> None:
        rows = {r["channel"]: r for r in self._get("report-trading").data["data"]["by_channel"]}
        self.assertEqual(set(rows), {"online", "phone", "walk_in"})
        self.assertEqual((rows["walk_in"]["orders"], rows["walk_in"]["revenue"]), (1, "2000.00"))
        self.assertEqual((rows["phone"]["orders"], rows["online"]["orders"]), (2, 0))

    def test_days_is_validated(self) -> None:
        for bad in ("0", "91", "two"):
            with self.subTest(days=bad):
                response = self._get("report-trading", days=bad)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("days", response.data["error"]["details"])


class TopSellersAndBrandsTests(ReportBase):
    def setUp(self) -> None:
        super().setUp()
        self._order(at=npt(TODAY, 9), lines=[(self.mouse, 3), (self.variant, 1)])
        self._order(at=npt(TODAY, 10), lines=[(self.mouse, 2)])
        self._order(at=npt(date(2026, 8, 1), 10), lines=[(self.variant, 5)])  # outside 14 days

    def test_top_sellers_order_by_units_and_respect_limit(self) -> None:
        rows = self._get("report-top-sellers").data["data"]["rows"]
        self.assertEqual(
            [(r["sku"], r["units"], r["revenue"]) for r in rows],
            [("G305", 5, "5000.00"), ("ZEP-G14-16", 1, "250000.00")],
        )
        self.assertEqual(rows[0]["product"], str(self.mouse_product.id))
        self.assertEqual(len(self._get("report-top-sellers", limit=1).data["data"]["rows"]), 1)
        self.assertEqual(self._get("report-top-sellers", limit=51).status_code, status.HTTP_400_BAD_REQUEST)

    def test_brand_sales_highest_revenue_first(self) -> None:
        rows = self._get("report-brands").data["data"]["rows"]
        self.assertEqual(
            [(r["brand_name"], r["units"], r["revenue"]) for r in rows],
            [("Asus", 1, "250000.00"), ("Logitech", 5, "5000.00")],
        )


class SummaryTests(ReportBase):
    def test_counts_and_money_owed(self) -> None:
        partial = self._order(at=npt(TODAY, 9), lines=[(self.mouse, 2)])  # 2000
        services.record_payment(actor=self.staff, order=partial, amount=Decimal("500.00"), method="cash")
        self._order(at=npt(TODAY, 9), lines=[(self.mouse, 1)])  # unpaid 1000
        paid = self._order(at=npt(TODAY, 9), lines=[(self.mouse, 1)])
        services.record_payment(actor=self.staff, order=paid, amount=Decimal("1000.00"), method="cash")
        self._order(at=npt(TODAY, 9), lines=[(self.mouse, 1)], end=OrderStatus.CANCELLED)  # not owed
        data = self._get("report-summary").data["data"]
        self.assertEqual(data["orders_by_status"]["pending"], 3)
        self.assertEqual(data["orders_by_status"]["cancelled"], 1)
        self.assertEqual(data["orders_by_status"]["returned"], 0)
        self.assertEqual(data["orders_by_payment_status"], {"unpaid": 2, "partial": 1, "paid": 1, "refunded": 0})
        self.assertEqual((data["owed_total"], data["owed_orders"]), ("2500.00", 2))


class ProductReportsTests(ReportBase):
    def setUp(self) -> None:
        super().setUp()
        self._order(at=npt(TODAY, 9), lines=[(self.mouse, 2)])
        self._order(at=npt(date(2026, 9, 1), 9), lines=[(self.mouse, 1)])  # inside 30, outside 14
        self._order(at=npt(TODAY, 12), lines=[(self.mouse, 7)], end=OrderStatus.CANCELLED)

    def test_product_sales_zero_fill_requested_ids(self) -> None:
        response = self._get("report-products", product=f"{self.mouse_product.id},{self.product.id}")
        rows = {r["product"]: r for r in response.data["data"]["rows"]}
        self.assertEqual(
            (rows[str(self.mouse_product.id)]["units"], rows[str(self.mouse_product.id)]["revenue"]), (2, "2000.00")
        )
        self.assertEqual((rows[str(self.product.id)]["units"], rows[str(self.product.id)]["revenue"]), (0, "0.00"))

    def test_product_ids_are_required_and_validated(self) -> None:
        for params in ({}, {"product": "not-a-uuid"}):
            with self.subTest(params=params):
                response = self._get("report-products", **params)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("product", response.data["error"]["details"])

    def test_product_stats_windows_and_last_sold(self) -> None:
        data = self._get("report-product-stats", self.mouse_product.id).data["data"]
        self.assertEqual(
            [(w["days"], w["units"], w["revenue"]) for w in data["windows"]], [(14, 2, "2000.00"), (30, 3, "3000.00")]
        )
        self.assertTrue(data["last_sold_at"].startswith("2026-09-20"))
        self.assertIsNotNone(data["last_sold_at_bs"])
        unsold = self._get("report-product-stats", self.product.id).data["data"]
        self.assertIsNone(unsold["last_sold_at"])

    def test_unknown_product_is_404(self) -> None:
        response = self._get("report-product-stats", "00000000-0000-4000-8000-000000000000")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class CustomerStatsTests(ReportBase):
    def test_spend_excludes_cancelled_orders_and_last_order_counts_any(self) -> None:
        self._order(at=npt(TODAY, 9), lines=[(self.mouse, 2)])
        self._order(at=npt(TODAY, 18), lines=[(self.variant, 1)], end=OrderStatus.CANCELLED)
        other = make_customer("other@example.com", "Other")
        self._order(at=npt(TODAY, 9), lines=[(self.mouse, 1)], customer=other)
        data = self._get("report-customer-stats", self.customer.id).data["data"]
        self.assertEqual((data["order_count"], data["total_spent"]), (1, "2000.00"))
        self.assertTrue(data["last_order_at"].startswith("2026-09-20T12:15"))  # 18:00 NPT in UTC

    def test_unknown_customer_is_404(self) -> None:
        response = self._get("report-customer-stats", "00000000-0000-4000-8000-000000000000")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class ReportAccessTests(ReportBase):
    def test_every_report_requires_a_staff_token(self) -> None:
        anonymous = self.client_class()
        routes = [
            ("report-trading", ()),
            ("report-top-sellers", ()),
            ("report-summary", ()),
            ("report-products", ()),
            ("report-product-stats", (self.product.id,)),
            ("report-brands", ()),
            ("report-customer-stats", (self.customer.id,)),
        ]
        for name, args in routes:
            with self.subTest(route=name):
                response = anonymous.get(reverse(f"v1:orders:{name}", args=args))
                self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
                self.assertFalse(response.data["success"])
                customer_response = self.client_c.get(reverse(f"v1:orders:{name}", args=args))
                self.assertIn(customer_response.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
