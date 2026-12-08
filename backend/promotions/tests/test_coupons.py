"""Coupons (concepts/promotions.txt pricing rules 3–8, ROADMAP.md §20 Phase 2):
the evaluation rules, the cart and checkout, cancellation, reports, and the staff API."""

from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

from authenticate.constants import AuthorityType
from customers.tests.factories import customer_client, make_customer
from django.urls import reverse
from django.utils import timezone
from inventory.tests.factories import make_product
from inventory.tests.factories import make_user as make_staff_user
from inventory.tests.factories import token_for as staff_token
from orders import services as order_services
from orders.constants import LogActorType, OrderStatus
from orders.models import Order, OrderItem
from orders.tests.test_orders import OrdersBase
from rest_framework import status
from rest_framework.test import APIClient

from promotions.constants import CouponKind, RedemptionKind
from promotions.models import Campaign, CampaignItem, Coupon, CouponRedemption
from promotions.services import CouponLine, allocate, coupon_discount, evaluate_coupon


def _coupon(code: str = "SAVE10", **fields) -> Coupon:
    values = {"kind": CouponKind.PERCENT, "value": Decimal("10"), "is_published": True}
    values.update(fields)
    return Coupon.objects.create(code=code, **values)


def _lines(*amounts: str, deal: int | None = None) -> list[CouponLine]:
    return [CouponLine(key=index, amount=Decimal(a), is_deal=index == deal) for index, a in enumerate(amounts)]


class CouponRuleTests(OrdersBase):
    """The evaluation, independent of any cart."""

    def test_percentage_rounds_half_up_and_respects_the_cap(self) -> None:
        coupon = _coupon(value=Decimal("12.5"))
        self.assertEqual(coupon_discount(coupon, Decimal("100.05")), Decimal("12.51"))
        coupon.max_discount = Decimal("10.00")
        self.assertEqual(coupon_discount(coupon, Decimal("100.05")), Decimal("10.00"))

    def test_fixed_never_exceeds_the_eligible_lines(self) -> None:
        coupon = _coupon(kind=CouponKind.FIXED, value=Decimal("500"))
        self.assertEqual(coupon_discount(coupon, Decimal("300.00")), Decimal("300.00"))
        self.assertEqual(coupon_discount(coupon, Decimal("900.00")), Decimal("500.00"))

    def test_allocation_is_proportional_and_sums_exactly(self) -> None:
        shares = allocate(Decimal("10.00"), _lines("100.00", "100.00", "100.00"))
        self.assertEqual(sum(shares.values()), Decimal("10.00"))
        self.assertEqual(sorted(shares.values()), [Decimal("3.33"), Decimal("3.33"), Decimal("3.34")])
        shares = allocate(Decimal("30.00"), _lines("100.00", "200.00"))
        self.assertEqual(shares, {0: Decimal("10.00"), 1: Decimal("20.00")})

    def test_deal_lines_are_skipped_and_measured_out_of_the_minimum(self) -> None:
        _coupon(min_spend=Decimal("150.00"))
        quote = evaluate_coupon("save10", customer_id=self.customer.id, lines=_lines("100.00", "500.00", deal=1))
        self.assertFalse(quote.is_applicable)
        self.assertEqual(quote.reason, "PROMOTIONS_COUPON_MIN_SPEND")
        self.assertEqual(quote.amount_needed, Decimal("50.00"))
        quote = evaluate_coupon("SAVE10", customer_id=self.customer.id, lines=_lines("200.00", "500.00", deal=1))
        self.assertTrue(quote.is_applicable)
        self.assertEqual(quote.discount, Decimal("20.00"))
        self.assertEqual(quote.allocations, {0: Decimal("20.00")})

    def test_only_deal_lines_is_nothing_eligible(self) -> None:
        _coupon()
        quote = evaluate_coupon("SAVE10", customer_id=self.customer.id, lines=_lines("500.00", deal=0))
        self.assertEqual(quote.reason, "PROMOTIONS_COUPON_NOTHING_ELIGIBLE")

    def test_refusals_in_order(self) -> None:
        now = timezone.now()
        lines = _lines("1000.00")
        self.assertEqual(
            evaluate_coupon("NOPE", customer_id=self.customer.id, lines=lines).reason, "PROMOTIONS_COUPON_UNKNOWN"
        )
        _coupon("DRAFT1", is_published=False)
        self.assertEqual(
            evaluate_coupon("DRAFT1", customer_id=self.customer.id, lines=lines).reason, "PROMOTIONS_COUPON_UNKNOWN"
        )
        _coupon("LATER1", starts_at=now + timedelta(days=1))
        quote = evaluate_coupon("LATER1", customer_id=self.customer.id, lines=lines)
        self.assertEqual(quote.reason, "PROMOTIONS_COUPON_NOT_STARTED")
        self.assertIn("can be used from", quote.message)
        _coupon("OLD1", ends_at=now - timedelta(seconds=1))
        self.assertEqual(
            evaluate_coupon("OLD1", customer_id=self.customer.id, lines=lines).reason, "PROMOTIONS_COUPON_EXPIRED"
        )

    def test_limits_count_redemptions_minus_reversals(self) -> None:
        coupon = _coupon(usage_limit=1, per_customer_limit=1)
        other = make_customer(email="ram@example.com")
        common = {"coupon": coupon, "order_number": "MW-2083-000001", "amount": Decimal("5.00")}
        order_id = uuid.uuid4()
        CouponRedemption.objects.create(customer=other, order_id=order_id, kind=RedemptionKind.REDEMPTION, **common)
        quote = evaluate_coupon("SAVE10", customer_id=self.customer.id, lines=_lines("100.00"))
        self.assertEqual(quote.reason, "PROMOTIONS_COUPON_EXHAUSTED")
        self.assertEqual(
            evaluate_coupon("SAVE10", customer_id=other.id, lines=_lines("100.00")).reason,
            "PROMOTIONS_COUPON_EXHAUSTED",
        )
        CouponRedemption.objects.create(customer=other, order_id=order_id, kind=RedemptionKind.REVERSAL, **common)
        self.assertTrue(evaluate_coupon("SAVE10", customer_id=self.customer.id, lines=_lines("100.00")).is_applicable)
        coupon.usage_limit = None
        coupon.save()
        CouponRedemption.objects.filter(kind=RedemptionKind.REVERSAL).delete()
        self.assertEqual(
            evaluate_coupon("SAVE10", customer_id=other.id, lines=_lines("100.00")).reason,
            "PROMOTIONS_COUPON_ALREADY_USED",
        )


class CartCouponTests(OrdersBase):
    def setUp(self) -> None:
        super().setUp()
        self.coupon = _coupon(min_spend=Decimal("100000.00"))
        self.url = reverse("v1:orders:cart-coupon")

    def _apply(self, code: str = "save10"):
        return self.client_c.post(self.url, {"code": code}, format="json")

    def test_apply_shows_the_discount_and_payable_total(self) -> None:
        self._fill_cart(quantity=2)
        response = self._apply()
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertTrue(response.data["success"])
        cart = response.data["data"]
        self.assertEqual(
            cart["coupon"],
            {"code": "SAVE10", "is_applicable": True, "reason": None, "message": None, "amount_needed": None},
        )
        self.assertEqual(cart["orderable_total"], "500000.00")
        self.assertEqual(cart["discount"], "50000.00")
        self.assertEqual(cart["payable_total"], "450000.00")

    def test_refusal_names_the_reason(self) -> None:
        self._fill_cart(quantity=1)
        self.coupon.min_spend = Decimal("300000.00")
        self.coupon.save()
        response = self._apply()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data["success"])
        self.assertEqual(response.data["error"]["code"], "PROMOTIONS_COUPON_MIN_SPEND")
        self.assertEqual(response.data["error"]["details"]["amount_needed"], ["50000.00"])
        self.assertEqual(self._apply("NOPE").data["error"]["code"], "PROMOTIONS_COUPON_UNKNOWN")
        self.assertIsNone(self.client_c.get(reverse("v1:orders:cart")).data["data"]["coupon"])

    def test_empty_cart_and_validation_and_auth(self) -> None:
        self.assertEqual(self._apply().data["error"]["code"], "ORDERS_CART_EMPTY")
        missing = self.client_c.post(self.url, {}, format="json")
        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(missing.data["error"]["code"], "VALIDATION_ERROR")
        self.assertIn("code", missing.data["error"]["details"])
        anonymous = APIClient().post(self.url, {"code": "SAVE10"}, format="json")
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)
        staff = self.client_s.post(self.url, {"code": "SAVE10"}, format="json")
        self.assertEqual(staff.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_remove(self) -> None:
        self._fill_cart(quantity=2)
        self._apply()
        response = self.client_c.delete(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsNone(response.data["data"]["coupon"])
        self.assertEqual(response.data["data"]["payable_total"], "500000.00")

    def test_cart_keeps_a_code_that_stopped_applying(self) -> None:
        self._fill_cart(quantity=2)
        self._apply()
        Coupon.objects.filter(pk=self.coupon.pk).update(ends_at=timezone.now() - timedelta(seconds=1))
        cart = self.client_c.get(reverse("v1:orders:cart")).data["data"]
        self.assertEqual(cart["coupon"]["code"], "SAVE10")
        self.assertFalse(cart["coupon"]["is_applicable"])
        self.assertEqual(cart["coupon"]["reason"], "PROMOTIONS_COUPON_EXPIRED")
        self.assertEqual(cart["discount"], "0.00")
        self.assertEqual(cart["payable_total"], "500000.00")

    def test_a_deal_line_is_not_discounted(self) -> None:
        now = timezone.now()
        campaign = Campaign.objects.create(
            name="Deals",
            code="DEALS",
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(days=1),
            is_published=True,
        )
        CampaignItem.objects.create(campaign=campaign, variant=self.variant, deal_price=Decimal("229000.00"))
        _product, plain = make_product(
            self.taxonomy, self.staff, name="Cable", slug="cable", sku="CABLE-1", price="150000.00", stock=10
        )
        self._fill_cart(quantity=1)
        self.client_c.post(reverse("v1:orders:cart-items"), {"variant": str(plain.id), "quantity": 1}, format="json")
        cart = self._apply().data["data"]
        self.assertEqual(cart["orderable_total"], "379000.00")
        self.assertEqual(cart["discount"], "15000.00")  # 10 % of the cable only
        self.assertEqual(cart["payable_total"], "364000.00")


class CheckoutCouponTests(OrdersBase):
    def setUp(self) -> None:
        super().setUp()
        self.coupon = _coupon(usage_limit=5)
        _product, self.plain = make_product(
            self.taxonomy, self.staff, name="Cable", slug="cable", sku="CABLE-1", price="1000.00", stock=10
        )
        self._fill_cart(quantity=1)
        self.client_c.post(
            reverse("v1:orders:cart-items"), {"variant": str(self.plain.id), "quantity": 3}, format="json"
        )
        self.client_c.post(reverse("v1:orders:cart-coupon"), {"code": "SAVE10"}, format="json")

    def test_order_records_the_discount_per_line_and_the_redemption(self) -> None:
        response = self._checkout()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        order = response.data["data"]
        self.assertEqual(order["subtotal"], "253000.00")
        self.assertEqual(order["coupon_code"], "SAVE10")
        self.assertEqual(order["discount_amount"], "25300.00")
        self.assertEqual(order["grand_total"], "227700.00")
        self.assertEqual(order["vat_amount"], "26195.58")  # 13/113 of the amount after the discount
        shares = {item["sku"]: item["discount_amount"] for item in order["items"]}
        self.assertEqual(shares, {"ZEP-G14-16": "25000.00", "CABLE-1": "300.00"})
        redemption = CouponRedemption.objects.get()
        self.assertEqual((redemption.kind, redemption.amount), (RedemptionKind.REDEMPTION, Decimal("25300.00")))
        self.assertEqual(str(redemption.order_id), order["id"])
        cart = self.client_c.get(reverse("v1:orders:cart")).data["data"]
        self.assertIsNone(cart["coupon"])

    def test_a_total_shown_before_the_coupon_stopped_applying_is_refused(self) -> None:
        shown = self.client_c.get(reverse("v1:orders:cart")).data["data"]["payable_total"]
        Coupon.objects.filter(pk=self.coupon.pk).update(is_published=False)
        response = self._checkout(expected_total=shown)
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], "ORDERS_CHECKOUT_PRICE_CHANGED")
        self.assertEqual(response.data["error"]["details"]["current_total"], ["253000.00"])
        self.assertFalse(CouponRedemption.objects.exists())

    def test_cancel_gives_the_use_back_and_a_return_keeps_it(self) -> None:
        order = Order.objects.get(pk=self._checkout().data["data"]["id"])
        cancelled = self.client_c.post(reverse("v1:orders:my-order-cancel", args=[order.id]), {}, format="json")
        self.assertEqual(cancelled.status_code, status.HTTP_200_OK, cancelled.data)
        kinds = list(CouponRedemption.objects.order_by("created_at").values_list("kind", flat=True))
        self.assertEqual(kinds, [RedemptionKind.REDEMPTION, RedemptionKind.REVERSAL])
        # The customer may use it again.
        self._fill_cart(quantity=1)
        reapplied = self.client_c.post(reverse("v1:orders:cart-coupon"), {"code": "SAVE10"}, format="json")
        self.assertEqual(reapplied.status_code, status.HTTP_200_OK, reapplied.data)
        second = Order.objects.get(pk=self._checkout().data["data"]["id"])
        for to_status in (
            OrderStatus.CONFIRMED,
            OrderStatus.PROCESSING,
            OrderStatus.SHIPPED,
            OrderStatus.DELIVERED,
        ):
            order_services.transition_order(
                order=second, to_status=to_status, actor_type=LogActorType.STAFF, actor_label="t", actor=self.staff
            )
        order_services.transition_order(
            order=second, to_status=OrderStatus.RETURN_REQUESTED, actor_type=LogActorType.CUSTOMER, actor_label="c"
        )
        order_services.transition_order(
            order=second,
            to_status=OrderStatus.RETURNED,
            actor_type=LogActorType.STAFF,
            actor_label="t",
            actor=self.staff,
        )
        self.assertEqual(CouponRedemption.objects.filter(order_id=second.id).count(), 1)

    def test_delivery_fee_keeps_the_discount(self) -> None:
        order = Order.objects.get(pk=self._checkout().data["data"]["id"])
        order = order_services.set_delivery_fee(actor=self.staff, order=order, delivery_fee=Decimal("300.00"))
        self.assertEqual(order.grand_total, Decimal("228000.00"))

    def test_reports_count_revenue_net_of_coupons(self) -> None:
        self._checkout()
        report = self.client_s.get(reverse("v1:orders:report-trading"), {"days": 7}).data["data"]
        self.assertEqual(report["today"]["revenue"], "227700.00")
        self.assertEqual(report["today"]["discount"], "25300.00")
        self.assertEqual(report["series"][-1]["discount"], "25300.00")
        self.assertEqual(sum(OrderItem.objects.values_list("discount_amount", flat=True)), Decimal("25300.00"))


class CouponAdminTests(OrdersBase):
    url = "v1:promotions:admin-coupons"

    def _create(self, **body):
        payload = {"code": "dashain-10", "kind": "percent", "value": "10"}
        payload.update(body)
        return self.client_s.post(reverse(self.url), payload, format="json")

    def test_create_read_list_update(self) -> None:
        response = self._create(max_discount="5000", min_spend="20000", ends_at="2026-12-31T00:00:00")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        data = response.data["data"]
        self.assertEqual(data["code"], "DASHAIN-10")
        self.assertEqual((data["state"], data["net_uses"], data["discount_given"]), ("draft", 0, "0.00"))
        self.assertEqual(data["ends_at"], "2026-12-30T18:15:00Z")  # entered in Nepal time
        self.assertEqual(data["per_customer_limit"], 1)
        detail = reverse("v1:promotions:admin-coupon-detail", args=[data["id"]])
        published = self.client_s.patch(detail, {"is_published": True}, format="json").data["data"]
        self.assertEqual(published["state"], "active")
        self.assertIsNotNone(published["first_published_at"])
        rows = self.client_s.get(reverse(self.url), {"state": "active"}).data["data"]
        self.assertEqual([row["code"] for row in rows], ["DASHAIN-10"])
        self.assertEqual(self.client_s.get(detail).data["data"]["code"], "DASHAIN-10")

    def test_value_window_and_code_rules(self) -> None:
        self.assertEqual(self._create(value="101").data["error"]["code"], "PROMOTIONS_COUPON_VALUE_INVALID")
        self.assertEqual(
            self._create(kind="fixed", value="500", max_discount="100").data["error"]["code"],
            "PROMOTIONS_COUPON_VALUE_INVALID",
        )
        window = self._create(starts_at="2026-12-10T00:00:00", ends_at="2026-12-09T00:00:00")
        self.assertEqual(window.data["error"]["code"], "PROMOTIONS_COUPON_WINDOW_INVALID")
        self.assertEqual(self._create(code="bad code").data["error"]["code"], "VALIDATION_ERROR")
        created = self._create(is_published=True).data["data"]
        taken = self._create()
        self.assertEqual(taken.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(taken.data["error"]["code"], "PROMOTIONS_COUPON_CODE_TAKEN")
        locked = self.client_s.patch(
            reverse("v1:promotions:admin-coupon-detail", args=[created["id"]]), {"code": "OTHER"}, format="json"
        )
        self.assertEqual(locked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(locked.data["error"]["code"], "PROMOTIONS_COUPON_CODE_LOCKED")

    def test_delete_only_before_any_use_and_redemptions_list(self) -> None:
        coupon = _coupon()
        detail = reverse("v1:promotions:admin-coupon-detail", args=[coupon.id])
        self._fill_cart(quantity=1)
        self.client_c.post(reverse("v1:orders:cart-coupon"), {"code": "SAVE10"}, format="json")
        order_id = self._checkout().data["data"]["id"]
        blocked = self.client_s.delete(detail)
        self.assertEqual(blocked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(blocked.data["error"]["code"], "PROMOTIONS_COUPON_DELETE_BLOCKED")
        ledger = self.client_s.get(reverse("v1:promotions:admin-coupon-redemptions", args=[coupon.id]))
        self.assertEqual(ledger.data["meta"]["count"], 1)
        row = ledger.data["data"][0]
        self.assertEqual((row["kind"], row["order"], row["amount"]), ("redemption", order_id, "25000.00"))
        self.assertEqual(row["customer_email"], self.customer.email)
        figures = self.client_s.get(detail).data["data"]
        self.assertEqual((figures["net_uses"], figures["discount_given"]), (1, "25000.00"))
        unused = _coupon("UNUSED")
        gone = self.client_s.delete(reverse("v1:promotions:admin-coupon-detail", args=[unused.id]))
        self.assertEqual(gone.status_code, status.HTTP_200_OK)
        self.assertFalse(Coupon.objects.filter(pk=unused.pk).exists())

    def test_auth_permission_and_not_found(self) -> None:
        self.assertEqual(APIClient().get(reverse(self.url)).status_code, status.HTTP_401_UNAUTHORIZED)
        shopper = customer_client(self.customer).get(reverse(self.url))
        self.assertEqual(shopper.status_code, status.HTTP_401_UNAUTHORIZED)
        missing = self.client_s.get(
            reverse("v1:promotions:admin-coupon-detail", args=["00000000-0000-4000-8000-000000000000"])
        )
        self.assertEqual(missing.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(missing.data["error"]["code"], "NOT_FOUND")
        plain = make_staff_user("plainacct", AuthorityType.ADMIN)
        type(plain).objects.filter(pk=plain.pk).update(is_staff=False)
        forbidden = APIClient()
        forbidden.credentials(HTTP_AUTHORIZATION=f"Bearer {staff_token(plain)}")
        refused = forbidden.post(reverse(self.url), {"code": "X1X", "kind": "fixed", "value": "5"}, format="json")
        self.assertEqual(refused.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(refused.data["error"]["code"], "PERMISSION_DENIED")
        self.assertFalse(Coupon.objects.exists())
        bad_state = self.client_s.get(reverse(self.url), {"state": "live"})
        self.assertEqual(bad_state.data["error"]["code"], "VALIDATION_ERROR")
