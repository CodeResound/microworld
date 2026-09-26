"""Read-only query logic for the orders app (no side effects, §6)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from core.querying import narrow_to_window
from customers.models import Customer
from django.db.models import DecimalField, Exists, F, OuterRef, Q, QuerySet, Subquery, Sum, Value
from django.db.models.functions import Coalesce

from orders.models import Cart, CartItem, Order, OrderItem, PaymentRecord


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
    # items__variant gives each line its product id without a query per line.
    return Order.objects.select_related("customer").prefetch_related(
        "items__variant", "status_logs", "payments__recorded_by"
    )


def _with_amount_paid(queryset: QuerySet[Order]) -> QuerySet[Order]:
    """Annotate ``amount_paid`` (net of refunds) and ``balance_due`` (grand total minus it).

    A correlated subquery, so a row costs no extra query and other joins
    cannot inflate the sum.
    """
    money = DecimalField(max_digits=12, decimal_places=2)
    paid = (
        PaymentRecord.objects.filter(order=OuterRef("pk"))
        .order_by()
        .values("order")
        .annotate(total=Sum("amount"))
        .values("total")
    )
    return queryset.annotate(
        amount_paid=Coalesce(Subquery(paid, output_field=money), Value(Decimal("0.00")), output_field=money)
    ).annotate(balance_due=F("grand_total") - F("amount_paid"))


def get_own_orders(customer: Customer) -> QuerySet[Order]:
    """ "My orders", newest first (idx_order_customer_time)."""
    return Order.objects.filter(customer=customer).prefetch_related("items").order_by("-created_at")


def get_own_order(customer: Customer, order_id: Any) -> Order | None:
    """Ownership-scoped: another customer's order is indistinguishable from absent."""
    return _order_base().filter(customer=customer, pk=order_id).first()


def get_order_admin(order_id: Any) -> Order | None:
    return _order_base().select_related("placed_by").filter(pk=order_id).first()


def get_order_admin_by_number(order_number: str) -> Order | None:
    """Exact, case-insensitive lookup on the unique ``order_number`` (``MW-2026-000042``)."""
    return _order_base().select_related("placed_by").filter(order_number=order_number.strip().upper()).first()


def get_payment_on_order(order: Order, payment_id: Any) -> PaymentRecord | None:
    """A payment record of this order, or None (another order's id is indistinguishable)."""
    return PaymentRecord.objects.filter(order=order, pk=payment_id).first()


def list_orders_admin(
    *,
    status: str | None = None,
    payment_status: str | None = None,
    query: str = "",
    variant_id: Any | None = None,
    product_id: Any | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    fiscal_year: str | None = None,
) -> QuerySet[Order]:
    """Admin queue (idx_order_status_time), newest first.

    - Status tabs and the payment badge filter.
    - Search over order number, customer email or customer name.
    - ``variant_id``/``product_id``: orders with a line of that variant or of any
      variant of that product. Uses ``Exists``, so an order appears once however
      many lines match.
    - Placement window: ``date_from``/``date_to``/``fiscal_year``, as NPT days on ``created_at``.

    Rows carry ``amount_paid`` and ``balance_due`` (``_with_amount_paid``).
    """
    queryset = _with_amount_paid(Order.objects.select_related("customer").prefetch_related("items"))
    if status:
        queryset = queryset.filter(status=status)
    if payment_status:
        queryset = queryset.filter(payment_status=payment_status)
    if query:
        queryset = queryset.filter(
            Q(order_number__icontains=query) | Q(customer__email__icontains=query) | Q(customer__name__icontains=query)
        )
    if variant_id is not None:
        queryset = queryset.filter(Exists(OrderItem.objects.filter(order=OuterRef("pk"), variant_id=variant_id)))
    if product_id is not None:
        queryset = queryset.filter(
            Exists(OrderItem.objects.filter(order=OuterRef("pk"), variant__product_id=product_id))
        )
    queryset = narrow_to_window(
        queryset, field="created_at", date_from=date_from, date_to=date_to, fiscal_year=fiscal_year
    )
    return queryset.order_by("-created_at")
