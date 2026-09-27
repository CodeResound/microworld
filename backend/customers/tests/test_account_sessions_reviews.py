"""Account sessions, review filters and the wishlist per variant (ROADMAP.md §18 Phase 5).

Requests 1.2 (list and sign out sessions), 6.2 (review sort and filter),
6.4 / 6.5 (``?product=`` on my reviews and my wishlist) and 6.6 (wishlist
per variant). 1.6 is in ``test_auth.LoginTests``; 6.1 and 6.3 in
``test_rating_copy`` and ``orders/tests/test_verified_buyer``.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from authenticate.constants import AuthorityType
from django.urls import reverse
from django.utils import timezone
from inventory.services import create_variant
from inventory.tests.factories import make_product, make_taxonomy
from inventory.tests.factories import make_user as make_staff_user
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from customers import services
from customers.constants import ErrorCode
from customers.models import CustomerSession, WishlistItem
from customers.services import build_customer_access_token, issue_customer_session
from customers.tests.factories import customer_client, make_customer


def _client_for(customer, device_id: str) -> tuple[APIClient, CustomerSession]:
    session, _refresh = issue_customer_session(
        customer=customer, device_id=device_id, device_name=f"{device_id} browser"
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {build_customer_access_token(customer, session)}")
    return client, session


class SessionTests(APITestCase):
    def setUp(self) -> None:
        self.customer = make_customer()
        self.laptop, self.laptop_session = _client_for(self.customer, "laptop")
        self.phone, self.phone_session = _client_for(self.customer, "phone")

    def test_the_list_shows_live_sessions_and_marks_the_current_one(self) -> None:
        CustomerSession.objects.filter(pk=self.phone_session.pk).update(
            idle_expires_at=timezone.now() - timedelta(minutes=1)
        )
        _tablet, _ = _client_for(self.customer, "tablet")
        rows = self.laptop.get(reverse("v1:customers:session-list")).data["data"]
        self.assertEqual(
            {row["device_name"]: row["is_current"] for row in rows}, {"laptop browser": True, "tablet browser": False}
        )
        self.assertEqual(set(rows[0]), {"id", "device_name", "signed_in_at", "last_used_at", "is_current"})

    def test_signing_out_another_device_ends_its_session(self) -> None:
        response = self.laptop.delete(reverse("v1:customers:session-detail", args=[self.phone_session.pk]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.phone.get(reverse("v1:customers:me")).status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(self.laptop.get(reverse("v1:customers:me")).status_code, status.HTTP_200_OK)

    def test_signing_out_the_current_session(self) -> None:
        response = self.laptop.delete(reverse("v1:customers:session-detail", args=[self.laptop_session.pk]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.laptop.get(reverse("v1:customers:me")).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_another_customers_session_is_not_found(self) -> None:
        other_client, other_session = _client_for(make_customer("ram@example.com", "Ram"), "desk")
        response = self.laptop.delete(reverse("v1:customers:session-detail", args=[other_session.pk]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(other_client.get(reverse("v1:customers:me")).status_code, status.HTTP_200_OK)

    def test_sign_out_everywhere_else(self) -> None:
        _client_for(self.customer, "tablet")
        response = self.laptop.post(reverse("v1:customers:session-revoke-others"))
        self.assertEqual(response.data["data"], {"revoked": 2})
        self.assertEqual(self.laptop.get(reverse("v1:customers:me")).status_code, status.HTTP_200_OK)
        self.assertEqual(self.phone.get(reverse("v1:customers:me")).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_sessions_need_a_customer_token(self) -> None:
        self.assertEqual(
            self.client.get(reverse("v1:customers:session-list")).status_code, status.HTTP_401_UNAUTHORIZED
        )


class ReviewListTests(APITestCase):
    def setUp(self) -> None:
        self.staff = make_staff_user("adm-reviews", AuthorityType.ADMIN)
        self.product, _ = make_product(make_taxonomy(), self.staff)
        for index, rating in enumerate((3, 5, 1)):
            customer = make_customer(f"r{index}@example.com", f"Reviewer {index}")
            review = services.submit_review(customer=customer, product=self.product, rating=rating, body="Text")
            services.moderate_review(actor=self.staff, review=review, approve=True)

    def _ratings(self, **params: str) -> list[int]:
        response = self.client.get(reverse("v1:customers:public-reviews"), {"product": str(self.product.id), **params})
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return [row["rating"] for row in response.data["data"]]

    def test_sort_by_rating_either_way(self) -> None:
        self.assertEqual(self._ratings(ordering="highest"), [5, 3, 1])
        self.assertEqual(self._ratings(ordering="lowest"), [1, 3, 5])
        self.assertEqual(self._ratings(), [1, 5, 3])  # newest first by default

    def test_filter_by_stars_keeps_the_whole_summary(self) -> None:
        response = self.client.get(
            reverse("v1:customers:public-reviews"), {"product": str(self.product.id), "rating": "5"}
        )
        self.assertEqual([row["rating"] for row in response.data["data"]], [5])
        self.assertEqual(response.data["meta"]["rating"]["count"], 3)
        self.assertEqual(response.data["meta"]["rating"]["breakdown"], {"5": 1, "4": 0, "3": 1, "2": 0, "1": 1})

    def test_bad_sort_or_stars_are_validation_errors(self) -> None:
        response = self.client.get(
            reverse("v1:customers:public-reviews"),
            {"product": str(self.product.id), "ordering": "best", "rating": "6"},
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(response.data["error"]["details"]), {"ordering", "rating"})

    def test_reviews_say_whether_the_reviewer_bought_it(self) -> None:
        response = self.client.get(reverse("v1:customers:public-reviews"), {"product": str(self.product.id)})
        self.assertEqual({row["is_verified_purchase"] for row in response.data["data"]}, {False})


class ProductLookupTests(APITestCase):
    def setUp(self) -> None:
        self.staff = make_staff_user("adm-lookup", AuthorityType.ADMIN)
        taxonomy = make_taxonomy()
        self.product, _ = make_product(taxonomy, self.staff)
        self.other, _ = make_product(taxonomy, self.staff, name="TUF A15", slug="tuf-a15", sku="TUF")
        self.customer = make_customer()
        self.client_c = customer_client(self.customer)
        for product in (self.product, self.other):
            services.add_to_wishlist(customer=self.customer, product=product)
            services.submit_review(customer=self.customer, product=product, rating=4, body="Good")

    def test_my_reviews_for_one_product(self) -> None:
        rows = self.client_c.get(reverse("v1:customers:my-reviews"), {"product": str(self.product.id)}).data["data"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(self.client_c.get(reverse("v1:customers:my-reviews")).data["data"]), 2)

    def test_my_wishlist_for_one_product(self) -> None:
        rows = self.client_c.get(reverse("v1:customers:wishlist"), {"product": str(self.other.id)}).data["data"]
        self.assertEqual([row["product"]["slug"] for row in rows], ["tuf-a15"])

    def test_a_malformed_product_id_is_a_validation_error(self) -> None:
        for name in ("v1:customers:my-reviews", "v1:customers:wishlist"):
            response = self.client_c.get(reverse(name), {"product": "abc"})
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, name)
            self.assertIn("product", response.data["error"]["details"])


class WishlistVariantTests(APITestCase):
    def setUp(self) -> None:
        self.staff = make_staff_user("adm-wish", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, self.default = make_product(self.taxonomy, self.staff)
        self.other_variant = create_variant(
            actor=self.staff,
            product=self.product,
            sku="ZEP-32",
            price=Decimal("280000.00"),
            attribute_values=[self.taxonomy["ram_32"]],
        )
        self.customer = make_customer()
        self.client_c = customer_client(self.customer)

    def _add(self, **payload: str):
        return self.client_c.post(reverse("v1:customers:wishlist"), {"product": str(self.product.id), **payload})

    def test_a_variant_and_the_product_are_separate_entries(self) -> None:
        response = self._add(variant=str(self.other_variant.id))
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(str(response.data["data"]["variant"]), str(self.other_variant.id))
        self.assertEqual(self._add().data["data"]["variant"], None)
        self.assertEqual(WishlistItem.objects.filter(customer=self.customer).count(), 2)

    def test_the_same_variant_twice_is_a_duplicate(self) -> None:
        self._add(variant=str(self.other_variant.id))
        again = self._add(variant=str(self.other_variant.id))
        self.assertEqual(again.data["error"]["code"], ErrorCode.WISHLIST_DUPLICATE)
        self._add()
        self.assertEqual(self._add().data["error"]["code"], ErrorCode.WISHLIST_DUPLICATE)

    def test_a_variant_of_another_product_or_withdrawn_is_refused(self) -> None:
        stranger, stranger_variant = make_product(self.taxonomy, self.staff, name="TUF A15", slug="tuf-a15", sku="TUF")
        response = self._add(variant=str(stranger_variant.id))
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["error"]["code"], ErrorCode.WISHLIST_VARIANT_INVALID)
        self.other_variant.is_active = False
        self.other_variant.save()
        self.assertEqual(
            self._add(variant=str(self.other_variant.id)).data["error"]["code"], ErrorCode.WISHLIST_VARIANT_INVALID
        )

    def test_unknown_or_malformed_variant(self) -> None:
        self.assertEqual(
            self._add(variant="4b0a1a3c-0000-4000-8000-000000000000").status_code, status.HTTP_404_NOT_FOUND
        )
        self.assertEqual(self._add(variant="nope").status_code, status.HTTP_400_BAD_REQUEST)


class DuplicateInsertRaceTests(APITestCase):
    """Regression (2026-09-27): the wishlist and review writes checked for a
    duplicate and then inserted. Two requests passing the check together sent
    the second insert into the unique constraint — an ``IntegrityError`` and a
    500. The race is simulated by making the pre-check miss a row that exists;
    the real concurrent run is ``test_transaction_safety.ConcurrentDuplicateInsertTests``.
    """

    def setUp(self) -> None:
        self.staff = make_staff_user("adm-race", AuthorityType.ADMIN)
        self.taxonomy = make_taxonomy()
        self.product, self.variant = make_product(self.taxonomy, self.staff)
        self.customer = make_customer()

    def _precheck_misses(self):
        from contextlib import ExitStack
        from unittest import mock

        stack = ExitStack()
        stack.enter_context(mock.patch.object(services, "is_on_wishlist", return_value=False))
        stack.enter_context(mock.patch.object(services, "has_reviewed", return_value=False))
        return stack

    def test_a_wishlist_insert_losing_the_race_is_a_duplicate(self) -> None:
        from customers.exceptions import RuleError

        for variant in (None, self.variant):
            services.add_to_wishlist(customer=self.customer, product=self.product, variant=variant)
            with self._precheck_misses(), self.assertRaises(RuleError) as caught:
                services.add_to_wishlist(customer=self.customer, product=self.product, variant=variant)
            self.assertEqual(caught.exception.code, ErrorCode.WISHLIST_DUPLICATE)
        self.assertEqual(WishlistItem.objects.filter(customer=self.customer).count(), 2)

    def test_a_review_insert_losing_the_race_is_a_duplicate(self) -> None:
        from customers.exceptions import RuleError
        from customers.models import Review

        services.submit_review(customer=self.customer, product=self.product, rating=5, body="Great")
        with self._precheck_misses(), self.assertRaises(RuleError) as caught:
            services.submit_review(customer=self.customer, product=self.product, rating=4, body="Again")
        self.assertEqual(caught.exception.code, ErrorCode.REVIEW_DUPLICATE)
        self.assertEqual(Review.objects.filter(customer=self.customer).count(), 1)
