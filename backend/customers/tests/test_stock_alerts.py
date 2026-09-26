"""Back-in-stock alerts (ROADMAP.md §18 Phase 6, storefront request 6.7)."""

from __future__ import annotations

from io import StringIO

from authenticate.constants import AuthorityType
from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from inventory.constants import ProductStatus, StockMovementReason
from inventory.models import Product, ProductVariant
from inventory.services import record_stock_movement
from inventory.tests.factories import make_product, make_taxonomy
from inventory.tests.factories import make_user as make_staff_user
from notifications.models import OutboundEmail
from rest_framework import status
from rest_framework.test import APITestCase

from customers import services
from customers.constants import ErrorCode
from customers.models import Customer, StockAlert
from customers.tests.factories import customer_client, make_customer


def run_alerts() -> str:
    out = StringIO()
    call_command("send_stock_alerts", stdout=out)
    return out.getvalue()


class StockAlertTests(APITestCase):
    def setUp(self) -> None:
        self.staff = make_staff_user("adm-alerts", AuthorityType.ADMIN)
        self.product, self.variant = make_product(make_taxonomy(), self.staff, stock=0)
        self.customer = make_customer()
        self.client_c = customer_client(self.customer)

    def _ask(self, variant: ProductVariant | None = None, client=None):
        return (client or self.client_c).post(
            reverse("v1:customers:stock-alert-list"), {"variant": str((variant or self.variant).id)}, format="json"
        )

    def _restock(self, quantity: int = 5) -> None:
        record_stock_movement(
            actor=self.staff, variant=self.variant, quantity=quantity, reason=StockMovementReason.GOODS_RECEIVED
        )

    def test_ask_list_and_remove(self) -> None:
        created = self._ask()
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.assertEqual(created.data["data"]["notified_at"], None)
        self.assertEqual(created.data["data"]["product_slug"], "zephyrus-g14")
        rows = self.client_c.get(reverse("v1:customers:stock-alert-list")).data["data"]
        self.assertEqual(len(rows), 1)
        removed = self.client_c.delete(reverse("v1:customers:stock-alert-detail", args=[rows[0]["id"]]))
        self.assertEqual(removed.status_code, status.HTTP_200_OK)
        self.assertFalse(StockAlert.objects.exists())

    def test_an_unverified_email_is_refused(self) -> None:
        Customer.objects.filter(pk=self.customer.pk).update(email_verified_at=None)
        response = self._ask()
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.data["error"]["code"], ErrorCode.STOCK_ALERT_EMAIL_UNVERIFIED)

    def test_an_item_in_stock_or_off_sale_is_refused(self) -> None:
        self._restock()
        self.assertEqual(self._ask().data["error"]["code"], ErrorCode.STOCK_ALERT_IN_STOCK)
        ProductVariant.objects.filter(pk=self.variant.pk).update(stock_cached=0)
        Product.objects.filter(pk=self.product.pk).update(status=ProductStatus.ARCHIVED)
        self.assertEqual(self._ask().data["error"]["code"], ErrorCode.STOCK_ALERT_VARIANT_UNAVAILABLE)

    def test_one_pending_alert_per_variant(self) -> None:
        self._ask()
        again = self._ask()
        self.assertEqual(again.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(again.data["error"]["code"], ErrorCode.STOCK_ALERT_DUPLICATE)

    def test_bad_input_and_ownership(self) -> None:
        missing = self.client_c.post(reverse("v1:customers:stock-alert-list"), {}, format="json")
        self.assertEqual(missing.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("variant", missing.data["error"]["details"])
        unknown = self.client_c.post(
            reverse("v1:customers:stock-alert-list"),
            {"variant": "4b0a1a3c-0000-4000-8000-000000000000"},
            format="json",
        )
        self.assertEqual(unknown.status_code, status.HTTP_404_NOT_FOUND)
        alert_id = self._ask().data["data"]["id"]
        other = customer_client(make_customer("ram@example.com", "Ram"))
        self.assertEqual(
            other.delete(reverse("v1:customers:stock-alert-detail", args=[alert_id])).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(self.client.get(reverse("v1:customers:stock-alert-list")).status_code, 401)

    def test_a_restock_sends_one_email_and_marks_the_alert(self) -> None:
        self._ask()
        self.assertIn("Queued 0", run_alerts())  # still out of stock
        self._restock()
        self.assertIn("Queued 1", run_alerts())
        alert = StockAlert.objects.get()
        self.assertIsNotNone(alert.notified_at)
        self.assertIn("Queued 0", run_alerts())  # never twice
        email = OutboundEmail.objects.get(idempotency_key=f"stock_alert:{alert.pk}")
        self.assertEqual(email.to_email, self.customer.email)
        call_command("run_email_worker", "--once", stdout=StringIO(), stderr=StringIO())
        expected = f"{self.product.name} {self.variant.name_suffix}".strip()
        self.assertEqual(mail.outbox[-1].subject, f"{expected} is back in stock")
        self.assertIn("/products/zephyrus-g14", mail.outbox[-1].body)

    def test_a_notified_alert_does_not_block_asking_again(self) -> None:
        self._ask()
        self._restock()
        run_alerts()
        ProductVariant.objects.filter(pk=self.variant.pk).update(stock_cached=0)  # sold out again
        self.assertEqual(self._ask().status_code, status.HTTP_201_CREATED)

    def test_alerts_wait_for_blocked_or_hidden_cases(self) -> None:
        self._ask()
        self._restock()
        services.block_customer(actor=self.staff, customer=self.customer, reason="Fraud check")
        self.assertIn("Queued 0", run_alerts())
        Customer.objects.filter(pk=self.customer.pk).update(is_active=True)
        Product.objects.filter(pk=self.product.pk).update(status=ProductStatus.ARCHIVED)
        self.assertIn("Queued 0", run_alerts())
        Product.objects.filter(pk=self.product.pk).update(status=ProductStatus.PUBLISHED)
        self.assertIn("Queued 1", run_alerts())
