"""Order lifecycle email to the customer (ROADMAP.md §17, Phase 4).

Each message is rendered now and queued in the notifications outbox inside
the transaction that caused it, so an email exists if and only if the change
committed; the notifications worker sends it. Every message has an idempotency
key built from the order and the event row (``order:<id>:<event>:<seq>``), so
the same event can never mail twice.

Mail goes only to a customer whose email is verified and who has not deleted
the account. A walk-in sale with no customer sends nothing. Staff get no
alerts from this module (owner decision, concepts/notifications.txt).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal
from typing import Any

from core.nepal.calendar import to_bs
from core.nepal.constants import NEPAL_TZ
from django.conf import settings
from notifications.constants import EmailCategory
from notifications.services import queue_email

from orders import selectors
from orders.constants import OrderStatus, PaymentMethod
from orders.models import Order, PaymentRecord

# Event keys, in the order a customer meets them.
PLACED = "placed"
CONFIRMED = "confirmed"
SHIPPED = "shipped"
DELIVERED = "delivered"
CANCELLED = "cancelled"
RETURN_REQUESTED = "return_requested"
RETURN_APPROVED = "return_approved"
RETURN_REJECTED = "return_rejected"
DELIVERY_FEE_SET = "delivery_fee_set"
PAYMENT_RECEIVED = "payment_received"
REFUND_ISSUED = "refund_issued"

# Fixed wording per event; nothing a user typed goes into a subject.
_COPY: dict[str, tuple[str, str]] = {
    PLACED: ("We received your order", "We will email you again when it is confirmed."),
    CONFIRMED: ("Your order is confirmed", "We are getting it ready."),
    SHIPPED: ("Your order is on its way", "It has left the store and is on its way to you."),
    DELIVERED: ("Your order was delivered", "Thank you for shopping with us."),
    CANCELLED: ("Your order was cancelled", "Any stock it held has been released."),
    RETURN_REQUESTED: ("We received your return request", "We will email you when it has been reviewed."),
    RETURN_APPROVED: ("Your return was approved", "Any refund due will follow in a separate email."),
    RETURN_REJECTED: ("Your return request was declined", "The order stays delivered."),
    DELIVERY_FEE_SET: ("Your delivery fee was updated", "Your order total below now includes it."),
    PAYMENT_RECEIVED: ("Payment received", "Thank you. Here is your receipt."),
    REFUND_ISSUED: ("Refund issued", "A refund was recorded for your order."),
}

# The customer-facing transitions and the event each one sends. Moving to
# processing sends nothing: it is an internal step.
_TRANSITION_EVENTS: dict[tuple[str | None, str], str] = {
    (None, OrderStatus.CONFIRMED): CONFIRMED,
    (None, OrderStatus.SHIPPED): SHIPPED,
    (None, OrderStatus.CANCELLED): CANCELLED,
    (None, OrderStatus.RETURN_REQUESTED): RETURN_REQUESTED,
    (None, OrderStatus.RETURNED): RETURN_APPROVED,
    (OrderStatus.SHIPPED, OrderStatus.DELIVERED): DELIVERED,
    (OrderStatus.RETURN_REQUESTED, OrderStatus.DELIVERED): RETURN_REJECTED,
}

# Set by ``suppressed()`` so the development demo seed can replay a history of
# orders without emailing its made-up shoppers. Never set in a request.
_SUPPRESSED: ContextVar[bool] = ContextVar("order_mail_suppressed", default=False)

_NAME_LIMIT = 40
_NOTE_LIMIT = 300


def event_for_transition(from_status: str, to_status: str) -> str | None:
    """The email a status change sends, or None."""
    return _TRANSITION_EVENTS.get((from_status, to_status)) or _TRANSITION_EVENTS.get((None, to_status))


def _recipient(order: Order) -> str | None:
    customer = order.customer
    if customer is None or customer.deleted_at is not None or customer.email_verified_at is None:
        return None
    return customer.email


def _when(moment: Any) -> str:
    """A Nepal-time date with its Bikram Sambat date alongside (§39.4)."""
    return f"{moment.astimezone(NEPAL_TZ).strftime('%d %b %Y')} ({to_bs(moment).display} BS)"


def _context(order: Order, event: str, *, note: str = "", payment: PaymentRecord | None = None) -> dict[str, Any]:
    headline, detail = _COPY[event]
    name = (order.customer.name if order.customer else "")[:_NAME_LIMIT]
    lines = [
        {
            "name": f"{item.product_name} {item.variant_suffix}".strip(),
            "quantity": item.quantity,
            "total": item.line_total,
        }
        for item in selectors.get_order_lines(order)
    ]
    context: dict[str, Any] = {
        "headline": headline,
        "detail": detail,
        "name": name,
        "order_number": order.order_number,
        "placed_on": _when(order.created_at),
        "lines": lines,
        "subtotal": order.subtotal,
        "coupon_code": order.coupon_code,
        "discount_amount": order.discount_amount if order.discount_amount > 0 else None,
        "delivery_fee": order.delivery_fee,
        "grand_total": order.grand_total,
        "note": note[:_NOTE_LIMIT],
        "order_url": f"{settings.STOREFRONT_BASE_URL}/account/orders/{order.id}",
    }
    if payment is not None:
        context["payment"] = {
            "amount": abs(payment.amount),
            "method": PaymentMethod(payment.method).label
            if payment.method in PaymentMethod.values
            else payment.method,
            "on": _when(payment.created_at),
            "reference": payment.reference[:100],
        }
    return context


@contextmanager
def suppressed() -> Iterator[None]:
    """Queue no order email inside this block (the demo seed only)."""
    token = _SUPPRESSED.set(True)
    try:
        yield
    finally:
        _SUPPRESSED.reset(token)


def _queue(order: Order, event: str, key: str, **context_extra: Any) -> None:
    if _SUPPRESSED.get():
        return
    to_email = _recipient(order)
    if to_email is None:
        return
    queue_email(
        template_key="order_update",
        category=EmailCategory.TRANSACTIONAL,
        to_email=to_email,
        context=_context(order, event, **context_extra),
        idempotency_key=key,
        account_type="customer",
        account_id=str(order.customer_id),
        entity_type="order",
        entity_id=str(order.id),
    )


def order_placed(order: Order) -> None:
    _queue(order, PLACED, f"order:{order.id}:{PLACED}")


def order_transitioned(order: Order, *, from_status: str, to_status: str, log_id: Any, note: str = "") -> None:
    event = event_for_transition(from_status, to_status)
    if event is not None:
        _queue(order, event, f"order:{order.id}:{event}:{log_id}", note=note)


def delivery_fee_set(order: Order, *, change_id: str, note: str = "") -> None:
    """The staff changed the delivery fee, so ``grand_total`` changed too.

    ``change_id`` names this change (the order's ``updated_at`` after the
    save): a fee change writes no status-log row to key on.
    """
    _queue(order, DELIVERY_FEE_SET, f"order:{order.id}:{DELIVERY_FEE_SET}:{change_id}", note=note)


def payment_recorded(order: Order, payment: PaymentRecord) -> None:
    event = PAYMENT_RECEIVED if payment.amount > Decimal("0") else REFUND_ISSUED
    _queue(order, event, f"order:{order.id}:{event}:{payment.id}", payment=payment)
