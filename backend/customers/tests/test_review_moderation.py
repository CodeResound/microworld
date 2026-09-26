"""Moderation-queue filters and `edited_at` (ROADMAP.md §16, items 4.7 and 4.9)."""

from __future__ import annotations

import importlib

from django.apps import apps as django_apps
from django.urls import reverse
from inventory.tests.factories import make_product
from inventory.tests.factories import token_for as staff_token
from rest_framework import status

from customers.constants import ReviewStatus
from customers.models import Review
from customers.services import edit_review, moderate_review, submit_review
from customers.tests.test_selfservice import SelfServiceBase

_MIGRATION = importlib.import_module("customers.migrations.0002_review_edited_at")


class ModerationQueueFilterTests(SelfServiceBase):
    def setUp(self) -> None:
        super().setUp()
        self.client_staff = self.client_class()
        self.client_staff.credentials(HTTP_AUTHORIZATION=f"Bearer {staff_token(self.staff)}")
        second, _ = make_product(self.taxonomy, self.staff, name="Strix", slug="strix", sku="STRIX-1")
        self.mine_pending = submit_review(customer=self.customer, product=self.product, rating=5, body="Good.")
        self.mine_published = submit_review(customer=self.customer, product=second, rating=4, body="Fine.")
        moderate_review(actor=self.staff, review=self.mine_published, approve=True)
        self.others = submit_review(customer=self.other, product=self.product, rating=2, body="Meh.")
        self.url = reverse("v1:customers:moderation-queue")

    def _ids(self, **params: str) -> set[str]:
        response = self.client_staff.get(self.url, params)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        return {row["id"] for row in response.data["data"]}

    def test_default_is_still_the_pending_queue(self) -> None:
        self.assertEqual(self._ids(), {str(self.mine_pending.id), str(self.others.id)})

    def test_customer_filter_with_every_status(self) -> None:
        self.assertEqual(
            self._ids(customer=str(self.customer.id), status="all"),
            {str(self.mine_pending.id), str(self.mine_published.id)},
        )
        self.assertEqual(
            self._ids(customer=str(self.customer.id), status=ReviewStatus.PUBLISHED), {str(self.mine_published.id)}
        )

    def test_invalid_filters_are_validation_errors(self) -> None:
        response = self.client_staff.get(self.url, {"customer": "sita", "status": "hidden"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(response.data["error"]["details"]), {"customer", "status"})

    def test_anonymous_is_401(self) -> None:
        response = self.client_class().get(self.url, {"status": "all"})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class EditedAtTests(SelfServiceBase):
    def setUp(self) -> None:
        super().setUp()
        self.review = submit_review(customer=self.customer, product=self.product, rating=5, body="Good.")

    def test_editing_stamps_edited_at_and_moderation_keeps_it(self) -> None:
        self.assertIsNone(self.review.edited_at)
        edit_review(customer=self.customer, review=self.review, body="Better after a week.")
        self.review.refresh_from_db()
        edited_at = self.review.edited_at
        self.assertIsNotNone(edited_at)
        moderate_review(actor=self.staff, review=self.review, approve=True)
        self.review.refresh_from_db()
        self.assertEqual(self.review.edited_at, edited_at)
        self.assertGreater(self.review.updated_at, edited_at)

    def test_moderation_row_carries_edited_at(self) -> None:
        self.client_c.patch(
            reverse("v1:customers:my-review-detail", args=[self.review.id]), {"body": "Changed."}, format="json"
        )
        client_staff = self.client_class()
        client_staff.credentials(HTTP_AUTHORIZATION=f"Bearer {staff_token(self.staff)}")
        row = client_staff.get(reverse("v1:customers:moderation-queue")).data["data"][0]
        self.assertTrue(row["is_edited"])
        self.assertIsNotNone(row["edited_at"])

    def test_backfill_fills_only_certain_edit_times(self) -> None:
        second, _ = make_product(self.taxonomy, self.staff, name="Strix", slug="strix", sku="STRIX-1")
        pending_edit = self.review
        moderated_edit = submit_review(customer=self.customer, product=second, rating=3, body="Ok.")
        Review.objects.filter(pk=pending_edit.pk).update(is_edited=True)
        moderate_review(actor=self.staff, review=moderated_edit, approve=True)
        Review.objects.filter(pk=moderated_edit.pk).update(is_edited=True)
        Review.objects.update(edited_at=None)
        _MIGRATION.backfill_edited_at(django_apps, None)
        pending_edit.refresh_from_db()
        moderated_edit.refresh_from_db()
        self.assertEqual(pending_edit.edited_at, pending_edit.updated_at)
        self.assertIsNone(moderated_edit.edited_at)
