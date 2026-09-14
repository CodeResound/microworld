"""Read-only query logic for the orders app (no side effects, §6)."""

from __future__ import annotations

from typing import Any

from customers.models import Customer
from django.db.models import Q, QuerySet

from orders.models import Cart, CartItem, Order


def get_cart_with_items(customer: Customer) -> Cart | None:
    """The customer's cart with live variant/product data prefetched (no N+1)."""
    return (
        Cart.objects.filter(customer=customer)
        .prefetch_related(
            "items__variant__product",
            "items__variant__product__brand",
        )
        .first()
    )


def get_cart_item(customer: Customer, item_id: Any) -> CartItem | None:
    """Ownership-scoped cart item."""
    return (
        CartItem.objects.select_related("variant", "variant__product", "cart")
        .filter(cart__customer=customer, pk=item_id)
        .first()
    )


def _order_base() -> QuerySet[Order]:
    return Order.objects.select_related("customer").prefetch_related("items", "status_logs", "payments__recorded_by")


def get_own_orders(customer: Customer) -> QuerySet[Order]:
    """ "My orders", newest first (idx_order_customer_time)."""
    return Order.objects.filter(customer=customer).prefetch_related("items").order_by("-created_at")


def get_own_order(customer: Customer, order_id: Any) -> Order | None:
    """Ownership-scoped: another customer's order is indistinguishable from absent."""
    return _order_base().filter(customer=customer, pk=order_id).first()


def get_order_admin(order_id: Any) -> Order | None:
    return _order_base().select_related("placed_by").filter(pk=order_id).first()


def list_orders_admin(
    *,
    status: str | None = None,
    payment_status: str | None = None,
    query: str = "",
) -> QuerySet[Order]:
    """Admin queue (idx_order_status_time): status tabs, payment badge filter,
    search over order number / customer email / recipient name."""
    queryset = Order.objects.select_related("customer").prefetch_related("items")
    if status:
        queryset = queryset.filter(status=status)
    if payment_status:
        queryset = queryset.filter(payment_status=payment_status)
    if query:
        queryset = queryset.filter(
            Q(order_number__icontains=query) | Q(customer__email__icontains=query) | Q(customer__name__icontains=query)
        )
    return queryset.order_by("-created_at")
