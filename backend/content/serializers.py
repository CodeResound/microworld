"""Request validation and response shaping for the content app (§6).

Every read returns UTC with the BS date of ``last_updated_at`` beside it: the
"Last updated" line of a policy page is user-facing (§39.4).
"""

from __future__ import annotations

from typing import Any

from core.nepal.calendar import to_bs
from core.nepal.text import normalize_unicode
from rest_framework import serializers

from content.constants import PAGE_BODY_MAX_LENGTH, PAGE_SEARCH_MAX_LENGTH
from content.models import Page
from content.validators import validate_page_slug


def _bs(value: Any) -> dict[str, Any] | None:
    return to_bs(value).to_dict() if value else None


class PageWriteSerializer(serializers.ModelSerializer):
    body = serializers.CharField(max_length=PAGE_BODY_MAX_LENGTH, trim_whitespace=False)

    class Meta:
        model = Page
        fields = ["slug", "title", "body", "seo_title", "seo_description", "is_published"]
        extra_kwargs = {"slug": {"validators": []}}  # uniqueness is the service's (a 409, not a 400)

    def validate_slug(self, value: str) -> str:
        value = value.strip().lower()
        validate_page_slug(value)
        return value

    def validate_title(self, value: str) -> str:
        value = normalize_unicode(value).strip()
        if not value:
            raise serializers.ValidationError("This field may not be blank.")
        return value

    def validate_body(self, value: str) -> str:
        value = normalize_unicode(value).strip()
        if not value:
            raise serializers.ValidationError("This field may not be blank.")
        if "\x00" in value:
            raise serializers.ValidationError("Remove the NUL character.")
        return value

    def validate_seo_title(self, value: str) -> str:
        return normalize_unicode(value).strip() if value else ""

    def validate_seo_description(self, value: str) -> str:
        return normalize_unicode(value).strip() if value else ""


class PageAdminSerializer(serializers.ModelSerializer):
    last_updated_at_bs = serializers.SerializerMethodField()

    class Meta:
        model = Page
        fields = [
            "id",
            "slug",
            "title",
            "body",
            "seo_title",
            "seo_description",
            "is_published",
            "last_updated_at",
            "last_updated_at_bs",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_last_updated_at_bs(self, obj: Page) -> dict[str, Any] | None:
        return _bs(obj.last_updated_at)


class PageAdminRowSerializer(PageAdminSerializer):
    """A staff list row: PageAdmin without the body, which can be long."""

    class Meta(PageAdminSerializer.Meta):
        fields = [field for field in PageAdminSerializer.Meta.fields if field != "body"]
        read_only_fields = fields


class PageListQuerySerializer(serializers.Serializer):
    q = serializers.CharField(required=False, allow_blank=True, max_length=PAGE_SEARCH_MAX_LENGTH)

    def validate_q(self, value: str) -> str:
        if "\x00" in value:
            raise serializers.ValidationError("Remove the NUL character.")
        return normalize_unicode(value).strip()


class PageLinkPublicSerializer(serializers.ModelSerializer):
    """One footer link: the page's slug and title."""

    class Meta:
        model = Page
        fields = ["slug", "title"]
        read_only_fields = fields


class PagePublicSerializer(serializers.ModelSerializer):
    last_updated_at_bs = serializers.SerializerMethodField()

    class Meta:
        model = Page
        fields = ["slug", "title", "body", "seo_title", "seo_description", "last_updated_at", "last_updated_at_bs"]
        read_only_fields = fields

    def get_last_updated_at_bs(self, obj: Page) -> dict[str, Any] | None:
        return _bs(obj.last_updated_at)
