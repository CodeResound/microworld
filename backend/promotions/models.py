"""Data models for the promotions app.

See ``promotions/docs/DATA_CONTRACT.md``. A Campaign is a time-boxed sale; its
CampaignItems are hand-picked variants, each with a deal price (owner decision
2026-12-08). This app never writes to a variant: inventory owns the price, and
reads the deal through the provider ``promotions.apps`` registers.
"""

from __future__ import annotations

from core.models import BaseModel
from django.db import models
from django.db.models import F, Q


class Campaign(BaseModel):
    """A named sale, live between ``starts_at`` and ``ends_at`` while published."""

    name = models.CharField(max_length=150)
    # Shown to shoppers as the offer code (the WhatsApp "Offer Code:" line) and
    # snapshotted on order lines; frozen once the campaign is first published.
    code = models.CharField(max_length=40, unique=True)
    headline = models.CharField(max_length=200, blank=True)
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

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="items")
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
