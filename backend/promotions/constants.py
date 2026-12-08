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


class CampaignState(models.TextChoices):
    """Derived from ``is_published`` and the window at the moment of reading; never stored."""

    DRAFT = "draft", "Draft"
    SCHEDULED = "scheduled", "Scheduled"
    LIVE = "live", "Live"
    ENDED = "ended", "Ended"


# A campaign longer than this is a standing price, which is what
# compare_at_price is for (concepts/promotions.txt).
CAMPAIGN_MAX_DAYS = 90
CAMPAIGN_CODE_MAX_LENGTH = 40
