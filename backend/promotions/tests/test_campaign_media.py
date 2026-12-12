"""Campaign description and image (owner request 2026-12-12): staff writes,
the admin and public reads, and the image stream."""

from __future__ import annotations

from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from inventory.tests.factories import uploaded_png
from rest_framework import status
from rest_framework.test import APIClient

from promotions.models import Campaign
from promotions.tests.test_views import PromotionsBase


class CampaignMediaTests(PromotionsBase):
    def _create(self, fmt: str = "multipart", **overrides):
        payload = {
            "name": "Weekend deals",
            "code": "weekend-deals",
            "starts_at": "2026-12-11T00:00:00",
            "ends_at": "2026-12-13T23:59:00",
            "description": "  Five laptops and two phones at their lowest price this year.\nUntil Sunday.  ",
            "image": uploaded_png("banner.png"),
        }
        payload.update(overrides)
        return self.client_s.post(reverse("v1:promotions:admin-campaigns"), payload, format=fmt)

    def test_create_with_description_and_image(self) -> None:
        response = self._create()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        data = response.data["data"]
        self.assertEqual(
            data["description"], "Five laptops and two phones at their lowest price this year.\nUntil Sunday."
        )
        self.assertTrue(data["image_url"].startswith(f"/api/v1/promotions/campaigns/{data['id']}/image/?v="))
        campaign = Campaign.objects.get(pk=data["id"])
        # Stored re-encoded under a server-generated name, never the client's.
        self.assertRegex(campaign.image.name, r"^promotions/campaigns/[0-9a-f]{32}\.png$")

    def test_both_fields_are_optional(self) -> None:
        payload = {
            "name": "Plain",
            "code": "plain",
            "starts_at": "2026-12-11T00:00:00",
            "ends_at": "2026-12-12T00:00:00",
        }
        response = self.client_s.post(reverse("v1:promotions:admin-campaigns"), payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["data"]["description"], "")
        self.assertIsNone(response.data["data"]["image_url"])

    def test_validation_failures(self) -> None:
        cases = {
            "image": {"image": SimpleUploadedFile("x.png", b"not an image", content_type="image/png")},
            "description": {"description": "x" * 2001},
        }
        for field, overrides in cases.items():
            with self.subTest(field=field):
                response = self._create(**overrides)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.data)
                self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
                self.assertIn(field, response.data["error"]["details"])

    def test_replace_clear_and_delete_remove_the_files(self) -> None:
        data = self._create().data["data"]
        campaign = Campaign.objects.get(pk=data["id"])
        first = campaign.image.name
        detail = reverse("v1:promotions:admin-campaign-detail", args=[data["id"]])

        with self.captureOnCommitCallbacks(execute=True):
            replaced = self.client_s.patch(detail, {"image": uploaded_png("next.png")}, format="multipart")
        self.assertEqual(replaced.status_code, status.HTTP_200_OK, replaced.data)
        self.assertNotEqual(replaced.data["data"]["image_url"], data["image_url"])  # versioned URL moves
        campaign.refresh_from_db()
        second = campaign.image.name
        self.assertNotEqual(second, first)
        self.assertFalse(campaign.image.storage.exists(first))

        with self.captureOnCommitCallbacks(execute=True):
            cleared = self.client_s.patch(detail, {"image": None, "description": ""}, format="json")
        self.assertIsNone(cleared.data["data"]["image_url"])
        self.assertEqual(cleared.data["data"]["description"], "")
        self.assertFalse(campaign.image.storage.exists(second))

        with self.captureOnCommitCallbacks(execute=True):
            self.client_s.patch(detail, {"image": uploaded_png("third.png")}, format="multipart")
        campaign.refresh_from_db()
        third = campaign.image.name
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client_s.delete(detail).status_code, status.HTTP_200_OK)
        self.assertFalse(campaign.image.storage.exists(third))

    def test_public_list_carries_description_and_image(self) -> None:
        campaign = self._campaign()
        campaign.description = "Lowest prices this year."
        campaign.image = uploaded_png("live.png")
        campaign.save()
        self._item(campaign)
        rows = APIClient().get(reverse("v1:promotions:public-campaigns")).data["data"]
        self.assertEqual(rows[0]["description"], "Lowest prices this year.")
        self.assertTrue(rows[0]["image_url"].startswith(f"/api/v1/promotions/campaigns/{campaign.id}/image/"))


class CampaignImageStreamTests(PromotionsBase):
    def _with_image(self, **kwargs) -> Campaign:
        campaign = self._campaign(**kwargs)
        campaign.image = uploaded_png("banner.png")
        campaign.save()
        return campaign

    def _url(self, campaign: Campaign) -> str:
        return reverse("v1:promotions:campaign-image", args=[campaign.id])

    def test_public_while_live(self) -> None:
        campaign = self._with_image()
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")  # ignored, never refused
        response = client.get(self._url(campaign))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(b"".join(response.streaming_content)[:4], b"\x89PNG")
        self.assertEqual(response["Cache-Control"], "public, max-age=86400")

    def test_not_live_is_hidden_from_the_public_and_previewable_by_staff(self) -> None:
        for label, kwargs in (
            ("draft", {"code": "DRAFT-1", "published": False}),
            (
                "scheduled",
                {"code": "LATER-1", "start": self.now + timedelta(days=1), "end": self.now + timedelta(days=2)},
            ),
            (
                "ended",
                {"code": "ENDED-1", "start": self.now - timedelta(days=2), "end": self.now - timedelta(hours=1)},
            ),
        ):
            with self.subTest(state=label):
                campaign = self._with_image(**kwargs)
                self.assertEqual(APIClient().get(self._url(campaign)).status_code, status.HTTP_404_NOT_FOUND)
                preview = self.client_s.get(self._url(campaign))
                self.assertEqual(preview.status_code, status.HTTP_200_OK)
                self.assertEqual(preview["Cache-Control"], "private, no-store")

    def test_not_found(self) -> None:
        no_image = self._campaign(code="NO-IMAGE")
        for pk in ("nope", "00000000-0000-0000-0000-000000000000", str(no_image.id)):
            with self.subTest(pk=pk):
                response = self.client_s.get(reverse("v1:promotions:campaign-image", args=[pk]))
                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
