"""Output serializers for the notifications app. Bodies are never serialized."""

from __future__ import annotations

from rest_framework import serializers

from notifications.constants import ANNOUNCEMENT_INTRO_MAX, ANNOUNCEMENT_MAX_PRODUCTS, ANNOUNCEMENT_SUBJECT_MAX
from notifications.models import Announcement, DeliveryAttempt, OutboundEmail

_ROW_FIELDS = [
    "id",
    "category",
    "template_key",
    "to_email",
    "subject",
    "status",
    "attempts",
    "entity_type",
    "entity_id",
    "last_error",
    "next_attempt_at",
    "sent_at",
    "created_at",
]


class OutboundEmailRowSerializer(serializers.ModelSerializer):
    """A delivery-log row: metadata only. Security rows have no subject at all."""

    class Meta:
        model = OutboundEmail
        fields = _ROW_FIELDS
        read_only_fields = fields


class DeliveryAttemptSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeliveryAttempt
        fields = ["attempt_number", "outcome", "detail", "created_at"]
        read_only_fields = fields


class OutboundEmailDetailSerializer(OutboundEmailRowSerializer):
    delivery_attempts = DeliveryAttemptSerializer(many=True, read_only=True)

    class Meta(OutboundEmailRowSerializer.Meta):
        fields = [*_ROW_FIELDS, "account_type", "account_id", "expires_at", "delivery_attempts"]
        read_only_fields = fields


class AnnouncementCreateSerializer(serializers.Serializer):
    product_ids = serializers.ListField(
        child=serializers.UUIDField(), min_length=1, max_length=ANNOUNCEMENT_MAX_PRODUCTS
    )
    # Staff-written; one line, shown as the email subject. Blank = "New at <store>".
    subject = serializers.CharField(max_length=ANNOUNCEMENT_SUBJECT_MAX, required=False, allow_blank=True, default="")
    # Plain text above the products; escaped in the HTML, never rendered as markup.
    intro = serializers.CharField(max_length=ANNOUNCEMENT_INTRO_MAX, required=False, allow_blank=True, default="")


class AnnouncementSerializer(serializers.ModelSerializer):
    created_by_username = serializers.CharField(source="created_by.username", default=None, read_only=True)
    pending_count = serializers.IntegerField(read_only=True)
    sent_count = serializers.IntegerField(read_only=True)
    failed_count = serializers.IntegerField(read_only=True)
    cancelled_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Announcement
        fields = [
            "id",
            "subject",
            "intro",
            "products",
            "status",
            "audience_size",
            "queued_count",
            "pending_count",
            "sent_count",
            "failed_count",
            "cancelled_count",
            "created_by_username",
            "created_at",
            "completed_at",
            "cancelled_at",
        ]
        read_only_fields = fields
