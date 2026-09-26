"""Public storefront routes ignore a bearer token instead of refusing it.

A signed-in shopper's browser sends its customer JWT on every call. The public
reads used to fall back to the staff authenticator, which rejects that token
with 401, so the storefront had to strip the header by hand (storefront
request 0.1, ROADMAP.md §18).
"""

from __future__ import annotations

from authenticate.constants import AuthorityType
from company.services import get_or_create_company
from customers.tests.factories import customer_token, make_customer
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from inventory.tests.factories import make_product, make_taxonomy, make_user, png_bytes, token_for
from rest_framework import status
from rest_framework.test import APITestCase


class PublicRoutesIgnoreTokensTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adminp", AuthorityType.ADMIN)
        taxonomy = make_taxonomy()
        self.product, _ = make_product(taxonomy, self.admin)
        self.draft, _ = make_product(
            taxonomy, self.admin, name="TUF A15", slug="tuf-a15", sku="TUF-A15", publish=False
        )
        brand = taxonomy["brand"]
        brand.logo = SimpleUploadedFile("logo.png", png_bytes(), content_type="image/png")
        brand.save()
        self.brand = brand
        company = get_or_create_company()
        company.logo_light = SimpleUploadedFile("light.png", png_bytes(), content_type="image/png")
        company.save()
        self.customer_bearer = f"Bearer {customer_token(make_customer())}"

    def _get_routes(self) -> list[str]:
        return [
            reverse("v1:inventory:public-navigation"),
            reverse("v1:inventory:public-brand-list"),
            reverse("v1:inventory:public-product-list"),
            reverse("v1:inventory:public-product-detail", args=[self.product.slug]),
            reverse("v1:inventory:public-autocomplete") + "?q=zeph",
            reverse("v1:inventory:image-file", args=[self.product.images.first().id]),
            reverse("v1:inventory:brand-logo", args=[self.brand.id]),
            reverse("v1:company:public-profile"),
            reverse("v1:company:media", args=["logo_light"]),
            reverse("v1:customers:public-reviews") + f"?product={self.product.id}",
        ]

    def _assert_all_ok(self, bearer: str) -> None:
        self.client.credentials(HTTP_AUTHORIZATION=bearer)
        for url in self._get_routes():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)
        beacon = reverse("v1:inventory:public-product-view", args=[self.product.slug])
        self.assertEqual(self.client.post(beacon).status_code, status.HTTP_200_OK)

    def test_customer_token_is_ignored(self) -> None:
        self._assert_all_ok(self.customer_bearer)

    def test_unreadable_token_is_ignored(self) -> None:
        self._assert_all_ok("Bearer not-a-jwt")

    def test_customer_token_cannot_preview_a_draft_image(self) -> None:
        self.client.credentials(HTTP_AUTHORIZATION=self.customer_bearer)
        url = reverse("v1:inventory:image-file", args=[self.draft.images.first().id])
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)

    def test_staff_token_still_previews_a_draft_image(self) -> None:
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")
        url = reverse("v1:inventory:image-file", args=[self.draft.images.first().id])
        self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)
