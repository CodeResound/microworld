"""Request validation and response shaping for the promotions app (§6).

Writes accept ISO 8601 datetimes; one sent without an offset is read as Nepal
time (§39.5), because staff plan a sale in local time. Every read returns UTC,
like the rest of the API, with the BS date beside each user-facing end time
(§39.4).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from core.nepal.calendar import to_bs
from core.nepal.text import normalize_unicode
from django.utils import timezone
from rest_framework import serializers

from promotions.constants import CouponState
from promotions.models import Campaign, CampaignItem, Coupon, CouponRedemption
from promotions.selectors import campaign_state, coupon_state
from promotions.validators import validate_promo_code

_NPT = ZoneInfo("Asia/Kathmandu")


def _bs(value: Any) -> dict[str, Any] | None:
    return to_bs(value).to_dict() if value else None


class CampaignWriteSerializer(serializers.ModelSerializer):
    starts_at = serializers.DateTimeField(default_timezone=_NPT)
    ends_at = serializers.DateTimeField(default_timezone=_NPT)

    class Meta:
        model = Campaign
        fields = ["name", "code", "headline", "starts_at", "ends_at", "is_published"]
        extra_kwargs = {"code": {"validators": []}}  # uniqueness is the service's (a 409, not a 400)

    def validate_name(self, value: str) -> str:
        value = normalize_unicode(value).strip()
        if not value:
            raise serializers.ValidationError("This field may not be blank.")
        return value

    def validate_headline(self, value: str) -> str:
        return normalize_unicode(value).strip() if value else ""

    def validate_code(self, value: str) -> str:
        value = value.strip().upper()
        validate_promo_code(value)
        return value


class CampaignAdminSerializer(serializers.ModelSerializer):
    state = serializers.SerializerMethodField()
    item_count = serializers.IntegerField(read_only=True)
    starts_at_bs = serializers.SerializerMethodField()
    ends_at_bs = serializers.SerializerMethodField()

    class Meta:
        model = Campaign
        fields = [
            "id",
            "name",
            "code",
            "headline",
            "starts_at",
            "starts_at_bs",
            "ends_at",
            "ends_at_bs",
            "is_published",
            "first_published_at",
            "state",
            "item_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_state(self, obj: Campaign) -> str:
        return campaign_state(obj, timezone.now())

    def get_starts_at_bs(self, obj: Campaign) -> dict[str, Any] | None:
        return _bs(obj.starts_at)

    def get_ends_at_bs(self, obj: Campaign) -> dict[str, Any] | None:
        return _bs(obj.ends_at)


class CampaignListQuerySerializer(serializers.Serializer):
    state = serializers.ChoiceField(choices=["draft", "scheduled", "live", "ended"], required=False)
    q = serializers.CharField(required=False, allow_blank=True, max_length=100)

    def validate_q(self, value: str) -> str:
        if "\x00" in value:
            raise serializers.ValidationError("Null characters are not allowed.")
        return normalize_unicode(value).strip()


class CampaignItemCreateSerializer(serializers.Serializer):
    variant = serializers.UUIDField()
    deal_price = serializers.DecimalField(max_digits=12, decimal_places=2)


class CampaignItemUpdateSerializer(serializers.Serializer):
    deal_price = serializers.DecimalField(max_digits=12, decimal_places=2)


class CampaignItemSerializer(serializers.ModelSerializer):
    sku = serializers.CharField(source="variant.sku", read_only=True)
    variant_suffix = serializers.CharField(source="variant.name_suffix", read_only=True)
    product = serializers.UUIDField(source="variant.product_id", read_only=True)
    product_name = serializers.CharField(source="variant.product.name", read_only=True)
    product_slug = serializers.CharField(source="variant.product.slug", read_only=True)
    regular_price = serializers.DecimalField(source="variant.price", max_digits=12, decimal_places=2, read_only=True)
    is_variant_active = serializers.BooleanField(source="variant.is_active", read_only=True)

    class Meta:
        model = CampaignItem
        fields = [
            "id",
            "variant",
            "sku",
            "variant_suffix",
            "product",
            "product_name",
            "product_slug",
            "regular_price",
            "deal_price",
            "is_variant_active",
            "created_at",
        ]
        read_only_fields = fields


class CampaignPublicSerializer(serializers.ModelSerializer):
    product_count = serializers.IntegerField(read_only=True)
    ends_at_bs = serializers.SerializerMethodField()

    class Meta:
        model = Campaign
        fields = ["name", "code", "headline", "starts_at", "ends_at", "ends_at_bs", "product_count"]
        read_only_fields = fields

    def get_ends_at_bs(self, obj: Campaign) -> dict[str, Any] | None:
        return _bs(obj.ends_at)


# ---------------------------------------------------------------------------
# Coupons
# ---------------------------------------------------------------------------


class CouponWriteSerializer(serializers.ModelSerializer):
    starts_at = serializers.DateTimeField(default_timezone=_NPT, required=False, allow_null=True)
    ends_at = serializers.DateTimeField(default_timezone=_NPT, required=False, allow_null=True)
    value = serializers.DecimalField(max_digits=12, decimal_places=2)
    max_discount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True)
    min_spend = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True)
    usage_limit = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    per_customer_limit = serializers.IntegerField(min_value=1, max_value=1000, required=False)

    class Meta:
        model = Coupon
        fields = [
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
        ]
        extra_kwargs = {"code": {"validators": []}}  # uniqueness is the service's (a 409, not a 400)

    def validate_code(self, value: str) -> str:
        value = value.strip().upper()
        validate_promo_code(value)
        return value

    def validate_description(self, value: str) -> str:
        return normalize_unicode(value).strip() if value else ""


class CouponAdminSerializer(serializers.ModelSerializer):
    state = serializers.SerializerMethodField()
    starts_at_bs = serializers.SerializerMethodField()
    ends_at_bs = serializers.SerializerMethodField()
    net_uses = serializers.SerializerMethodField()
    discount_given = serializers.SerializerMethodField()

    class Meta:
        model = Coupon
        fields = [
            "id",
            "code",
            "description",
            "kind",
            "value",
            "max_discount",
            "min_spend",
            "starts_at",
            "starts_at_bs",
            "ends_at",
            "ends_at_bs",
            "usage_limit",
            "per_customer_limit",
            "is_published",
            "first_published_at",
            "state",
            "net_uses",
            "discount_given",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_state(self, obj: Coupon) -> str:
        return coupon_state(obj, timezone.now())

    def get_starts_at_bs(self, obj: Coupon) -> dict[str, Any] | None:
        return _bs(obj.starts_at)

    def get_ends_at_bs(self, obj: Coupon) -> dict[str, Any] | None:
        return _bs(obj.ends_at)

    def get_net_uses(self, obj: Coupon) -> int:
        return obj.redeemed - obj.reversed_count

    def get_discount_given(self, obj: Coupon) -> str:
        return str((obj.redeemed_amount - obj.reversed_amount).quantize(Decimal("0.01")))


class CouponListQuerySerializer(serializers.Serializer):
    state = serializers.ChoiceField(choices=CouponState.choices, required=False)
    q = serializers.CharField(required=False, allow_blank=True, max_length=100)

    def validate_q(self, value: str) -> str:
        if "\x00" in value:
            raise serializers.ValidationError("Null characters are not allowed.")
        return normalize_unicode(value).strip()


class CouponRedemptionSerializer(serializers.ModelSerializer):
    customer_email = serializers.SerializerMethodField()
    order = serializers.UUIDField(source="order_id", read_only=True)

    class Meta:
        model = CouponRedemption
        fields = ["id", "kind", "customer", "customer_email", "order", "order_number", "amount", "created_at"]
        read_only_fields = fields

    def get_customer_email(self, obj: CouponRedemption) -> str:
        return obj.customer.email
