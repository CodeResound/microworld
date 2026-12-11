"""Data models for the orders app.

See ``orders/docs/DATA_CONTRACT.md`` for the authoritative contract. Orders
snapshot everything volatile (prices, address, variant identity) at placement;
stock moves only through the inventory app's services; payment facts are
append-only and ``payment_status`` derives from them.
"""

from __future__ import annotations

from core.models import BaseModel
from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.db import models

from orders.constants import (
    LogActorType,
    OrderChannel,
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
)


class Cart(BaseModel):
    """The one open pre-order staging area per customer."""

    customer = models.OneToOneField("customers.Customer", on_delete=models.CASCADE, related_name="cart")
    # The coupon the shopper applied, kept as typed (upper-cased). It is
    # re-evaluated on every read and at checkout, never locked here.
    coupon_code = models.CharField(max_length=40, blank=True)

    def __str__(self) -> str:
        return f"Cart of {self.customer.email}"


class CartItem(BaseModel):
    """One variant in the cart. Prices are not locked here — they lock at placement."""

    # Indexed as the leading column of uniq_cart_variant (cart, variant).
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items", db_index=False)
    variant = models.ForeignKey("inventory.ProductVariant", on_delete=models.CASCADE, related_name="+")
    quantity = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["cart", "variant"], name="uniq_cart_variant"),
            models.CheckConstraint(condition=models.Q(quantity__gte=1), name="chk_cartitem_quantity_min"),
        ]

    def __str__(self) -> str:
        return f"{self.variant.sku} × {self.quantity}"


class Order(BaseModel):
    """The order of record; totals and addresses frozen at placement."""

    order_number = models.CharField(max_length=20, unique=True)
    # Null only for a walk-in counter sale with no customer record
    # (chk_order_customer_or_walk_in); every other channel names a customer.
    # Indexed as the leading column of idx_order_customer_time (customer, created_at).
    customer = models.ForeignKey(
        "customers.Customer", on_delete=models.PROTECT, related_name="orders", null=True, blank=True, db_index=False
    )
    status = models.CharField(max_length=20, choices=OrderStatus.choices, default=OrderStatus.PENDING)
    payment_status = models.CharField(max_length=10, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID)
    channel = models.CharField(max_length=10, choices=OrderChannel.choices, default=OrderChannel.ONLINE)
    shipping_address = models.JSONField()
    billing_address = models.JSONField(null=True, blank=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    vat_amount = models.DecimalField(max_digits=12, decimal_places=2)
    delivery_fee = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # The coupon used at checkout and the total it took off; "" and 0 without one.
    coupon_code = models.CharField(max_length=40, blank=True)
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # subtotal − discount_amount + delivery_fee.
    grand_total = models.DecimalField(max_digits=12, decimal_places=2)
    customer_note = models.CharField(max_length=500, blank=True)
    # Internal; never serialized to customers.
    staff_note = models.CharField(max_length=500, blank=True)
    placed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="placed_orders",
    )
    delivered_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(customer__isnull=False) | models.Q(channel="walk_in"),
                name="chk_order_customer_or_walk_in",
            ),
        ]
        indexes = [
            # Admin queue tabs (status), newest first.
            models.Index(fields=["status", "created_at"], name="idx_order_status_time"),
            # "My orders", newest first.
            models.Index(fields=["customer", "created_at"], name="idx_order_customer_time"),
            # Placement-date windows across every status: the sales reports and
            # the queue's date_from/date_to/fiscal_year. idx_order_status_time
            # cannot serve a range that spans all statuses.
            models.Index(fields=["created_at"], name="idx_order_created"),
            # The queue's payment badge filter (?payment_status=), newest first,
            # and the summary's money-owed set (unpaid/partial).
            models.Index(fields=["payment_status", "created_at"], name="idx_order_payment_time"),
            # The queue's ?q= substring search on the order number (§39.6).
            GinIndex(fields=["order_number"], name="idx_order_number_trgm", opclasses=["gin_trgm_ops"]),
        ]

    def __str__(self) -> str:
        return f"{self.order_number} ({self.status})"


class OrderItem(BaseModel):
    """One order line, immutable after placement."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey("inventory.ProductVariant", on_delete=models.PROTECT, related_name="order_items")
    product_name = models.CharField(max_length=255)
    variant_suffix = models.CharField(max_length=150, blank=True)
    sku = models.CharField(max_length=50)
    # The price charged: the live deal price when a campaign covered the
    # variant at placement, else the regular price (ROADMAP.md §20).
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    # The variant's regular price at placement, equal to unit_price without a deal.
    regular_unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    # The campaign whose deal set unit_price, snapshotted; blank without one.
    campaign_name = models.CharField(max_length=150, blank=True)
    campaign_code = models.CharField(max_length=40, blank=True)
    quantity = models.PositiveSmallIntegerField()
    line_total = models.DecimalField(max_digits=12, decimal_places=2)
    # This line's share of the order's coupon discount (pricing rule 5); its
    # revenue is line_total − discount_amount.
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.order.order_number}: {self.sku} × {self.quantity}"


class OrderStatusLog(BaseModel):
    """Append-only transition log — the customer's tracking timeline."""

    # Indexed as the leading column of idx_statuslog_order_time (order, created_at).
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="status_logs", db_index=False)
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    actor_type = models.CharField(max_length=10, choices=LogActorType.choices)
    actor_label = models.CharField(max_length=150, blank=True)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["order", "created_at"], name="idx_statuslog_order_time"),
        ]

    def __str__(self) -> str:
        return f"{self.order.order_number}: {self.from_status or '∅'} → {self.to_status}"


class PaymentRecord(BaseModel):
    """One staff-entered payment fact; negative amounts record refunds. Append-only."""

    # Indexed as the leading column of idx_payment_order_time (order, created_at).
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="payments", db_index=False)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=15, choices=PaymentMethod.choices)
    reference = models.CharField(max_length=100, blank=True)
    # A reversal (negative amount) names the positive payment it undoes.
    # services.record_payment enforces the rules; the link is never edited.
    reverses = models.ForeignKey("self", on_delete=models.PROTECT, related_name="reversals", null=True, blank=True)
    note = models.CharField(max_length=500, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_payments",
    )

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(condition=~models.Q(amount=0), name="chk_payment_amount_nonzero"),
        ]
        indexes = [
            models.Index(fields=["order", "created_at"], name="idx_payment_order_time"),
        ]

    def __str__(self) -> str:
        return f"{self.order.order_number}: {self.amount} ({self.method})"


class OrderCounter(BaseModel):
    """Per-year sequential order-number allocator (internal; row-locked)."""

    year = models.PositiveSmallIntegerField(unique=True)
    last_value = models.PositiveIntegerField(default=0)

    def __str__(self) -> str:
        return f"{self.year}: {self.last_value}"
