"""Query-shape regressions for orders (2026-12-11 performance pass).

Write views check the order exists with an id-only lookup (the services re-read
it under a lock), reorder is set-based under the cart lock, and the list rows
count their lines with a subquery instead of loading them.
"""

from __future__ import annotations

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from inventory.tests.factories import make_product
from rest_framework import status

from orders import services
from orders.constants import OrderChannel
from orders.models import CartItem, Order
from orders.tests.test_orders import OrdersBase

ADDRESS = {"recipient_name": "R", "phone": "9800000000", "street": "S", "city": "Kathmandu", "district": "Kathmandu"}


def _selects_from(captured: CaptureQueriesContext, table: str) -> int:
    """Queries whose own (outermost) FROM is ``table``; a correlated subquery
    over it inside another table's query does not count."""
    count = 0
    for query in captured:
        sql = query["sql"]
        if not sql.startswith("SELECT"):
            continue
        # Skip the select list (which may hold subqueries): the outermost FROM
        # is the first one not inside parentheses.
        depth = 0
        main = ""
        for index, char in enumerate(sql):
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif depth == 0 and sql.startswith(" FROM ", index):
                main = sql[index + len(" FROM ") :]
                break
        if main.startswith(f'"{table}"'):
            count += 1
    return count


class QueryPathBase(OrdersBase):
    def setUp(self) -> None:
        super().setUp()
        self.extra = [
            make_product(self.taxonomy, self.staff, name=f"Item {n}", slug=f"item-{n}", sku=f"ITEM-{n}", stock=10)[1]
            for n in range(3)
        ]

    def _place(self, variants, *, customer="default") -> Order:
        return services.place_order_for_customer(
            actor=self.staff,
            customer=self.customer if customer == "default" else customer,
            items=[(variant, 1) for variant in variants],
            shipping_address=dict(ADDRESS),
            channel=OrderChannel.PHONE,
        )


class WriteViewLookupTests(QueryPathBase):
    """The detail graph (lines, timeline, payments) is read once, for the
    response, not also before the write."""

    def test_the_staff_note_reads_the_timeline_once(self) -> None:
        order = self._place([self.variant])
        with CaptureQueriesContext(connection) as captured:
            response = self.client_s.patch(
                reverse("v1:orders:admin-staff-note", args=[order.pk]), {"staff_note": "Call first"}, format="json"
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["data"]["staff_note"], "Call first")
        self.assertEqual(_selects_from(captured, "orders_orderstatuslog"), 1)

    def test_a_customer_cancel_reads_the_timeline_once(self) -> None:
        order = self._place([self.variant])
        with CaptureQueriesContext(connection) as captured:
            response = self.client_c.post(reverse("v1:orders:my-order-cancel", args=[order.pk]), {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(response.data["data"]["status"], "cancelled")
        self.assertEqual(_selects_from(captured, "orders_orderstatuslog"), 1)

    def test_another_customers_order_is_still_not_found(self) -> None:
        from customers.tests.factories import make_customer

        theirs = self._place([self.variant], customer=make_customer("ram@example.com", "Ram"))
        response = self.client_c.post(reverse("v1:orders:my-order-cancel", args=[theirs.pk]), {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class ReorderQueryTests(QueryPathBase):
    def _reorder_queries(self, order: Order) -> int:
        services.get_or_create_cart(self.customer)  # measured: the lines, not the first-ever cart insert
        CartItem.objects.filter(cart__customer=self.customer).delete()
        with CaptureQueriesContext(connection) as captured:
            services.reorder(customer=self.customer, order=order)
        return len(captured)

    def test_reorder_costs_the_same_for_any_number_of_lines(self) -> None:
        one_line = self._reorder_queries(self._place([self.variant]))
        four_lines = self._reorder_queries(self._place([self.variant, *self.extra]))
        self.assertEqual(four_lines, one_line)
        self.assertEqual(CartItem.objects.filter(cart__customer=self.customer).count(), 4)

    def test_lines_already_carted_add_up_and_new_ones_are_created(self) -> None:
        order = self._place([self.variant, self.extra[0]])
        CartItem.objects.filter(cart__customer=self.customer).delete()
        cart = services.get_or_create_cart(self.customer)
        before = CartItem.objects.create(cart=cart, variant=self.variant, quantity=3)
        services.reorder(customer=self.customer, order=order)
        quantities = dict(CartItem.objects.filter(cart=cart).values_list("variant__sku", "quantity"))
        self.assertEqual(quantities, {self.variant.sku: 4, self.extra[0].sku: 1})
        before.refresh_from_db()
        self.assertGreater(before.updated_at, before.created_at)


class ListItemCountTests(QueryPathBase):
    def test_list_rows_count_their_lines(self) -> None:
        order = self._place([self.variant, *self.extra[:2]])
        mine = self.client_c.get(reverse("v1:orders:my-orders")).data["data"]
        self.assertEqual({row["id"]: row["item_count"] for row in mine}[str(order.pk)], 3)
        admin = self.client_s.get(reverse("v1:orders:admin-list")).data["data"]
        self.assertEqual({row["id"]: row["item_count"] for row in admin}[str(order.pk)], 3)

    def test_list_rows_load_no_order_lines(self) -> None:
        self._place([self.variant, *self.extra])
        with CaptureQueriesContext(connection) as captured:
            response = self.client_s.get(reverse("v1:orders:admin-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(_selects_from(captured, "orders_orderitem"), 0)
