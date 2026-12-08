"""The review list's "verified buyer" flag (ROADMAP.md §18 Phase 5, storefront 6.3).

A reviewer is a verified buyer of a product when they hold an order in status
``delivered`` that contains it. orders answers that through a checker it
registers with customers at start-up (``OrdersConfig.ready``).
"""

from __future__ import annotations

from customers import services as customer_services
from customers.tests.factories import customer_client, make_customer
from django.urls import reverse

from orders.constants import LogActorType, OrderStatus
from orders.models import Order
from orders.services import transition_order
from orders.tests.test_orders import OrdersBase


class VerifiedBuyerTests(OrdersBase):
    def _order(self) -> Order:
        self._fill_cart(quantity=1)
        return Order.objects.get(pk=self._checkout().data["data"]["id"])

    def _deliver(self, order: Order) -> None:
        for step in (OrderStatus.CONFIRMED, OrderStatus.PROCESSING, OrderStatus.SHIPPED, OrderStatus.DELIVERED):
            order = transition_order(
                order=order, to_status=step, actor_type=LogActorType.STAFF, actor_label="staff", actor=self.staff
            )

    def _review(self, customer, rating: int = 5) -> None:
        review = customer_services.submit_review(customer=customer, product=self.product, rating=rating, body="Solid")
        customer_services.moderate_review(actor=self.staff, review=review, approve=True)

    def _flags(self) -> dict[str, bool]:
        response = self.client.get(reverse("v1:customers:public-reviews"), {"product": str(self.product.id)})
        return {row["reviewer"]: row["is_verified_purchase"] for row in response.data["data"]}

    def test_only_a_delivered_purchase_verifies_the_reviewer(self) -> None:
        order = self._order()
        self._review(self.customer)
        self.assertEqual(self._flags(), {"Sita Sharma": False})  # ordered, not yet delivered
        self._deliver(order)
        self.assertEqual(self._flags(), {"Sita Sharma": True})

    def test_a_reviewer_who_never_bought_it_is_not_verified(self) -> None:
        self._deliver(self._order())
        self._review(self.customer)
        stranger = make_customer("ram@example.com", "Ram Thapa")
        customer_client(stranger)  # a real account, no order
        self._review(stranger, rating=2)
        self.assertEqual(self._flags(), {"Sita Sharma": True, "Ram Thapa": False})
