"""Business logic for the promotions app.

Campaigns hold hand-picked variants at deal prices (``concepts/promotions.txt``,
pricing rules 1 and 2). This app never writes to a variant. Every staff write
emits a central audit event. Writes to one campaign lock its row first, so two
admins editing the same campaign serialize.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from audit.services import record_event
from core.constants import ErrorCode as CoreErrorCode
from core.nepal.text import normalize_unicode
from django.db import IntegrityError, transaction
from django.utils import timezone
from inventory.selectors import get_variant_by_id
from rest_framework import status

from promotions import selectors
from promotions.constants import CAMPAIGN_MAX_DAYS, ErrorCode
from promotions.exceptions import PromotionsError
from promotions.models import Campaign, CampaignItem

_TEXT_FIELDS = ("name", "headline")


def _audit(actor: Any, action: str, entity_type: str, entity_id: Any, summary: str, **extra: Any) -> None:
    record_event(
        app_label="promotions",
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        actor_type="admin",
        actor_id=getattr(actor, "id", None),
        actor_label=getattr(actor, "username", ""),
        summary=summary,
        **extra,
    )


def _check_window(starts_at: datetime, ends_at: datetime) -> None:
    if ends_at <= starts_at:
        raise PromotionsError(
            "The campaign must end after it starts.",
            code=ErrorCode.CAMPAIGN_WINDOW_INVALID,
            details={"ends_at": ["Must be after starts_at."]},
        )
    if ends_at - starts_at > timedelta(days=CAMPAIGN_MAX_DAYS):
        raise PromotionsError(
            f"A campaign can run for at most {CAMPAIGN_MAX_DAYS} days.",
            code=ErrorCode.CAMPAIGN_WINDOW_INVALID,
            details={"ends_at": [f"At most {CAMPAIGN_MAX_DAYS} days after starts_at."]},
        )


def _check_no_overlap(campaign: Campaign, variant_ids: list[Any]) -> None:
    """Refuse when a published campaign would share a variant with another
    published campaign over overlapping windows (pricing rule 2). Drafts never
    conflict: only a published campaign can price anything."""
    if not campaign.is_published:
        return
    clashes = selectors.overlapping_items(
        variant_ids=variant_ids,
        starts_at=campaign.starts_at,
        ends_at=campaign.ends_at,
        exclude_campaign=campaign.pk,
    )
    if clashes:
        raise PromotionsError(
            "A variant is already in another campaign over the same dates.",
            code=ErrorCode.CAMPAIGN_OVERLAP,
            details={"overlaps": [f"{row['variant__sku']} is in {row['campaign__code']}" for row in clashes]},
            http_status=status.HTTP_409_CONFLICT,
        )


def _save_code(campaign: Campaign, fields: list[str] | None) -> Campaign:
    """Save, turning a lost race on the unique code into the documented refusal."""
    try:
        with transaction.atomic():
            campaign.save(update_fields=fields)
    except IntegrityError as exc:
        raise PromotionsError(
            "That code is already used by another campaign.",
            code=ErrorCode.CAMPAIGN_CODE_TAKEN,
            details={"code": ["Already used by another campaign."]},
            http_status=status.HTTP_409_CONFLICT,
        ) from exc
    return campaign


# ---------------------------------------------------------------------------
# Campaigns
# ---------------------------------------------------------------------------


@transaction.atomic
def create_campaign(
    *,
    actor: Any,
    name: str,
    code: str,
    starts_at: datetime,
    ends_at: datetime,
    headline: str = "",
    is_published: bool = False,
) -> Campaign:
    """Create a campaign. It has no items yet, so publishing it at once cannot overlap anything."""
    _check_window(starts_at, ends_at)
    campaign = Campaign(
        name=normalize_unicode(name),
        code=code.strip().upper(),
        headline=normalize_unicode(headline) if headline else "",
        starts_at=starts_at,
        ends_at=ends_at,
        is_published=is_published,
        first_published_at=timezone.now() if is_published else None,
    )
    if Campaign.objects.filter(code=campaign.code).exists():
        raise PromotionsError(
            "That code is already used by another campaign.",
            code=ErrorCode.CAMPAIGN_CODE_TAKEN,
            details={"code": ["Already used by another campaign."]},
            http_status=status.HTTP_409_CONFLICT,
        )
    _save_code(campaign, None)
    _audit(actor, "campaign_created", "campaign", campaign.id, f"Created campaign {campaign.code}.")
    return campaign


@transaction.atomic
def update_campaign(*, actor: Any, campaign: Campaign, **data: Any) -> Campaign:
    """Apply a partial update on the locked row.

    The code is frozen once the campaign has ever been published (orders and
    shoppers have seen it). Publishing, or moving a published campaign's
    window, re-checks every item for overlaps.
    """
    locked = selectors.lock_campaign(campaign.pk)
    if locked is None:
        raise PromotionsError(
            "Campaign not found.", code=CoreErrorCode.NOT_FOUND, http_status=status.HTTP_404_NOT_FOUND
        )
    campaign = locked
    changed: list[str] = []
    for field, value in data.items():
        if field in _TEXT_FIELDS and value:
            value = normalize_unicode(value)
        if field == "code":
            value = value.strip().upper()
            if value != campaign.code and campaign.first_published_at is not None:
                raise PromotionsError(
                    "A campaign's code cannot change once it has been published.",
                    code=ErrorCode.CAMPAIGN_CODE_LOCKED,
                    details={"code": ["Frozen since the campaign was first published."]},
                    http_status=status.HTTP_409_CONFLICT,
                )
            if value != campaign.code and Campaign.objects.filter(code=value).exclude(pk=campaign.pk).exists():
                raise PromotionsError(
                    "That code is already used by another campaign.",
                    code=ErrorCode.CAMPAIGN_CODE_TAKEN,
                    details={"code": ["Already used by another campaign."]},
                    http_status=status.HTTP_409_CONFLICT,
                )
        if getattr(campaign, field) != value:
            setattr(campaign, field, value)
            changed.append(field)
    if not changed:
        return campaign
    _check_window(campaign.starts_at, campaign.ends_at)
    if campaign.is_published and {"is_published", "starts_at", "ends_at"} & set(changed):
        _check_no_overlap(campaign, list(campaign.items.values_list("variant_id", flat=True)))
    if campaign.is_published and campaign.first_published_at is None:
        campaign.first_published_at = timezone.now()
        changed.append("first_published_at")
    _save_code(campaign, [*changed, "updated_at"])
    _audit(
        actor,
        "campaign_updated",
        "campaign",
        campaign.id,
        f"Updated campaign {campaign.code}: {', '.join(sorted(changed))}.",
    )
    return campaign


@transaction.atomic
def delete_campaign(*, actor: Any, campaign: Campaign) -> None:
    """Delete a campaign that was never published. One that was is unpublished
    or left to end instead: shoppers and order lines have seen it."""
    locked = selectors.lock_campaign(campaign.pk)
    if locked is None:
        return
    if locked.first_published_at is not None:
        raise PromotionsError(
            "A campaign that has been published cannot be deleted; unpublish it instead.",
            code=ErrorCode.CAMPAIGN_DELETE_BLOCKED,
            http_status=status.HTTP_409_CONFLICT,
        )
    code = locked.code
    locked.delete()
    _audit(actor, "campaign_deleted", "campaign", campaign.pk, f"Deleted draft campaign {code}.")


# ---------------------------------------------------------------------------
# Campaign items
# ---------------------------------------------------------------------------


def _check_deal_price(deal_price: Decimal, regular_price: Decimal) -> None:
    if deal_price <= 0 or deal_price >= regular_price:
        raise PromotionsError(
            "The deal price must be above zero and below the variant's regular price.",
            code=ErrorCode.ITEM_PRICE_INVALID,
            details={"deal_price": [f"Must be more than 0 and less than {regular_price}."]},
        )


@transaction.atomic
def add_campaign_item(*, actor: Any, campaign: Campaign, variant_id: Any, deal_price: Decimal) -> CampaignItem:
    """Add a variant at a deal price below its current regular price."""
    locked = selectors.lock_campaign(campaign.pk)
    if locked is None:
        raise PromotionsError(
            "Campaign not found.", code=CoreErrorCode.NOT_FOUND, http_status=status.HTTP_404_NOT_FOUND
        )
    variant = get_variant_by_id(variant_id)
    if variant is None or not variant.is_active:
        raise PromotionsError(
            "Choose an active variant.",
            code=ErrorCode.ITEM_VARIANT_INVALID,
            details={"variant": ["No active variant has this id."]},
        )
    if CampaignItem.objects.filter(campaign=locked, variant=variant).exists():
        raise PromotionsError(
            "This variant is already in the campaign.",
            code=ErrorCode.ITEM_DUPLICATE,
            details={"variant": ["Already in this campaign; change its deal price instead."]},
            http_status=status.HTTP_409_CONFLICT,
        )
    _check_deal_price(deal_price, variant.price)
    _check_no_overlap(locked, [variant.id])
    item = CampaignItem.objects.create(campaign=locked, variant=variant, deal_price=deal_price)
    _audit(
        actor,
        "campaign_item_added",
        "campaign",
        locked.id,
        f"Added {variant.sku} to {locked.code} at {deal_price} (regular {variant.price}).",
    )
    return item


@transaction.atomic
def update_campaign_item(*, actor: Any, item: CampaignItem, deal_price: Decimal) -> CampaignItem:
    locked = selectors.lock_campaign(item.campaign_id)
    if locked is None:
        raise PromotionsError(
            "Campaign not found.", code=CoreErrorCode.NOT_FOUND, http_status=status.HTTP_404_NOT_FOUND
        )
    _check_deal_price(deal_price, item.variant.price)
    previous = item.deal_price
    item.deal_price = deal_price
    item.save(update_fields=["deal_price", "updated_at"])
    _audit(
        actor,
        "campaign_item_updated",
        "campaign",
        locked.id,
        f"{item.variant.sku} in {locked.code}: {previous} -> {deal_price}.",
    )
    return item


@transaction.atomic
def remove_campaign_item(*, actor: Any, item: CampaignItem) -> None:
    locked = selectors.lock_campaign(item.campaign_id)
    if locked is None:
        return
    sku = item.variant.sku
    item.delete()
    _audit(actor, "campaign_item_removed", "campaign", locked.id, f"Removed {sku} from {locked.code}.")
