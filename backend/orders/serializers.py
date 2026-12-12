"""Serializers for the orders app.

Customer shapes expose the status log as the tracking timeline and a
payments summary (net paid) but never `staff_note` or payment internals;
placement/delivery times are user-facing dates, so they carry BS twins
(§39.4). Admin shapes add the internals.
"""

from __future__ import annotations

import uuid
from typing import Any

from core.nepal.calendar import to_bs
from core.nepal.text import normalize_unicode
from core.querying import parse_date_window
from inventory.selectors import effective_price, primary_image_ref
from inventory.services import public_deal
from rest_framework import serializers

from orders.constants import (
    BESTSELLERS_DAYS_DEFAULT,
    BESTSELLERS_DAYS_MAX,
    BESTSELLERS_LIMIT_DEFAULT,
    BESTSELLERS_LIMIT_MAX,
    REPORT_DAYS_DEFAULT,
    REPORT_DAYS_MAX,
    REPORT_PRODUCT_IDS_MAX,
    STAFF_ACTOR_PUBLIC_LABEL,
    TOP_SELLERS_LIMIT_DEFAULT,
    TOP_SELLERS_LIMIT_MAX,
    CartAddMode,
    CartLineUnavailableReason,
    LogActorType,
    OrderChannel,
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
)
from orders.models import CartItem, Order, OrderItem, OrderStatusLog, PaymentRecord
from orders.services import (
    applied_discount,
    cart_line_unavailable_reason,
    deals_for,
    line_total,
    lines_total,
    orderable_lines,
    quote_coupon,
    unit_price,
)


def _bs(value: Any) -> dict[str, Any] | None:
    return to_bs(value).to_dict() if value else None


# ---------------------------------------------------------------------------
# Cart
# ---------------------------------------------------------------------------


class CartItemSerializer(serializers.ModelSerializer):
    """Cart line with LIVE price/availability (nothing is locked in a cart)."""

    product_name = serializers.CharField(source="variant.product.name", read_only=True)
    product_slug = serializers.CharField(source="variant.product.slug", read_only=True)
    category_slug = serializers.CharField(source="variant.product.category.slug", read_only=True)
    primary_image = serializers.SerializerMethodField()
    sku = serializers.CharField(source="variant.sku", read_only=True)
    variant_suffix = serializers.CharField(source="variant.name_suffix", read_only=True)
    unit_price = serializers.SerializerMethodField()
    regular_price = serializers.CharField(source="variant.price", read_only=True)
    deal = serializers.SerializerMethodField()
    line_total = serializers.SerializerMethodField()
    is_available = serializers.SerializerMethodField()
    unavailable_reason = serializers.SerializerMethodField()
    available_quantity = serializers.SerializerMethodField()

    class Meta:
        model = CartItem
        fields = [
            "id",
            "variant",
            "product_name",
            "product_slug",
            "category_slug",
            "primary_image",
            "sku",
            "variant_suffix",
            "unit_price",
            "regular_price",
            "deal",
            "quantity",
            "line_total",
            "is_available",
            "unavailable_reason",
            "available_quantity",
        ]
        read_only_fields = fields

    def get_primary_image(self, obj: CartItem) -> dict[str, Any] | None:
        return primary_image_ref(obj.variant.product)

    def _deals(self) -> dict[Any, Any]:
        """The live deals on the lines being rendered: passed in by
        ``cart_payload`` for a whole cart, read once here for a single line."""
        deals = self.context.get("cart_deals")
        if deals is None:
            instance = self.root.instance
            items = instance if isinstance(instance, list) else [instance]
            deals = deals_for(item.variant for item in items)
            self.context["cart_deals"] = deals
        return deals

    def get_unit_price(self, obj: CartItem) -> str:
        """The price charged now: the live deal price, else the regular price."""
        return str(unit_price(obj.variant, self._deals()))

    def get_deal(self, obj: CartItem) -> dict[str, Any] | None:
        _price, deal = effective_price(obj.variant, self._deals())
        return public_deal(deal)

    def get_line_total(self, obj: CartItem) -> str:
        return str(line_total(unit_price(obj.variant, self._deals()), obj.quantity))

    def get_is_available(self, obj: CartItem) -> bool:
        return cart_line_unavailable_reason(obj) is None

    def get_unavailable_reason(self, obj: CartItem) -> str | None:
        return cart_line_unavailable_reason(obj)

    def get_available_quantity(self, obj: CartItem) -> int | None:
        """How many can be ordered — only on a line asking for more than is in
        stock (owner decision 2026-09-27); stock counts stay hidden otherwise."""
        if cart_line_unavailable_reason(obj) != CartLineUnavailableReason.INSUFFICIENT_STOCK:
            return None
        return max(obj.variant.stock_cached, 0)


def cart_payload(items: list[CartItem], *, coupon_code: str = "", customer_id: Any = None) -> dict[str, Any]:
    """The cart response: lines, the live ``total`` over every line, the
    ``orderable_total`` over the lines checkout would accept now, the coupon
    evaluated against those same lines, its ``discount``, and ``payable_total``
    (``orderable_total − discount``: what checkout charges before any delivery
    fee, and the ``expected_total`` to send it). Every figure is at the price
    charged now (a live deal's price where one applies), from one read of the
    deals."""
    deals = deals_for(item.variant for item in items)
    total = lines_total((unit_price(item.variant, deals), item.quantity) for item in items)
    lines = orderable_lines(items)
    orderable = lines_total((unit_price(variant, deals), quantity) for variant, quantity in lines)
    quote = quote_coupon(coupon_code=coupon_code, customer_id=customer_id, lines=lines, deals=deals)
    discount = applied_discount(quote)
    return {
        "items": CartItemSerializer(items, many=True, context={"cart_deals": deals}).data,
        "total": str(total),
        "orderable_total": str(orderable),
        "coupon": None
        if quote is None
        else {
            "code": quote.code,
            "is_applicable": quote.is_applicable,
            "reason": quote.reason,
            "message": quote.message or None,
            "amount_needed": str(quote.amount_needed) if quote.amount_needed is not None else None,
        },
        "discount": str(discount),
        "payable_total": str(orderable - discount),
    }


class CouponApplySerializer(serializers.Serializer):
    """The code a shopper typed; matched case-insensitively, so it is upper-cased here."""

    code = serializers.CharField(max_length=40)

    def validate_code(self, value: str) -> str:
        value = value.strip().upper()
        if not value or "\x00" in value:
            raise serializers.ValidationError("Enter a code.")
        return value


class CartAddSerializer(serializers.Serializer):
    variant = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1)
    mode = serializers.ChoiceField(choices=CartAddMode.choices, required=False, default=CartAddMode.SET)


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
        return normalize_unicode(value) if value else value


class CheckoutSerializer(serializers.Serializer):
    address = serializers.UUIDField()
    # Optional second address from the same book; omitted or equal to `address`
    # means "same as shipping" (stored as null).
    billing_address = serializers.UUIDField(required=False, allow_null=True, default=None)
    customer_note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    # Required (owner decision 2026-09-27): the cart payable_total the shopper was shown.
    expected_total = serializers.DecimalField(max_digits=12, decimal_places=2)

    def validate_customer_note(self, value: str) -> str:
        return normalize_unicode(value) if value else value


# ---------------------------------------------------------------------------
# Orders — shared read shapes
# ---------------------------------------------------------------------------


class OrderItemSerializer(serializers.ModelSerializer):
    # A variant never moves to another product, so the line's product is stable.
    # Its slug and image are read live: the name and price stay the snapshot.
    product = serializers.UUIDField(source="variant.product_id", read_only=True)
    product_slug = serializers.CharField(source="variant.product.slug", read_only=True)
    primary_image = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = [
            "id",
            "variant",
            "product",
            "product_slug",
            "primary_image",
            "product_name",
            "variant_suffix",
            "sku",
            "unit_price",
            "regular_unit_price",
            "campaign_name",
            "campaign_code",
            "quantity",
            "line_total",
            "discount_amount",
        ]
        read_only_fields = fields

    def get_primary_image(self, obj: OrderItem) -> dict[str, Any] | None:
        return primary_image_ref(obj.variant.product)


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
        # List selectors annotate the count; the detail view prefetches its lines.
        count = getattr(obj, "item_count", None)
        return count if count is not None else len(obj.items.all())

    def get_placed_at_bs(self, obj: Order) -> dict[str, Any] | None:
        return _bs(obj.created_at)


class OrderDetailSerializer(OrderRowSerializer):
    """Customer order detail: items, timeline, payment summary — no staff internals."""

    items = OrderItemSerializer(many=True, read_only=True)
    timeline = CustomerStatusLogSerializer(source="status_logs", many=True, read_only=True)
    # Annotated by every order selector (selectors._with_amount_paid) — the one net-paid figure.
    amount_paid = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    delivered_at_bs = serializers.SerializerMethodField()
    closed_at_bs = serializers.SerializerMethodField()

    class Meta(OrderRowSerializer.Meta):
        fields = OrderRowSerializer.Meta.fields + [
            "channel",
            "shipping_address",
            "billing_address",
            "subtotal",
            "coupon_code",
            "discount_amount",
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
    # Deliberately a CharField, not a ChoiceField (ROADMAP.md §3.13 item 4, owner decision
    # 2026-12-12): the service's status machine whitelists only real statuses, so an unknown
    # value answers ORDERS_ORDER_TRANSITION_INVALID, the code clients have relied on since
    # v0.2.0. A ChoiceField would turn it into VALIDATION_ERROR, a breaking change (§29).
    to_status = serializers.CharField(max_length=20)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")

    def validate_note(self, value: str) -> str:
        return normalize_unicode(value) if value else value


class DeliveryFeeSerializer(serializers.Serializer):
    delivery_fee = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")

    def validate_note(self, value: str) -> str:
        return normalize_unicode(value) if value else value


class PaymentCreateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    method = serializers.ChoiceField(choices=PaymentMethod.choices)
    reference = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    reverses = serializers.UUIDField(required=False, allow_null=True, default=None)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")

    def validate_reference(self, value: str) -> str:
        return normalize_unicode(value) if value else value

    def validate_note(self, value: str) -> str:
        return normalize_unicode(value) if value else value


class StaffNoteSerializer(serializers.Serializer):
    staff_note = serializers.CharField(max_length=500, allow_blank=True, trim_whitespace=True)

    def validate_staff_note(self, value: str) -> str:
        return normalize_unicode(value) if value else value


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
                attrs[field] = normalize_unicode(attrs[field])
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
        return normalize_unicode(value) if value else value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs.get("customer") is None and attrs.get("channel") != OrderChannel.WALK_IN:
            raise serializers.ValidationError({"customer": ["Required unless the channel is walk_in."]})
        return attrs


# ---------------------------------------------------------------------------
# Query-string validation (GET filters; §6 — views never parse params inline)
# ---------------------------------------------------------------------------


class _QueryParamsSerializer(serializers.Serializer):
    """Validates a query string. Every bad parameter is reported at once, each
    under its own key in ``details`` (field errors and date-window errors
    together). ``date_window`` adds ``date_from``/``date_to``/``fiscal_year``
    through ``core.querying.parse_date_window`` (the project-wide messages)."""

    date_window = False

    def to_internal_value(self, data: Any) -> dict[str, Any]:
        errors: dict[str, Any] = {}
        attrs: dict[str, Any] = {}
        try:
            attrs = super().to_internal_value(data)
        except serializers.ValidationError as exc:
            errors.update(exc.detail)
        attrs.update(self.extra_params(data, errors))
        if self.date_window:
            window, window_errors = parse_date_window(data)
            errors.update(window_errors)
            attrs.update(window)
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def extra_params(self, data: Any, errors: dict[str, Any]) -> dict[str, Any]:
        """Parameters a field cannot express (repeated keys); problems go into ``errors``."""
        return {}


def _one_of(value: str, choices: list[str]) -> str | None:
    if value and value not in choices:
        raise serializers.ValidationError(f"Must be one of: {', '.join(choices)}.")
    return value or None


def _optional_uuid(value: str) -> uuid.UUID | None:
    if not value:
        return None
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise serializers.ValidationError("Must be a UUID.") from exc


def _bounded_int(value: str, *, default: int, maximum: int) -> int:
    """A positive whole number in ``1..maximum``, or ``default`` when omitted."""
    if value in (None, ""):
        return default
    try:
        number = int(value)
    except ValueError:
        number = 0
    if not 1 <= number <= maximum:
        raise serializers.ValidationError(f"Must be a whole number from 1 to {maximum}.")
    return number


class MyOrdersQuerySerializer(_QueryParamsSerializer):
    """``GET mine/``: ``?status=`` and the placement date window."""

    date_window = True
    status = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_status(self, value: str) -> str | None:
        return _one_of(value, OrderStatus.values)


class AdminOrderQuerySerializer(_QueryParamsSerializer):
    """``GET admin/``: the queue filters (``API.md`` §4.1)."""

    date_window = True
    status = serializers.CharField(required=False, allow_blank=True, default="")
    payment_status = serializers.CharField(required=False, allow_blank=True, default="")
    q = serializers.CharField(required=False, allow_blank=True, default="")
    variant = serializers.CharField(required=False, allow_blank=True, default="")
    product = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_status(self, value: str) -> str | None:
        return _one_of(value, OrderStatus.values)

    def validate_payment_status(self, value: str) -> str | None:
        return _one_of(value, PaymentStatus.values)

    def validate_variant(self, value: str) -> uuid.UUID | None:
        return _optional_uuid(value)

    def validate_product(self, value: str) -> uuid.UUID | None:
        return _optional_uuid(value)


class ReportDaysQuerySerializer(_QueryParamsSerializer):
    """``?days=`` (1–90, default 14) on the windowed reports."""

    days = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_days(self, value: str) -> int:
        return _bounded_int(value, default=REPORT_DAYS_DEFAULT, maximum=REPORT_DAYS_MAX)


class TopSellersQuerySerializer(ReportDaysQuerySerializer):
    limit = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_limit(self, value: str) -> int:
        return _bounded_int(value, default=TOP_SELLERS_LIMIT_DEFAULT, maximum=TOP_SELLERS_LIMIT_MAX)


class BestsellersQuerySerializer(_QueryParamsSerializer):
    """``?days=`` (1–90, default 30) and ``?limit=`` (1–24, default 12) on the public bestsellers."""

    days = serializers.CharField(required=False, allow_blank=True, default="")
    limit = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_days(self, value: str) -> int:
        return _bounded_int(value, default=BESTSELLERS_DAYS_DEFAULT, maximum=BESTSELLERS_DAYS_MAX)

    def validate_limit(self, value: str) -> int:
        return _bounded_int(value, default=BESTSELLERS_LIMIT_DEFAULT, maximum=BESTSELLERS_LIMIT_MAX)


class ProductSalesQuerySerializer(ReportDaysQuerySerializer):
    """Adds ``?product=`` — 1–100 product ids, repeated or comma-separated, duplicates ignored."""

    def extra_params(self, data: Any, errors: dict[str, Any]) -> dict[str, Any]:
        values = data.getlist("product") if hasattr(data, "getlist") else [data.get("product") or ""]
        product_ids: list[uuid.UUID] = []
        for raw in filter(None, (chunk.strip() for value in values for chunk in value.split(","))):
            try:
                product_id = uuid.UUID(raw)
            except ValueError:
                errors["product"] = ["Must be product ids (UUIDs), repeated or comma-separated."]
                return {}
            if product_id not in product_ids:
                product_ids.append(product_id)
        if not 1 <= len(product_ids) <= REPORT_PRODUCT_IDS_MAX:
            errors["product"] = [f"Send between 1 and {REPORT_PRODUCT_IDS_MAX} product ids."]
            return {}
        return {"product_ids": product_ids}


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
    discount = _money()
    orders = serializers.IntegerField(read_only=True)
    units = serializers.IntegerField(read_only=True)

    def get_date_bs(self, obj: dict[str, Any]) -> dict[str, Any] | None:
        return _bs(obj["date"])


class _DayFiguresSerializer(serializers.Serializer):
    revenue = _money()
    discount = _money()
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
