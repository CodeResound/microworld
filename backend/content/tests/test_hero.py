"""Home hero slides (ROADMAP.md §21 Phase 6): staff management and the public
read with product cards, through HTTP, plus the YouTube URL rule."""

from __future__ import annotations

from datetime import timedelta
from unittest import mock

from audit.models import AuditEvent
from customers.tests.factories import customer_client, make_customer
from django.db import connection
from django.test import SimpleTestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from inventory.tests.factories import make_product, make_taxonomy, make_user, token_for
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from content import services
from content.constants import ErrorCode
from content.models import HeroSlide
from content.validators import youtube_video_id

_VIDEO = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


class YoutubeUrlTests(SimpleTestCase):
    def test_accepted_forms(self) -> None:
        for url in (
            _VIDEO,
            "https://youtube.com/watch?v=dQw4w9WgXcQ&t=42s",
            "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtu.be/dQw4w9WgXcQ",
            "https://www.youtube.com/shorts/dQw4w9WgXcQ",
            "https://www.youtube.com/embed/dQw4w9WgXcQ",
            "https://www.youtube.com/live/dQw4w9WgXcQ",
            "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ",
        ):
            with self.subTest(url=url):
                self.assertEqual(youtube_video_id(url), "dQw4w9WgXcQ")

    def test_refused_forms(self) -> None:
        for url in (
            "http://www.youtube.com/watch?v=dQw4w9WgXcQ",  # not https
            "https://vimeo.com/123456",
            "https://www.youtube.com.evil.example/watch?v=dQw4w9WgXcQ",
            "https://user@www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://www.youtube.com/watch?v=short",
            "https://www.youtube.com/channel/UCabc",
            "javascript:alert(1)",
            "",
        ):
            with self.subTest(url=url):
                self.assertIsNone(youtube_video_id(url))


class _Base(APITestCase):
    def setUp(self) -> None:
        self.staff = make_user("hero-editor")
        self.client_s = APIClient()
        self.client_s.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.staff)}")
        self.taxonomy = make_taxonomy()
        self.product, _ = make_product(self.taxonomy, self.staff)

    def assert_error(self, response, http_status: int, code: str) -> None:
        self.assertEqual(response.status_code, http_status, response.data)
        self.assertFalse(response.data["success"])
        self.assertEqual(response.data["error"]["code"], code)

    def _slide(self, product=None, **overrides) -> HeroSlide:
        values = {"youtube_url": _VIDEO, "quote": "Fast enough for anything.", "is_published": True}
        values.update(overrides)
        return services.create_hero_slide(actor=self.staff, product_id=(product or self.product).id, **values)


class HeroAdminTests(_Base):
    def _create(self, **overrides):
        payload = {
            "product": str(self.product.id),
            "youtube_url": "https://youtu.be/dQw4w9WgXcQ",
            "quote": "  The laptop that keeps up.  ",
            "display_price": "199999.00",
            "shows_from": "2026-12-10T09:00:00",
        }
        payload.update(overrides)
        return self.client_s.post(reverse("v1:content:admin-hero"), payload, format="json")

    def test_create_success_envelope_and_audit(self) -> None:
        response = self._create()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(response.data["success"])
        data = response.data["data"]
        self.assertEqual(data["product"]["id"], str(self.product.id))
        self.assertTrue(data["is_visible"])
        self.assertEqual(data["youtube_video_id"], "dQw4w9WgXcQ")
        self.assertEqual(data["quote"], "The laptop that keeps up.")
        self.assertEqual(data["display_price"], "199999.00")
        self.assertEqual(data["shows_from"], "2026-12-10T03:15:00Z")  # read as Nepal time
        self.assertIn("display", data["shows_from_bs"])
        self.assertFalse(data["is_published"])
        self.assertFalse(data["is_live"])
        self.assertEqual(data["position"], 0)
        self.assertTrue(
            AuditEvent.objects.filter(app_label="content", action="hero_slide_created", entity_id=data["id"]).exists()
        )

    def test_validation_failures(self) -> None:
        cases = {
            "youtube_url": {"youtube_url": "https://vimeo.com/1"},
            "quote": {"quote": "   "},
            "display_price": {"display_price": "0"},
            "product": {"product": "not-a-uuid"},
        }
        for field, overrides in cases.items():
            with self.subTest(field=field):
                response = self._create(**overrides)
                self.assert_error(response, status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR")
                self.assertIn(field, response.data["error"]["details"])
        missing = self.client_s.post(reverse("v1:content:admin-hero"), {"quote": "Q"}, format="json")
        self.assert_error(missing, status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR")
        self.assertIn("product", missing.data["error"]["details"])
        self.assertIn("youtube_url", missing.data["error"]["details"])

    def test_business_rule_failures(self) -> None:
        unknown = self._create(product="00000000-0000-0000-0000-000000000000")
        self.assert_error(unknown, status.HTTP_400_BAD_REQUEST, ErrorCode.HERO_PRODUCT_INVALID)
        window = self._create(shows_from="2026-12-10T09:00:00", shows_until="2026-12-10T08:00:00")
        self.assert_error(window, status.HTTP_400_BAD_REQUEST, ErrorCode.HERO_WINDOW_INVALID)
        with mock.patch("content.services.HERO_SLIDES_MAX", 1):
            self._slide()
            full = self._create()
        self.assert_error(full, status.HTTP_400_BAD_REQUEST, ErrorCode.HERO_FULL)

    def test_list_read_update_delete(self) -> None:
        first = self._slide()
        second = self._slide(quote="Second")
        self.assertEqual(second.position, 1)
        listed = self.client_s.get(reverse("v1:content:admin-hero"))
        self.assertEqual([row["id"] for row in listed.data["data"]], [str(first.id), str(second.id)])
        self.assertEqual(listed.data["meta"]["count"], 2)

        detail = reverse("v1:content:admin-hero-detail", args=[first.id])
        self.assertTrue(self.client_s.get(detail).data["data"]["is_live"])
        other, _ = make_product(self.taxonomy, self.staff, name="Other", slug="other", sku="OTHER-1")
        updated = self.client_s.patch(
            detail, {"product": str(other.id), "position": 5, "display_price": None}, format="json"
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data["data"]["product"]["slug"], "other")
        self.assertEqual(updated.data["data"]["position"], 5)
        self.assertIsNone(updated.data["data"]["display_price"])
        bad_window = self.client_s.patch(
            detail, {"shows_until": (timezone.now() - timedelta(days=400)).isoformat()}, format="json"
        )
        self.assertEqual(bad_window.status_code, status.HTTP_200_OK)  # an end alone is allowed (already ended)
        self.assertFalse(bad_window.data["data"]["is_live"])

        self.assertEqual(self.client_s.delete(detail).status_code, status.HTTP_200_OK)
        self.assertFalse(HeroSlide.objects.filter(pk=first.pk).exists())
        self.assertTrue(AuditEvent.objects.filter(action="hero_slide_deleted", entity_id=str(first.id)).exists())

    def test_not_found(self) -> None:
        for pk in ("nope", "00000000-0000-0000-0000-000000000000"):
            response = self.client_s.get(reverse("v1:content:admin-hero-detail", args=[pk]))
            self.assert_error(response, status.HTTP_404_NOT_FOUND, "NOT_FOUND")

    def test_auth_and_permission_failures(self) -> None:
        anonymous = APIClient().get(reverse("v1:content:admin-hero"))
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(anonymous.data["success"])
        shopper = customer_client(make_customer("hero-shopper@example.com"))
        refused = shopper.post(reverse("v1:content:admin-hero"), {"quote": "x"}, format="json")
        self.assertIn(refused.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
        self.assertFalse(refused.data["success"])

    def test_deleting_the_product_removes_its_slides(self) -> None:
        # A product with stock history cannot be deleted at all (PROTECT); one without can.
        product, _ = make_product(self.taxonomy, self.staff, name="Gone", slug="gone", sku="GONE-1", stock=0)
        slide = self._slide(product=product)
        product.delete()
        self.assertFalse(HeroSlide.objects.filter(pk=slide.pk).exists())


class HeroPublicTests(_Base):
    def test_live_slides_with_cards_in_order(self) -> None:
        second = self._slide(position=2, quote="Second", display_price="1000.00")
        first = self._slide(position=1, quote="First")
        self._slide(position=0, quote="Draft", is_published=False)
        self._slide(position=0, quote="Later", shows_from=timezone.now() + timedelta(days=1))
        self._slide(position=0, quote="Ended", shows_until=timezone.now() - timedelta(minutes=1))
        hidden, _ = make_product(self.taxonomy, self.staff, name="Hidden", slug="hidden", sku="HID-1", publish=False)
        self._slide(product=hidden, position=0, quote="Hidden product")

        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")  # ignored, never refused
        response = client.get(reverse("v1:content:public-hero"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        rows = response.data["data"]
        self.assertEqual([row["id"] for row in rows], [str(first.id), str(second.id)])
        self.assertEqual(set(rows[0]), {"id", "youtube_url", "youtube_video_id", "quote", "display_price", "product"})
        self.assertIsNone(rows[0]["display_price"])
        self.assertEqual(rows[1]["display_price"], "1000.00")
        self.assertEqual(rows[0]["product"]["id"], str(self.product.id))
        self.assertIn("price_min", rows[0]["product"])  # the storefront ProductCard
        self.assertIn("public", response["Cache-Control"])

    def test_query_count_does_not_grow_with_slides(self) -> None:
        self._slide()
        with CaptureQueriesContext(connection) as one:
            APIClient().get(reverse("v1:content:public-hero"))
        for index in range(3):
            product, _ = make_product(self.taxonomy, self.staff, name=f"P{index}", slug=f"p{index}", sku=f"P-{index}")
            self._slide(product=product)
        with CaptureQueriesContext(connection) as four:
            response = APIClient().get(reverse("v1:content:public-hero"))
        self.assertEqual(len(response.data["data"]), 4)
        self.assertEqual(len(four), len(one))
