"""Image widths, category images, SEO text and product video (ROADMAP.md §18 Phase 7).

Storefront requests 2.12 (category and brand landing content), 2.13 (product
video) and 2.14 (image derivatives).
"""

from __future__ import annotations

import io
from io import StringIO

from authenticate.constants import AuthorityType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from inventory import services
from inventory.models import Category, ProductImage
from inventory.tests.factories import make_product, make_taxonomy, make_user, token_for, uploaded_png


def wide_png(width: int = 1200, height: int = 800) -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "navy").save(buffer, format="PNG")
    return SimpleUploadedFile("wide.png", buffer.getvalue(), content_type="image/png")


class ImageDerivativeTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-media", AuthorityType.ADMIN)
        self.product, _ = make_product(make_taxonomy(), self.admin)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")

    def _upload(self, upload: SimpleUploadedFile) -> ProductImage:
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("v1:inventory:image-create", args=[self.product.id]),
                {"image": upload, "alt_text": "Front"},
                format="multipart",
            )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        return ProductImage.objects.get(pk=response.data["data"]["id"])

    def _fetch(self, image: ProductImage, **params: str):
        self.client.credentials()
        return self.client.get(reverse("v1:inventory:image-file", args=[image.id]), params)

    def _width_of(self, response) -> tuple[str, int]:
        body = b"".join(response.streaming_content)
        with Image.open(io.BytesIO(body)) as served:
            return served.format, served.width

    def test_an_upload_gets_narrower_webp_copies(self) -> None:
        image = self._upload(wide_png())
        storage = image.image.storage
        for width in (320, 640, 1024):
            self.assertTrue(storage.exists(services.image_derivative_name(image.image.name, width)), width)
        response = self._fetch(image, w="320")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Content-Type"], "image/webp")
        self.assertEqual(self._width_of(response), ("WEBP", 320))
        self.assertEqual(self._width_of(self._fetch(image)), ("PNG", 1200))  # no w: the original

    def test_a_width_wider_than_the_original_serves_the_original(self) -> None:
        image = self._upload(wide_png(800, 600))
        self.assertFalse(image.image.storage.exists(services.image_derivative_name(image.image.name, 1024)))
        self.assertEqual(self._width_of(self._fetch(image, w="1024")), ("PNG", 800))

    def test_an_unknown_width_is_a_validation_error(self) -> None:
        image = self._upload(wide_png())
        response = self._fetch(image, w="500")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertIn("w", response.data["error"]["details"])

    def test_deleting_an_image_deletes_its_copies(self) -> None:
        image = self._upload(wide_png())
        storage, names = image.image.storage, [image.image.name]
        names += [services.image_derivative_name(image.image.name, width) for width in (320, 640, 1024)]
        with self.captureOnCommitCallbacks(execute=True):  # files go once the delete commits
            response = self.client.delete(reverse("v1:inventory:image-detail", args=[image.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        for name in names:
            self.assertFalse(storage.exists(name), name)

    def test_the_command_backfills_missing_copies(self) -> None:
        image = self._upload(wide_png())
        storage = image.image.storage
        missing = services.image_derivative_name(image.image.name, 640)
        storage.delete(missing)
        out = StringIO()
        call_command("build_image_derivatives", stdout=out)
        self.assertTrue(storage.exists(missing))
        self.assertIn("Wrote 1 image cop(ies)", out.getvalue())


class CategoryImageAndSeoTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-landing", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.category = self.taxonomy["category"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")

    def _patch_category(self, payload: dict, format: str = "multipart"):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.patch(
                reverse("v1:inventory:category-detail", args=[self.category.id]), payload, format=format
            )

    def test_a_category_image_is_uploaded_listed_and_streamed(self) -> None:
        response = self._patch_category({"image": uploaded_png("laptops.png"), "meta_title": "Laptops in Nepal"})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        image_url = response.data["data"]["image_url"]
        self.assertTrue(image_url.startswith(f"/api/v1/inventory/categories/{self.category.id}/image/?v="))
        self.client.credentials()
        nav = self.client.get(reverse("v1:inventory:public-navigation")).data["data"][0]["categories"][0]
        self.assertEqual((nav["image_url"], nav["meta_title"]), (image_url, "Laptops in Nepal"))
        streamed = self.client.get(reverse("v1:inventory:category-image", args=[self.category.id]))
        self.assertEqual(streamed.status_code, status.HTTP_200_OK)
        self.assertEqual(streamed["Cache-Control"], "public, max-age=86400")

    def test_an_inactive_category_image_is_hidden_except_from_staff(self) -> None:
        self._patch_category({"image": uploaded_png("laptops.png")})
        Category.objects.filter(pk=self.category.pk).update(is_active=False)
        url = reverse("v1:inventory:category-image", args=[self.category.id])
        self.assertEqual(self.client.get(url).status_code, status.HTTP_200_OK)  # staff token still set
        self.client.credentials(HTTP_AUTHORIZATION="Bearer not-a-jwt")
        self.assertEqual(self.client.get(url).status_code, status.HTTP_404_NOT_FOUND)

    def test_replacing_or_removing_the_image_purges_the_file(self) -> None:
        self._patch_category({"image": uploaded_png("first.png")})
        self.category.refresh_from_db()
        storage, first = self.category.image.storage, self.category.image.name
        self._patch_category({"image": uploaded_png("second.png")})
        self.assertFalse(storage.exists(first))
        self.category.refresh_from_db()
        second = self.category.image.name
        self._patch_category({"image": None}, format="json")
        self.assertFalse(storage.exists(second))
        self.assertIsNone(
            self.client.get(reverse("v1:inventory:category-detail", args=[self.category.id])).data["data"]["image_url"]
        )

    def test_deleting_the_category_purges_its_image(self) -> None:
        empty = Category.objects.create(department=self.taxonomy["department"], name="Tablets", slug="tablets")
        with self.captureOnCommitCallbacks(execute=True):
            self.client.patch(
                reverse("v1:inventory:category-detail", args=[empty.id]),
                {"image": uploaded_png("tablets.png")},
                format="multipart",
            )
        empty.refresh_from_db()
        storage, name = empty.image.storage, empty.image.name
        superadmin = make_user("super-landing", AuthorityType.SUPERADMIN)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(superadmin)}")
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(reverse("v1:inventory:category-detail", args=[empty.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertFalse(storage.exists(name))

    def test_no_image_is_not_found(self) -> None:
        self.assertEqual(
            self.client.get(reverse("v1:inventory:category-image", args=[self.category.id])).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_brand_seo_text_reaches_the_storefront(self) -> None:
        brand = self.taxonomy["brand"]
        self.client.patch(
            reverse("v1:inventory:brand-detail", args=[brand.id]),
            {"meta_title": "Asus laptops", "meta_description": "Every Asus we sell."},
            format="json",
        )
        self.client.credentials()
        detail = self.client.get(reverse("v1:inventory:public-brand-detail", args=[brand.slug])).data["data"]
        self.assertEqual((detail["meta_title"], detail["meta_description"]), ("Asus laptops", "Every Asus we sell."))


class ProductVideoTests(APITestCase):
    def setUp(self) -> None:
        self.admin = make_user("adm-video", AuthorityType.ADMIN)
        self.product, _ = make_product(make_taxonomy(), self.admin)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.admin)}")
        self.url = reverse("v1:inventory:product-detail", args=[self.product.id])

    def test_an_https_video_link_is_saved_and_shown(self) -> None:
        link = "https://www.youtube.com/watch?v=abc123"
        response = self.client.patch(self.url, {"video_url": link}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.client.credentials()
        detail = self.client.get(reverse("v1:inventory:public-product-detail", args=[self.product.slug])).data["data"]
        self.assertEqual(detail["video_url"], link)

    def test_a_plain_http_link_is_refused(self) -> None:
        response = self.client.patch(self.url, {"video_url": "http://example.com/v.mp4"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("video_url", response.data["error"]["details"])
