"""Enums, error codes, the status machine, and limits for the orders app."""

from decimal import Decimal

from django.db import models


class OrderStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    CONFIRMED = "confirmed", "Confirmed"
    PROCESSING = "processing", "Processing"
    SHIPPED = "shipped", "Shipped"
    DELIVERED = "delivered", "Delivered"
    CANCELLED = "cancelled", "Cancelled"
    RETURN_REQUESTED = "return_requested", "Return Requested"
    RETURNED = "returned", "Returned"


class PaymentStatus(models.TextChoices):
    UNPAID = "unpaid", "Unpaid"
    PARTIAL = "partial", "Partial"
    PAID = "paid", "Paid"
    REFUNDED = "refunded", "Refunded"


class OrderChannel(models.TextChoices):
    ONLINE = "online", "Online"
    PHONE = "phone", "Phone"
    WALK_IN = "walk_in", "Walk-in"


class PaymentMethod(models.TextChoices):
    CASH = "cash", "Cash"
    BANK_TRANSFER = "bank_transfer", "Bank Transfer"
    COD = "cod", "Cash on Delivery"
    OTHER = "other", "Other"


class CartLineUnavailableReason(models.TextChoices):
    """Why a cart line cannot be ordered right now (checkout would refuse it).

    ``unpublished`` covers every way a product leaves the storefront: not
    published, or its brand, category or department is inactive
    (``inventory.selectors.publicly_visible_q``).
    """

    INACTIVE = "inactive", "Variant withdrawn"
    UNPUBLISHED = "unpublished", "Product not on sale"
    INSUFFICIENT_STOCK = "insufficient_stock", "Not enough stock"


class CartAddMode(models.TextChoices):
    """``set`` replaces an already-carted variant's quantity; ``increment`` adds to it."""

    SET = "set", "Set"
    INCREMENT = "increment", "Increment"


class LogActorType(models.TextChoices):
    CUSTOMER = "customer", "Customer"
    STAFF = "staff", "Staff"
    SYSTEM = "system", "System"


# What a customer sees as the actor of a staff step on their own order's
# timeline. The stored label is the staff username, which stays staff-only.
STAFF_ACTOR_PUBLIC_LABEL = "Store"


# The transition whitelist (DATA_CONTRACT §3). Key: from-status; value: map of
# to-status → who may drive it ("customer" implies staff may too; "staff" is
# staff-only). Placement itself creates the order at PENDING.
STATUS_MACHINE: dict[str, dict[str, str]] = {
    OrderStatus.PENDING: {OrderStatus.CONFIRMED: "staff", OrderStatus.CANCELLED: "customer"},
    OrderStatus.CONFIRMED: {OrderStatus.PROCESSING: "staff", OrderStatus.CANCELLED: "customer"},
    OrderStatus.PROCESSING: {OrderStatus.SHIPPED: "staff", OrderStatus.CANCELLED: "staff"},
    OrderStatus.SHIPPED: {OrderStatus.DELIVERED: "staff"},
    OrderStatus.DELIVERED: {OrderStatus.RETURN_REQUESTED: "customer"},
    # delivered re-entered = the return request was rejected; the order stands.
    OrderStatus.RETURN_REQUESTED: {OrderStatus.RETURNED: "staff", OrderStatus.DELIVERED: "staff"},
}

# Statuses whose entry restores stock (compensating inventory movements).
STOCK_RESTORING_STATUSES = (OrderStatus.CANCELLED, OrderStatus.RETURNED)

# Closed orders: they take refunds but no further payments, and derive
# ``refunded`` once the net paid is back to zero.
CLOSED_STATUSES = (OrderStatus.CANCELLED, OrderStatus.RETURNED)


class ErrorCode:
    """`APP_RESOURCE_REASON` error codes for the orders app (§7)."""

    CART_ITEM_UNAVAILABLE = "ORDERS_CART_ITEM_UNAVAILABLE"
    CART_QUANTITY_INVALID = "ORDERS_CART_QUANTITY_INVALID"
    CART_EMPTY = "ORDERS_CART_EMPTY"
    CHECKOUT_ADDRESS_INVALID = "ORDERS_CHECKOUT_ADDRESS_INVALID"
    CHECKOUT_STOCK_INSUFFICIENT = "ORDERS_CHECKOUT_STOCK_INSUFFICIENT"
    CHECKOUT_PRICE_CHANGED = "ORDERS_CHECKOUT_PRICE_CHANGED"
    CHECKOUT_EMAIL_UNVERIFIED = "ORDERS_CHECKOUT_EMAIL_UNVERIFIED"
    ORDER_TRANSITION_INVALID = "ORDERS_ORDER_TRANSITION_INVALID"
    ORDER_TRANSITION_FORBIDDEN = "ORDERS_ORDER_TRANSITION_FORBIDDEN"
    ORDER_FEE_LOCKED = "ORDERS_ORDER_FEE_LOCKED"
    PAYMENT_AMOUNT_INVALID = "ORDERS_PAYMENT_AMOUNT_INVALID"
    PLACE_ITEMS_INVALID = "ORDERS_PLACE_ITEMS_INVALID"
    PLACE_CUSTOMER_REQUIRED = "ORDERS_PLACE_CUSTOMER_REQUIRED"
    PLACE_CUSTOMER_INACTIVE = "ORDERS_PLACE_CUSTOMER_INACTIVE"
    RETURN_WINDOW_CLOSED = "ORDERS_RETURN_WINDOW_CLOSED"
    PAYMENT_REVERSAL_INVALID = "ORDERS_PAYMENT_REVERSAL_INVALID"


# VAT is presented, not accounted (DATA_CONTRACT Deliberate Deviations):
# displayed prices are VAT-inclusive; the invoice line extracts 13/113.
VAT_RATE = Decimal("0.13")

CART_ITEM_MAX_QUANTITY = 20

# A shopper may request a return only within this many days after the order
# was marked delivered (owner decision 2026-09-27; 3 days since 2026-12-08,
# was 7). Staff may still record a return request later (a phoned-in exception).
RETURN_WINDOW_DAYS = 3
ORDER_NUMBER_PREFIX = "MW"

# DRF throttle scope (rate in settings DEFAULT_THROTTLE_RATES). Checkout is the
# one customer endpoint that consumes stock, so it is rate-limited per customer
# on top of the row lock in ``services.checkout`` — the lock makes a duplicate
# order impossible, the throttle stops a client hammering the attempt.
THROTTLE_SCOPE_CHECKOUT = "orders_checkout"

# Sales reports (ROADMAP.md §16, Phase 6). A report's window is the last `days`
# Nepal-time days, today included.
REPORT_DAYS_DEFAULT = 14
REPORT_DAYS_MAX = 90
TOP_SELLERS_LIMIT_DEFAULT = 10
TOP_SELLERS_LIMIT_MAX = 50
REPORT_PRODUCT_IDS_MAX = 100
# The two windows the per-product stats report (days).
PRODUCT_STATS_WINDOWS = (14, 30)

# Public bestsellers (ROADMAP.md §19 Phase 2, storefront INV-7): the home
# strip ranks products by units sold under the §16.1 rule, shows cards only.
BESTSELLERS_DAYS_DEFAULT = 30
BESTSELLERS_DAYS_MAX = REPORT_DAYS_MAX
BESTSELLERS_LIMIT_DEFAULT = 12
BESTSELLERS_LIMIT_MAX = 24
