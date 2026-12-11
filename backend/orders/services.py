"""Business logic for the orders app.

Placement is one transaction: allocate the order number (row-locked counter),
snapshot prices/address, create the order + items + opening log row, and
consume stock through the inventory app's oversell-guarded service — any
failure aborts the whole placement. Transitions go through the whitelist in
``constants.STATUS_MACHINE`` only; every transition writes one log row, and
staff-side actions additionally emit to the central audit.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING, Any

from audit.services import record_event
from core.nepal.calendar import nepal_today
from customers.constants import ActivityEventType
from customers.selectors import lock_customer_for_update
from customers.services import log_activity
from django.db import transaction
from django.utils import timezone
from inventory.exceptions import StockError
from inventory.selectors import LiveDeal, effective_price, is_product_publicly_visible, live_deals
from inventory.services import consume_stock_for_sale, lock_variant_for_sale, published_product_cards, restore_stock
from promotions.services import CouponLine, CouponQuote, evaluate_coupon, record_redemption, reverse_redemption

from orders import mail as order_mail
from orders import selectors
from orders.constants import (
    CART_ITEM_MAX_QUANTITY,
    CLOSED_STATUSES,
    ORDER_NUMBER_PREFIX,
    RETURN_WINDOW_DAYS,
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
from orders.exceptions import CartError, CartItemGoneError, CheckoutError, TransitionError
from orders.models import Cart, CartItem, Order, OrderCounter, OrderItem, OrderStatusLog, PaymentRecord

# Annotations only: another app's model is never used at runtime here (§4).
if TYPE_CHECKING:
    from customers.models import Address, Customer
    from inventory.models import ProductVariant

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


def line_total(price: Decimal, quantity: int) -> Decimal:
    """One line's money: ``price × quantity`` to two places. The one place line
    and cart arithmetic is defined (cart lines, cart totals, the price-drift
    guard, placement subtotals and order lines)."""
    return (price * quantity).quantize(_TWO_PLACES)


def lines_total(lines: Iterable[tuple[Decimal, int]]) -> Decimal:
    """Sum of ``line_total`` over ``(price, quantity)`` pairs; ``0.00`` when empty."""
    return sum((line_total(price, quantity) for price, quantity in lines), Decimal("0.00"))


def deals_for(variants: Iterable[ProductVariant]) -> dict[Any, LiveDeal]:
    """The deals live now on ``variants`` (one read), for ``unit_price``."""
    return live_deals([variant.id for variant in variants])


def unit_price(variant: ProductVariant, deals: dict[Any, LiveDeal]) -> Decimal:
    """What one unit costs now: the live deal price when it is below the
    regular price, else the regular price. The one rule cart lines, the
    drift guard and placement share (concepts/promotions.txt, pricing rule 1)."""
    return effective_price(variant, deals)[0]


def priced_total(lines: list[tuple[ProductVariant, int]]) -> Decimal:
    """The total of ``(variant, quantity)`` lines at the prices charged now."""
    deals = deals_for(variant for variant, _quantity in lines)
    return lines_total((unit_price(variant, deals), quantity) for variant, quantity in lines)


def unorderable_reason(variant: ProductVariant, *, product_on_sale: bool) -> str | None:
    """Why a variant cannot be ordered now, or None — the one orderability rule.

    Used by add-to-cart, the cart line's ``unavailable_reason``, reorder,
    checkout and staff placement. ``product_on_sale`` is inventory's storefront
    rule (``inventory.selectors.publicly_visible_q``: published under an active
    brand, category and department), read from a selector annotation or
    ``is_product_publicly_visible``. Stock is a separate, later check.
    """
    if not variant.is_active:
        return CartLineUnavailableReason.INACTIVE
    if not product_on_sale:
        return CartLineUnavailableReason.UNPUBLISHED
    return None


def cart_line_unavailable_reason(item: CartItem) -> str | None:
    """Why checkout would refuse this cart line now, or None when it can be ordered.

    ``item.product_on_sale`` is annotated by the cart selectors
    (``selectors.get_cart_with_items`` / ``get_cart_item`` /
    ``get_cart_lines_for_checkout``).
    """
    reason = unorderable_reason(item.variant, product_on_sale=item.product_on_sale)
    if reason is not None:
        return reason
    if item.variant.stock_cached < item.quantity:
        return CartLineUnavailableReason.INSUFFICIENT_STOCK
    return None


def orderable_lines(items: Iterable[CartItem]) -> list[tuple[ProductVariant, int]]:
    """The ``(variant, quantity)`` of the cart lines checkout would accept now —
    what ``orderable_total`` and the coupon are measured over."""
    return [(item.variant, item.quantity) for item in items if cart_line_unavailable_reason(item) is None]


# ---------------------------------------------------------------------------
# Coupons (evaluated by the promotions app; concepts/promotions.txt rules 3–8)
# ---------------------------------------------------------------------------


def coupon_lines(lines: Iterable[tuple[ProductVariant, int]], deals: dict[Any, LiveDeal]) -> list[CouponLine]:
    """Lines as a coupon sees them: their total at the price charged now, and
    whether a live deal priced them (a coupon skips those, pricing rule 3)."""
    result = []
    for variant, quantity in lines:
        price, deal = effective_price(variant, deals)
        result.append(CouponLine(key=variant.id, amount=line_total(price, quantity), is_deal=deal is not None))
    return result


def quote_coupon(
    *,
    coupon_code: str,
    customer_id: Any,
    lines: list[tuple[ProductVariant, int]],
    deals: dict[Any, LiveDeal],
    lock: bool = False,
) -> CouponQuote | None:
    """The cart's coupon evaluated against ``lines`` now, or None without a code."""
    if not coupon_code:
        return None
    return evaluate_coupon(coupon_code, customer_id=customer_id, lines=coupon_lines(lines, deals), lock=lock)


def applied_discount(quote: CouponQuote | None) -> Decimal:
    """What the coupon takes off: its discount when it applies, else zero."""
    return quote.discount if quote is not None and quote.is_applicable else Decimal("0.00")


@transaction.atomic
def apply_coupon(*, customer: Customer, code: str) -> None:
    """Put a coupon code on the cart, refusing one that does not apply to it now
    with the reason's own ``PROMOTIONS_COUPON_*`` code (concepts/promotions.txt
    flow 3). A code already on the cart is replaced."""
    cart = _lock_cart(customer)
    items = selectors.get_cart_lines_for_checkout(cart)
    if not items:
        raise CartError("Add something to your cart before using a code.", code=ErrorCode.CART_EMPTY)
    lines = orderable_lines(items)
    quote = quote_coupon(coupon_code=code, customer_id=customer.id, lines=lines, deals=deals_for(v for v, _q in lines))
    assert quote is not None  # a non-empty code always gets a quote
    if not quote.is_applicable:
        details = {"code": [quote.message]}
        if quote.amount_needed is not None:
            details["amount_needed"] = [str(quote.amount_needed)]
        raise CartError(quote.message, code=quote.reason or ErrorCode.CART_EMPTY, details=details)
    cart.coupon_code = quote.code
    cart.save(update_fields=["coupon_code", "updated_at"])


@transaction.atomic
def remove_coupon(*, customer: Customer) -> None:
    """Take the coupon code off the cart (nothing happens without one)."""
    cart = _lock_cart(customer)
    if cart.coupon_code:
        cart.coupon_code = ""
        cart.save(update_fields=["coupon_code", "updated_at"])


def _require_orderable(variant: ProductVariant, *, product_on_sale: bool) -> None:
    if unorderable_reason(variant, product_on_sale=product_on_sale) is not None:
        raise CartError(
            f"{variant.sku} is not available to order.",
            code=ErrorCode.CART_ITEM_UNAVAILABLE,
            details={"sku": [variant.sku]},
        )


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


def _lock_cart(customer: Customer) -> Cart:
    """The customer's cart, row-locked for the rest of the transaction.

    Every cart write and checkout takes this lock, so they serialize: a line
    added in another tab while checkout runs waits for it, and lands in the
    emptied cart afterwards instead of being deleted unordered.
    """
    cart = get_or_create_cart(customer)
    return Cart.objects.select_for_update().get(pk=cart.pk)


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

    The cart row is locked first (``_lock_cart``), so two tabs incrementing at
    once both count and an add never races a checkout. The resulting quantity
    must stay within 1–20.
    """
    _validate_quantity(quantity)
    _require_orderable(variant, product_on_sale=is_product_publicly_visible(variant.product_id))
    cart = _lock_cart(customer)
    item, created = CartItem.objects.get_or_create(cart=cart, variant=variant, defaults={"quantity": quantity})
    if not created:
        item = CartItem.objects.select_for_update().get(pk=item.pk)
        new_quantity = item.quantity + quantity if mode == CartAddMode.INCREMENT else quantity
        _validate_quantity(new_quantity)
        item.quantity = new_quantity
        item.save(update_fields=["quantity", "updated_at"])
    return item


@transaction.atomic
def update_cart_item(*, item: CartItem, quantity: int) -> CartItem:
    """Set a line's quantity under the cart lock.

    The line may have gone since the caller read it — a checkout in another tab
    ordered and removed it. That is ``CartItemGoneError`` (the view's 404), not a
    failed save.
    """
    _validate_quantity(quantity)
    if Cart.objects.select_for_update().filter(pk=item.cart_id).first() is None:
        raise CartItemGoneError
    # Locked too: a remove from another tab that is still in flight is waited
    # for, and then reads as gone.
    current = CartItem.objects.select_for_update().filter(pk=item.pk).first()
    if current is None:
        raise CartItemGoneError
    current.quantity = quantity
    current.save(update_fields=["quantity", "updated_at"])
    return current


def remove_cart_item(*, item: CartItem) -> None:
    item.delete()


def clear_cart(*, customer: Customer) -> int:
    """Remove every line of the customer's cart; returns how many there were."""
    deleted, _ = CartItem.objects.filter(cart__customer=customer).delete()
    return deleted


@transaction.atomic
def reorder(*, customer: Customer, order: Order) -> list[dict[str, Any]]:
    """Put an earlier order's lines back in the customer's cart.

    Each line whose variant can still be ordered (``unorderable_reason``) is
    added to the cart with the ordered quantity on top of any quantity already
    carted, capped at ``CART_ITEM_MAX_QUANTITY``. The cart row is locked first,
    like every cart write. Stock is not
    reserved or checked here: an out-of-stock line is carted and shows
    ``insufficient_stock``, as checkout would. Returns the lines that were
    left out, each ``{variant, product_name, reason}``.
    """
    cart = _lock_cart(customer)
    skipped: list[dict[str, Any]] = []
    wanted: dict[Any, int] = {}  # variant id → ordered quantity, in lock order
    for line in selectors.get_order_lines_for_reorder(order):
        variant = line.variant
        reason = unorderable_reason(variant, product_on_sale=line.product_on_sale)
        if reason is not None:
            skipped.append({"variant": str(variant.id), "product_name": line.product_name, "reason": reason})
            continue
        wanted[variant.id] = wanted.get(variant.id, 0) + line.quantity
    if not wanted:
        return skipped
    # Set-based under the cart lock, which every cart write takes first, so no
    # other writer can add or change these lines meanwhile: one read of the
    # lines already carted, one insert, one update.
    carted = {item.variant_id: item for item in selectors.get_cart_items_for_update(cart, list(wanted))}
    now = timezone.now()
    new_items: list[CartItem] = []
    changed: list[CartItem] = []
    for variant_id, quantity in wanted.items():
        item = carted.get(variant_id)
        if item is None:
            new_items.append(
                CartItem(cart=cart, variant_id=variant_id, quantity=min(quantity, CART_ITEM_MAX_QUANTITY))
            )
        else:
            item.quantity = min(item.quantity + quantity, CART_ITEM_MAX_QUANTITY)
            item.updated_at = now  # bulk_update does not apply auto_now
            changed.append(item)
    CartItem.objects.bulk_create(new_items)
    CartItem.objects.bulk_update(changed, ["quantity", "updated_at"])
    return skipped


# ---------------------------------------------------------------------------
# Placement
# ---------------------------------------------------------------------------


def _allocate_order_number() -> str:
    """Next sequential number for the current year, under a row lock.

    The year is the Gregorian year **in Nepal time** (§39.5). With the UTC
    clock, an order placed between 00:00 and 05:45 NPT on 1 January carried
    the previous year's number.

    The lock is held until the placement commits, and every placement in the
    year shares the row, so call this only once every contended lock is
    already held (``_create_order`` locks the variants first; ROADMAP.md §3.5).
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
    deals: dict[Any, LiveDeal],
    shipping_address: dict[str, str],
    billing_address: dict[str, str] | None,
    channel: str,
    customer_note: str,
    placed_by: Any | None,
    actor_type: str,
    actor_label: str,
    coupon: CouponQuote | None = None,
) -> Order:
    """Shared placement core (checkout + staff-placed orders). Caller-validated
    lines; runs inside one transaction; variants locked in ``variant_lock_key``
    order by the per-line stock consumption (inventory's row lock).

    ``deals`` is the caller's one read of the live deals, so the lines are
    priced exactly as the caller's drift guard priced them. Each line
    snapshots the price charged, the regular price and the deal's campaign.

    ``coupon`` is the caller's evaluation of the cart's coupon over these same
    lines; when it applies, the order records its code and discount and each
    line its share (pricing rule 5). Prices include VAT, so VAT is taken from
    the amount after the discount."""
    priced = [(variant, quantity, *effective_price(variant, deals)) for variant, quantity in lines]
    subtotal = lines_total((price, quantity) for _variant, quantity, price, _deal in priced)
    discount = applied_discount(coupon)
    shares = coupon.allocations if coupon is not None and discount > 0 else {}
    taxable = subtotal - discount
    vat_amount = (taxable * VAT_RATE / (1 + VAT_RATE)).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)
    # Stable lock order prevents deadlock with concurrent placements and restocks.
    locking_order = sorted(lines, key=lambda pair: variant_lock_key(pair[0].id))
    # Every variant row first, the year's order counter last: a placement that
    # waits for a busy stock row must not hold the counter every other
    # placement needs (ROADMAP.md §3.5). From here to commit is only inserts.
    for variant, _quantity in locking_order:
        lock_variant_for_sale(variant=variant)
    order = Order.objects.create(
        order_number=_allocate_order_number(),
        customer=customer,
        channel=channel,
        shipping_address=shipping_address,
        billing_address=billing_address,
        subtotal=subtotal,
        coupon_code=coupon.code if coupon is not None and discount > 0 else "",
        discount_amount=discount,
        vat_amount=vat_amount,
        grand_total=taxable,  # delivery_fee starts at 0
        customer_note=customer_note,
        placed_by=placed_by,
    )
    for variant, quantity in locking_order:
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
                unit_price=price,
                regular_unit_price=variant.price,
                campaign_name=deal.campaign_name if deal else "",
                campaign_code=deal.campaign_code if deal else "",
                quantity=quantity,
                line_total=line_total(price, quantity),
                discount_amount=shares.get(variant.id, Decimal("0.00")),
            )
            for variant, quantity, price, deal in priced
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
    expected_total: Decimal,
    customer_note: str = "",
    billing_address: Address | None = None,
) -> Order:
    """Turn the customer's cart into an order.

    ``billing_address`` is an optional second address from the same book; it is
    snapshotted like the shipping address. None, or the shipping address itself,
    is stored as null ("same as shipping").

    ``expected_total`` (required, owner decision 2026-09-27) is the cart's
    ``payable_total`` the client last showed the shopper — the lines at the
    prices charged now, less the coupon discount. If anything moved it (a price,
    a deal starting or ending, the coupon ceasing to apply), placement is
    refused with the current total in ``details`` so the client re-confirms
    (concepts/orders.txt flow 1; concepts/promotions.txt pricing rule 7).

    A coupon on the cart is evaluated with its row locked, so two orders racing
    for its last use serialize; the use is recorded with the order (rule 8).

    The cart row is locked for the whole placement. Without the lock two
    concurrent calls — a double-clicked button, a client retry after a slow
    response — both read the same items and both place a full order, consuming
    stock twice. Holding the lock serializes them, so the loser reads the
    emptied cart and is refused with ``CART_EMPTY`` instead. See
    ``docs/DEBUG_HISTORY.md`` (2026-08-18).
    """
    # The customer row first, before the cart or any stock row: account deletion
    # takes the same lock (customers INTEGRATION.md §2). A deletion that committed
    # after this request authenticated is seen here and refused; one that starts
    # now waits, then finds this order among the account's open obligations.
    locked = lock_customer_for_update(customer.pk)
    if locked is None or locked.deleted_at is not None or not locked.is_active:
        raise CheckoutError("This account can no longer place orders.", code=ErrorCode.PLACE_CUSTOMER_INACTIVE)
    customer = locked
    if customer.email_verified_at is None:
        # Order and payment mail must reach the customer, and an address nobody
        # has proven might not be theirs (concepts/orders.txt, revision 2026-09-26).
        raise CheckoutError(
            "Confirm your email address before placing an order.", code=ErrorCode.CHECKOUT_EMAIL_UNVERIFIED
        )
    cart = _lock_cart(customer)
    items = selectors.get_cart_lines_for_checkout(cart)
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
        _require_orderable(item.variant, product_on_sale=item.product_on_sale)
        lines.append((item.variant, item.quantity))
    for variant, quantity in lines:
        # A line the cart already shows as short of stock is left out of its
        # payable_total, so the drift guard below would misreport it as a price
        # change. Refuse it as what it is; the locked consume in _build_order
        # still catches stock that runs out after this read.
        if variant.stock_cached < quantity:
            raise CheckoutError(
                f"Insufficient stock for {variant.sku}.",
                code=ErrorCode.CHECKOUT_STOCK_INSUFFICIENT,
                details={"sku": [variant.sku]},
            )
    # One read of the live deals prices the drift guard, the coupon and the order lines.
    deals = deals_for(variant for variant, _quantity in lines)
    coupon = quote_coupon(coupon_code=cart.coupon_code, customer_id=customer.id, lines=lines, deals=deals, lock=True)
    live_total = lines_total((unit_price(variant, deals), quantity) for variant, quantity in lines) - applied_discount(
        coupon
    )
    if live_total != expected_total.quantize(_TWO_PLACES):
        raise CheckoutError(
            "Prices changed since the cart was shown.",
            code=ErrorCode.CHECKOUT_PRICE_CHANGED,
            details={"current_total": [str(live_total)]},
        )
    order = _build_order(
        customer=customer,
        lines=lines,
        deals=deals,
        shipping_address=snapshot_address(address),
        billing_address=billing_snapshot,
        channel=OrderChannel.ONLINE,
        customer_note=customer_note,
        placed_by=None,
        actor_type=LogActorType.CUSTOMER,
        actor_label=customer.email,
        coupon=coupon,
    )
    if order.discount_amount > 0 and coupon is not None:
        record_redemption(quote=coupon, customer_id=customer.id, order_id=order.id, order_number=order.order_number)
        # Used: a code left on the cart would only read "already used" next time.
        cart.coupon_code = ""
        cart.save(update_fields=["coupon_code", "updated_at"])
    # Only the lines this order was built from: anything else in the cart was
    # not ordered and stays.
    CartItem.objects.filter(pk__in=[item.pk for item in items]).delete()
    return order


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
    (``chk_order_customer_or_walk_in``). A blocked or deleted customer cannot
    be ordered for (``PLACE_CUSTOMER_INACTIVE``).
    """
    if customer is None and channel != OrderChannel.WALK_IN:
        raise CheckoutError(
            "A customer is required unless the sale is walk-in.",
            code=ErrorCode.PLACE_CUSTOMER_REQUIRED,
            details={"customer": ["Required unless the channel is walk_in."]},
        )
    if customer is not None and (not customer.is_active or customer.is_deleted):
        raise CheckoutError(
            "This customer account is blocked or deleted.",
            code=ErrorCode.PLACE_CUSTOMER_INACTIVE,
            details={"customer": ["The account is blocked or deleted; no order can be placed for it."]},
        )
    if not items:
        raise CheckoutError("At least one item is required.", code=ErrorCode.PLACE_ITEMS_INVALID)
    for variant, quantity in items:
        _validate_quantity(quantity)
        _require_orderable(variant, product_on_sale=is_product_publicly_visible(variant.product_id))
    order = _build_order(
        customer=customer,
        lines=items,
        deals=deals_for(variant for variant, _quantity in items),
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
    """Drive the status machine (whitelist-enforced; actor-gated; logged).

    A customer may request a return only within ``RETURN_WINDOW_DAYS`` of
    ``delivered_at`` (owner decision 2026-09-27); staff are not limited.
    """
    order = Order.objects.select_for_update().get(pk=order.pk)
    allowed = STATUS_MACHINE.get(order.status, {})
    if to_status not in allowed:
        raise TransitionError(
            f"Cannot move an order from {order.status} to {to_status}.",
            code=ErrorCode.ORDER_TRANSITION_INVALID,
        )
    if allowed[to_status] == "staff" and actor_type != LogActorType.STAFF:
        raise TransitionError("This transition is staff-only.", code=ErrorCode.ORDER_TRANSITION_FORBIDDEN)
    if to_status == OrderStatus.RETURN_REQUESTED and actor_type != LogActorType.STAFF and not _in_return_window(order):
        raise TransitionError(
            f"Returns can be requested within {RETURN_WINDOW_DAYS} days of delivery.",
            code=ErrorCode.RETURN_WINDOW_CLOSED,
        )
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
        items = sorted(selectors.get_order_lines(order), key=lambda item: variant_lock_key(item.variant_id))
        for item in items:
            restore_stock(variant=item.variant, quantity=item.quantity, order_reference=order.order_number)
        _derive_payment_status(order)
    if to_status == OrderStatus.CANCELLED:
        # A cancelled order gives its coupon use back; a returned one keeps it
        # (concepts/promotions.txt pricing rule 8).
        reverse_redemption(order_id=order.id)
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


def _in_return_window(order: Order) -> bool:
    """Whether now is within ``RETURN_WINDOW_DAYS`` after the order was marked
    delivered. ``delivered_at`` is stamped on the first ``delivered`` transition
    and kept when a rejected return re-enters ``delivered``, so the window never
    restarts. A delivered order always has it; without it the window is closed."""
    if order.delivered_at is None:
        return False
    return timezone.now() <= order.delivered_at + timedelta(days=RETURN_WINDOW_DAYS)


@transaction.atomic
def set_delivery_fee(*, actor: Any, order: Order, delivery_fee: Decimal, note: str = "") -> Order:
    """Staff sets the delivery fee while the order is still pending/confirmed."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status not in (OrderStatus.PENDING, OrderStatus.CONFIRMED):
        raise TransitionError("The delivery fee is locked once processing starts.", code=ErrorCode.ORDER_FEE_LOCKED)
    previous_fee = order.delivery_fee
    order.delivery_fee = delivery_fee.quantize(_TWO_PLACES)
    order.grand_total = (order.subtotal - order.discount_amount + order.delivery_fee).quantize(_TWO_PLACES)
    order.save(update_fields=["delivery_fee", "grand_total", "updated_at"])
    _derive_payment_status(order)
    # A fee change is not a status transition, so it writes no timeline row
    # (owner decision 2026-12-09, ROADMAP.md §3.13 item 3); the audit event is
    # its record, and the shopper hears of it by email.
    note = note or f"Delivery fee set to {order.delivery_fee}."
    _staff_audit(
        actor,
        "order_fee_set",
        order,
        f"{order.order_number}: delivery fee {order.delivery_fee}.",
        changes={"delivery_fee": {"from": str(previous_fee), "to": str(order.delivery_fee)}, "note": note},
    )
    if order.delivery_fee != previous_fee:
        order_mail.delivery_fee_set(order, change_id=order.updated_at.isoformat(), note=note)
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
    net = selectors.net_amount_paid(order)
    if net <= 0:
        derived = (
            PaymentStatus.REFUNDED
            if order.status in CLOSED_STATUSES and selectors.has_positive_payment(order)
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
    remaining = reverses.amount - selectors.amount_reversed(reverses)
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
    unlinked negative amount is accepted as a general refund or correction, up
    to the net amount paid so far. A cancelled or returned order takes refunds
    only (owner decision 2026-09-27).
    """
    if amount == 0:
        raise TransitionError("Amount must not be zero.", code=ErrorCode.PAYMENT_AMOUNT_INVALID)
    order = Order.objects.select_for_update().get(pk=order.pk)
    amount = amount.quantize(_TWO_PLACES)
    if amount > 0 and order.status in CLOSED_STATUSES:
        raise TransitionError(
            f"A {order.status} order takes no further payments; record refunds only.",
            code=ErrorCode.PAYMENT_AMOUNT_INVALID,
            details={"amount": ["Must be negative (a refund) on a cancelled or returned order."]},
        )
    if reverses is not None:
        _check_reversal(order=order, amount=amount, method=method, reverses=reverses)
    elif amount < 0:
        net = selectors.net_amount_paid(order)
        if -amount > net:
            raise TransitionError(
                f"A refund cannot exceed the net amount paid ({max(net, Decimal('0.00'))}).",
                code=ErrorCode.PAYMENT_AMOUNT_INVALID,
                details={"amount": [f"At most {max(net, Decimal('0.00'))} can be refunded."]},
            )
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


def public_bestseller_cards(*, days: int, limit: int) -> list[dict[str, Any]]:
    """The storefront's bestseller strip: inventory ProductCards, best first.

    Ranks with ``selectors.public_bestseller_product_ids`` and renders through
    inventory's ``published_product_cards`` (§4: never its serializers), which
    also drops anything that left the storefront in between. No unit or
    revenue figure is returned: sales data stays staff-only (§16.1).
    """
    return published_product_cards(selectors.public_bestseller_product_ids(days=days, limit=limit))
