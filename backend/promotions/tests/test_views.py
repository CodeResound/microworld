"""Promotions endpoints (ROADMAP.md §20 Phase 1): staff campaign management and
the public live-campaign reads, through HTTP."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from audit.models import AuditEvent
from customers.tests.factories import customer_client, make_customer
from django.urls import reverse
from django.utils import timezone
from inventory.constants import ProductStatus
from inventory.models import Product
from inventory.tests.factories import make_product, make_taxonomy, make_user, token_for
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from promotions.models import Campaign, CampaignItem


class PromotionsBase(APITestCase):
    def setUp(self) -> None:
        self.staff = make_user("promo-admin")
        self.client_s = APIClient()
        self.client_s.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.staff)}")
        self.taxonomy = make_taxonomy()
        self.product, self.variant = make_product(self.taxonomy, self.staff, price="250000.00")
        self.mouse_product, self.mouse = make_product(
            self.taxonomy, self.staff, name="G305", slug="g305", sku="G305", price="1000.00"
        )
        self.now = timezone.now()

    def _campaign(self, *, code: str = "WEEKEND-DEALS", published: bool = True, start=None, end=None) -> Campaign:
        start = start or self.now - timedelta(hours=1)
        end = end or self.now + timedelta(days=2)
        return Campaign.objects.create(
            name="Weekend deals",
            code=code,
            headline="Five deals, live until Sunday",
            starts_at=start,
            ends_at=end,
            is_published=published,
            first_published_at=self.now if published else None,
        )

    def _item(self, campaign: Campaign, variant=None, price: str = "229000.00") -> CampaignItem:
        return CampaignItem.objects.create(
            campaign=campaign, variant=variant or self.variant, deal_price=Decimal(price)
        )


class CampaignAdminTests(PromotionsBase):
    def _create(self, **overrides):
        payload = {
            "name": "Weekend deals",
            "code": "weekend-deals",
            "headline": "Five deals, live until Sunday",
            "starts_at": "2026-12-11T00:00:00",
            "ends_at": "2026-12-13T23:59:00",
        }
        payload.update(overrides)
        return self.client_s.post(reverse("v1:promotions:admin-campaigns"), payload, format="json")

    def test_create_reads_naive_times_as_nepal_time(self) -> None:
        response = self._create()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertTrue(response.data["success"])
        data = response.data["data"]
        self.assertEqual(data["code"], "WEEKEND-DEALS")
        # 00:00 NPT is 18:15 UTC the day before.
        self.assertEqual(data["starts_at"], "2026-12-10T18:15:00Z")
        self.assertEqual(data["ends_at_bs"]["display"].split()[0], "2083")
        self.assertEqual(data["state"], "draft")
        self.assertEqual(data["item_count"], 0)
        self.assertIsNone(data["first_published_at"])
        self.assertTrue(AuditEvent.objects.filter(app_label="promotions", action="campaign_created").exists())

    def test_create_validation(self) -> None:
        for overrides, field in (
            ({"code": "a b"}, "code"),
            ({"code": "X"}, "code"),
            ({"name": "  "}, "name"),
            ({"starts_at": "not a date"}, "starts_at"),
        ):
            with self.subTest(field=field):
                response = self._create(**overrides)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertFalse(response.data["success"])
                self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
                self.assertIn(field, response.data["error"]["details"])

    def test_window_rules(self) -> None:
        backwards = self._create(starts_at="2026-12-13T00:00:00", ends_at="2026-12-11T00:00:00")
        self.assertEqual(backwards.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(backwards.data["error"]["code"], "PROMOTIONS_CAMPAIGN_WINDOW_INVALID")
        too_long = self._create(starts_at="2026-01-01T00:00:00", ends_at="2026-06-01T00:00:00")
        self.assertEqual(too_long.data["error"]["code"], "PROMOTIONS_CAMPAIGN_WINDOW_INVALID")

    def test_code_taken(self) -> None:
        self._campaign()
        response = self._create()
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], "PROMOTIONS_CAMPAIGN_CODE_TAKEN")

    def test_list_filters_by_state(self) -> None:
        self._campaign(code="LIVE-ONE")
        self._campaign(code="DRAFT-ONE", published=False)
        self._campaign(code="ENDED-ONE", start=self.now - timedelta(days=3), end=self.now - timedelta(days=1))
        self._campaign(code="SOON-ONE", start=self.now + timedelta(days=1), end=self.now + timedelta(days=2))
        url = reverse("v1:promotions:admin-campaigns")
        response = self.client_s.get(url)
        self.assertEqual(response.data["meta"]["count"], 4)
        for state, code in (
            ("live", "LIVE-ONE"),
            ("draft", "DRAFT-ONE"),
            ("ended", "ENDED-ONE"),
            ("scheduled", "SOON-ONE"),
        ):
            with self.subTest(state=state):
                rows = self.client_s.get(url, {"state": state}).data["data"]
                self.assertEqual([row["code"] for row in rows], [code])
                self.assertEqual(rows[0]["state"], state)
        self.assertEqual(self.client_s.get(url, {"state": "nope"}).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual([r["code"] for r in self.client_s.get(url, {"q": "soon"}).data["data"]], ["SOON-ONE"])

    def test_publish_sets_first_published_and_freezes_code(self) -> None:
        campaign = self._campaign(published=False)
        url = reverse("v1:promotions:admin-campaign-detail", args=[campaign.id])
        response = self.client_s.patch(url, {"is_published": True}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["state"], "live")
        self.assertIsNotNone(response.data["data"]["first_published_at"])
        self.client_s.patch(url, {"is_published": False}, format="json")
        locked = self.client_s.patch(url, {"code": "OTHER-CODE"}, format="json")
        self.assertEqual(locked.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(locked.data["error"]["code"], "PROMOTIONS_CAMPAIGN_CODE_LOCKED")

    def test_draft_code_can_change(self) -> None:
        campaign = self._campaign(published=False)
        response = self.client_s.patch(
            reverse("v1:promotions:admin-campaign-detail", args=[campaign.id]), {"code": "new-code"}, format="json"
        )
        self.assertEqual(response.data["data"]["code"], "NEW-CODE")

    def test_publishing_refuses_an_overlap(self) -> None:
        live = self._campaign(code="LIVE-ONE")
        self._item(live)
        draft = self._campaign(code="DRAFT-ONE", published=False)
        self._item(draft, price="200000.00")
        response = self.client_s.patch(
            reverse("v1:promotions:admin-campaign-detail", args=[draft.id]), {"is_published": True}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], "PROMOTIONS_CAMPAIGN_OVERLAP")
        self.assertEqual(response.data["error"]["details"]["overlaps"], ["ZEP-G14-16 is in LIVE-ONE"])
        draft.refresh_from_db()
        self.assertFalse(draft.is_published)
        # Moved past the live one, it publishes.
        response = self.client_s.patch(
            reverse("v1:promotions:admin-campaign-detail", args=[draft.id]),
            {
                "is_published": True,
                "starts_at": (live.ends_at).isoformat(),
                "ends_at": (live.ends_at + timedelta(days=1)).isoformat(),
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_delete_only_a_never_published_campaign(self) -> None:
        draft = self._campaign(code="DRAFT-ONE", published=False)
        self._item(draft)
        response = self.client_s.delete(reverse("v1:promotions:admin-campaign-detail", args=[draft.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(Campaign.objects.filter(pk=draft.pk).exists())
        self.assertFalse(CampaignItem.objects.filter(campaign_id=draft.pk).exists())
        published = self._campaign()
        response = self.client_s.delete(reverse("v1:promotions:admin-campaign-detail", args=[published.id]))
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], "PROMOTIONS_CAMPAIGN_DELETE_BLOCKED")

    def test_not_found(self) -> None:
        for pk in ("not-a-uuid", "6f1d1c9e-0000-4000-8000-000000000000"):
            response = self.client_s.get(reverse("v1:promotions:admin-campaign-detail", args=[pk]))
            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
            self.assertEqual(response.data["error"]["code"], "NOT_FOUND")

    def test_auth_and_permission(self) -> None:
        url = reverse("v1:promotions:admin-campaigns")
        anonymous = APIClient().get(url)
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(anonymous.data["error"]["code"], "AUTHENTICATION_REQUIRED")
        shopper = customer_client(make_customer()).post(url, {}, format="json")
        self.assertEqual(shopper.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(shopper.data["success"])


class CampaignItemAdminTests(PromotionsBase):
    def setUp(self) -> None:
        super().setUp()
        self.campaign = self._campaign(published=False)
        self.url = reverse("v1:promotions:admin-campaign-items", args=[self.campaign.id])

    def test_add_list_update_remove(self) -> None:
        response = self.client_s.post(
            self.url, {"variant": str(self.variant.id), "deal_price": "229000.00"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        item = response.data["data"]
        self.assertEqual(item["sku"], "ZEP-G14-16")
        self.assertEqual(item["regular_price"], "250000.00")
        self.assertEqual(item["deal_price"], "229000.00")
        rows = self.client_s.get(self.url)
        self.assertEqual(rows.data["meta"]["count"], 1)
        detail = reverse("v1:promotions:admin-campaign-item-detail", args=[self.campaign.id, item["id"]])
        updated = self.client_s.patch(detail, {"deal_price": "225000.00"}, format="json")
        self.assertEqual(updated.data["data"]["deal_price"], "225000.00")
        self.assertEqual(self.client_s.delete(detail).status_code, status.HTTP_200_OK)
        self.assertEqual(self.client_s.get(self.url).data["meta"]["count"], 0)
        actions = set(AuditEvent.objects.filter(app_label="promotions").values_list("action", flat=True))
        self.assertTrue({"campaign_item_added", "campaign_item_updated", "campaign_item_removed"} <= actions)

    def test_deal_price_must_be_below_regular(self) -> None:
        for price in ("250000.00", "260000.00", "0.00"):
            with self.subTest(price=price):
                response = self.client_s.post(
                    self.url, {"variant": str(self.variant.id), "deal_price": price}, format="json"
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(response.data["error"]["code"], "PROMOTIONS_ITEM_PRICE_INVALID")

    def test_duplicate_and_unknown_variant(self) -> None:
        self._item(self.campaign)
        dup = self.client_s.post(self.url, {"variant": str(self.variant.id), "deal_price": "1.00"}, format="json")
        self.assertEqual(dup.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(dup.data["error"]["code"], "PROMOTIONS_ITEM_DUPLICATE")
        unknown = self.client_s.post(
            self.url, {"variant": "6f1d1c9e-0000-4000-8000-000000000000", "deal_price": "1.00"}, format="json"
        )
        self.assertEqual(unknown.data["error"]["code"], "PROMOTIONS_ITEM_VARIANT_INVALID")
        bad = self.client_s.post(self.url, {"variant": "x", "deal_price": "abc"}, format="json")
        self.assertEqual(bad.data["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(set(bad.data["error"]["details"]), {"variant", "deal_price"})

    def test_adding_to_a_published_campaign_refuses_an_overlap(self) -> None:
        other = self._campaign(code="OTHER")
        self._item(other)
        self.campaign.is_published = True
        self.campaign.save()
        response = self.client_s.post(self.url, {"variant": str(self.variant.id), "deal_price": "1.00"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], "PROMOTIONS_CAMPAIGN_OVERLAP")

    def test_item_of_another_campaign_is_not_found(self) -> None:
        other = self._campaign(code="OTHER")
        item = self._item(other)
        response = self.client_s.patch(
            reverse("v1:promotions:admin-campaign-item-detail", args=[self.campaign.id, item.id]),
            {"deal_price": "1.00"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class PublicCampaignTests(PromotionsBase):
    def test_live_campaigns_only_with_visible_products(self) -> None:
        live = self._campaign(code="LIVE-ONE")
        self._item(live)
        self._item(live, self.mouse, price="900.00")
        empty = self._campaign(code="EMPTY-ONE")
        self._item(self._campaign(code="DRAFT-ONE", published=False))
        self._campaign(code="SOON-ONE", start=self.now + timedelta(days=1))
        self.assertTrue(empty)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer not-a-real-token")  # ignored, never refused
        response = client.get(reverse("v1:promotions:public-campaigns"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response["Cache-Control"], "public, max-age=60")
        rows = response.data["data"]
        self.assertEqual([row["code"] for row in rows], ["LIVE-ONE"])
        self.assertEqual(rows[0]["product_count"], 2)
        self.assertEqual(
            set(rows[0]),
            {
                "name",
                "code",
                "headline",
                "description",
                "image_url",
                "starts_at",
                "ends_at",
                "ends_at_bs",
                "product_count",
            },
        )

    def test_campaign_products_are_cards_with_the_deal(self) -> None:
        live = self._campaign(code="LIVE-ONE")
        self._item(live)
        self._item(live, self.mouse, price="900.00")
        Product.objects.filter(pk=self.mouse_product.pk).update(status=ProductStatus.ARCHIVED)
        response = APIClient().get(reverse("v1:promotions:public-campaign-products", args=["live-one"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["meta"]["count"], 1)
        card = response.data["data"][0]
        self.assertEqual(card["slug"], self.product.slug)
        self.assertEqual(card["deal"]["price"], "229000.00")
        self.assertEqual(card["deal"]["code"], "LIVE-ONE")

    def test_campaign_products_404_unless_live(self) -> None:
        self._campaign(code="DRAFT-ONE", published=False)
        for code in ("DRAFT-ONE", "NOPE"):
            response = APIClient().get(reverse("v1:promotions:public-campaign-products", args=[code]))
            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
            self.assertFalse(response.data["success"])
            self.assertEqual(response.data["error"]["code"], "NOT_FOUND")
