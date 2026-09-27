"""Business logic for the orders app.

Placement is one transaction: allocate the order number (row-locked counter),
snapshot prices/address, create the order + items + opening log row, and
consume stock through the inventory app's oversell-guarded service — any
failure aborts the whole placement. Transitions go through the whitelist in
``constants.STATUS_MACHINE`` only; every transition writes one log row, and
staff-side actions additionally emit to the central audit.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from audit.services import record_event
from core.nepal.calendar import nepal_today
from customers.constants import ActivityEventType
from customers.models import Address, Customer
from customers.services import log_activity
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from inventory.constants import ProductStatus
from inventory.exceptions import StockError
from inventory.models import ProductVariant
from inventory.services import consume_stock_for_sale, restore_stock

from orders import mail as order_mail
from orders.constants import (
    CART_ITEM_MAX_QUANTITY,
    ORDER_NUMBER_PREFIX,
    STATUS_MACHINE,
    STOCK_RESTORING_STATUSES,
    VAT_RATE,
    CartAddMode,
    CartLineUnavailableReason,
    ErrorCode,
    LogActorType,
    OrderChannel,
    OrderStatus,
    PaymentStatus,
)
from orders.exceptions import CartError, CheckoutError, TransitionError
from orders.models import Cart, CartItem, Order, OrderCounter, OrderItem, OrderStatusLog, PaymentRecord

_TWO_PLACES = Decimal("0.01")


def variant_lock_key(variant_id: Any) -> str:
    """The one order every multi-variant stock path locks variant rows in.

    Each inventory stock hook takes the variant's row lock, so a transaction
    that touches several variants acquires them in the order it calls the hook.
    Placement, cancel/return restock, and any future path must all sort by this
    key; two paths that disagree deadlock against each other on PostgreSQL
    (``docs/DEBUG_HISTORY.md``, 2026-09-27).
    """
    return str(variant_id)


def _staff_audit(actor: Any, action: str, order: Order, summary: str, **extra: Any) -> None:
    record_event(
        app_label="orders",
        action=action,
        entity_type="order",
        entity_id=str(order.id),
        actor_type="admin",
        actor_id=getattr(actor, "id", None),
        actor_label=getattr(actor, "username", ""),
        summary=summary,
        **extra,
    )


def _log(
    order: Order, *, from_status: str, to_status: str, actor_type: str, actor_label: str, note: str = ""
) -> OrderStatusLog:
    return OrderStatusLog.objects.create(
        order=order,
        from_status=from_status,
        to_status=to_status,
        actor_type=actor_type,
        actor_label=actor_label,
        note=note,
    )


# ---------------------------------------------------------------------------
# Cart
# ---------------------------------------------------------------------------


def get_or_create_cart(customer: Customer) -> Cart:
    cart, _created = Cart.objects.get_or_create(customer=customer)
    return cart


def _require_orderable(variant: ProductVariant) -> None:
    if not variant.is_active or variant.product.status != ProductStatus.PUBLISHED:
        raise CartError("This item is not available to order.", code=ErrorCode.CART_ITEM_UNAVAILABLE)


def _validate_quantity(quantity: int) -> None:
    if not 1 <= quantity <= CART_ITEM_MAX_QUANTITY:
        raise CartError(
            f"Quantity must be between 1 and {CART_ITEM_MAX_QUANTITY}.",
            code=ErrorCode.CART_QUANTITY_INVALID,
        )


@transaction.atomic
def add_cart_item(
    *, customer: Customer, variant: ProductVariant, quantity: int, mode: str = CartAddMode.SET
) -> CartItem:
    """Add a variant. An already-carted variant's quantity is replaced
    (``set``, the default) or raised by ``quantity`` (``increment``).

    The existing row is locked before it is read, so two tabs incrementing at
    once both count. The resulting quantity must stay within 1–20.
    """
    _validate_quantity(quantity)
    _require_orderable(variant)
    cart = get_or_create_cart(customer)
    item, created = CartItem.objects.get_or_create(cart=cart, variant=variant, defaults={"quantity": quantity})
    if not created:
        item = CartItem.objects.select_for_update().get(pk=item.pk)
        new_quantity = item.quantity + quantity if mode == CartAddMode.INCREMENT else quantity
        _validate_quantity(new_quantity)
        item.quantity = new_quantity
        item.save(update_fields=["quantity", "updated_at"])
    return item


def update_cart_item(*, item: CartItem, quantity: int) -> CartItem:
    _validate_quantity(quantity)
    item.quantity = quantity
    item.save(update_fields=["quantity", "updated_at"])
    return item


def remove_cart_item(*, item: CartItem) -> None:
    item.delete()


def clear_cart(*, customer: Customer) -> int:
    """Remove every line of the customer's cart; returns how many there were."""
    deleted, _ = CartItem.objects.filter(cart__customer=customer).delete()
    return deleted


@transaction.atomic
def reorder(*, customer: Customer, order: Order) -> list[dict[str, Any]]:
    """Put an earlier order's lines back in the customer's cart.

    Each line whose variant can still be ordered (active, on a published
    product) is added to the cart with the ordered quantity on top of any
    quantity already carted, capped at ``CART_ITEM_MAX_QUANTITY``. Stock is not
    reserved or checked here: an out-of-stock line is carted and shows
    ``insufficient_stock``, as checkout would. Returns the lines that were
    left out, each ``{variant, product_name, reason}``.
    """
    cart = get_or_create_cart(customer)
    skipped: list[dict[str, Any]] = []
    for line in order.items.select_related("variant__product").order_by("variant_id"):
        variant = line.variant
        if not variant.is_active or variant.product.status != ProductStatus.PUBLISHED:
            reason = (
                CartLineUnavailableReason.INACTIVE if not variant.is_active else CartLineUnavailableReason.UNPUBLISHED
            )
            skipped.append({"variant": str(variant.id), "product_name": line.product_name, "reason": reason})
            continue
        item, created = CartItem.objects.get_or_create(
            cart=cart, variant=variant, defaults={"quantity": min(line.quantity, CART_ITEM_MAX_QUANTITY)}
        )
        if not created:
            item = CartItem.objects.select_for_update().get(pk=item.pk)
            item.quantity = min(item.quantity + line.quantity, CART_ITEM_MAX_QUANTITY)
            item.save(update_fields=["quantity", "updated_at"])
    return skipped


# ---------------------------------------------------------------------------
# Placement
# ---------------------------------------------------------------------------


def _allocate_order_number() -> str:
    """Next sequential number for the current year, under a row lock.

    The year is the Gregorian year **in Nepal time** (§39.5). With the UTC
    clock, an order placed between 00:00 and 05:45 NPT on 1 January carried
    the previous year's number.
    """
    year = nepal_today().year
    counter, _created = OrderCounter.objects.get_or_create(year=year)
    counter = OrderCounter.objects.select_for_update().get(pk=counter.pk)
    counter.last_value += 1
    counter.save(update_fields=["last_value", "updated_at"])
    return f"{ORDER_NUMBER_PREFIX}-{year}-{counter.last_value:06d}"


def snapshot_address(address: Address) -> dict[str, str]:
    return {
        "label": address.label,
        "recipient_name": address.recipient_name,
        "phone": address.phone,
        "street": address.street,
        "city": address.city,
        "district": address.district,
        "landmark": address.landmark,
    }


def _build_order(
    *,
    customer: Customer | None,
    lines: list[tuple[ProductVariant, int]],
    shipping_address: dict[str, str],
    billing_address: dict[str, str] | None,
    channel: str,
    customer_note: str,
    placed_by: Any | None,
    actor_type: str,
    actor_label: str,
) -> Order:
    """Shared placement core (checkout + staff-placed orders). Caller-validated
    lines; runs inside one transaction; variants locked in ``variant_lock_key``
    order by the per-line stock consumption (inventory's row lock)."""
    subtotal = Decimal("0.00")
    for variant, quantity in lines:
        subtotal += (variant.price * quantity).quantize(_TWO_PLACES)
    vat_amount = (subtotal * VAT_RATE / (1 + VAT_RATE)).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)
    order = Order.objects.create(
        order_number=_allocate_order_number(),
        customer=customer,
        channel=channel,
        shipping_address=shipping_address,
        billing_address=billing_address,
        subtotal=subtotal,
        vat_amount=vat_amount,
        grand_total=subtotal,  # delivery_fee starts at 0
        customer_note=customer_note,
        placed_by=placed_by,
    )
    # Stable lock order prevents deadlock with concurrent placements and restocks.
    for variant, quantity in sorted(lines, key=lambda pair: variant_lock_key(pair[0].id)):
        try:
            consume_stock_for_sale(variant=variant, quantity=quantity, order_reference=order.order_number)
        except StockError as exc:
            raise CheckoutError(
                f"Insufficient stock for {variant.sku}.",
                code=ErrorCode.CHECKOUT_STOCK_INSUFFICIENT,
                details={"sku": [variant.sku]},
            ) from exc
    OrderItem.objects.bulk_create(
        [
            OrderItem(
                order=order,
                variant=variant,
                product_name=variant.product.name,
                variant_suffix=variant.name_suffix,
                sku=variant.sku,
                unit_price=variant.price,
                quantity=quantity,
                line_total=(variant.price * quantity).quantize(_TWO_PLACES),
            )
            for variant, quantity in lines
        ]
    )
    _log(order, from_status="", to_status=OrderStatus.PENDING, actor_type=actor_type, actor_label=actor_label)
    if customer is not None:
        log_activity(
            customer=customer,
            event_type=ActivityEventType.ORDER_PLACED,
            metadata={
                "order_number": order.order_number,
                "grand_total": str(order.grand_total),
            },
        )
        order_mail.order_placed(order)
    return order


@transaction.atomic
def checkout(
    *,
    customer: Customer,
    address: Address,
    customer_note: str = "",
    expected_total: Decimal | None = None,
    billing_address: Address | None = None,
) -> Order:
    """Turn the customer's cart into an order.

    ``billing_address`` is an optional second address from the same book; it is
    snapshotted like the shipping address. None, or the shipping address itself,
    is stored as null ("same as shipping").

    ``expected_total`` is the cart total the client last showed the shopper;
    if live prices have drifted, placement is refused with the current total
    in ``details`` so the client re-confirms (concepts/orders.txt flow 1).

    The cart row is locked for the whole placement. Without the lock two
    concurrent calls — a double-clicked button, a client retry after a slow
    response — both read the same items and both place a full order, consuming
    stock twice. Holding the lock serializes them, so the loser reads the
    emptied cart and is refused with ``CART_EMPTY`` instead. See
    ``docs/DEBUG_HISTORY.md`` (2026-08-18).
    """
    if customer.email_verified_at is None:
        # Order and payment mail must reach the customer, and an address nobody
        # has proven might not be theirs (concepts/orders.txt, revision 2026-09-26).
        raise CheckoutError(
            "Confirm your email address before placing an order.", code=ErrorCode.CHECKOUT_EMAIL_UNVERIFIED
        )
    cart = get_or_create_cart(customer)
    cart = Cart.objects.select_for_update().get(pk=cart.pk)
    items = list(cart.items.select_related("variant", "variant__product"))
    if not items:
        raise CheckoutError("The cart is empty.", code=ErrorCode.CART_EMPTY)
    if address.customer_id != customer.id:
        raise CheckoutError("Address does not belong to this customer.", code=ErrorCode.CHECKOUT_ADDRESS_INVALID)
    if billing_address is not None and billing_address.customer_id != customer.id:
        raise CheckoutError(
            "Billing address does not belong to this customer.",
            code=ErrorCode.CHECKOUT_ADDRESS_INVALID,
            details={"billing_address": ["Choose an address from your address book."]},
        )
    billing_snapshot = (
        snapshot_address(billing_address) if billing_address is not None and billing_address.pk != address.pk else None
    )
    lines: list[tuple[ProductVariant, int]] = []
    for item in items:
        _require_orderable_checkout(item.variant)
        lines.append((item.variant, item.quantity))
    if expected_total is not None:
        live_total = sum((variant.price * quantity for variant, quantity in lines), Decimal("0.00"))
        if live_total.quantize(_TWO_PLACES) != expected_total.quantize(_TWO_PLACES):
            raise CheckoutError(
                "Prices changed since the cart was shown.",
                code=ErrorCode.CHECKOUT_PRICE_CHANGED,
                details={"current_total": [str(live_total.quantize(_TWO_PLACES))]},
            )
    order = _build_order(
        customer=customer,
        lines=lines,
        shipping_address=snapshot_address(address),
        billing_address=billing_snapshot,
        channel=OrderChannel.ONLINE,
        customer_note=customer_note,
        placed_by=None,
        actor_type=LogActorType.CUSTOMER,
        actor_label=customer.email,
    )
    cart.items.all().delete()
    return order


def _require_orderable_checkout(variant: ProductVariant) -> None:
    if not variant.is_active or variant.product.status != ProductStatus.PUBLISHED:
        raise CheckoutError(
            f"{variant.sku} is no longer available.",
            code=ErrorCode.CART_ITEM_UNAVAILABLE,
            details={"sku": [variant.sku]},
        )


@transaction.atomic
def place_order_for_customer(
    *,
    actor: Any,
    customer: Customer | None,
    items: list[tuple[ProductVariant, int]],
    shipping_address: dict[str, str],
    channel: str,
    customer_note: str = "",
) -> Order:
    """Staff-placed order (phone / walk-in): the same core as checkout, audited.

    ``customer`` may be None only for a walk-in counter sale. The order then has
    no customer, appears in no one's "my orders", and writes no customer
    activity. The database enforces the same rule
    (``chk_order_customer_or_walk_in``).
    """
    if customer is None and channel != OrderChannel.WALK_IN:
        raise CheckoutError(
            "A customer is required unless the sale is walk-in.",
            code=ErrorCode.PLACE_CUSTOMER_REQUIRED,
            details={"customer": ["Required unless the channel is walk_in."]},
        )
    if not items:
        raise CheckoutError("At least one item is required.", code=ErrorCode.PLACE_ITEMS_INVALID)
    for variant, quantity in items:
        _validate_quantity(quantity)
        _require_orderable_checkout(variant)
    order = _build_order(
        customer=customer,
        lines=items,
        shipping_address=shipping_address,
        billing_address=None,
        channel=channel,
        customer_note=customer_note,
        placed_by=actor,
        actor_type=LogActorType.STAFF,
        actor_label=getattr(actor, "username", ""),
    )
    who = customer.email if customer is not None else "a walk-in customer"
    _staff_audit(actor, "order_placed_by_staff", order, f"Placed {order.order_number} for {who}.")
    return order


# ---------------------------------------------------------------------------
# Transitions
# ---------------------------------------------------------------------------


@transaction.atomic
def transition_order(
    *,
    order: Order,
    to_status: str,
    actor_type: str,
    actor_label: str,
    actor: Any | None = None,
    note: str = "",
) -> Order:
    """Drive the status machine (whitelist-enforced; actor-gated; logged)."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    allowed = STATUS_MACHINE.get(order.status, {})
    if to_status not in allowed:
        raise TransitionError(
            f"Cannot move an order from {order.status} to {to_status}.",
            code=ErrorCode.ORDER_TRANSITION_INVALID,
        )
    if allowed[to_status] == "staff" and actor_type != LogActorType.STAFF:
        raise TransitionError("This transition is staff-only.", code=ErrorCode.ORDER_TRANSITION_FORBIDDEN)
    from_status = order.status
    order.status = to_status
    update_fields = ["status", "updated_at"]
    now = timezone.now()
    if to_status == OrderStatus.DELIVERED and order.delivered_at is None:
        order.delivered_at = now
        update_fields.append("delivered_at")
    if to_status in (OrderStatus.CANCELLED, OrderStatus.RETURNED):
        order.closed_at = now
        update_fields.append("closed_at")
    order.save(update_fields=update_fields)
    if to_status in STOCK_RESTORING_STATUSES:
        # Same lock order as placement, not cart order: a restock walking items
        # B-then-A against a checkout locking A-then-B deadlocks.
        items = sorted(order.items.select_related("variant"), key=lambda item: variant_lock_key(item.variant_id))
        for item in items:
            restore_stock(variant=item.variant, quantity=item.quantity, order_reference=order.order_number)
        _derive_payment_status(order)
    log = _log(
        order,
        from_status=from_status,
        to_status=to_status,
        actor_type=actor_type,
        actor_label=actor_label,
        note=note,
    )
    # Queued in this transaction: no email for a change that rolls back.
    order_mail.order_transitioned(order, from_status=from_status, to_status=to_status, log_id=log.id, note=note)
    if actor_type == LogActorType.STAFF and actor is not None:
        _staff_audit(
            actor,
            "order_transitioned",
            order,
            f"{order.order_number}: {from_status} → {to_status}.",
            reason=note,
        )
    return order


@transaction.atomic
def set_delivery_fee(*, actor: Any, order: Order, delivery_fee: Decimal, note: str = "") -> Order:
    """Staff sets the delivery fee while the order is still pending/confirmed."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status not in (OrderStatus.PENDING, OrderStatus.CONFIRMED):
        raise TransitionError("The delivery fee is locked once processing starts.", code=ErrorCode.ORDER_FEE_LOCKED)
    previous_fee = order.delivery_fee
    order.delivery_fee = delivery_fee.quantize(_TWO_PLACES)
    order.grand_total = (order.subtotal + order.delivery_fee).quantize(_TWO_PLACES)
    order.save(update_fields=["delivery_fee", "grand_total", "updated_at"])
    _derive_payment_status(order)
    log = _log(
        order,
        from_status=order.status,
        to_status=order.status,
        actor_type=LogActorType.STAFF,
        actor_label=getattr(actor, "username", ""),
        note=note or f"Delivery fee set to {order.delivery_fee}.",
    )
    _staff_audit(actor, "order_fee_set", order, f"{order.order_number}: delivery fee {order.delivery_fee}.")
    if order.delivery_fee != previous_fee:
        order_mail.delivery_fee_set(order, log_id=log.id, note=log.note)
    return order


@transaction.atomic
def set_staff_note(*, actor: Any, order: Order, staff_note: str) -> Order:
    """Overwrite the order's internal note (any status); audited with old and new text.

    Staff-only and never shown to the customer, so it writes no timeline row.
    The previous text is kept in the audit event, since the column holds only
    the current version.
    """
    order = Order.objects.select_for_update().get(pk=order.pk)
    previous = order.staff_note
    if staff_note == previous:
        return order
    order.staff_note = staff_note
    order.save(update_fields=["staff_note", "updated_at"])
    _staff_audit(
        actor,
        "order_staff_note_set",
        order,
        f"{order.order_number}: staff note updated.",
        changes={"staff_note": {"from": previous, "to": staff_note}},
    )
    return order


# ---------------------------------------------------------------------------
# Payments
# ---------------------------------------------------------------------------


def _derive_payment_status(order: Order) -> None:
    net = order.payments.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    had_payments = order.payments.filter(amount__gt=0).exists()
    if net <= 0:
        derived = (
            PaymentStatus.REFUNDED
            if had_payments and order.status in (OrderStatus.CANCELLED, OrderStatus.RETURNED)
            else PaymentStatus.UNPAID
        )
    elif net < order.grand_total:
        derived = PaymentStatus.PARTIAL
    else:
        derived = PaymentStatus.PAID
    if derived != order.payment_status:
        order.payment_status = derived
        order.save(update_fields=["payment_status", "updated_at"])


def _check_reversal(*, order: Order, amount: Decimal, method: str, reverses: PaymentRecord) -> None:
    """The rules a linked reversal must satisfy. Called with the order row locked."""

    def refuse(message: str) -> None:
        raise TransitionError(message, code=ErrorCode.PAYMENT_REVERSAL_INVALID)

    if reverses.order_id != order.id:
        refuse("The payment being reversed belongs to another order.")
    if reverses.amount <= 0:
        refuse("Only a positive payment can be reversed.")
    if amount >= 0:
        refuse("A reversal must be a negative amount.")
    if method != reverses.method:
        refuse(f"A reversal must use the original payment's method ({reverses.method}).")
    already = reverses.reversals.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    remaining = reverses.amount + already  # `already` is negative
    if -amount > remaining:
        refuse(f"Only {remaining} of that payment is left to reverse.")


@transaction.atomic
def record_payment(
    *,
    actor: Any,
    order: Order,
    amount: Decimal,
    method: str,
    reference: str = "",
    reverses: PaymentRecord | None = None,
    note: str = "",
) -> PaymentRecord:
    """Append one payment fact (negative = refund); payment_status re-derives.

    The order row is re-fetched under a lock: deriving from a caller-held stale
    instance (e.g. status changed since it was loaded) would mis-derive.

    ``reverses`` links a refund to the payment it undoes (``_check_reversal``):
    - the amount must be negative;
    - the original must be a positive payment on this order, with the same method;
    - all reversals of one payment together may not exceed it.

    The order lock serializes concurrent reversals of the same payment. An
    unlinked negative amount is still accepted as a general refund or correction.
    """
    if amount == 0:
        raise TransitionError("Amount must not be zero.", code=ErrorCode.PAYMENT_AMOUNT_INVALID)
    order = Order.objects.select_for_update().get(pk=order.pk)
    amount = amount.quantize(_TWO_PLACES)
    if reverses is not None:
        _check_reversal(order=order, amount=amount, method=method, reverses=reverses)
    payment = PaymentRecord.objects.create(
        order=order,
        amount=amount,
        method=method,
        reference=reference,
        reverses=reverses,
        note=note,
        recorded_by=actor,
    )
    _derive_payment_status(order)
    order_mail.payment_recorded(order, payment)
    _staff_audit(
        actor,
        "payment_recorded",
        order,
        f"{order.order_number}: {payment.amount} via {method}.",
        metadata={"reference": reference, "reverses": str(reverses.id) if reverses else None},
    )
    return payment
