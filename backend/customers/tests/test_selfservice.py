"""Profile, addresses, wishlist, reviews, activity — ownership scoping throughout."""

from __future__ import annotations

from authenticate.constants import AuthorityType
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from inventory.constants import ProductStatus
from inventory.models import Brand, Product
from inventory.tests.factories import make_product, make_taxonomy
from inventory.tests.factories import make_user as make_staff_user
from rest_framework import status
from rest_framework.test import APITestCase

from customers.constants import ActivityEventType, ErrorCode, ReviewStatus
from customers.models import ActivityEvent, Address, Review, WishlistItem
from customers.services import moderate_review, submit_review
from customers.tests.factories import customer_client, make_customer


class SelfServiceBase(APITestCase):
    def setUp(self) -> None:
        self.customer = make_customer()
        self.other = make_customer(email="ram@example.com", name="Ram Thapa")
        self.client_c = customer_client(self.customer)
        self.staff = make_staff_user("adminz", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, self.variant = make_product(self.taxonomy, self.staff)


class ProfileTests(SelfServiceBase):
    def test_me_requires_customer_token(self) -> None:
        response = self.client.get(reverse("v1:customers:me"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_patch_profile_and_consent_logged(self) -> None:
        response = self.client_c.patch(reverse("v1:customers:me"), {"newsletter_opt_in": True, "name": "Sita S."})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["data"]["newsletter_opt_in"])
        events = ActivityEvent.objects.filter(customer=self.customer, event_type=ActivityEventType.CONSENT_CHANGED)
        # one at registration + one for this change
        self.assertEqual(events.count(), 2)
        self.assertIn("newsletter_opt_in", events.order_by("-created_at").first().metadata)

    def test_email_not_editable(self) -> None:
        self.client_c.patch(reverse("v1:customers:me"), {"email": "new@example.com"})
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.email, "sita@example.com")


class AddressTests(SelfServiceBase):
    def _create(self, client=None, **overrides):
        payload = {
            "label": "Home",
            "recipient_name": "Sita Sharma",
            "phone": "9800000000",
            "street": "Baluwatar-4",
            "city": "Kathmandu",
            "district": "Kathmandu",
        }
        payload.update(overrides)
        return (client or self.client_c).post(reverse("v1:customers:address-list"), payload)

    def test_first_address_becomes_defaults(self) -> None:
        response = self._create()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["data"]["is_default_shipping"])
        self.assertTrue(response.data["data"]["is_default_billing"])

    def test_default_flag_moves(self) -> None:
        first = self._create().data["data"]
        second = self._create(label="Office", is_default_shipping=True).data["data"]
        self.assertTrue(second["is_default_shipping"])
        self.assertFalse(Address.objects.get(pk=first["id"]).is_default_shipping)

    def test_ownership_scoped_404(self) -> None:
        address_id = self._create().data["data"]["id"]
        other_client = customer_client(self.other)
        response = other_client.patch(reverse("v1:customers:address-detail", args=[address_id]), {"label": "Stolen"})
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_address_limit(self) -> None:
        for index in range(10):
            self._create(label=f"A{index}")
        response = self._create(label="A10")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.ADDRESS_LIMIT_REACHED)


class WishlistTests(SelfServiceBase):
    def test_add_list_remove_and_duplicate(self) -> None:
        response = self.client_c.post(reverse("v1:customers:wishlist"), {"product": str(self.product.id)})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        item_id = response.data["data"]["id"]
        duplicate = self.client_c.post(reverse("v1:customers:wishlist"), {"product": str(self.product.id)})
        self.assertEqual(duplicate.data["error"]["code"], ErrorCode.WISHLIST_DUPLICATE)
        listing = self.client_c.get(reverse("v1:customers:wishlist"))
        self.assertEqual(len(listing.data["data"]), 1)
        self.assertEqual(listing.data["data"][0]["product"]["slug"], "zephyrus-g14")
        removed = self.client_c.delete(reverse("v1:customers:wishlist-detail", args=[item_id]))
        self.assertEqual(removed.status_code, status.HTTP_200_OK)
        events = set(ActivityEvent.objects.filter(customer=self.customer).values_list("event_type", flat=True))
        self.assertIn(ActivityEventType.WISHLIST_ADDED, events)
        self.assertIn(ActivityEventType.WISHLIST_REMOVED, events)

    def test_unpublished_product_rejected(self) -> None:
        draft, _ = make_product(
            self.taxonomy, self.staff, name="Draft X", slug="draft-x", sku="DRAFT-X", publish=False
        )
        response = self.client_c.post(reverse("v1:customers:wishlist"), {"product": str(draft.id)})
        self.assertEqual(response.data["error"]["code"], ErrorCode.WISHLIST_PRODUCT_UNAVAILABLE)

    def test_hidden_products_leave_the_wishlist_read_until_republished(self) -> None:
        self.client_c.post(reverse("v1:customers:wishlist"), {"product": str(self.product.id)})
        Product.objects.filter(pk=self.product.pk).update(status=ProductStatus.ARCHIVED)
        self.assertEqual(self.client_c.get(reverse("v1:customers:wishlist")).data["data"], [])
        self.assertEqual(WishlistItem.objects.filter(customer=self.customer).count(), 1)  # hidden, not deleted
        Product.objects.filter(pk=self.product.pk).update(status=ProductStatus.PUBLISHED)
        Brand.objects.filter(pk=self.product.brand_id).update(is_active=False)
        self.assertEqual(self.client_c.get(reverse("v1:customers:wishlist")).data["data"], [])
        Brand.objects.filter(pk=self.product.brand_id).update(is_active=True)
        self.assertEqual(len(self.client_c.get(reverse("v1:customers:wishlist")).data["data"]), 1)


class ReviewTests(SelfServiceBase):
    def test_submit_review_pending_then_moderated_public(self) -> None:
        response = self.client_c.post(
            reverse("v1:customers:my-reviews"),
            {"product": str(self.product.id), "rating": 5, "title": "Great", "body": "Battery lasts."},
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["data"]["status"], ReviewStatus.PENDING)
        review_id = response.data["data"]["id"]
        # not public while pending
        public = self.client.get(reverse("v1:customers:public-reviews"), {"product": str(self.product.id)})
        self.assertEqual(public.data["meta"]["count"], 0)
        # moderate → published
        moderated = self.client.post(  # unauthenticated → 401
            reverse("v1:customers:moderate", args=[review_id]), {"approve": True}
        )
        self.assertEqual(moderated.status_code, status.HTTP_401_UNAUTHORIZED)
        from inventory.tests.factories import token_for as staff_token

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {staff_token(self.staff)}")
        version = Review.objects.get(pk=review_id).updated_at.isoformat()
        moderated = self.client.post(
            reverse("v1:customers:moderate", args=[review_id]), {"approve": True, "expected_updated_at": version}
        )
        self.assertEqual(moderated.status_code, status.HTTP_200_OK)
        self.client.credentials()
        public = self.client.get(reverse("v1:customers:public-reviews"), {"product": str(self.product.id)})
        self.assertEqual(public.data["meta"]["count"], 1)
        self.assertEqual(
            public.data["meta"]["rating"],
            {"average": 5.0, "count": 1, "breakdown": {"5": 1, "4": 0, "3": 0, "2": 0, "1": 0}},
        )
        self.assertEqual(public.data["data"][0]["reviewer"], "Sita Sharma")
        self.assertNotIn("moderation_note", public.data["data"][0])

    def test_duplicate_review_rejected(self) -> None:
        submit_review(customer=self.customer, product=self.product, rating=4, body="ok")
        response = self.client_c.post(
            reverse("v1:customers:my-reviews"),
            {"product": str(self.product.id), "rating": 5, "body": "again"},
        )
        self.assertEqual(response.data["error"]["code"], ErrorCode.REVIEW_DUPLICATE)

    def test_edit_resets_to_pending(self) -> None:
        review = submit_review(customer=self.customer, product=self.product, rating=4, body="ok")
        moderate_review(actor=self.staff, review=review, approve=True)
        response = self.client_c.patch(
            reverse("v1:customers:my-review-detail", args=[review.id]), {"body": "changed my mind"}
        )
        self.assertEqual(response.data["data"]["status"], ReviewStatus.PENDING)
        self.assertTrue(response.data["data"]["is_edited"])

    def test_rating_bounds_validated(self) -> None:
        response = self.client_c.post(
            reverse("v1:customers:my-reviews"),
            {"product": str(self.product.id), "rating": 6, "body": "too good"},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("rating", response.data["error"]["details"])

    def test_moderate_non_pending_rejected(self) -> None:
        review = submit_review(customer=self.customer, product=self.product, rating=4, body="ok")
        moderate_review(actor=self.staff, review=review, approve=True)
        from inventory.tests.factories import token_for as staff_token

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {staff_token(self.staff)}")
        review.refresh_from_db()
        response = self.client.post(
            reverse("v1:customers:moderate", args=[review.id]),
            {"approve": False, "expected_updated_at": review.updated_at.isoformat()},
        )
        self.assertEqual(response.data["error"]["code"], ErrorCode.REVIEW_STATUS_INVALID)


class ActivityTests(SelfServiceBase):
    def test_track_view_and_recently_viewed(self) -> None:
        response = self.client_c.post(
            reverse("v1:customers:activity-track"),
            {"event_type": "product_viewed", "product": str(self.product.id)},
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        recent = self.client_c.get(reverse("v1:customers:recently-viewed"))
        self.assertEqual(len(recent.data["data"]), 1)
        self.assertEqual(recent.data["data"][0]["product"]["slug"], "zephyrus-g14")

    def test_search_event_requires_query(self) -> None:
        response = self.client_c.post(reverse("v1:customers:activity-track"), {"event_type": "product_searched"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("search_query", response.data["error"]["details"])

    def test_untrackable_event_rejected(self) -> None:
        response = self.client_c.post(reverse("v1:customers:activity-track"), {"event_type": "consent_changed"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_prune_command(self) -> None:
        event = ActivityEvent.objects.create(customer=self.customer, event_type=ActivityEventType.LOGIN)
        ActivityEvent.objects.filter(pk=event.pk).update(created_at=timezone.now() - timezone.timedelta(days=400))
        call_command("prune_activity_events")
        self.assertFalse(ActivityEvent.objects.filter(pk=event.pk).exists())


class AdminOversightTests(SelfServiceBase):
    def setUp(self) -> None:
        super().setUp()
        from inventory.tests.factories import token_for as staff_token

        self.client_staff = self.client_class()
        self.client_staff.credentials(HTTP_AUTHORIZATION=f"Bearer {staff_token(self.staff)}")

    def test_customer_search_and_detail(self) -> None:
        response = self.client_staff.get(reverse("v1:customers:admin-list"), {"q": "sita"})
        self.assertEqual(response.data["meta"]["count"], 1)
        detail = self.client_staff.get(reverse("v1:customers:admin-detail", args=[self.customer.id]))
        self.assertEqual(detail.data["data"]["email"], "sita@example.com")
        self.assertNotIn("password", detail.data["data"])

    def test_block_and_restore_with_audit(self) -> None:
        from audit.models import AuditEvent

        response = self.client_staff.post(
            reverse("v1:customers:admin-block", args=[self.customer.id]), {"reason": "chargeback abuse"}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["data"]["is_active"])
        # blocked customer's token no longer works
        me = self.client_c.get(reverse("v1:customers:me"))
        self.assertEqual(me.status_code, status.HTTP_401_UNAUTHORIZED)
        restored = self.client_staff.post(reverse("v1:customers:admin-restore", args=[self.customer.id]), {})
        self.assertTrue(restored.data["data"]["is_active"])
        actions = set(AuditEvent.objects.values_list("action", flat=True))
        self.assertIn("customer_blocked", actions)
        self.assertIn("customer_restored", actions)

    def test_admin_surface_rejects_anonymous_and_admits_admin(self) -> None:
        """The staff tier was removed on 2026-08-18, so no authenticated authority is
        refused here any more — this asserts the two facts that remain: an
        anonymous caller is rejected, and an admin gets through. The tier that
        used to fail this gate is the one the store actually employs.
        """
        anonymous = self.client_class().get(reverse("v1:customers:admin-list"))
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)
        allowed = self.client_staff.get(reverse("v1:customers:admin-list"))
        self.assertEqual(allowed.status_code, status.HTTP_200_OK)

    def test_admin_activity_timeline(self) -> None:
        self.client_c.post(
            reverse("v1:customers:activity-track"),
            {"event_type": "product_viewed", "product": str(self.product.id)},
        )
        response = self.client_staff.get(reverse("v1:customers:admin-activity", args=[self.customer.id]))
        self.assertGreaterEqual(response.data["meta"]["count"], 1)
