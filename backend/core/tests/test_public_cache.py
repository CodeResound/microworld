"""Public storefront JSON carries a short shared-cache lifetime; nothing else does (ROADMAP.md §17 Phase 7)."""

from __future__ import annotations

from authenticate.constants import AuthorityType
from customers.tests.factories import make_customer
from django.urls import reverse
from inventory.tests.factories import make_product, make_taxonomy, make_user, token_for
from rest_framework.test import APITestCase

PUBLIC = "public, max-age=60"


class PublicCacheHeaderTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adminc", AuthorityType.ADMIN)
        self.product, _ = make_product(make_taxonomy(), self.admin)

    def test_every_public_json_read_is_cacheable_for_a_minute(self) -> None:
        urls = [
            reverse("v1:inventory:public-navigation"),
            reverse("v1:inventory:public-brand-list"),
            reverse("v1:inventory:public-product-list"),
            reverse("v1:inventory:public-product-detail", args=["zephyrus-g14"]),
            reverse("v1:inventory:public-autocomplete") + "?q=ze",
            reverse("v1:company:public-profile"),
            reverse("v1:customers:public-reviews") + f"?product={self.product.id}",
        ]
        for url in urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertEqual(response["Cache-Control"], PUBLIC, url)

    def test_errors_writes_and_private_reads_are_not_cached(self) -> None:
        not_found = self.client.get(reverse("v1:inventory:public-product-detail", args=["nope"]))
        invalid = self.client.get(reverse("v1:inventory:public-product-list"), {"ordering": "cheapest"})
        beacon = self.client.post(reverse("v1:inventory:public-product-view", args=["zephyrus-g14"]))
        for response in (not_found, invalid, beacon):
            self.assertFalse(response.has_header("Cache-Control"), response.status_code)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")
        admin_read = self.client.get(reverse("v1:inventory:product-list"))
        self.assertEqual(admin_read.status_code, 200)
        self.assertNotIn("public", admin_read.get("Cache-Control", ""))

    def test_media_keeps_its_one_day_lifetime(self) -> None:
        image = self.product.images.first()
        response = self.client.get(reverse("v1:inventory:image-file", args=[image.id]))
        self.assertEqual(response["Cache-Control"], "public, max-age=86400")

    def test_customer_surface_is_not_cached(self) -> None:
        make_customer()
        response = self.client.post(
            reverse("v1:customers:login"), {"email": "sita@example.com", "password": "x"}, format="json"
        )
        self.assertNotIn("public", response.get("Cache-Control", ""))
