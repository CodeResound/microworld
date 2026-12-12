"""Inventory's copy of a product's published-review summary (ROADMAP.md §18 Phase 2, request 2.3).

customers owns reviews and writes the copy through
``inventory.services.refresh_product_rating`` after every change that can move
the published set, so product cards show a rating without a review query.
"""

from __future__ import annotations

from decimal import Decimal

from authenticate.constants import AuthorityType
from django.urls import reverse
from inventory.constants import ProductStatus
from inventory.models import Product
from inventory.tests.factories import make_product, make_taxonomy
from inventory.tests.factories import make_user as make_staff_user
from rest_framework.test import APITestCase

from customers import services
from customers.selectors import get_rating_meta, get_rating_summary
from customers.tests.factories import customer_client, make_customer


class RatingCopyTests(APITestCase):
    def setUp(self) -> None:
        self.staff = make_staff_user("adm-rating", AuthorityType.ADMIN)
        self.product, _ = make_product(make_taxonomy(), self.staff)
        self.alice = make_customer("alice@example.com", "Alice")
        self.bob = make_customer("bob@example.com", "Bob")

    def _copy(self) -> tuple[Decimal | None, int]:
        product = Product.objects.get(pk=self.product.pk)
        return product.rating_average, product.rating_count

    def _published(self, customer, rating: int):
        review = services.submit_review(customer=customer, product=self.product, rating=rating, body="Fine")
        return services.moderate_review(actor=self.staff, review=review, approve=True)

    def test_a_pending_review_does_not_count(self) -> None:
        services.submit_review(customer=self.alice, product=self.product, rating=5, body="Great")
        self.assertEqual(self._copy(), (None, 0))

    def test_publishing_updates_the_copy(self) -> None:
        self._published(self.alice, 5)
        self._published(self.bob, 4)
        self.assertEqual(self._copy(), (Decimal("4.50"), 2))

    def test_a_rejected_review_does_not_count(self) -> None:
        self._published(self.alice, 5)
        review = services.submit_review(customer=self.bob, product=self.product, rating=1, body="Spam")
        services.moderate_review(actor=self.staff, review=review, approve=False)
        self.assertEqual(self._copy(), (Decimal("5.00"), 1))

    def test_editing_takes_the_review_out_until_it_is_approved_again(self) -> None:
        review = self._published(self.alice, 5)
        services.edit_review(review=review, rating=2)
        self.assertEqual(self._copy(), (None, 0))
        services.moderate_review(actor=self.staff, review=review, approve=True)
        self.assertEqual(self._copy(), (Decimal("2.00"), 1))

    def test_deleting_updates_the_copy(self) -> None:
        review = self._published(self.alice, 5)
        self._published(self.bob, 3)
        services.delete_review(review=review)
        self.assertEqual(self._copy(), (Decimal("3.00"), 1))

    def test_a_rating_edit_does_not_touch_updated_at(self) -> None:
        before = Product.objects.get(pk=self.product.pk).updated_at
        self._published(self.alice, 5)
        self.assertEqual(Product.objects.get(pk=self.product.pk).updated_at, before)

    def test_card_and_review_list_round_the_same_way(self) -> None:
        # 4, 4, 5, 4 → 4.25: halves round up to 4.3 on both surfaces.
        for index, rating in enumerate((4, 4, 5, 4)):
            customer = make_customer(f"shopper{index}@example.com", f"Shopper {index}")
            self._published(customer, rating)
        listing = self.client.get(reverse("v1:inventory:public-product-list"))
        card = listing.data["data"][0]
        reviews = self.client.get(reverse("v1:customers:public-reviews"), {"product": str(self.product.id)})
        self.assertEqual((card["rating_average"], card["rating_count"]), (4.3, 4))
        self.assertEqual(
            reviews.data["meta"]["rating"],
            {"average": 4.3, "count": 4, "breakdown": {"5": 1, "4": 3, "3": 0, "2": 0, "1": 0}},
        )

    def test_the_customer_edit_endpoint_updates_the_copy(self) -> None:
        review = self._published(self.alice, 5)
        response = customer_client(self.alice).patch(
            reverse("v1:customers:my-review-detail", args=[review.id]), {"rating": 3}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._copy(), (None, 0))

    def test_the_review_list_summary_matches_the_stored_copy(self) -> None:
        """``meta.rating`` is computed from the star breakdown in one query
        (2026-12-11); it must equal the database average the copy stores."""
        self.assertEqual(get_rating_meta(self.product.id)[:2], (None, 0))
        for index, rating in enumerate((5, 4, 4, 2, 5, 3, 1)):
            self._published(make_customer(f"meta{index}@example.com", f"Meta {index}"), rating)
            average, count, breakdown = get_rating_meta(self.product.id)
            self.assertEqual((average, count), get_rating_summary(self.product.id))
            self.assertEqual(sum(breakdown.values()), count)

    def test_an_archived_products_review_summary_is_empty(self) -> None:
        self._published(self.alice, 5)
        Product.objects.filter(pk=self.product.pk).update(status=ProductStatus.ARCHIVED)
        self.assertEqual(get_rating_meta(self.product.id), (None, 0, {"5": 0, "4": 0, "3": 0, "2": 0, "1": 0}))
