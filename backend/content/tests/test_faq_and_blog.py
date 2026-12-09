"""FAQ and blog (ROADMAP.md §21 Phase 5): staff management, the public reads
and the cover stream, through HTTP."""

from __future__ import annotations

from unittest import mock

from audit.models import AuditEvent
from customers.tests.factories import customer_client, make_customer
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from inventory.tests.factories import make_user, token_for, uploaded_png
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from content import services
from content.constants import ErrorCode
from content.models import BlogPost, FaqItem

_ANSWER = "Yes. See [our warranty](/pages/warranty) or [message us](https://wa.me/9779800000000)."
_BODY = "# Choosing a laptop\n\nStart with **what you run**, then pick the screen."


class _Base(APITestCase):
    def setUp(self) -> None:
        self.staff = make_user("content-editor")
        self.client_s = APIClient()
        self.client_s.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.staff)}")

    def assert_error(self, response, http_status: int, code: str) -> None:
        self.assertEqual(response.status_code, http_status, response.data)
        self.assertFalse(response.data["success"])
        self.assertEqual(response.data["error"]["code"], code)


# ---------------------------------------------------------------------------
# FAQ
# ---------------------------------------------------------------------------


class FaqAdminTests(_Base):
    def _item(self, **overrides) -> FaqItem:
        values = {"question": "Is there a warranty?", "answer": _ANSWER, "is_published": True}
        values.update(overrides)
        return services.create_faq_item(actor=self.staff, **values)

    def test_create_success_envelope_position_and_audit(self) -> None:
        self._item()
        response = self.client_s.post(
            reverse("v1:content:admin-faq"),
            {"question": "  Do you deliver outside the valley?  ", "answer": _ANSWER, "topic": "Delivery"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["success"])
        data = response.data["data"]
        self.assertEqual(data["question"], "Do you deliver outside the valley?")
        self.assertEqual(data["topic"], "Delivery")
        self.assertEqual(data["position"], 1)  # appended after the first item
        self.assertFalse(data["is_published"])
        self.assertTrue(
            AuditEvent.objects.filter(app_label="content", action="faq_item_created", entity_id=data["id"]).exists()
        )

    def test_validation_failure_and_unsafe_answer(self) -> None:
        missing = self.client_s.post(reverse("v1:content:admin-faq"), {"answer": _ANSWER}, format="json")
        self.assert_error(missing, status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR")
        self.assertIn("question", missing.data["error"]["details"])
        unsafe = self.client_s.post(
            reverse("v1:content:admin-faq"),
            {"question": "Q?", "answer": "[x](javascript:alert(1))"},
            format="json",
        )
        self.assert_error(unsafe, status.HTTP_400_BAD_REQUEST, ErrorCode.FAQ_ANSWER_UNSAFE)
        self.assertIn("answer", unsafe.data["error"]["details"])
        negative = self.client_s.post(
            reverse("v1:content:admin-faq"), {"question": "Q?", "answer": "A.", "position": -1}, format="json"
        )
        self.assert_error(negative, status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR")

    def test_cap_is_enforced(self) -> None:
        with mock.patch("content.services.FAQ_ITEMS_MAX", 1):
            self._item()
            response = self.client_s.post(
                reverse("v1:content:admin-faq"), {"question": "Q?", "answer": "A."}, format="json"
            )
        self.assert_error(response, status.HTTP_400_BAD_REQUEST, ErrorCode.FAQ_FULL)

    def test_list_search_read_update_delete(self) -> None:
        item = self._item(topic="Warranty")
        self._item(question="How do I pay?", topic="Orders")
        listed = self.client_s.get(reverse("v1:content:admin-faq"), {"q": "warranty"})
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(listed.data["meta"]["count"], 1)
        detail = reverse("v1:content:admin-faq-detail", args=[item.id])
        self.assertEqual(self.client_s.get(detail).data["data"]["id"], str(item.id))
        updated = self.client_s.patch(detail, {"is_published": False, "position": 7}, format="json")
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual((updated.data["data"]["is_published"], updated.data["data"]["position"]), (False, 7))
        bad = self.client_s.patch(detail, {"answer": "<b>bold</b>"}, format="json")
        self.assert_error(bad, status.HTTP_400_BAD_REQUEST, ErrorCode.FAQ_ANSWER_UNSAFE)
        deleted = self.client_s.delete(detail)
        self.assertEqual(deleted.status_code, status.HTTP_200_OK)
        self.assertFalse(FaqItem.objects.filter(pk=item.pk).exists())
        self.assertTrue(AuditEvent.objects.filter(action="faq_item_deleted", entity_id=str(item.id)).exists())

    def test_not_found(self) -> None:
        for pk in ("not-a-uuid", "00000000-0000-0000-0000-000000000000"):
            response = self.client_s.get(reverse("v1:content:admin-faq-detail", args=[pk]))
            self.assert_error(response, status.HTTP_404_NOT_FOUND, "NOT_FOUND")

    def test_auth_and_permission_failures(self) -> None:
        anonymous = APIClient().get(reverse("v1:content:admin-faq"))
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(anonymous.data["success"])
        shopper = customer_client(make_customer("faq-shopper@example.com"))
        refused = shopper.post(reverse("v1:content:admin-faq"), {"question": "Q?", "answer": "A."}, format="json")
        self.assertIn(refused.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
        self.assertFalse(refused.data["success"])


class FaqPublicTests(_Base):
    def test_published_items_in_display_order_without_auth(self) -> None:
        services.create_faq_item(actor=self.staff, question="Second", answer="B.", position=2, is_published=True)
        services.create_faq_item(actor=self.staff, question="First", answer="A.", position=1, is_published=True)
        services.create_faq_item(actor=self.staff, question="Hidden", answer="C.", position=0)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")  # ignored, never refused
        response = client.get(reverse("v1:content:public-faq"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        self.assertEqual([row["question"] for row in response.data["data"]], ["First", "Second"])
        self.assertEqual(set(response.data["data"][0]), {"id", "question", "answer", "topic"})
        self.assertIn("public", response["Cache-Control"])


# ---------------------------------------------------------------------------
# Blog
# ---------------------------------------------------------------------------


class BlogAdminTests(_Base):
    def _create(self, **overrides):
        payload = {
            "slug": "Choosing-A-Laptop",
            "title": " Choosing a laptop ",
            "body": _BODY,
            "excerpt": "Start here.",
        }
        payload.update(overrides)
        return self.client_s.post(reverse("v1:content:admin-blog"), payload, format="json")

    def test_create_draft_then_publish_sets_published_at_once(self) -> None:
        created = self._create()
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        data = created.data["data"]
        self.assertEqual((data["slug"], data["title"]), ("choosing-a-laptop", "Choosing a laptop"))
        self.assertIsNone(data["published_at"])
        self.assertIsNone(data["published_at_bs"])
        self.assertIsNone(data["cover_image_url"])
        detail = reverse("v1:content:admin-blog-detail", args=[data["id"]])

        published = self.client_s.patch(detail, {"is_published": True}, format="json").data["data"]
        self.assertIsNotNone(published["published_at"])
        self.assertIn("display", published["published_at_bs"])
        first_date = published["published_at"]

        self.client_s.patch(detail, {"is_published": False}, format="json")
        again = self.client_s.patch(detail, {"is_published": True, "title": "Picking a laptop"}, format="json")
        self.assertEqual(again.data["data"]["published_at"], first_date)
        self.assertTrue(
            AuditEvent.objects.filter(app_label="content", action="blog_post_updated", entity_id=data["id"]).exists()
        )

    def test_created_published_has_a_date(self) -> None:
        data = self._create(is_published=True).data["data"]
        self.assertIsNotNone(data["published_at"])

    def test_slug_taken_validation_and_unsafe_body(self) -> None:
        self._create()
        taken = self._create(title="Another")
        self.assert_error(taken, status.HTTP_409_CONFLICT, ErrorCode.BLOG_SLUG_TAKEN)
        bad_slug = self._create(slug="not a slug")
        self.assert_error(bad_slug, status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR")
        self.assertIn("slug", bad_slug.data["error"]["details"])
        unsafe = self._create(slug="unsafe", body="<script>alert(1)</script>")
        self.assert_error(unsafe, status.HTTP_400_BAD_REQUEST, ErrorCode.BLOG_BODY_UNSAFE)
        blank = self._create(slug="blank", body="   ")
        self.assert_error(blank, status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR")

    def test_slug_change_to_a_taken_slug_is_refused(self) -> None:
        self._create()
        other = self._create(slug="other").data["data"]
        response = self.client_s.patch(
            reverse("v1:content:admin-blog-detail", args=[other["id"]]), {"slug": "choosing-a-laptop"}, format="json"
        )
        self.assert_error(response, status.HTTP_409_CONFLICT, ErrorCode.BLOG_SLUG_TAKEN)

    def test_cover_upload_validate_replace_clear_and_delete(self) -> None:
        created = self.client_s.post(
            reverse("v1:content:admin-blog"),
            {"slug": "with-cover", "title": "With cover", "body": _BODY, "cover_image": uploaded_png("c.png")},
            format="multipart",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
        data = created.data["data"]
        self.assertTrue(data["cover_image_url"].startswith(f"/api/v1/content/blog/{data['id']}/cover/"))
        post = BlogPost.objects.get(pk=data["id"])
        first_name = post.cover_image.name
        # Stored under a server-generated name. A substring check failed 1 run in 16, whenever the
        # random hex ended in "c" (DEBUG_HISTORY.md 2026-12-09).
        self.assertRegex(first_name, r"^content/blog/[0-9a-f]{32}\.png$")

        detail = reverse("v1:content:admin-blog-detail", args=[data["id"]])
        not_an_image = self.client_s.patch(
            detail,
            {"cover_image": SimpleUploadedFile("x.png", b"not an image", content_type="image/png")},
            format="multipart",
        )
        self.assert_error(not_an_image, status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR")

        with self.captureOnCommitCallbacks(execute=True):
            replaced = self.client_s.patch(detail, {"cover_image": uploaded_png("d.png")}, format="multipart")
        self.assertEqual(replaced.status_code, status.HTTP_200_OK)
        post.refresh_from_db()
        self.assertNotEqual(post.cover_image.name, first_name)
        self.assertFalse(post.cover_image.storage.exists(first_name))

        with self.captureOnCommitCallbacks(execute=True):
            cleared = self.client_s.patch(detail, {"cover_image": None}, format="json")
        self.assertIsNone(cleared.data["data"]["cover_image_url"])

        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client_s.delete(detail).status_code, status.HTTP_200_OK)
        self.assertFalse(BlogPost.objects.filter(pk=data["id"]).exists())

    def test_list_search_read_and_not_found(self) -> None:
        self._create()
        self._create(slug="phones", title="Phones under 50,000")
        listed = self.client_s.get(reverse("v1:content:admin-blog"), {"q": "phones"})
        self.assertEqual(listed.data["meta"]["count"], 1)
        self.assertNotIn("body", listed.data["data"][0])
        missing = self.client_s.get(
            reverse("v1:content:admin-blog-detail", args=["00000000-0000-0000-0000-000000000000"])
        )
        self.assert_error(missing, status.HTTP_404_NOT_FOUND, "NOT_FOUND")

    def test_auth_and_permission_failures(self) -> None:
        anonymous = APIClient().post(reverse("v1:content:admin-blog"), {"slug": "x"}, format="json")
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)
        shopper = customer_client(make_customer("blog-shopper@example.com"))
        refused = shopper.get(reverse("v1:content:admin-blog"))
        self.assertIn(refused.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
        self.assertFalse(refused.data["success"])


class BlogPublicTests(_Base):
    def _post(self, slug: str, *, published: bool = True, cover: bool = False) -> BlogPost:
        values = {"slug": slug, "title": slug.title(), "body": _BODY, "is_published": published}
        if cover:
            values["cover_image"] = uploaded_png(f"{slug}.png")
        return services.create_blog_post(actor=self.staff, **values)

    def test_list_is_paginated_newest_first_without_bodies(self) -> None:
        older = self._post("older")
        BlogPost.objects.filter(pk=older.pk).update(published_at=older.published_at.replace(year=2025))
        self._post("newer")
        self._post("draft", published=False)
        response = APIClient().get(reverse("v1:content:public-blog"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([row["slug"] for row in response.data["data"]], ["newer", "older"])
        self.assertEqual(response.data["meta"]["count"], 2)
        self.assertNotIn("body", response.data["data"][0])
        self.assertIn("public", response["Cache-Control"])

    def test_read_published_and_404_for_draft_or_unknown(self) -> None:
        self._post("guide")
        self._post("draft", published=False)
        response = APIClient().get(reverse("v1:content:public-blog-detail", args=["GUIDE"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["body"], _BODY)
        for slug in ("draft", "missing"):
            missing = APIClient().get(reverse("v1:content:public-blog-detail", args=[slug]))
            self.assert_error(missing, status.HTTP_404_NOT_FOUND, "NOT_FOUND")

    def test_cover_stream_public_when_published_preview_for_staff(self) -> None:
        live = self._post("live", cover=True)
        draft = self._post("hidden", published=False, cover=True)
        response = APIClient().get(reverse("v1:content:blog-cover", args=[live.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("public", response["Cache-Control"])
        hidden = APIClient().get(reverse("v1:content:blog-cover", args=[draft.id]))
        self.assertEqual(hidden.status_code, status.HTTP_404_NOT_FOUND)
        preview = self.client_s.get(reverse("v1:content:blog-cover", args=[draft.id]))
        self.assertEqual(preview.status_code, status.HTTP_200_OK)
        self.assertIn("no-store", preview["Cache-Control"])
        no_cover = self._post("plain")
        self.assertEqual(
            APIClient().get(reverse("v1:content:blog-cover", args=[no_cover.id])).status_code,
            status.HTTP_404_NOT_FOUND,
        )
