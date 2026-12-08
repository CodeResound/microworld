"""Read-only query logic for the promotions app (no side effects, §6).

The access pattern of every list is documented in ``promotions/docs/API.md``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from django.db.models import Count, Min, Q, QuerySet
from inventory.selectors import LiveDeal, publicly_visible_q

from promotions.constants import CampaignState
from promotions.models import Campaign, CampaignItem


def live_q(at: datetime, prefix: str = "") -> Q:
    """Published, and ``at`` falls inside the window (start inclusive, end exclusive)."""
    return Q(
        **{
            f"{prefix}is_published": True,
            f"{prefix}starts_at__lte": at,
            f"{prefix}ends_at__gt": at,
        }
    )


def campaign_state(campaign: Campaign, at: datetime) -> str:
    """The state a campaign is in at ``at`` (``CampaignState``); derived, never stored."""
    if not campaign.is_published:
        return CampaignState.DRAFT
    if at < campaign.starts_at:
        return CampaignState.SCHEDULED
    if at < campaign.ends_at:
        return CampaignState.LIVE
    return CampaignState.ENDED


def state_q(state: str, at: datetime) -> Q:
    """The filter for one ``CampaignState`` at ``at``, matching ``campaign_state``."""
    if state == CampaignState.DRAFT:
        return Q(is_published=False)
    if state == CampaignState.SCHEDULED:
        return Q(is_published=True, starts_at__gt=at)
    if state == CampaignState.LIVE:
        return live_q(at)
    return Q(is_published=True, ends_at__lte=at)


# ---------------------------------------------------------------------------
# The deal provider inventory calls (registered in promotions/apps.py)
# ---------------------------------------------------------------------------


def live_deals_for_variants(variant_ids: list[Any] | None, at: datetime) -> list[LiveDeal]:
    """Every deal live at ``at``, optionally only on ``variant_ids``. One query.

    A deal on an inactive variant is still returned: the variant cannot be
    bought or shown anyway, and inventory's own rules hide it.
    """
    rows = CampaignItem.objects.filter(live_q(at, "campaign__"))
    if variant_ids is not None:
        rows = rows.filter(variant_id__in=variant_ids)
    return [
        LiveDeal(
            variant_id=row["variant_id"],
            price=row["deal_price"],
            campaign_name=row["campaign__name"],
            campaign_code=row["campaign__code"],
            ends_at=row["campaign__ends_at"],
        )
        for row in rows.values("variant_id", "deal_price", "campaign__name", "campaign__code", "campaign__ends_at")
    ]


# ---------------------------------------------------------------------------
# Staff reads
# ---------------------------------------------------------------------------


def list_campaigns_admin(*, state: str | None, query: str, at: datetime) -> QuerySet[Campaign]:
    """Every campaign with its item count, newest start first; optionally one state or a name/code match."""
    rows = Campaign.objects.annotate(item_count=Count("items"))
    if state:
        rows = rows.filter(state_q(state, at))
    if query:
        rows = rows.filter(Q(name__icontains=query) | Q(code__icontains=query))
    return rows.order_by("-starts_at", "name", "id")


def get_campaign_admin(pk: Any) -> Campaign | None:
    return Campaign.objects.annotate(item_count=Count("items")).filter(pk=pk).first()


def lock_campaign(pk: Any) -> Campaign | None:
    """The campaign row, locked for the rest of the transaction."""
    return Campaign.objects.select_for_update().filter(pk=pk).first()


def list_campaign_items(campaign: Campaign) -> QuerySet[CampaignItem]:
    """A campaign's variants with their product, in the order they were added. Two joins, no per-row query."""
    return (
        CampaignItem.objects.filter(campaign=campaign)
        .select_related("variant", "variant__product")
        .order_by("created_at", "id")
    )


def get_campaign_item(campaign: Campaign, pk: Any) -> CampaignItem | None:
    return CampaignItem.objects.filter(campaign=campaign, pk=pk).select_related("variant", "variant__product").first()


def overlapping_items(
    *, variant_ids: list[Any], starts_at: datetime, ends_at: datetime, exclude_campaign: Any
) -> list[dict[str, Any]]:
    """Items of OTHER published campaigns whose window overlaps ``[starts_at, ends_at)``
    and which hold one of ``variant_ids`` (pricing rule 2)."""
    if not variant_ids:
        return []
    return list(
        CampaignItem.objects.filter(
            variant_id__in=variant_ids,
            campaign__is_published=True,
            campaign__starts_at__lt=ends_at,
            campaign__ends_at__gt=starts_at,
        )
        .exclude(campaign_id=exclude_campaign)
        .values("variant__sku", "campaign__code")
        .order_by("variant__sku", "campaign__code")
    )


# ---------------------------------------------------------------------------
# Public reads
# ---------------------------------------------------------------------------


def list_live_campaigns(at: datetime) -> QuerySet[Campaign]:
    """Live campaigns, soonest-ending first, each with the number of distinct
    storefront-visible products it holds. Campaigns with none are left out."""
    visible = Q(items__variant__is_active=True) & publicly_visible_q("items__variant__product__")
    return (
        Campaign.objects.filter(live_q(at))
        .annotate(product_count=Count("items__variant__product", filter=visible, distinct=True))
        .filter(product_count__gt=0)
        .order_by("ends_at", "name", "id")
    )


def get_live_campaign_by_code(code: str, at: datetime) -> Campaign | None:
    return Campaign.objects.filter(live_q(at), code=code.strip().upper()).first()


def live_campaign_product_ids(campaign: Campaign) -> list[Any]:
    """The storefront-visible products in a campaign, in the order their first
    variant was added. One grouped query."""
    rows = (
        CampaignItem.objects.filter(campaign=campaign, variant__is_active=True)
        .filter(publicly_visible_q("variant__product__"))
        .values("variant__product_id")
        .annotate(first_added=Min("created_at"))
        .order_by("first_added", "variant__product_id")
    )
    return [row["variant__product_id"] for row in rows]
