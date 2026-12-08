"""Content pages (ROADMAP.md §20 Phase 3, storefront request CON-2): staff page
management and the public footer list and page read, through HTTP, plus the
body safety rules."""

from __future__ import annotations

from datetime import timedelta

from audit.models import AuditEvent
from authenticate.constants import AuthorityType
from customers.tests.factories import customer_client, make_customer
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from inventory.tests.factories import make_user, token_for
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from content import services
from content.models import Page
from content.validators import body_safety_problems

_BODY = "# Returns\n\nReturn an item within **7 days** of delivery. See [our terms](/pages/terms) or [mail us](mailto:help@example.com)."


class BodySafetyTests(TestCase):
    def test_markdown_and_safe_links_pass(self) -> None:
        for body in (
            _BODY,
            "Visit <https://example.com> or call [us](tel:+9771234567).",
            "Orders under 5 items: a < b and c > d hold.",
            "[Section](#warranty) and [ref][1]\n\n[1]: https://example.com/terms",
        ):
            with self.subTest(body=body):
                self.assertEqual(body_safety_problems(body), [])

    def test_html_and_unsafe_links_refused(self) -> None:
        for body in (
            "Hello <b>bold</b>",
            "<img src=x onerror=alert(1)>",
            "<!-- hidden -->",
            "</div>",
            "<!DOCTYPE html>",
            "<?php echo 1; ?>",
            "[click](javascript:alert(1))",
            "[click]( JavaScript:alert(1))",
            "[click](<java\tscript:alert(1)>)",
            "[click](javascript&#58;alert(1))",
            "[x][1]\n\n[1]: <java script:alert(1)>",
            "![pic](data:text/html;base64,PHNjcmlwdD4=)",
            "[x][1]\n\n[1]: vbscript:msgbox",
            "<javascript:alert(1)>",
        ):
            with self.subTest(body=body):
                self.assertNotEqual(body_safety_problems(body), [])


class ContentBase(APITestCase):
    def setUp(self) -> None:
        self.staff = make_user("content-admin")
        self.client_s = APIClient()
        self.client_s.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.staff)}")

    def _page(self, *, slug: str = "return-policy", title: str = "Return policy", published: bool = True) -> Page:
        return services.create_page(actor=self.staff, slug=slug, title=title, body=_BODY, is_published=published)


class PageAdminTests(ContentBase):
    url = "v1:content:admin-pages"

    def _create(self, **overrides):
        payload = {"slug": "Return-Policy", "title": "  Return policy ", "body": _BODY, "seo_title": "Returns"}
        payload.update(overrides)
        return self.client_s.post(reverse(self.url), payload, format="json")

    def test_create_success_envelope_and_audit(self) -> None:
        response = self._create()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["success"])
        data = response.data["data"]
        self.assertEqual(data["slug"], "return-policy")
        self.assertEqual(data["title"], "Return policy")
        self.assertFalse(data["is_published"])
        self.assertIsNotNone(data["last_updated_at_bs"]["display"])
        self.assertTrue(AuditEvent.objects.filter(app_label="content", action="page_created").exists())

    def test_validation_failures(self) -> None:
        for overrides in (
            {"slug": "return policy"},
            {"slug": "रिटर्न"},
            {"title": "   "},
            {"body": ""},
            {"seo_title": "x" * 71},
        ):
            with self.subTest(overrides=overrides):
                response = self._create(**overrides)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertFalse(response.data["success"])
                self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertFalse(Page.objects.exists())

    def test_unsafe_body_refused(self) -> None:
        response = self._create(body="Read <script>alert(1)</script> this")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "CONTENT_PAGE_BODY_UNSAFE")
        self.assertIn("body", response.data["error"]["details"])
        response = self._create(body="[x](javascript:alert(1))")
        self.assertEqual(response.data["error"]["code"], "CONTENT_PAGE_BODY_UNSAFE")
        self.assertFalse(Page.objects.exists())

    def test_slug_taken_is_409(self) -> None:
        self._page()
        response = self._create(slug="return-policy")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], "CONTENT_PAGE_SLUG_TAKEN")
        other = self._page(slug="warranty", title="Warranty")
        renamed = self.client_s.patch(
            reverse("v1:content:admin-page-detail", args=[other.id]), {"slug": "return-policy"}, format="json"
        )
        self.assertEqual(renamed.status_code, status.HTTP_409_CONFLICT)

    def test_list_search_and_pagination(self) -> None:
        self._page()
        self._page(slug="warranty", title="Warranty", published=False)
        response = self.client_s.get(reverse(self.url))
        self.assertEqual([row["slug"] for row in response.data["data"]], ["return-policy", "warranty"])
        self.assertEqual(response.data["meta"]["count"], 2)
        self.assertNotIn("body", response.data["data"][0])
        searched = self.client_s.get(reverse(self.url), {"q": "warr"})
        self.assertEqual([row["slug"] for row in searched.data["data"]], ["warranty"])
        too_long = self.client_s.get(reverse(self.url), {"q": "x" * 101})
        self.assertEqual(too_long.data["error"]["code"], "VALIDATION_ERROR")

    def test_last_updated_moves_only_on_title_or_body(self) -> None:
        page = self._page(published=False)
        earlier = timezone.now() - timedelta(days=3)
        Page.objects.filter(pk=page.pk).update(last_updated_at=earlier)
        detail = reverse("v1:content:admin-page-detail", args=[page.id])
        published = self.client_s.patch(
            detail, {"is_published": True, "seo_description": "Our returns"}, format="json"
        )
        self.assertEqual(published.status_code, status.HTTP_200_OK)
        page.refresh_from_db()
        self.assertEqual(page.last_updated_at, earlier)
        edited = self.client_s.patch(detail, {"body": _BODY + "\n\nUpdated."}, format="json")
        self.assertEqual(edited.status_code, status.HTTP_200_OK)
        page.refresh_from_db()
        self.assertGreater(page.last_updated_at, earlier)
        self.assertEqual(AuditEvent.objects.filter(app_label="content", action="page_updated").count(), 2)

    def test_delete_then_not_found(self) -> None:
        page = self._page()
        detail = reverse("v1:content:admin-page-detail", args=[page.id])
        response = self.client_s.delete(detail)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"], {})
        self.assertTrue(AuditEvent.objects.filter(app_label="content", action="page_deleted").exists())
        missing = self.client_s.get(detail)
        self.assertEqual(missing.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(missing.data["error"]["code"], "NOT_FOUND")
        garbage = self.client_s.get(reverse("v1:content:admin-page-detail", args=["not-a-uuid"]))
        self.assertEqual(garbage.status_code, status.HTTP_404_NOT_FOUND)

    def test_auth_and_permission_failures(self) -> None:
        anonymous = APIClient().get(reverse(self.url))
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(anonymous.data["error"]["code"], "AUTHENTICATION_REQUIRED")
        shopper = customer_client(make_customer()).get(reverse(self.url))
        self.assertEqual(shopper.status_code, status.HTTP_401_UNAUTHORIZED)
        plain = make_user("plain-content", AuthorityType.ADMIN)
        type(plain).objects.filter(pk=plain.pk).update(is_staff=False)
        forbidden = APIClient()
        forbidden.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(plain)}")
        refused = forbidden.post(reverse(self.url), {"slug": "x", "title": "X", "body": "x"}, format="json")
        self.assertEqual(refused.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(refused.data["error"]["code"], "PERMISSION_DENIED")
        self.assertFalse(Page.objects.exists())


class PagePublicTests(ContentBase):
    def test_footer_list_shows_published_pages_only(self) -> None:
        self._page()
        self._page(slug="about-warranty", title="Warranty")
        self._page(slug="draft-terms", title="Terms", published=False)
        with self.assertNumQueries(1):
            response = APIClient().get(reverse("v1:content:public-pages"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["data"],
            [{"slug": "return-policy", "title": "Return policy"}, {"slug": "about-warranty", "title": "Warranty"}],
        )
        self.assertEqual(response["Cache-Control"], "public, max-age=60")

    def test_page_read_and_token_ignored(self) -> None:
        self._page()
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer garbage")
        response = client.get(reverse("v1:content:public-page-detail", args=["Return-Policy"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data["data"]
        self.assertEqual(data["body"], _BODY)
        self.assertEqual(
            set(data),
            {"slug", "title", "body", "seo_title", "seo_description", "last_updated_at", "last_updated_at_bs"},
        )
        self.assertEqual(response["Cache-Control"], "public, max-age=60")

    def test_unpublished_or_unknown_is_not_found(self) -> None:
        self._page(published=False)
        for slug in ("return-policy", "no-such-page"):
            with self.subTest(slug=slug):
                response = APIClient().get(reverse("v1:content:public-page-detail", args=[slug]))
                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
                self.assertFalse(response.data["success"])
                self.assertEqual(response.data["error"]["code"], "NOT_FOUND")
                self.assertNotIn("Cache-Control", response)
