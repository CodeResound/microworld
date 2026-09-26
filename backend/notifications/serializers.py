"""Output serializers for the notifications app. Bodies are never serialized."""

from __future__ import annotations

from rest_framework import serializers

from notifications.models import DeliveryAttempt, OutboundEmail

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
