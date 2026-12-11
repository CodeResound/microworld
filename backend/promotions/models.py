"""Data models for the promotions app.

See ``promotions/docs/DATA_CONTRACT.md``. A Campaign is a time-boxed sale; its
CampaignItems are hand-picked variants, each with a deal price (owner decision
2026-12-08). This app never writes to a variant: inventory owns the price, and
reads the deal through the provider ``promotions.apps`` registers.

A Coupon is a code a shopper types at checkout; CouponRedemption is its
append-only use ledger, written by the orders app through this app's services.
"""

from __future__ import annotations

from core.models import BaseModel
from django.db import models
from django.db.models import F, Q

from promotions.constants import CAMPAIGN_DESCRIPTION_MAX_LENGTH, CouponKind, RedemptionKind


class Campaign(BaseModel):
    """A named sale, live between ``starts_at`` and ``ends_at`` while published."""

    name = models.CharField(max_length=150)
    # Shown to shoppers as the offer code (the WhatsApp "Offer Code:" line) and
    # snapshotted on order lines; frozen once the campaign is first published.
    code = models.CharField(max_length=40, unique=True)
    headline = models.CharField(max_length=200, blank=True)
    description = models.TextField(max_length=CAMPAIGN_DESCRIPTION_MAX_LENGTH, blank=True)
    # The campaign's banner. Served only through the image stream (never a raw
    # MEDIA path): public while the campaign is live, staff preview otherwise.
    image = models.ImageField(upload_to="promotions/campaigns/", null=True, blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    is_published = models.BooleanField(default=False)
    # Set the first time the campaign is published and never cleared: a
    # campaign that was ever public cannot be deleted or have its code changed.
    first_published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-starts_at", "name"]
        constraints = [
            models.CheckConstraint(condition=Q(ends_at__gt=F("starts_at")), name="chk_campaign_window"),
        ]
        indexes = [
            # The live-deal lookup every card, cart and checkout makes:
            # published campaigns whose window holds "now".
            models.Index(fields=["is_published", "ends_at", "starts_at"], name="idx_campaign_live"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


class CampaignItem(BaseModel):
    """One variant in a campaign, at its hand-picked deal price."""

    # Indexed as the leading column of uniq_campaign_item_variant (campaign, variant).
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="items", db_index=False)
    variant = models.ForeignKey("inventory.ProductVariant", on_delete=models.CASCADE, related_name="+")
    deal_price = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["campaign", "variant"], name="uniq_campaign_item_variant"),
            models.CheckConstraint(condition=Q(deal_price__gt=0), name="chk_campaign_item_price_positive"),
        ]

    def __str__(self) -> str:
        return f"{self.campaign.code}: {self.variant_id} at {self.deal_price}"


class Coupon(BaseModel):
    """A code that takes a percentage or a fixed amount off the lines not on a deal."""

    # Typed by shoppers; matched case-insensitively (stored upper-case) and
    # frozen once the coupon is first published.
    code = models.CharField(max_length=40, unique=True)
    # Internal: never shown to shoppers.
    description = models.CharField(max_length=500, blank=True)
    kind = models.CharField(max_length=10, choices=CouponKind.choices)
    # Percent (0 < value <= 100) or rupees (> 0), per ``kind``.
    value = models.DecimalField(max_digits=12, decimal_places=2)
    # Percentage coupons only: the most it takes off, in rupees.
    max_discount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    # Measured over the lines not on a deal (pricing rule 3).
    min_spend = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    # Net uses (redemptions minus reversals) across everyone; null = unlimited.
    usage_limit = models.PositiveIntegerField(null=True, blank=True)
    per_customer_limit = models.PositiveSmallIntegerField(default=1)
    is_published = models.BooleanField(default=False)
    first_published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "code"]
        constraints = [
            models.CheckConstraint(condition=Q(value__gt=0), name="chk_coupon_value_positive"),
            models.CheckConstraint(
                condition=Q(kind=CouponKind.FIXED) | Q(value__lte=100), name="chk_coupon_percent_max"
            ),
            models.CheckConstraint(
                condition=Q(max_discount__isnull=True) | Q(kind=CouponKind.PERCENT, max_discount__gt=0),
                name="chk_coupon_cap_percent_only",
            ),
            models.CheckConstraint(
                condition=Q(min_spend__isnull=True) | Q(min_spend__gte=0), name="chk_coupon_min_spend"
            ),
            models.CheckConstraint(
                condition=Q(starts_at__isnull=True) | Q(ends_at__isnull=True) | Q(ends_at__gt=F("starts_at")),
                name="chk_coupon_window",
            ),
            models.CheckConstraint(condition=Q(per_customer_limit__gte=1), name="chk_coupon_per_customer_min"),
            models.CheckConstraint(
                condition=Q(usage_limit__isnull=True) | Q(usage_limit__gte=1), name="chk_coupon_usage_min"
            ),
        ]

    def __str__(self) -> str:
        return self.code


class CouponRedemption(BaseModel):
    """One use of a coupon on one order, or its reversal. Append-only: rows are
    never edited or deleted. Net uses = redemptions minus reversals."""

    # Indexed as the leading column of idx_redemption_coupon (coupon, kind).
    coupon = models.ForeignKey(Coupon, on_delete=models.PROTECT, related_name="redemptions", db_index=False)
    customer = models.ForeignKey("customers.Customer", on_delete=models.PROTECT, related_name="+")
    # The order is referenced by id and number, not by foreign key: the orders
    # app calls this one, and a key back would make the two depend on each other.
    order_id = models.UUIDField()
    order_number = models.CharField(max_length=20)
    kind = models.CharField(max_length=12, choices=RedemptionKind.choices)
    # The discount the order received (the same amount on its reversal).
    amount = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            # One redemption per order, and at most one reversal of it.
            models.UniqueConstraint(fields=["order_id", "kind"], name="uniq_redemption_order_kind"),
            models.CheckConstraint(condition=Q(amount__gt=0), name="chk_redemption_amount_positive"),
        ]
        indexes = [
            # Net-use counts for the usage limits: per coupon, and per coupon and customer.
            models.Index(fields=["coupon", "customer", "kind"], name="idx_redemption_customer"),
            models.Index(fields=["coupon", "kind"], name="idx_redemption_coupon"),
        ]

    def __str__(self) -> str:
        return f"{self.coupon.code} {self.kind} on {self.order_number}"
