"""Serializers for the customers app.

Explicit ``fields`` lists everywhere; user-entered text Unicode-normalized on
write (§39.2). The password hash, lockout internals, and other customers'
data never serialize. Public review shapes mask the reviewer to a display
name only.
"""

from __future__ import annotations

from typing import Any

from core.nepal.text import normalize_unicode
from inventory.serializers import ProductCardSerializer
from rest_framework import serializers

from customers.constants import ActivityEventType
from customers.models import ActivityEvent, Address, Customer, Review, TrustedDevice, WishlistItem


def _normalize(value: str | None) -> str | None:
    return normalize_unicode(value) if value else value


class NormalizedTextMixin:
    normalized_fields: tuple[str, ...] = ()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        for field in self.normalized_fields:
            if field in attrs and isinstance(attrs[field], str):
                attrs[field] = _normalize(attrs[field])
        return super().validate(attrs)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


class RegisterSerializer(NormalizedTextMixin, serializers.ModelSerializer):
    normalized_fields = ("name", "phone")

    password = serializers.CharField(write_only=True, max_length=128)
    # Declared, not generated from the model: the model field is unique, and the
    # generated uniqueness check would answer "already exists" with a 400 — the
    # very enumeration non-revealing registration exists to prevent. The service
    # handles a taken address without saying so.
    email = serializers.EmailField(max_length=254)

    class Meta:
        model = Customer
        fields = [
            "email",
            "password",
            "name",
            "phone",
            "gender",
            "date_of_birth",
            "newsletter_opt_in",
            "marketing_opt_in",
            "preferred_channel",
        ]

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(max_length=128)
    device_id = serializers.CharField(max_length=100)
    device_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    # Development only: the trusted-device secret, which staging and production
    # carry in an HttpOnly cookie instead.
    trust_token = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class RefreshSerializer(serializers.Serializer):
    # Development only; staging and production read the refresh cookie.
    refresh = serializers.CharField(max_length=256, required=False, allow_blank=True, default="")


class LoginVerifySerializer(serializers.Serializer):
    challenge_id = serializers.UUIDField()
    code = serializers.CharField(max_length=10)
    device_id = serializers.CharField(max_length=100)
    trust_device = serializers.BooleanField(required=False, default=False)


class ChallengeResendSerializer(serializers.Serializer):
    challenge_id = serializers.UUIDField()
    device_id = serializers.CharField(max_length=100)


class CodeConfirmSerializer(serializers.Serializer):
    challenge_id = serializers.UUIDField()
    code = serializers.CharField(max_length=10)


class TokenSerializer(serializers.Serializer):
    # From the link's URL fragment (#token=...).
    token = serializers.CharField(max_length=128)


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class PasswordResetConfirmSerializer(TokenSerializer):
    new_password = serializers.CharField(max_length=128)


class EmailChangeSerializer(serializers.Serializer):
    new_email = serializers.EmailField()
    current_password = serializers.CharField(max_length=128)

    def validate_new_email(self, value: str) -> str:
        return value.strip().lower()


class OtpSettingSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()


class DeleteAccountSerializer(serializers.Serializer):
    password = serializers.CharField(max_length=128)


class TrustedDeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = TrustedDevice
        fields = ["id", "device_id", "device_name", "last_seen_at", "trusted_until", "created_at"]
        read_only_fields = fields


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(max_length=128)
    new_password = serializers.CharField(max_length=128)


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------


class ProfileSerializer(NormalizedTextMixin, serializers.ModelSerializer):
    normalized_fields = ("name", "phone")

    email_verified = serializers.BooleanField(source="is_email_verified", read_only=True)

    class Meta:
        model = Customer
        fields = [
            "id",
            "email",
            "email_verified",
            "pending_email",
            "always_require_otp",
            "name",
            "phone",
            "gender",
            "date_of_birth",
            "newsletter_opt_in",
            "marketing_opt_in",
            "preferred_channel",
            "created_at",
        ]
        read_only_fields = ["id", "email", "pending_email", "always_require_otp", "created_at"]


class AddressSerializer(NormalizedTextMixin, serializers.ModelSerializer):
    normalized_fields = ("label", "recipient_name", "street", "city", "district", "landmark")

    class Meta:
        model = Address
        fields = [
            "id",
            "label",
            "recipient_name",
            "phone",
            "street",
            "city",
            "district",
            "landmark",
            "is_default_shipping",
            "is_default_billing",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


# ---------------------------------------------------------------------------
# Wishlist
# ---------------------------------------------------------------------------


class WishlistItemSerializer(serializers.ModelSerializer):
    product = ProductCardSerializer(read_only=True)

    class Meta:
        model = WishlistItem
        fields = ["id", "product", "created_at"]
        read_only_fields = fields


# ---------------------------------------------------------------------------
# Reviews
# ---------------------------------------------------------------------------


class ReviewWriteSerializer(NormalizedTextMixin, serializers.ModelSerializer):
    normalized_fields = ("title", "body")

    class Meta:
        model = Review
        fields = ["rating", "title", "body"]


class ReviewOwnSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_slug = serializers.CharField(source="product.slug", read_only=True)

    class Meta:
        model = Review
        fields = [
            "id",
            "product",
            "product_name",
            "product_slug",
            "rating",
            "title",
            "body",
            "status",
            "is_edited",
            "moderation_note",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ReviewPublicSerializer(serializers.ModelSerializer):
    """Storefront shape: reviewer masked to a display name; no moderation internals."""

    reviewer = serializers.CharField(source="customer.name", read_only=True)

    class Meta:
        model = Review
        fields = ["id", "reviewer", "rating", "title", "body", "is_edited", "created_at"]
        read_only_fields = fields


class ReviewModerationSerializer(serializers.ModelSerializer):
    customer_email = serializers.CharField(source="customer.email", read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)

    class Meta:
        model = Review
        fields = [
            "id",
            "customer_email",
            "customer_name",
            "product",
            "product_name",
            "rating",
            "title",
            "body",
            "status",
            "is_edited",
            "edited_at",
            "moderation_note",
            "created_at",
        ]
        read_only_fields = fields


# ---------------------------------------------------------------------------
# Activity
# ---------------------------------------------------------------------------

# Client-reportable events; everything else is written server-side by actions.
TRACKABLE_EVENTS = (ActivityEventType.PRODUCT_VIEWED, ActivityEventType.PRODUCT_SEARCHED)


class ActivityTrackSerializer(serializers.Serializer):
    event_type = serializers.ChoiceField(choices=[(event, event) for event in TRACKABLE_EVENTS])
    product = serializers.UUIDField(required=False, allow_null=True, default=None)
    search_query = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["event_type"] == ActivityEventType.PRODUCT_VIEWED and not attrs.get("product"):
            raise serializers.ValidationError({"product": ["Required for product_viewed."]})
        if attrs["event_type"] == ActivityEventType.PRODUCT_SEARCHED and not attrs.get("search_query"):
            raise serializers.ValidationError({"search_query": ["Required for product_searched."]})
        if attrs.get("search_query"):
            attrs["search_query"] = _normalize(attrs["search_query"])
        return attrs


class RecentlyViewedSerializer(serializers.ModelSerializer):
    product = ProductCardSerializer(read_only=True)

    class Meta:
        model = ActivityEvent
        fields = ["product", "created_at"]
        read_only_fields = fields


class ActivityEventAdminSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True, default=None)

    class Meta:
        model = ActivityEvent
        fields = ["id", "event_type", "product", "product_name", "search_query", "metadata", "created_at"]
        read_only_fields = fields


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------


class CustomerAdminListSerializer(serializers.ModelSerializer):
    email_verified = serializers.BooleanField(source="is_email_verified", read_only=True)

    class Meta:
        model = Customer
        fields = [
            "id",
            "email",
            "email_verified",
            "name",
            "phone",
            "is_active",
            "deleted_at",
            "last_login_at",
            "created_at",
        ]
        read_only_fields = fields


class CustomerAdminDetailSerializer(CustomerAdminListSerializer):
    addresses = AddressSerializer(many=True, read_only=True)

    class Meta(CustomerAdminListSerializer.Meta):
        fields = CustomerAdminListSerializer.Meta.fields + [
            "gender",
            "date_of_birth",
            "newsletter_opt_in",
            "marketing_opt_in",
            "preferred_channel",
            "blocked_reason",
            "addresses",
        ]
        read_only_fields = fields


class BlockSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255)

    def validate_reason(self, value: str) -> str:
        return _normalize(value)


class ModerateSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")

    def validate_note(self, value: str) -> str:
        return _normalize(value) if value else value
