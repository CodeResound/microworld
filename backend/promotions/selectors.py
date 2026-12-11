"""Read-only query logic for the promotions app (no side effects, §6).

The access pattern of every list is documented in ``promotions/docs/API.md``.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from django.db.models import Count, DecimalField, Min, Q, QuerySet, Sum, Value
from django.db.models.functions import Coalesce
from inventory.selectors import LiveDeal, publicly_visible_q

from promotions.constants import CampaignState, CouponState, RedemptionKind
from promotions.models import Campaign, CampaignItem, Coupon, CouponRedemption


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


def get_campaign(pk: Any) -> Campaign | None:
    """One campaign by id, without annotations (the image stream)."""
    return Campaign.objects.filter(pk=pk).first()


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


# ---------------------------------------------------------------------------
# Coupons
# ---------------------------------------------------------------------------


def coupon_state(coupon: Coupon, at: datetime) -> str:
    """The state a coupon is in at ``at`` (``CouponState``); derived, never stored."""
    if not coupon.is_published:
        return CouponState.DRAFT
    if coupon.starts_at is not None and at < coupon.starts_at:
        return CouponState.SCHEDULED
    if coupon.ends_at is not None and at >= coupon.ends_at:
        return CouponState.ENDED
    return CouponState.ACTIVE


def coupon_state_q(state: str, at: datetime) -> Q:
    """The filter for one ``CouponState`` at ``at``, matching ``coupon_state``."""
    if state == CouponState.DRAFT:
        return Q(is_published=False)
    if state == CouponState.SCHEDULED:
        return Q(is_published=True, starts_at__gt=at)
    if state == CouponState.ENDED:
        return Q(is_published=True, ends_at__lte=at)
    return (
        Q(is_published=True)
        & (Q(starts_at__isnull=True) | Q(starts_at__lte=at))
        & (Q(ends_at__isnull=True) | Q(ends_at__gt=at))
    )


_MONEY = DecimalField(max_digits=12, decimal_places=2)


def _signed_count(kind: str, prefix: str = "") -> Count:
    return Count(f"{prefix}id", filter=Q(**{f"{prefix}kind": kind}))


def _with_usage(rows: QuerySet[Coupon]) -> QuerySet[Coupon]:
    """``net_uses`` (redemptions minus reversals) and ``discount_given`` (their
    amounts likewise), in one grouped query."""
    return rows.annotate(
        redeemed=_signed_count(RedemptionKind.REDEMPTION, "redemptions__"),
        reversed_count=_signed_count(RedemptionKind.REVERSAL, "redemptions__"),
        redeemed_amount=Coalesce(
            Sum("redemptions__amount", filter=Q(redemptions__kind=RedemptionKind.REDEMPTION)),
            Value(Decimal("0.00")),
            output_field=_MONEY,
        ),
        reversed_amount=Coalesce(
            Sum("redemptions__amount", filter=Q(redemptions__kind=RedemptionKind.REVERSAL)),
            Value(Decimal("0.00")),
            output_field=_MONEY,
        ),
    )


def list_coupons_admin(*, state: str | None, query: str, at: datetime) -> QuerySet[Coupon]:
    """Every coupon with its usage figures, newest first; optionally one state or a code/description match."""
    rows = _with_usage(Coupon.objects.all())
    if state:
        rows = rows.filter(coupon_state_q(state, at))
    if query:
        rows = rows.filter(Q(code__icontains=query) | Q(description__icontains=query))
    return rows.order_by("-created_at", "code", "id")


def get_coupon_admin(pk: Any) -> Coupon | None:
    return _with_usage(Coupon.objects.filter(pk=pk)).first()


def lock_coupon(pk: Any) -> Coupon | None:
    """The coupon row, locked for the rest of the transaction."""
    return Coupon.objects.select_for_update().filter(pk=pk).first()


def coupon_code_taken(code: str, *, exclude: Any = None) -> bool:
    rows = Coupon.objects.filter(code=code)
    if exclude is not None:
        rows = rows.exclude(pk=exclude)
    return rows.exists()


def get_coupon_by_code(code: str, *, lock: bool = False) -> Coupon | None:
    """The coupon with this code (any case), published or not; locked when asked."""
    rows = Coupon.objects.filter(code=code.strip().upper())
    if lock:
        rows = rows.select_for_update()
    return rows.first()


def net_uses(coupon: Coupon, *, customer_id: Any = None) -> int:
    """Redemptions minus reversals, overall or for one customer. One query."""
    rows = CouponRedemption.objects.filter(coupon=coupon)
    if customer_id is not None:
        rows = rows.filter(customer_id=customer_id)
    counts = rows.aggregate(
        redeemed=_signed_count(RedemptionKind.REDEMPTION), reversed_count=_signed_count(RedemptionKind.REVERSAL)
    )
    return counts["redeemed"] - counts["reversed_count"]


def coupon_has_redemptions(coupon: Coupon) -> bool:
    return CouponRedemption.objects.filter(coupon=coupon).exists()


def get_order_redemption(order_id: Any) -> CouponRedemption | None:
    """The redemption recorded for an order, if it used a coupon."""
    return (
        CouponRedemption.objects.filter(order_id=order_id, kind=RedemptionKind.REDEMPTION)
        .select_related("coupon")
        .first()
    )


def order_redemption_reversed(order_id: Any) -> bool:
    return CouponRedemption.objects.filter(order_id=order_id, kind=RedemptionKind.REVERSAL).exists()


def list_coupon_redemptions(coupon: Coupon) -> QuerySet[CouponRedemption]:
    """A coupon's ledger, newest first, with the customer (one join)."""
    return CouponRedemption.objects.filter(coupon=coupon).select_related("customer").order_by("-created_at", "-id")
