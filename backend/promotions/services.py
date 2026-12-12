"""Business logic for the promotions app.

Campaigns hold hand-picked variants at deal prices (``concepts/promotions.txt``,
pricing rules 1 and 2). This app never writes to a variant. Every staff write
emits a central audit event. Writes to one campaign lock its row first, so two
admins editing the same campaign serialize.
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field as dataclass_field
from datetime import datetime, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import Any

from audit.services import record_event
from core.constants import ErrorCode as CoreErrorCode
from core.nepal.calendar import to_bs
from core.nepal.text import normalize_unicode
from django.db import IntegrityError, transaction
from django.utils import timezone
from inventory.selectors import get_variant_by_id
from rest_framework import status

from promotions import selectors
from promotions.constants import CAMPAIGN_MAX_DAYS, COUPON_PERCENT_MAX, CouponKind, ErrorCode, RedemptionKind
from promotions.exceptions import PromotionsError
from promotions.models import Campaign, CampaignItem, Coupon, CouponRedemption

_TEXT_FIELDS = ("name", "headline", "description")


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


def _purge_after_commit(stored: Any) -> None:
    """Delete a replaced, cleared or orphaned image file once the transaction
    commits, so a rolled-back write never points at a deleted file."""
    if stored:
        name, storage = stored.name, stored.storage
        transaction.on_commit(lambda: storage.delete(name))


@transaction.atomic
def create_campaign(
    *,
    actor: Any,
    name: str,
    code: str,
    starts_at: datetime,
    ends_at: datetime,
    headline: str = "",
    description: str = "",
    image: Any = None,
    is_published: bool = False,
) -> Campaign:
    """Create a campaign. It has no items yet, so publishing it at once cannot overlap anything."""
    _check_window(starts_at, ends_at)
    campaign = Campaign(
        name=normalize_unicode(name),
        code=code.strip().upper(),
        headline=normalize_unicode(headline) if headline else "",
        description=normalize_unicode(description) if description else "",
        image=image,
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
    purge: list[tuple[str, Any]] = []
    for field, value in data.items():
        if field == "image":
            # A new file replaces the old one; None clears it. The old file is
            # deleted once the transaction commits.
            if value is None and not campaign.image:
                continue
            if campaign.image:
                purge.append((campaign.image.name, campaign.image.storage))
            campaign.image = value
            changed.append(field)
            continue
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
    for name, storage in purge:
        transaction.on_commit(lambda name=name, storage=storage: storage.delete(name))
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
    _purge_after_commit(locked.image)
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


# ---------------------------------------------------------------------------
# Coupons — staff administration
# ---------------------------------------------------------------------------

_COUPON_FIELDS = (
    "code",
    "description",
    "kind",
    "value",
    "max_discount",
    "min_spend",
    "starts_at",
    "ends_at",
    "usage_limit",
    "per_customer_limit",
    "is_published",
)


def _coupon_not_found() -> PromotionsError:
    return PromotionsError("Coupon not found.", code=CoreErrorCode.NOT_FOUND, http_status=status.HTTP_404_NOT_FOUND)


def _code_taken() -> PromotionsError:
    return PromotionsError(
        "That code is already used by another coupon.",
        code=ErrorCode.COUPON_CODE_TAKEN,
        details={"code": ["Already used by another coupon."]},
        http_status=status.HTTP_409_CONFLICT,
    )


def _check_coupon(coupon: Coupon) -> None:
    """The rules a coupon's own fields must satisfy together (create and every update)."""
    if coupon.kind == CouponKind.PERCENT and not 0 < coupon.value <= COUPON_PERCENT_MAX:
        raise PromotionsError(
            f"A percentage coupon takes between 0 and {COUPON_PERCENT_MAX} percent off.",
            code=ErrorCode.COUPON_VALUE_INVALID,
            details={"value": [f"Above 0 and at most {COUPON_PERCENT_MAX}."]},
        )
    if coupon.kind == CouponKind.FIXED and coupon.value <= 0:
        raise PromotionsError(
            "A fixed coupon takes off more than zero.",
            code=ErrorCode.COUPON_VALUE_INVALID,
            details={"value": ["Above 0."]},
        )
    if coupon.max_discount is not None and (coupon.kind != CouponKind.PERCENT or coupon.max_discount <= 0):
        raise PromotionsError(
            "Only a percentage coupon takes a cap, and the cap is above zero.",
            code=ErrorCode.COUPON_VALUE_INVALID,
            details={"max_discount": ["Percentage coupons only, above 0."]},
        )
    if coupon.min_spend is not None and coupon.min_spend < 0:
        raise PromotionsError(
            "The minimum spend cannot be negative.",
            code=ErrorCode.COUPON_VALUE_INVALID,
            details={"min_spend": ["0 or more."]},
        )
    if coupon.starts_at is not None and coupon.ends_at is not None and coupon.ends_at <= coupon.starts_at:
        raise PromotionsError(
            "The coupon must end after it starts.",
            code=ErrorCode.COUPON_WINDOW_INVALID,
            details={"ends_at": ["Must be after starts_at."]},
        )


def _save_coupon(coupon: Coupon, fields: list[str] | None) -> Coupon:
    """Save, turning a lost race on the unique code into the documented refusal."""
    try:
        with transaction.atomic():
            coupon.save(update_fields=fields)
    except IntegrityError as exc:
        raise _code_taken() from exc
    return coupon


@transaction.atomic
def create_coupon(*, actor: Any, **data: Any) -> Coupon:
    """Create a coupon from validated fields (``_COUPON_FIELDS``); audited."""
    coupon = Coupon(**{field: data[field] for field in _COUPON_FIELDS if field in data})
    coupon.code = coupon.code.strip().upper()
    coupon.description = normalize_unicode(coupon.description) if coupon.description else ""
    _check_coupon(coupon)
    if selectors.coupon_code_taken(coupon.code):
        raise _code_taken()
    if coupon.is_published:
        coupon.first_published_at = timezone.now()
    _save_coupon(coupon, None)
    _audit(actor, "coupon_created", "coupon", coupon.id, f"Created coupon {coupon.code}.")
    return coupon


@transaction.atomic
def update_coupon(*, actor: Any, coupon: Coupon, **data: Any) -> Coupon:
    """Apply a partial update on the locked row. The code freezes once the
    coupon is first published (shoppers may hold it in their carts). Carts
    re-evaluate the coupon on their next read, and checkout's total guard
    catches a change made after a shopper saw the cart."""
    locked = selectors.lock_coupon(coupon.pk)
    if locked is None:
        raise _coupon_not_found()
    coupon = locked
    changed: list[str] = []
    for field, value in data.items():
        if field not in _COUPON_FIELDS:
            continue
        if field == "description" and value:
            value = normalize_unicode(value)
        if field == "code":
            value = value.strip().upper()
            if value != coupon.code and coupon.first_published_at is not None:
                raise PromotionsError(
                    "A coupon's code cannot change once it has been published.",
                    code=ErrorCode.COUPON_CODE_LOCKED,
                    details={"code": ["Frozen since the coupon was first published."]},
                    http_status=status.HTTP_409_CONFLICT,
                )
            if value != coupon.code and selectors.coupon_code_taken(value, exclude=coupon.pk):
                raise _code_taken()
        if getattr(coupon, field) != value:
            setattr(coupon, field, value)
            changed.append(field)
    if not changed:
        return coupon
    _check_coupon(coupon)
    if coupon.is_published and coupon.first_published_at is None:
        coupon.first_published_at = timezone.now()
        changed.append("first_published_at")
    _save_coupon(coupon, [*changed, "updated_at"])
    _audit(
        actor, "coupon_updated", "coupon", coupon.id, f"Updated coupon {coupon.code}: {', '.join(sorted(changed))}."
    )
    return coupon


@transaction.atomic
def delete_coupon(*, actor: Any, coupon: Coupon) -> None:
    """Delete a coupon that was never redeemed; one that was is unpublished instead
    (its redemptions are the record of what orders received)."""
    locked = selectors.lock_coupon(coupon.pk)
    if locked is None:
        return
    if selectors.coupon_has_redemptions(locked):
        raise PromotionsError(
            "A coupon that has been used cannot be deleted; unpublish it instead.",
            code=ErrorCode.COUPON_DELETE_BLOCKED,
            http_status=status.HTTP_409_CONFLICT,
        )
    code = locked.code
    locked.delete()
    _audit(actor, "coupon_deleted", "coupon", coupon.pk, f"Deleted coupon {code}.")


# ---------------------------------------------------------------------------
# Coupons — evaluation and redemption (called by the orders app)
# ---------------------------------------------------------------------------

_PAISA = Decimal("0.01")


@dataclass(frozen=True)
class CouponLine:
    """One cart or order line, as a coupon sees it: ``amount`` is the line total
    at the price charged; a line priced by a live deal is never discounted."""

    key: Any
    amount: Decimal
    is_deal: bool


@dataclass(frozen=True)
class CouponQuote:
    """What a coupon does to a set of lines at a moment.

    ``discount`` is the total off and ``allocations`` its share per line key
    (summing exactly to it) when ``is_applicable``; otherwise both are zero or
    empty and ``reason`` is the ``PROMOTIONS_COUPON_*`` code with a shopper
    ``message`` (and ``amount_needed`` for a minimum spend)."""

    code: str
    coupon_id: Any | None
    is_applicable: bool
    reason: str | None = None
    message: str = ""
    amount_needed: Decimal | None = None
    discount: Decimal = Decimal("0.00")
    allocations: dict[Any, Decimal] = dataclass_field(default_factory=dict)


def _refuse(code: str, coupon: Coupon | None, reason: str, message: str, **extra: Any) -> CouponQuote:
    return CouponQuote(
        code=code,
        coupon_id=coupon.pk if coupon else None,
        is_applicable=False,
        reason=reason,
        message=message,
        **extra,
    )


def coupon_discount(coupon: Coupon, eligible_total: Decimal) -> Decimal:
    """Pricing rule 4: a percentage of the eligible lines, capped; or a fixed
    amount, never more than they are worth. Half up, to the paisa."""
    if coupon.kind == CouponKind.PERCENT:
        amount = (eligible_total * coupon.value / 100).quantize(_PAISA, rounding=ROUND_HALF_UP)
        if coupon.max_discount is not None:
            amount = min(amount, coupon.max_discount)
    else:
        amount = coupon.value
    return min(amount, eligible_total).quantize(_PAISA)


def allocate(discount: Decimal, lines: list[CouponLine]) -> dict[Any, Decimal]:
    """Pricing rule 5: spread ``discount`` over ``lines`` in proportion to their
    amounts. Each share is rounded down to the paisa, and the paisa left over go
    one each to the lines with the largest remainders (ties in line order), so
    the shares always sum to exactly ``discount``."""
    total = sum((line.amount for line in lines), Decimal("0.00"))
    if not lines or total <= 0 or discount <= 0:
        return {line.key: Decimal("0.00") for line in lines}
    exact = [(line, discount * line.amount / total) for line in lines]
    shares = {line.key: value.quantize(_PAISA, rounding=ROUND_DOWN) for line, value in exact}
    left = int(((discount - sum(shares.values())) / _PAISA).to_integral_value())
    by_remainder = sorted(
        range(len(exact)), key=lambda index: (-(exact[index][1] - shares[exact[index][0].key]), index)
    )
    for index in by_remainder[:left]:
        shares[exact[index][0].key] += _PAISA
    return shares


def evaluate_coupon(
    code: str, *, customer_id: Any, lines: list[CouponLine], at: datetime | None = None, lock: bool = False
) -> CouponQuote:
    """Whether the coupon ``code`` applies to ``lines`` for this customer now,
    and what it takes off (``concepts/promotions.txt`` pricing rules 3–7).

    The checks run in a fixed order, so a shopper always sees the first thing
    to fix: unknown (or unpublished), not started, expired, used up, already
    used by this customer, nothing eligible, below the minimum spend. With
    ``lock`` the coupon row is locked for the caller's transaction (checkout),
    so two orders racing for its last use serialize (pricing rule 8)."""
    at = at or timezone.now()
    code = code.strip().upper()
    coupon = selectors.get_coupon_by_code(code, lock=lock)
    if coupon is None or not coupon.is_published:
        return _refuse(code, None, ErrorCode.COUPON_UNKNOWN, "This code is not recognised.")
    if coupon.starts_at is not None and at < coupon.starts_at:
        when = to_bs(coupon.starts_at).to_dict()["display"]
        return _refuse(code, coupon, ErrorCode.COUPON_NOT_STARTED, f"This code can be used from {when}.")
    if coupon.ends_at is not None and at >= coupon.ends_at:
        return _refuse(code, coupon, ErrorCode.COUPON_EXPIRED, "This code has expired.")
    if coupon.usage_limit is not None and selectors.net_uses(coupon) >= coupon.usage_limit:
        return _refuse(code, coupon, ErrorCode.COUPON_EXHAUSTED, "This code has been fully used.")
    if selectors.net_uses(coupon, customer_id=customer_id) >= coupon.per_customer_limit:
        return _refuse(code, coupon, ErrorCode.COUPON_ALREADY_USED, "You have already used this code.")
    eligible = [line for line in lines if not line.is_deal and line.amount > 0]
    if not eligible:
        return _refuse(
            code, coupon, ErrorCode.COUPON_NOTHING_ELIGIBLE, "This code does not apply to items already on a deal."
        )
    eligible_total = sum((line.amount for line in eligible), Decimal("0.00"))
    if coupon.min_spend is not None and eligible_total < coupon.min_spend:
        needed = (coupon.min_spend - eligible_total).quantize(_PAISA)
        return _refuse(
            code,
            coupon,
            ErrorCode.COUPON_MIN_SPEND,
            f"Add Rs. {needed} more of items not on a deal to use this code.",
            amount_needed=needed,
        )
    discount = coupon_discount(coupon, eligible_total)
    return CouponQuote(
        code=code, coupon_id=coupon.pk, is_applicable=True, discount=discount, allocations=allocate(discount, eligible)
    )


def record_redemption(*, quote: CouponQuote, customer_id: Any, order_id: Any, order_number: str) -> None:
    """Record one use of an applicable coupon on a just-placed order. Called by
    the orders app inside its placement transaction, after ``evaluate_coupon``
    with ``lock=True`` — the coupon row stays locked until that commits."""
    if not quote.is_applicable or quote.discount <= 0:
        return
    CouponRedemption.objects.create(
        coupon_id=quote.coupon_id,
        customer_id=customer_id,
        order_id=order_id,
        order_number=order_number,
        kind=RedemptionKind.REDEMPTION,
        amount=quote.discount,
    )


def reverse_redemption(*, order_id: Any) -> bool:
    """Give a cancelled order's coupon use back (pricing rule 8): one reversing
    row, never an edit. Idempotent — an order without a redemption, or already
    reversed, is left alone. Returns whether a reversal was written."""
    redemption = selectors.get_order_redemption(order_id)
    if redemption is None or selectors.order_redemption_reversed(order_id):
        return False
    CouponRedemption.objects.create(
        coupon_id=redemption.coupon_id,
        customer_id=redemption.customer_id,
        order_id=order_id,
        order_number=redemption.order_number,
        kind=RedemptionKind.REVERSAL,
        amount=redemption.amount,
    )
    return True
