"""Serializers for the company app. Public shape exposes media as streaming
endpoint paths; admin shape mirrors it plus PAN."""

from __future__ import annotations

from typing import Any

from core.media import versioned_media_url
from core.nepal.text import normalize_unicode
from inventory.constants import IMAGE_MAX_BYTES, LOGO_MAX_BYTES
from inventory.validators import sanitized_image_upload, validate_image_upload
from rest_framework import serializers

from company.constants import MEDIA_FIELDS, WHATSAPP_NUMBER_PATTERN
from company.models import BusinessHour, Company


def _normalize(value: str | None) -> str | None:
    return normalize_unicode(value) if value else value


def _media_urls(company: Company) -> dict[str, str | None]:
    """Streaming paths, versioned so a replaced image gets a new URL (``core.media``)."""
    return {
        field: (
            versioned_media_url(f"/api/v1/company/media/{field}/", company.updated_at)
            if getattr(company, field)
            else None
        )
        for field in MEDIA_FIELDS
    }


class BusinessHourSerializer(serializers.ModelSerializer):
    """Read shape."""

    class Meta:
        model = BusinessHour
        fields = ["weekday", "opens_at", "closes_at", "is_closed"]


class BusinessHourWriteSerializer(serializers.Serializer):
    """Write shape for the bulk set.

    Deliberately NOT a ModelSerializer: ``BusinessHour.weekday`` is unique, so a
    ModelSerializer would attach a ``UniqueValidator`` that runs *before* the
    service deletes the existing rows — making the weekly hours writable exactly
    once and every later save a 400. The service owns the replace-and-validate
    rules (`services.set_business_hours`).
    """

    weekday = serializers.IntegerField(min_value=0, max_value=6)
    opens_at = serializers.TimeField(required=False, allow_null=True, default=None)
    closes_at = serializers.TimeField(required=False, allow_null=True, default=None)
    is_closed = serializers.BooleanField(required=False, default=False)


class CompanyPublicSerializer(serializers.ModelSerializer):
    media = serializers.SerializerMethodField()

    class Meta:
        model = Company
        # pan_number and vat_registered are public by the owner's decision
        # (2026-09-26, ROADMAP.md §18.1): Nepali storefronts show them.
        fields = [
            "name",
            "tagline",
            "description",
            "pan_number",
            "vat_registered",
            "contact_email",
            "support_email",
            "phone_primary",
            "phone_secondary",
            "whatsapp_number",
            "address",
            "latitude",
            "longitude",
            "map_url",
            "facebook_url",
            "instagram_url",
            "tiktok_url",
            "traffic_note",
            "media",
        ]
        read_only_fields = fields

    def get_media(self, obj: Company) -> dict[str, str | None]:
        return _media_urls(obj)


class CompanyAdminSerializer(serializers.ModelSerializer):
    media = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Company
        fields = [
            "id",
            "name",
            "tagline",
            "description",
            "pan_number",
            "vat_registered",
            "contact_email",
            "support_email",
            "phone_primary",
            "phone_secondary",
            "whatsapp_number",
            "address",
            "latitude",
            "longitude",
            "map_url",
            "logo_light",
            "logo_dark",
            "hero_image",
            "facebook_url",
            "instagram_url",
            "tiktok_url",
            "traffic_note",
            "media",
            "updated_at",
        ]
        read_only_fields = ["id", "media", "updated_at"]
        extra_kwargs = {
            "logo_light": {"write_only": True, "required": False},
            "logo_dark": {"write_only": True, "required": False},
            "hero_image": {"write_only": True, "required": False},
        }

    def get_media(self, obj: Company) -> dict[str, str | None]:
        return _media_urls(obj)

    def validate_whatsapp_number(self, value: str) -> str:
        """Empty, or the international (E.164) form a wa.me link needs: +, then 8–15 digits."""
        cleaned = value.replace(" ", "").replace("-", "")
        if cleaned and not WHATSAPP_NUMBER_PATTERN.fullmatch(cleaned):
            raise serializers.ValidationError("Use the international form, e.g. +9779801234567.")
        return cleaned

    def validate_map_url(self, value: str) -> str:
        if value and not value.lower().startswith("https://"):
            raise serializers.ValidationError("Must be an https:// link.")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        for field in ("name", "tagline", "description", "address", "traffic_note"):
            if field in attrs and isinstance(attrs[field], str):
                attrs[field] = _normalize(attrs[field])
        for field, cap in (
            ("logo_light", LOGO_MAX_BYTES),
            ("logo_dark", LOGO_MAX_BYTES),
            ("hero_image", IMAGE_MAX_BYTES),
        ):
            if attrs.get(field) is not None:
                image_format = validate_image_upload(attrs[field], max_bytes=cap)
                # Stored re-encoded without metadata (EXIF GPS, camera serial)
                # under a server-generated name, like the catalogue's images (§14).
                attrs[field] = sanitized_image_upload(attrs[field], image_format)
        return attrs
