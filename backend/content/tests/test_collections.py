"""Collections (ROADMAP.md §20 Phase 4, storefront request CON-1): staff
collection and item management, the public cards and page header, the image
stream, and the inventory listing scoped to a collection (``?collection=``)."""

from __future__ import annotations

from datetime import timedelta

from audit.models import AuditEvent
from authenticate.constants import AuthorityType
from customers.tests.factories import customer_client, make_customer
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from inventory import services as inventory_services
from inventory.models import Product
from inventory.tests.factories import make_product, make_taxonomy, make_user, png_bytes, token_for, uploaded_png
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from content import services
from content.constants import COLLECTION_ITEMS_MAX
from content.models import Collection, CollectionItem

LISTING = "v1:inventory:public-product-list"


class CollectionBase(APITestCase):
    def setUp(self) -> None:
        self.staff = make_user("collection-admin")
        self.client_s = APIClient()
        self.client_s.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(self.staff)}")
        self.taxonomy = make_taxonomy()
        self.alpha, _ = make_product(self.taxonomy, self.staff, name="Alpha", slug="alpha", sku="ALPHA-1")
        self.beta, _ = make_product(self.taxonomy, self.staff, name="Beta", slug="beta", sku="BETA-1")
        self.gamma, _ = make_product(self.taxonomy, self.staff, name="Gamma", slug="gamma", sku="GAMMA-1")
        self.draft, _ = make_product(
            self.taxonomy, self.staff, name="Draft", slug="draft", sku="DRAFT-1", publish=False
        )

    def _collection(self, *, slug: str = "gaming-rigs", published: bool = True, **extra) -> Collection:
        values = {
            "slug": slug,
            "label": "Gaming",
            "card_title": "Gaming Rigs",
            "page_title": "Gaming rigs for every budget",
            "is_published": published,
        }
        values.update(extra)
        return services.create_collection(actor=self.staff, **values)

    def _add(self, collection: Collection, *products: Product) -> list[CollectionItem]:
        return [
            services.add_collection_item(actor=self.staff, collection=collection, product_id=product.pk)
            for product in products
        ]


class CollectionAdminTests(CollectionBase):
    url = "v1:content:admin-collections"

    def _create(self, **overrides):
        payload = {
            "slug": "Gaming-Rigs",
            "label": " Gaming ",
            "card_title": "Gaming Rigs",
            "page_title": "Gaming rigs for every budget",
            "tagline": "Frames, not excuses.",
            "text_color": "#ffffff",
            "action_color": "#FF5500",
            "shows_from": "2026-12-10T09:00:00",
        }
        payload.update(overrides)
        return self.client_s.post(reverse(self.url), payload, format="json")

    def test_create_success_envelope_and_audit(self) -> None:
        response = self._create()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["success"])
        data = response.data["data"]
        self.assertEqual(data["slug"], "gaming-rigs")
        self.assertEqual(data["label"], "Gaming")
        self.assertEqual(data["text_color"], "#FFFFFF")
        # A datetime without an offset is Nepal time: 09:00 NPT is 03:15 UTC.
        self.assertTrue(data["shows_from"].startswith("2026-12-10T03:15:00"))
        self.assertIsNotNone(data["shows_from_bs"]["display"])
        self.assertIsNone(data["shows_until_bs"])
        self.assertFalse(data["is_published"])
        self.assertFalse(data["is_live"])
        self.assertEqual((data["item_count"], data["visible_item_count"]), (0, 0))
        self.assertIsNone(data["header_image_url"])
        self.assertTrue(AuditEvent.objects.filter(app_label="content", action="collection_created").exists())

    def test_validation_failures(self) -> None:
        for overrides in (
            {"slug": "gaming rigs"},
            {"label": "  "},
            {"label": "x" * 41},
            {"text_color": "white"},
            {"action_color": "#FFF"},
            {"description": "x" * 2001},
            {"shows_from": "not a date"},
        ):
            with self.subTest(overrides=overrides):
                response = self._create(**overrides)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertFalse(response.data["success"])
                self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
        self.assertFalse(Collection.objects.exists())

    def test_window_must_end_after_start(self) -> None:
        response = self._create(shows_until="2026-12-10T08:00:00")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], "CONTENT_COLLECTION_WINDOW_INVALID")
        created = self._create()
        detail = reverse("v1:content:admin-collection-detail", args=[created.data["data"]["id"]])
        moved = self.client_s.patch(detail, {"shows_until": "2026-12-09T00:00:00"}, format="json")
        self.assertEqual(moved.data["error"]["code"], "CONTENT_COLLECTION_WINDOW_INVALID")

    def test_slug_taken_is_409(self) -> None:
        self._collection()
        response = self._create(slug="gaming-rigs")
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.data["error"]["code"], "CONTENT_COLLECTION_SLUG_TAKEN")
        other = self._collection(slug="work-from-home")
        renamed = self.client_s.patch(
            reverse("v1:content:admin-collection-detail", args=[other.id]), {"slug": "gaming-rigs"}, format="json"
        )
        self.assertEqual(renamed.status_code, status.HTTP_409_CONFLICT)

    def test_images_upload_validate_replace_and_clear(self) -> None:
        bad = self.client_s.post(
            reverse(self.url),
            {
                "slug": "x",
                "label": "X",
                "card_title": "X",
                "page_title": "X",
                "card_image": SimpleUploadedFile("x.png", b"not an image", content_type="image/png"),
            },
            format="multipart",
        )
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("card_image", bad.data["error"]["details"])
        two_files = self.client_s.post(
            reverse(self.url),
            {
                "slug": "gaming-rigs",
                "label": "Gaming",
                "card_title": "Gaming Rigs",
                "page_title": "Gaming rigs",
                "header_image": uploaded_png("header.png"),
                "card_image": uploaded_png("card.png"),
            },
            format="multipart",
        )
        # One file per request (DATA_UPLOAD_MAX_NUMBER_FILES): a clean 400, never a 500.
        self.assertEqual(two_files.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(two_files.data["error"]["code"], "BAD_REQUEST")
        response = self.client_s.post(
            reverse(self.url),
            {
                "slug": "gaming-rigs",
                "label": "Gaming",
                "card_title": "Gaming Rigs",
                "page_title": "Gaming rigs",
                "header_image": uploaded_png("header.png"),
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created = Collection.objects.get(pk=response.data["data"]["id"])
        # Re-encoded under a server-generated name, never the client's file name.
        self.assertNotIn("header", created.header_image.name.rsplit("/", 1)[-1])
        self.assertTrue(created.header_image.name.endswith(".png"))
        detail = reverse("v1:content:admin-collection-detail", args=[created.id])
        response = self.client_s.patch(detail, {"card_image": uploaded_png("card.png")}, format="multipart")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data["data"]
        self.assertIn("/images/header/?v=", data["header_image_url"])
        self.assertIn("/images/card/?v=", data["card_image_url"])
        collection = Collection.objects.get(pk=data["id"])
        old_name = collection.header_image.name
        storage = collection.header_image.storage
        with self.captureOnCommitCallbacks(execute=True):
            replaced = self.client_s.patch(detail, {"header_image": uploaded_png("header2.png")}, format="multipart")
        self.assertEqual(replaced.status_code, status.HTTP_200_OK)
        self.assertNotEqual(replaced.data["data"]["header_image_url"], data["header_image_url"])
        self.assertFalse(storage.exists(old_name))
        card_name = collection.card_image.name
        with self.captureOnCommitCallbacks(execute=True):
            cleared = self.client_s.patch(detail, {"card_image": None}, format="json")
        self.assertIsNone(cleared.data["data"]["card_image_url"])
        self.assertFalse(storage.exists(card_name))
        header_name = Collection.objects.get(pk=collection.pk).header_image.name
        with self.captureOnCommitCallbacks(execute=True):
            emptied = self.client_s.patch(detail, {"header_image": ""}, format="multipart")
        self.assertEqual(emptied.status_code, status.HTTP_200_OK)
        self.assertIsNone(emptied.data["data"]["header_image_url"])
        self.assertFalse(storage.exists(header_name))

    def test_list_search_order_and_counts(self) -> None:
        second = self._collection(slug="work-from-home", card_title="Work From Home", position=2)
        first = self._collection(position=1)
        self._add(first, self.alpha, self.draft)
        response = self.client_s.get(reverse(self.url))
        self.assertEqual([row["slug"] for row in response.data["data"]], ["gaming-rigs", "work-from-home"])
        self.assertEqual(response.data["meta"]["count"], 2)
        row = response.data["data"][0]
        self.assertEqual((row["item_count"], row["visible_item_count"]), (2, 1))
        self.assertTrue(row["is_live"])
        searched = self.client_s.get(reverse(self.url), {"q": "home"})
        self.assertEqual([row["slug"] for row in searched.data["data"]], [second.slug])
        too_long = self.client_s.get(reverse(self.url), {"q": "x" * 101})
        self.assertEqual(too_long.data["error"]["code"], "VALIDATION_ERROR")

    def test_delete_removes_items_not_products(self) -> None:
        collection = self._collection()
        self._add(collection, self.alpha)
        detail = reverse("v1:content:admin-collection-detail", args=[collection.id])
        response = self.client_s.delete(detail)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"], {})
        self.assertFalse(CollectionItem.objects.exists())
        self.assertTrue(Product.objects.filter(pk=self.alpha.pk).exists())
        self.assertTrue(AuditEvent.objects.filter(app_label="content", action="collection_deleted").exists())
        missing = self.client_s.get(detail)
        self.assertEqual(missing.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(missing.data["error"]["code"], "NOT_FOUND")
        garbage = self.client_s.get(reverse("v1:content:admin-collection-detail", args=["nope"]))
        self.assertEqual(garbage.status_code, status.HTTP_404_NOT_FOUND)

    def test_auth_and_permission_failures(self) -> None:
        anonymous = APIClient().get(reverse(self.url))
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(anonymous.data["error"]["code"], "AUTHENTICATION_REQUIRED")
        shopper = customer_client(make_customer()).get(reverse(self.url))
        self.assertEqual(shopper.status_code, status.HTTP_401_UNAUTHORIZED)
        plain = make_user("plain-collections", AuthorityType.ADMIN)
        type(plain).objects.filter(pk=plain.pk).update(is_staff=False)
        forbidden = APIClient()
        forbidden.credentials(HTTP_AUTHORIZATION=f"Bearer {token_for(plain)}")
        refused = forbidden.post(
            reverse(self.url), {"slug": "x", "label": "X", "card_title": "X", "page_title": "X"}, format="json"
        )
        self.assertEqual(refused.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(refused.data["error"]["code"], "PERMISSION_DENIED")
        collection = self._collection()
        items = forbidden.get(reverse("v1:content:admin-collection-items", args=[collection.id]))
        self.assertEqual(items.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Collection.objects.count(), 1)


class CollectionItemTests(CollectionBase):
    def setUp(self) -> None:
        super().setUp()
        self.collection = self._collection()
        self.items_url = reverse("v1:content:admin-collection-items", args=[self.collection.id])

    def test_add_appends_and_lists_in_order(self) -> None:
        for product in (self.beta, self.draft, self.alpha):
            response = self.client_s.post(self.items_url, {"product": str(product.id)}, format="json")
            self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["data"]["product"]["slug"], "alpha")
        self.assertEqual(response.data["data"]["position"], 2)
        listed = self.client_s.get(self.items_url)
        rows = listed.data["data"]
        self.assertEqual([row["product"]["slug"] for row in rows], ["beta", "draft", "alpha"])
        self.assertEqual([row["is_visible"] for row in rows], [True, False, True])
        self.assertEqual(rows[1]["product"]["status"], "draft")
        self.assertTrue(AuditEvent.objects.filter(app_label="content", action="collection_item_added").exists())

    def test_add_refusals(self) -> None:
        self._add(self.collection, self.alpha)
        duplicate = self.client_s.post(self.items_url, {"product": str(self.alpha.id)}, format="json")
        self.assertEqual(duplicate.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(duplicate.data["error"]["code"], "CONTENT_COLLECTION_ITEM_DUPLICATE")
        unknown = self.client_s.post(
            self.items_url, {"product": "00000000-0000-4000-8000-000000000000"}, format="json"
        )
        self.assertEqual(unknown.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(unknown.data["error"]["code"], "CONTENT_COLLECTION_ITEM_PRODUCT_INVALID")
        malformed = self.client_s.post(self.items_url, {"product": "alpha"}, format="json")
        self.assertEqual(malformed.data["error"]["code"], "VALIDATION_ERROR")
        missing = self.client_s.post(
            reverse("v1:content:admin-collection-items", args=["00000000-0000-4000-8000-000000000000"]),
            {"product": str(self.beta.id)},
            format="json",
        )
        self.assertEqual(missing.status_code, status.HTTP_404_NOT_FOUND)

    def test_item_cap(self) -> None:
        CollectionItem.objects.bulk_create(
            [CollectionItem(collection=self.collection, product=self.alpha, position=0)]
            + [
                CollectionItem(
                    collection=self.collection,
                    product=make_product(
                        self.taxonomy, self.staff, name=f"P{index}", slug=f"p-{index}", sku=f"P-{index}", stock=0
                    )[0],
                    position=index + 1,
                )
                for index in range(COLLECTION_ITEMS_MAX - 1)
            ]
        )
        full = self.client_s.post(self.items_url, {"product": str(self.beta.id)}, format="json")
        self.assertEqual(full.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(full.data["error"]["code"], "CONTENT_COLLECTION_ITEMS_FULL")

    def test_reorder_and_remove(self) -> None:
        first, second, third = self._add(self.collection, self.alpha, self.beta, self.gamma)
        order_url = reverse("v1:content:admin-collection-items-order", args=[self.collection.id])
        response = self.client_s.put(
            order_url, {"items": [str(third.id), str(first.id), str(second.id)]}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([row["product"]["slug"] for row in response.data["data"]], ["gamma", "alpha", "beta"])
        self.assertEqual([row["position"] for row in response.data["data"]], [0, 1, 2])
        for bad in (
            [str(third.id), str(first.id)],
            [str(third.id), str(first.id), str(first.id)],
            [str(third.id), str(first.id), "00000000-0000-4000-8000-000000000000"],
        ):
            with self.subTest(items=bad):
                refused = self.client_s.put(order_url, {"items": bad}, format="json")
                self.assertEqual(refused.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(refused.data["error"]["code"], "CONTENT_COLLECTION_ORDER_INVALID")
        malformed = self.client_s.put(order_url, {"items": "x"}, format="json")
        self.assertEqual(malformed.data["error"]["code"], "VALIDATION_ERROR")
        remove = reverse("v1:content:admin-collection-item-detail", args=[self.collection.id, first.id])
        removed = self.client_s.delete(remove)
        self.assertEqual(removed.status_code, status.HTTP_200_OK)
        self.assertEqual(removed.data["data"], {})
        again = self.client_s.delete(remove)
        self.assertEqual(again.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(again.data["error"]["code"], "NOT_FOUND")
        self.assertEqual(
            list(CollectionItem.objects.order_by("position").values_list("product__slug", flat=True)),
            ["gamma", "beta"],
        )


class CollectionPublicTests(CollectionBase):
    def test_cards_show_live_collections_with_visible_products(self) -> None:
        now = timezone.now()
        live = self._collection(position=2, text_color="#FFFFFF")
        self._add(live, self.alpha, self.draft)
        early = self._collection(slug="early", card_title="Early", position=1)
        self._add(early, self.beta)
        self._add(self._collection(slug="empty", card_title="Empty"), self.draft)  # nothing visible
        self._add(self._collection(slug="hidden", card_title="Hidden", published=False), self.alpha)
        self._add(self._collection(slug="later", card_title="Later", shows_from=now + timedelta(days=1)), self.alpha)
        self._add(self._collection(slug="over", card_title="Over", shows_until=now - timedelta(seconds=1)), self.alpha)
        with self.assertNumQueries(1):
            response = APIClient().get(reverse("v1:content:public-collections"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        rows = response.data["data"]
        self.assertEqual([row["slug"] for row in rows], ["early", "gaming-rigs"])
        self.assertEqual(rows[1]["product_count"], 1)
        self.assertEqual(
            set(rows[1]),
            {
                "slug",
                "label",
                "card_title",
                "tagline",
                "card_image_url",
                "text_color",
                "action_color",
                "product_count",
            },
        )
        self.assertEqual(response["Cache-Control"], "public, max-age=60")

    def test_page_header_read_and_not_found(self) -> None:
        collection = self._collection(description="Builds that hold 144 fps.")
        self._add(collection, self.alpha)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer garbage")
        response = client.get(reverse("v1:content:public-collection-detail", args=["Gaming-Rigs"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["description"], "Builds that hold 144 fps.")
        self.assertEqual(response.data["data"]["product_count"], 1)
        self._collection(slug="hidden", published=False)
        for slug in ("hidden", "no-such-collection"):
            with self.subTest(slug=slug):
                missing = APIClient().get(reverse("v1:content:public-collection-detail", args=[slug]))
                self.assertEqual(missing.status_code, status.HTTP_404_NOT_FOUND)
                self.assertEqual(missing.data["error"]["code"], "NOT_FOUND")

    def test_image_stream_public_while_live_staff_preview_otherwise(self) -> None:
        collection = self._collection(header_image=uploaded_png("h.png"))
        url = reverse("v1:content:collection-image", args=[collection.id, "header"])
        public = APIClient().get(url)
        self.assertEqual(public.status_code, status.HTTP_200_OK)
        self.assertEqual(b"".join(public.streaming_content), png_bytes())
        self.assertEqual(public["Cache-Control"], "public, max-age=86400")
        Collection.objects.filter(pk=collection.pk).update(is_published=False)
        hidden = APIClient().get(url)
        self.assertEqual(hidden.status_code, status.HTTP_404_NOT_FOUND)
        preview = self.client_s.get(url)
        self.assertEqual(preview.status_code, status.HTTP_200_OK)
        self.assertEqual(preview["Cache-Control"], "private, no-store")
        for kind in ("card", "footer"):
            with self.subTest(kind=kind):
                absent = self.client_s.get(reverse("v1:content:collection-image", args=[collection.id, kind]))
                self.assertEqual(absent.status_code, status.HTTP_404_NOT_FOUND)

    def test_image_stream_reads_the_collection_and_its_gate_in_one_query(self) -> None:
        collection = self._collection(header_image=uploaded_png("h.png"))
        url = reverse("v1:content:collection-image", args=[collection.id, "header"])
        with CaptureQueriesContext(connection) as captured:
            response = APIClient().get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(captured), 1, [query["sql"] for query in captured])

    def test_image_stream_follows_the_collections_window(self) -> None:
        collection = self._collection(header_image=uploaded_png("h.png"))
        url = reverse("v1:content:collection-image", args=[collection.id, "header"])
        now = timezone.now()
        for window, expected in (
            ({"shows_from": now + timedelta(hours=1), "shows_until": None}, status.HTTP_404_NOT_FOUND),
            ({"shows_from": None, "shows_until": now - timedelta(hours=1)}, status.HTTP_404_NOT_FOUND),
            ({"shows_from": now - timedelta(hours=1), "shows_until": now + timedelta(hours=1)}, status.HTTP_200_OK),
        ):
            with self.subTest(window=window):
                Collection.objects.filter(pk=collection.pk).update(**window)
                self.assertEqual(APIClient().get(url).status_code, expected)


class CollectionListingTests(CollectionBase):
    """The collection grid is inventory's own listing with ?collection=<slug>."""

    def setUp(self) -> None:
        super().setUp()
        self.collection = self._collection()
        self._add(self.collection, self.gamma, self.draft, self.alpha)

    def _slugs(self, response) -> list[str]:
        return [row["slug"] for row in response.data["data"]]

    def test_curated_order_is_the_default_and_drafts_are_left_out(self) -> None:
        response = APIClient().get(reverse(LISTING), {"collection": "gaming-rigs"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self._slugs(response), ["gamma", "alpha"])
        self.assertEqual(response.data["meta"]["count"], 2)
        explicit = APIClient().get(reverse(LISTING), {"collection": "gaming-rigs", "ordering": "curated"})
        self.assertEqual(self._slugs(explicit), ["gamma", "alpha"])
        by_name = APIClient().get(reverse(LISTING), {"collection": "gaming-rigs", "ordering": "name"})
        self.assertEqual(self._slugs(by_name), ["alpha", "gamma"])

    def test_draft_returns_when_published(self) -> None:
        inventory_services.publish_product(actor=self.staff, product=self.draft)
        response = APIClient().get(reverse(LISTING), {"collection": "gaming-rigs"})
        self.assertEqual(self._slugs(response), ["gamma", "draft", "alpha"])

    def test_filters_and_facets_apply_within_the_collection(self) -> None:
        response = APIClient().get(
            reverse(LISTING), {"collection": "gaming-rigs", "q": "alp", "include_facets": "true"}
        )
        self.assertEqual(self._slugs(response), ["alpha"])
        brands = response.data["meta"]["facets"]["brands"]
        self.assertEqual(brands[0]["product_count"], 1)

    def test_unknown_or_not_live_collection_and_curated_without_one(self) -> None:
        Collection.objects.filter(pk=self.collection.pk).update(shows_until=timezone.now() - timedelta(minutes=1))
        for params in ({"collection": "gaming-rigs"}, {"collection": "no-such"}):
            with self.subTest(params=params):
                response = APIClient().get(reverse(LISTING), params)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(response.data["error"]["code"], "VALIDATION_ERROR")
                self.assertIn("collection", response.data["error"]["details"])
        curated = APIClient().get(reverse(LISTING), {"ordering": "curated"})
        self.assertEqual(curated.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ordering", curated.data["error"]["details"])
