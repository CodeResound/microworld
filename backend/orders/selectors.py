"""Read-only query logic for the orders app (no side effects, §6)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from core.nepal.calendar import nepal_today
from core.nepal.constants import NEPAL_TZ
from core.querying import narrow_to_window
from django.db.models import (
    BooleanField,
    Count,
    DecimalField,
    Exists,
    ExpressionWrapper,
    F,
    IntegerField,
    Max,
    OuterRef,
    Prefetch,
    Q,
    QuerySet,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce, TruncDate
from inventory.selectors import (
    count_product_views,
    count_stock_at_risk,
    get_stock_risk_snapshot,
    publicly_visible_q,
)

from orders.constants import PRODUCT_STATS_WINDOWS, STOCK_RESTORING_STATUSES, OrderChannel, OrderStatus, PaymentStatus
from orders.models import Cart, CartItem, Order, OrderItem, PaymentRecord

# Annotations only: another app's model is never used at runtime here (§4).
if TYPE_CHECKING:
    from customers.models import Customer


def _product_on_sale() -> ExpressionWrapper:
    """Whether a line's product is on the storefront, by inventory's own rule
    (``publicly_visible_q``: published, active brand, category and department).

    Annotated as ``product_on_sale`` on every cart/order line that the
    orderability rule (``services.unorderable_reason``) reads, so the rule costs
    no query per line.
    """
    return ExpressionWrapper(publicly_visible_q("variant__product__"), output_field=BooleanField())


def get_cart_with_items(customer: Customer) -> Cart | None:
    """The customer's cart with live variant/product data prefetched (no N+1).

    Each line carries ``product_on_sale`` (``_product_on_sale``).
    """
    return (
        Cart.objects.filter(customer=customer)
        .prefetch_related(
            Prefetch("items", queryset=CartItem.objects.annotate(product_on_sale=_product_on_sale())),
            "items__variant__product",
            "items__variant__product__brand",
            "items__variant__product__category",
            "items__variant__product__images",
        )
        .first()
    )


def get_cart_item(customer: Customer, item_id: Any) -> CartItem | None:
    """Ownership-scoped cart item, with ``product_on_sale``."""
    return (
        CartItem.objects.select_related("variant", "variant__product", "variant__product__category", "cart")
        .annotate(product_on_sale=_product_on_sale())
        .filter(cart__customer=customer, pk=item_id)
        .first()
    )


def get_cart_lines_for_checkout(cart: Cart) -> list[CartItem]:
    """Every line of the cart with its variant and product, and ``product_on_sale``."""
    return list(
        CartItem.objects.filter(cart=cart)
        .select_related("variant", "variant__product")
        .annotate(product_on_sale=_product_on_sale())
    )


def get_order_lines_for_reorder(order: Order) -> list[OrderItem]:
    """The order's lines with their live variant and product, and ``product_on_sale``,
    in the variant lock order (``services.variant_lock_key``)."""
    return list(
        OrderItem.objects.filter(order=order)
        .select_related("variant__product")
        .annotate(product_on_sale=_product_on_sale())
        .order_by("variant_id")
    )


def get_cart_items_for_update(cart: Cart, variant_ids: list[Any]) -> list[CartItem]:
    """The cart's lines for these variants, row-locked, in the variant lock order."""
    return list(
        CartItem.objects.select_for_update().filter(cart=cart, variant_id__in=variant_ids).order_by("variant_id")
    )


def get_order_lines(order: Order) -> list[OrderItem]:
    """The order's lines with their variant (uses a prefetch when the order has one)."""
    if "items" in getattr(order, "_prefetched_objects_cache", {}):
        return list(order.items.all())
    return list(order.items.select_related("variant"))


def net_amount_paid(order: Order) -> Decimal:
    """Net of all the order's payment facts, refunds subtracted — the same
    figure as the ``amount_paid`` annotation (``_with_amount_paid``)."""
    return _with_amount_paid(Order.objects.filter(pk=order.pk)).values_list("amount_paid", flat=True).get()


def has_positive_payment(order: Order) -> bool:
    """Whether any money was ever received on the order."""
    return PaymentRecord.objects.filter(order=order, amount__gt=0).exists()


def amount_reversed(payment: PaymentRecord) -> Decimal:
    """How much of a payment its linked reversals have undone, as a positive amount."""
    total = PaymentRecord.objects.filter(reverses=payment).aggregate(total=Sum("amount"))["total"]
    return -(total or Decimal("0.00"))


def _order_base() -> QuerySet[Order]:
    # items__variant__product gives each line its product id, slug and image
    # without a query per line. amount_paid is the one net-paid figure every
    # order shape reads (_with_amount_paid).
    return _with_amount_paid(
        Order.objects.select_related("customer").prefetch_related(
            "items__variant__product__images", "status_logs", "payments__recorded_by"
        )
    )


def _with_item_count(queryset: QuerySet[Order]) -> QuerySet[Order]:
    """Annotate ``item_count`` (the order's lines) as a correlated subquery, so
    a list row neither loads its lines nor groups the outer query."""
    lines = (
        OrderItem.objects.filter(order=OuterRef("pk")).order_by().values("order").annotate(n=Count("id")).values("n")
    )
    return queryset.annotate(item_count=Coalesce(Subquery(lines, output_field=IntegerField()), 0))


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


_SETTLED_STATUSES = (OrderStatus.DELIVERED, OrderStatus.CANCELLED, OrderStatus.RETURNED)


def open_order_numbers_for_customer(customer: Customer) -> list[str]:
    """Order numbers that keep a customer from deleting their account.

    An order still moving through the status machine; a delivered order with
    money still owed either way; or a cancelled or returned order that still
    holds a payment not yet refunded.
    """
    rows = _with_amount_paid(Order.objects.filter(customer=customer).order_by())
    blocking = rows.filter(
        ~Q(status__in=_SETTLED_STATUSES)
        | (Q(status=OrderStatus.DELIVERED) & ~Q(balance_due=Decimal("0.00")))
        | (Q(status__in=(OrderStatus.CANCELLED, OrderStatus.RETURNED)) & ~Q(amount_paid=Decimal("0.00")))
    )
    return list(blocking.values_list("order_number", flat=True))


def get_own_orders(
    customer: Customer,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    fiscal_year: str | None = None,
    status: str | None = None,
) -> QuerySet[Order]:
    """ "My orders", newest first (idx_order_customer_time), optionally narrowed by
    placement date — Nepal-time days, ``date_to`` inclusive — or Nepali fiscal
    year, and by status."""
    queryset = _with_item_count(Order.objects.filter(customer=customer))
    if status:
        queryset = queryset.filter(status=status)
    queryset = narrow_to_window(
        queryset, field="created_at", date_from=date_from, date_to=date_to, fiscal_year=fiscal_year
    )
    return queryset.order_by("-created_at")


def get_own_order(customer: Customer, order_id: Any) -> Order | None:
    """Ownership-scoped: another customer's order is indistinguishable from absent."""
    return _order_base().filter(customer=customer, pk=order_id).first()


def get_own_order_by_number(customer: Customer, order_number: str) -> Order | None:
    """The caller's order with this number (exact, case-insensitive, spaces trimmed).

    Ownership-scoped like ``get_own_order``: another customer's number is
    indistinguishable from one that does not exist.
    """
    return _order_base().filter(customer=customer, order_number=order_number.strip().upper()).first()


def get_own_order_ref(customer: Customer, order_id: Any) -> Order | None:
    """``get_own_order`` without the detail graph: the order's id only, for a
    write view's 404/ownership check. Every order service re-reads the row
    under its own lock, so nothing it does needs the preloaded relations."""
    return Order.objects.filter(customer=customer, pk=order_id).only("id").first()


def get_order_ref_admin(order_id: Any) -> Order | None:
    """``get_order_admin`` without the detail graph (see ``get_own_order_ref``)."""
    return Order.objects.filter(pk=order_id).only("id").first()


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
    queryset = _with_item_count(_with_amount_paid(Order.objects.select_related("customer")))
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


# ---------------------------------------------------------------------------
# Sales reports (ROADMAP.md §16.1 — the owner's revenue definition)
#
# A sale is an order line whose order is not cancelled or returned (the
# statuses that give stock back). Revenue is the sum of line_total less each
# line's share of a coupon discount (owner decision 2026-12-08: net of coupons),
# VAT-inclusive and excluding the delivery fee. Units are the sum of quantity.
# Both are bucketed by the Nepal-time day the order was placed (created_at).
# ---------------------------------------------------------------------------

_ZERO = Decimal("0.00")
_CENT = Decimal("0.01")
# A line's revenue: what was charged for it after its coupon share.
_REVENUE = Sum(F("line_total") - F("discount_amount"), output_field=DecimalField(max_digits=12, decimal_places=2))


def report_window(days: int) -> tuple[date, date]:
    """The last ``days`` Nepal-time days, today included, as inclusive ``(first, last)``."""
    today = nepal_today()
    return today - timedelta(days=days - 1), today


def _sales_lines(date_from: date, date_to: date) -> QuerySet[OrderItem]:
    lines = OrderItem.objects.exclude(order__status__in=STOCK_RESTORING_STATUSES).order_by()
    return narrow_to_window(lines, field="order__created_at", date_from=date_from, date_to=date_to)


def _totals(lines: QuerySet[OrderItem]) -> dict[str, Any]:
    agg = lines.aggregate(
        revenue=_REVENUE, discount=Sum("discount_amount"), units=Sum("quantity"), orders=Count("order", distinct=True)
    )
    return {
        "revenue": agg["revenue"] or _ZERO,
        "discount": agg["discount"] or _ZERO,
        "units": agg["units"] or 0,
        "orders": agg["orders"],
    }


def _day_figures(day: date, *, stock_at_risk: int | None, totals: dict[str, Any] | None = None) -> dict[str, Any]:
    """One day's figures; ``totals`` is that day's row of the report series when
    the day is inside the window (same lines, same NPT day), so it is not
    aggregated a second time."""
    figures = dict(totals) if totals is not None else _totals(_sales_lines(day, day))
    figures["average_order"] = (figures["revenue"] / figures["orders"]).quantize(_CENT) if figures["orders"] else None
    figures["stock_at_risk"] = stock_at_risk
    figures["product_views"] = count_product_views(date_from=day, date_to=day)
    return figures


def trading_report(*, days: int) -> dict[str, Any]:
    """Per-day series, today against yesterday, and orders by channel for the window.

    ``stock_at_risk`` is today's live count of low-stock variants; yesterday's
    is the closing count inventory recorded for that day, or None when no
    snapshot was taken. ``product_views`` is inventory's anonymous per-day
    count of product-page opens, signed in or not.
    """
    date_from, date_to = report_window(days)
    yesterday = date_to - timedelta(days=1)
    lines = _sales_lines(date_from, date_to)
    per_day = {
        row["day"]: row
        for row in lines.annotate(day=TruncDate("order__created_at", tzinfo=NEPAL_TZ))
        .values("day")
        .annotate(
            revenue=_REVENUE,
            discount=Sum("discount_amount"),
            units=Sum("quantity"),
            orders=Count("order", distinct=True),
        )
    }
    series = []
    for offset in range(days):
        day = date_from + timedelta(days=offset)
        row = per_day.get(day, {})
        series.append(
            {
                "date": day,
                "revenue": row.get("revenue") or _ZERO,
                "discount": row.get("discount") or _ZERO,
                "orders": row.get("orders", 0),
                "units": row.get("units") or 0,
            }
        )
    in_window = {row["date"]: {key: row[key] for key in ("revenue", "discount", "units", "orders")} for row in series}
    channel_rows = {
        row["order__channel"]: row
        for row in lines.values("order__channel").annotate(orders=Count("order", distinct=True), revenue=_REVENUE)
    }
    by_channel = [
        {
            "channel": channel,
            "orders": channel_rows.get(channel, {}).get("orders", 0),
            "revenue": channel_rows.get(channel, {}).get("revenue") or _ZERO,
        }
        for channel in OrderChannel.values
    ]
    return {
        "date_from": date_from,
        "date_to": date_to,
        "days": days,
        "series": series,
        "today": _day_figures(date_to, stock_at_risk=count_stock_at_risk(), totals=in_window.get(date_to)),
        "yesterday": _day_figures(
            yesterday, stock_at_risk=get_stock_risk_snapshot(yesterday), totals=in_window.get(yesterday)
        ),
        "by_channel": by_channel,
    }


def top_sellers_report(*, days: int, limit: int) -> dict[str, Any]:
    """Best-selling variants in the window by units, then revenue. SKU and product name are live."""
    date_from, date_to = report_window(days)
    rows = (
        _sales_lines(date_from, date_to)
        .values("variant_id", "variant__sku", "variant__product_id", "variant__product__name")
        .annotate(units=Sum("quantity"), revenue=_REVENUE)
        .order_by("-units", "-revenue", "variant__sku")[:limit]
    )
    return {
        "date_from": date_from,
        "date_to": date_to,
        "days": days,
        "rows": [
            {
                "variant": row["variant_id"],
                "sku": row["variant__sku"],
                "product": row["variant__product_id"],
                "product_name": row["variant__product__name"],
                "units": row["units"],
                "revenue": row["revenue"],
            }
            for row in rows
        ],
    }


def public_bestseller_product_ids(*, days: int, limit: int) -> list[Any]:
    """Ids of the storefront-visible products that sold the most units in the
    last ``days`` Nepal-time days, best first (units, then revenue, then id).

    The §16.1 sales rule (``_sales_lines``: cancelled and returned orders do
    not count) grouped by product rather than variant, restricted to what the
    storefront may show. One grouped query; the figures never leave here.
    """
    date_from, date_to = report_window(days)
    rows = (
        _sales_lines(date_from, date_to)
        .filter(publicly_visible_q("variant__product__"))
        .values("variant__product_id")
        .annotate(units=Sum("quantity"), revenue=_REVENUE)
        .order_by("-units", "-revenue", "variant__product_id")[:limit]
    )
    return [row["variant__product_id"] for row in rows]


def orders_summary() -> dict[str, Any]:
    """Board tiles in one read: counts per status and per payment status, and money owed.

    Money owed is the sum of ``grand_total − net payments`` over orders that
    are unpaid or partial and not cancelled or returned (owner definition,
    ROADMAP.md §16.1). It is computed set-based — Σ grand_total over those
    orders minus Σ amount over their payments — rather than a net-paid
    subquery per order: the two are equal term by term.
    """
    by_status = dict.fromkeys(OrderStatus.values, 0)
    by_status.update(
        {row["status"]: row["n"] for row in Order.objects.order_by().values("status").annotate(n=Count("id"))}
    )
    by_payment = dict.fromkeys(PaymentStatus.values, 0)
    by_payment.update(
        {
            row["payment_status"]: row["n"]
            for row in Order.objects.order_by().values("payment_status").annotate(n=Count("id"))
        }
    )
    owing = (
        Order.objects.order_by()
        .exclude(status__in=STOCK_RESTORING_STATUSES)
        .filter(payment_status__in=[PaymentStatus.UNPAID, PaymentStatus.PARTIAL])
    )
    owed = owing.aggregate(grand=Sum("grand_total"), orders=Count("id"))
    paid = PaymentRecord.objects.filter(order__in=owing.values("pk")).aggregate(total=Sum("amount"))["total"]
    return {
        "orders_by_status": by_status,
        "orders_by_payment_status": by_payment,
        "owed_total": (owed["grand"] or _ZERO) - (paid or _ZERO),
        "owed_orders": owed["orders"],
    }


def product_sales_report(*, days: int, product_ids: list[Any]) -> dict[str, Any]:
    """Units and revenue per requested product in the window; products with no sales read zero."""
    date_from, date_to = report_window(days)
    found = {
        row["variant__product_id"]: row
        for row in _sales_lines(date_from, date_to)
        .filter(variant__product_id__in=product_ids)
        .values("variant__product_id")
        .annotate(units=Sum("quantity"), revenue=_REVENUE)
    }
    return {
        "date_from": date_from,
        "date_to": date_to,
        "days": days,
        "rows": [
            {
                "product": product_id,
                "units": found.get(product_id, {}).get("units") or 0,
                "revenue": found.get(product_id, {}).get("revenue") or _ZERO,
            }
            for product_id in product_ids
        ],
    }


def product_stats_report(*, product_id: Any) -> dict[str, Any]:
    """One product's units and revenue over the 14- and 30-day windows, and when it last sold."""
    windows = []
    for days in PRODUCT_STATS_WINDOWS:
        date_from, date_to = report_window(days)
        totals = _totals(_sales_lines(date_from, date_to).filter(variant__product_id=product_id))
        windows.append({"days": days, "units": totals["units"], "revenue": totals["revenue"]})
    last_sold_at = (
        OrderItem.objects.exclude(order__status__in=STOCK_RESTORING_STATUSES)
        .filter(variant__product_id=product_id)
        .aggregate(last=Max("order__created_at"))["last"]
    )
    return {"product": product_id, "windows": windows, "last_sold_at": last_sold_at}


def brand_sales_report(*, days: int) -> dict[str, Any]:
    """Units and revenue per brand in the window, highest revenue first. Brands without sales are absent."""
    date_from, date_to = report_window(days)
    rows = (
        _sales_lines(date_from, date_to)
        .values("variant__product__brand_id", "variant__product__brand__name")
        .annotate(units=Sum("quantity"), revenue=_REVENUE)
        .order_by("-revenue", "variant__product__brand__name")
    )
    return {
        "date_from": date_from,
        "date_to": date_to,
        "days": days,
        "rows": [
            {
                "brand": row["variant__product__brand_id"],
                "brand_name": row["variant__product__brand__name"],
                "units": row["units"],
                "revenue": row["revenue"],
            }
            for row in rows
        ],
    }


def customer_stats_report(*, customer: Customer) -> dict[str, Any]:
    """A customer's order count and spend (the revenue rule) and when they last ordered (any status)."""
    kept = Order.objects.filter(customer=customer).exclude(status__in=STOCK_RESTORING_STATUSES)
    spent = OrderItem.objects.filter(order__in=kept).aggregate(total=_REVENUE)["total"] or _ZERO
    last_order_at: datetime | None = Order.objects.filter(customer=customer).aggregate(last=Max("created_at"))["last"]
    return {
        "customer": customer.id,
        "order_count": kept.count(),
        "total_spent": spent,
        "last_order_at": last_order_at,
    }


def customers_with_delivered_product(product_id: Any, customer_ids: list[Any]) -> set[Any]:
    """The customers among ``customer_ids`` holding an order in status
    ``delivered`` that contains the product — the review list's "verified
    buyer". Registered with customers at start-up (``apps.OrdersConfig``)."""
    return set(
        Order.objects.filter(
            status=OrderStatus.DELIVERED, customer_id__in=customer_ids, items__variant__product_id=product_id
        )
        .values_list("customer_id", flat=True)
        .distinct()
    )
