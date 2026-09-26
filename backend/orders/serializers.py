"""Serializers for the orders app.

Customer shapes expose the status log as the tracking timeline and a
payments summary (net paid) but never `staff_note` or payment internals;
placement/delivery times are user-facing dates, so they carry BS twins
(§39.4). Admin shapes add the internals.
"""

from __future__ import annotations

from typing import Any

from core.nepal.calendar import to_bs
from core.nepal.text import normalize_unicode
from rest_framework import serializers

from orders.constants import STAFF_ACTOR_PUBLIC_LABEL, LogActorType, OrderChannel, PaymentMethod
from orders.models import CartItem, Order, OrderItem, OrderStatusLog, PaymentRecord


def _bs(value: Any) -> dict[str, Any] | None:
    return to_bs(value).to_dict() if value else None


def _normalize(value: str | None) -> str | None:
    return normalize_unicode(value) if value else value


# ---------------------------------------------------------------------------
# Cart
# ---------------------------------------------------------------------------


class CartItemSerializer(serializers.ModelSerializer):
    """Cart line with LIVE price/availability (nothing is locked in a cart)."""

    product_name = serializers.CharField(source="variant.product.name", read_only=True)
    product_slug = serializers.CharField(source="variant.product.slug", read_only=True)
    sku = serializers.CharField(source="variant.sku", read_only=True)
    variant_suffix = serializers.CharField(source="variant.name_suffix", read_only=True)
    unit_price = serializers.CharField(source="variant.price", read_only=True)
    line_total = serializers.SerializerMethodField()
    is_available = serializers.SerializerMethodField()

    class Meta:
        model = CartItem
        fields = [
            "id",
            "variant",
            "product_name",
            "product_slug",
            "sku",
            "variant_suffix",
            "unit_price",
            "quantity",
            "line_total",
            "is_available",
        ]
        read_only_fields = fields

    def get_line_total(self, obj: CartItem) -> str:
        return str(obj.variant.price * obj.quantity)

    def get_is_available(self, obj: CartItem) -> bool:
        variant = obj.variant
        return variant.is_active and variant.product.status == "published" and variant.stock_cached >= obj.quantity


class CartAddSerializer(serializers.Serializer):
    variant = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1)


class CartQuantitySerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1)


class ReasonSerializer(serializers.Serializer):
    """The customer-supplied `reason` on cancel/return.

    Exists so this body goes through the same path as every other text input in
    the project: `max_length` is enforced (an over-long reason is rejected with
    `VALIDATION_ERROR`, not silently truncated) and the value is
    Unicode-normalized (§39.2). Views must not read `request.data` directly (§6).
    """

    reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")

    def validate_reason(self, value: str) -> str:
        return _normalize(value) if value else value


class CheckoutSerializer(serializers.Serializer):
    address = serializers.UUIDField()
    # Optional second address from the same book; omitted or equal to `address`
    # means "same as shipping" (stored as null).
    billing_address = serializers.UUIDField(required=False, allow_null=True, default=None)
    customer_note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    expected_total = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True, default=None
    )

    def validate_customer_note(self, value: str) -> str:
        return _normalize(value) if value else value


# ---------------------------------------------------------------------------
# Orders — shared read shapes
# ---------------------------------------------------------------------------


class OrderItemSerializer(serializers.ModelSerializer):
    # A variant never moves to another product, so the line's product is stable.
    product = serializers.UUIDField(source="variant.product_id", read_only=True)

    class Meta:
        model = OrderItem
        fields = [
            "id",
            "variant",
            "product",
            "product_name",
            "variant_suffix",
            "sku",
            "unit_price",
            "quantity",
            "line_total",
        ]
        read_only_fields = fields


class StatusLogSerializer(serializers.ModelSerializer):
    created_at_bs = serializers.SerializerMethodField()

    class Meta:
        model = OrderStatusLog
        fields = ["from_status", "to_status", "actor_type", "actor_label", "note", "created_at", "created_at_bs"]
        read_only_fields = fields

    def get_created_at_bs(self, obj: OrderStatusLog) -> dict[str, Any] | None:
        return _bs(obj.created_at)


class CustomerStatusLogSerializer(StatusLogSerializer):
    """The customer's timeline: a staff step reads "Store", never a username."""

    actor_label = serializers.SerializerMethodField()

    def get_actor_label(self, obj: OrderStatusLog) -> str:
        return STAFF_ACTOR_PUBLIC_LABEL if obj.actor_type == LogActorType.STAFF else obj.actor_label


class OrderRowSerializer(serializers.ModelSerializer):
    """Customer 'my orders' row."""

    item_count = serializers.SerializerMethodField()
    placed_at = serializers.DateTimeField(source="created_at", read_only=True)
    placed_at_bs = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "order_number",
            "status",
            "payment_status",
            "grand_total",
            "item_count",
            "placed_at",
            "placed_at_bs",
        ]
        read_only_fields = fields

    def get_item_count(self, obj: Order) -> int:
        return len(obj.items.all())

    def get_placed_at_bs(self, obj: Order) -> dict[str, Any] | None:
        return _bs(obj.created_at)


class OrderDetailSerializer(OrderRowSerializer):
    """Customer order detail: items, timeline, payment summary — no staff internals."""

    items = OrderItemSerializer(many=True, read_only=True)
    timeline = CustomerStatusLogSerializer(source="status_logs", many=True, read_only=True)
    amount_paid = serializers.SerializerMethodField()
    delivered_at_bs = serializers.SerializerMethodField()
    closed_at_bs = serializers.SerializerMethodField()

    class Meta(OrderRowSerializer.Meta):
        fields = OrderRowSerializer.Meta.fields + [
            "channel",
            "shipping_address",
            "billing_address",
            "subtotal",
            "vat_amount",
            "delivery_fee",
            "customer_note",
            "delivered_at",
            "delivered_at_bs",
            "closed_at",
            "closed_at_bs",
            "items",
            "timeline",
            "amount_paid",
        ]
        read_only_fields = fields

    def get_amount_paid(self, obj: Order) -> str:
        from decimal import Decimal

        net = sum((payment.amount for payment in obj.payments.all()), start=Decimal("0.00"))
        return str(net.quantize(Decimal("0.01")))

    def get_delivered_at_bs(self, obj: Order) -> dict[str, Any] | None:
        return _bs(obj.delivered_at)

    def get_closed_at_bs(self, obj: Order) -> dict[str, Any] | None:
        return _bs(obj.closed_at)


# ---------------------------------------------------------------------------
# Admin shapes
# ---------------------------------------------------------------------------


class PaymentRecordSerializer(serializers.ModelSerializer):
    recorded_by_username = serializers.CharField(source="recorded_by.username", read_only=True, default=None)

    class Meta:
        model = PaymentRecord
        fields = ["id", "amount", "method", "reference", "reverses", "note", "recorded_by_username", "created_at"]
        read_only_fields = fields


class OrderAdminRowSerializer(OrderRowSerializer):
    """Queue row. ``amount_paid``/``balance_due`` come from ``selectors.list_orders_admin``.

    The ``customer*`` fields are null on a walk-in order with no customer.
    """

    customer_email = serializers.CharField(source="customer.email", read_only=True, default=None)
    customer_name = serializers.CharField(source="customer.name", read_only=True, default=None)
    amount_paid = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    balance_due = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    delivered_at_bs = serializers.SerializerMethodField()

    class Meta(OrderRowSerializer.Meta):
        fields = OrderRowSerializer.Meta.fields + [
            "customer",
            "customer_email",
            "customer_name",
            "channel",
            "amount_paid",
            "balance_due",
            "delivered_at",
            "delivered_at_bs",
        ]
        read_only_fields = fields

    def get_delivered_at_bs(self, obj: Order) -> dict[str, Any] | None:
        return _bs(obj.delivered_at)


class OrderAdminDetailSerializer(OrderDetailSerializer):
    customer_email = serializers.CharField(source="customer.email", read_only=True, default=None)
    customer_name = serializers.CharField(source="customer.name", read_only=True, default=None)
    customer_phone = serializers.CharField(source="customer.phone", read_only=True, default=None)
    payments = PaymentRecordSerializer(many=True, read_only=True)
    timeline = StatusLogSerializer(source="status_logs", many=True, read_only=True)  # staff see who
    placed_by_username = serializers.CharField(source="placed_by.username", read_only=True, default=None)

    class Meta(OrderDetailSerializer.Meta):
        fields = OrderDetailSerializer.Meta.fields + [
            "customer",
            "customer_email",
            "customer_name",
            "customer_phone",
            "staff_note",
            "placed_by_username",
            "payments",
        ]
        read_only_fields = fields


class TransitionSerializer(serializers.Serializer):
    to_status = serializers.CharField(max_length=20)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")

    def validate_note(self, value: str) -> str:
        return _normalize(value) if value else value


class DeliveryFeeSerializer(serializers.Serializer):
    delivery_fee = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")

    def validate_note(self, value: str) -> str:
        return _normalize(value) if value else value


class PaymentCreateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    method = serializers.ChoiceField(choices=PaymentMethod.choices)
    reference = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    reverses = serializers.UUIDField(required=False, allow_null=True, default=None)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")

    def validate_reference(self, value: str) -> str:
        return _normalize(value) if value else value

    def validate_note(self, value: str) -> str:
        return _normalize(value) if value else value


class StaffNoteSerializer(serializers.Serializer):
    staff_note = serializers.CharField(max_length=500, allow_blank=True, trim_whitespace=True)

    def validate_staff_note(self, value: str) -> str:
        return _normalize(value) if value else value


class AddressPayloadSerializer(serializers.Serializer):
    """Inline shipping address for staff-placed orders (snapshot shape)."""

    label = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")
    recipient_name = serializers.CharField(max_length=150)
    phone = serializers.CharField(max_length=20)
    street = serializers.CharField(max_length=255)
    city = serializers.CharField(max_length=100)
    district = serializers.CharField(max_length=100)
    landmark = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        for field in ("label", "recipient_name", "street", "city", "district", "landmark"):
            if attrs.get(field):
                attrs[field] = _normalize(attrs[field])
        return attrs


class PlaceItemSerializer(serializers.Serializer):
    variant = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1)


class AdminPlaceSerializer(serializers.Serializer):
    # Optional only for a walk-in counter sale (checked in validate()).
    customer = serializers.UUIDField(required=False, allow_null=True, default=None)
    channel = serializers.ChoiceField(choices=[(OrderChannel.PHONE, "Phone"), (OrderChannel.WALK_IN, "Walk-in")])
    items = PlaceItemSerializer(many=True, allow_empty=False)
    shipping_address = AddressPayloadSerializer()
    customer_note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")

    def validate_customer_note(self, value: str) -> str:
        return _normalize(value) if value else value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs.get("customer") is None and attrs.get("channel") != OrderChannel.WALK_IN:
            raise serializers.ValidationError({"customer": ["Required unless the channel is walk_in."]})
        return attrs


# ---------------------------------------------------------------------------
# Sales reports (output only; shapes built by selectors.*_report)
# ---------------------------------------------------------------------------


def _money() -> serializers.DecimalField:
    return serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)


class _ReportWindowSerializer(serializers.Serializer):
    date_from = serializers.DateField(read_only=True)
    date_to = serializers.DateField(read_only=True)
    days = serializers.IntegerField(read_only=True)
    date_from_bs = serializers.SerializerMethodField()
    date_to_bs = serializers.SerializerMethodField()

    def get_date_from_bs(self, obj: dict[str, Any]) -> dict[str, Any] | None:
        return _bs(obj["date_from"])

    def get_date_to_bs(self, obj: dict[str, Any]) -> dict[str, Any] | None:
        return _bs(obj["date_to"])


class _SeriesPointSerializer(serializers.Serializer):
    date = serializers.DateField(read_only=True)
    date_bs = serializers.SerializerMethodField()
    revenue = _money()
    orders = serializers.IntegerField(read_only=True)
    units = serializers.IntegerField(read_only=True)

    def get_date_bs(self, obj: dict[str, Any]) -> dict[str, Any] | None:
        return _bs(obj["date"])


class _DayFiguresSerializer(serializers.Serializer):
    revenue = _money()
    orders = serializers.IntegerField(read_only=True)
    units = serializers.IntegerField(read_only=True)
    average_order = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True, allow_null=True)
    stock_at_risk = serializers.IntegerField(read_only=True, allow_null=True)
    product_views = serializers.IntegerField(read_only=True)


class _ChannelFiguresSerializer(serializers.Serializer):
    channel = serializers.CharField(read_only=True)
    orders = serializers.IntegerField(read_only=True)
    revenue = _money()


class TradingReportSerializer(_ReportWindowSerializer):
    series = _SeriesPointSerializer(many=True, read_only=True)
    today = _DayFiguresSerializer(read_only=True)
    yesterday = _DayFiguresSerializer(read_only=True)
    by_channel = _ChannelFiguresSerializer(many=True, read_only=True)


class _TopSellerSerializer(serializers.Serializer):
    variant = serializers.UUIDField(read_only=True)
    sku = serializers.CharField(read_only=True)
    product = serializers.UUIDField(read_only=True)
    product_name = serializers.CharField(read_only=True)
    units = serializers.IntegerField(read_only=True)
    revenue = _money()


class TopSellersReportSerializer(_ReportWindowSerializer):
    rows = _TopSellerSerializer(many=True, read_only=True)


class OrdersSummarySerializer(serializers.Serializer):
    orders_by_status = serializers.DictField(child=serializers.IntegerField(), read_only=True)
    orders_by_payment_status = serializers.DictField(child=serializers.IntegerField(), read_only=True)
    owed_total = _money()
    owed_orders = serializers.IntegerField(read_only=True)


class _SalesFiguresSerializer(serializers.Serializer):
    units = serializers.IntegerField(read_only=True)
    revenue = _money()


class _ProductSalesRowSerializer(_SalesFiguresSerializer):
    product = serializers.UUIDField(read_only=True)


class ProductSalesReportSerializer(_ReportWindowSerializer):
    rows = _ProductSalesRowSerializer(many=True, read_only=True)


class _WindowFiguresSerializer(_SalesFiguresSerializer):
    days = serializers.IntegerField(read_only=True)


class ProductStatsReportSerializer(serializers.Serializer):
    product = serializers.UUIDField(read_only=True)
    windows = _WindowFiguresSerializer(many=True, read_only=True)
    last_sold_at = serializers.DateTimeField(read_only=True, allow_null=True)
    last_sold_at_bs = serializers.SerializerMethodField()

    def get_last_sold_at_bs(self, obj: dict[str, Any]) -> dict[str, Any] | None:
        return _bs(obj["last_sold_at"])


class _BrandSalesRowSerializer(_SalesFiguresSerializer):
    brand = serializers.UUIDField(read_only=True)
    brand_name = serializers.CharField(read_only=True)


class BrandSalesReportSerializer(_ReportWindowSerializer):
    rows = _BrandSalesRowSerializer(many=True, read_only=True)


class CustomerStatsReportSerializer(serializers.Serializer):
    customer = serializers.UUIDField(read_only=True)
    order_count = serializers.IntegerField(read_only=True)
    total_spent = _money()
    last_order_at = serializers.DateTimeField(read_only=True, allow_null=True)
    last_order_at_bs = serializers.SerializerMethodField()

    def get_last_order_at_bs(self, obj: dict[str, Any]) -> dict[str, Any] | None:
        return _bs(obj["last_order_at"])
