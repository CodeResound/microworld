"""Error codes, states and limits for the promotions app."""

from django.db import models


class ErrorCode:
    """`APP_RESOURCE_REASON` error codes for the promotions app (§7)."""

    CAMPAIGN_WINDOW_INVALID = "PROMOTIONS_CAMPAIGN_WINDOW_INVALID"
    CAMPAIGN_CODE_TAKEN = "PROMOTIONS_CAMPAIGN_CODE_TAKEN"
    CAMPAIGN_CODE_LOCKED = "PROMOTIONS_CAMPAIGN_CODE_LOCKED"
    CAMPAIGN_DELETE_BLOCKED = "PROMOTIONS_CAMPAIGN_DELETE_BLOCKED"
    CAMPAIGN_OVERLAP = "PROMOTIONS_CAMPAIGN_OVERLAP"
    ITEM_DUPLICATE = "PROMOTIONS_ITEM_DUPLICATE"
    ITEM_PRICE_INVALID = "PROMOTIONS_ITEM_PRICE_INVALID"
    ITEM_VARIANT_INVALID = "PROMOTIONS_ITEM_VARIANT_INVALID"
    # Coupon administration.
    COUPON_CODE_TAKEN = "PROMOTIONS_COUPON_CODE_TAKEN"
    COUPON_CODE_LOCKED = "PROMOTIONS_COUPON_CODE_LOCKED"
    COUPON_DELETE_BLOCKED = "PROMOTIONS_COUPON_DELETE_BLOCKED"
    COUPON_VALUE_INVALID = "PROMOTIONS_COUPON_VALUE_INVALID"
    COUPON_WINDOW_INVALID = "PROMOTIONS_COUPON_WINDOW_INVALID"
    # Why a coupon does not apply to a cart (concepts/promotions.txt flow 3):
    # each its own code, so a shopper can tell what to do.
    COUPON_UNKNOWN = "PROMOTIONS_COUPON_UNKNOWN"
    COUPON_NOT_STARTED = "PROMOTIONS_COUPON_NOT_STARTED"
    COUPON_EXPIRED = "PROMOTIONS_COUPON_EXPIRED"
    COUPON_EXHAUSTED = "PROMOTIONS_COUPON_EXHAUSTED"
    COUPON_ALREADY_USED = "PROMOTIONS_COUPON_ALREADY_USED"
    COUPON_NOTHING_ELIGIBLE = "PROMOTIONS_COUPON_NOTHING_ELIGIBLE"
    COUPON_MIN_SPEND = "PROMOTIONS_COUPON_MIN_SPEND"


class CampaignState(models.TextChoices):
    """Derived from ``is_published`` and the window at the moment of reading; never stored."""

    DRAFT = "draft", "Draft"
    SCHEDULED = "scheduled", "Scheduled"
    LIVE = "live", "Live"
    ENDED = "ended", "Ended"


class CouponKind(models.TextChoices):
    PERCENT = "percent", "Percentage off"
    FIXED = "fixed", "Fixed amount off"


class CouponState(models.TextChoices):
    """Derived from ``is_published`` and the optional window; never stored.
    A coupon whose uses ran out stays ``active``: compare ``net_uses`` with
    ``usage_limit``."""

    DRAFT = "draft", "Draft"
    SCHEDULED = "scheduled", "Scheduled"
    ACTIVE = "active", "Active"
    ENDED = "ended", "Ended"


class RedemptionKind(models.TextChoices):
    """A redemption takes a use; a reversal (the order was cancelled) gives it back."""

    REDEMPTION = "redemption", "Redemption"
    REVERSAL = "reversal", "Reversal"


COUPON_PERCENT_MAX = 100
COUPON_DESCRIPTION_MAX_LENGTH = 500

# A campaign longer than this is a standing price, which is what
# compare_at_price is for (concepts/promotions.txt).
CAMPAIGN_MAX_DAYS = 90
CAMPAIGN_CODE_MAX_LENGTH = 40
# A campaign's shopper-facing description (plain text).
CAMPAIGN_DESCRIPTION_MAX_LENGTH = 2000
