"""Request validation and response shaping for the content app (§6).

Every read returns UTC with the BS date of ``last_updated_at`` beside it: the
"Last updated" line of a policy page is user-facing (§39.4). A collection's
schedule carries its BS dates the same way.
"""

from __future__ import annotations

from typing import Any
from zoneinfo import ZoneInfo

from core.media import versioned_media_url
from core.nepal.calendar import to_bs
from core.nepal.text import normalize_unicode
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from inventory.constants import IMAGE_MAX_BYTES
from inventory.validators import sanitized_image_upload, validate_image_upload
from rest_framework import serializers

from content.constants import (
    COLLECTION_DESCRIPTION_MAX_LENGTH,
    COLLECTION_IMAGE_FIELDS,
    COLLECTION_SEARCH_MAX_LENGTH,
    PAGE_BODY_MAX_LENGTH,
    PAGE_SEARCH_MAX_LENGTH,
)
from content.models import Collection, CollectionItem, Page
from content.validators import validate_collection_slug, validate_page_slug

# Schedules are entered in Nepal time (§39.5): a datetime sent without an
# offset is read as Asia/Kathmandu.
_NPT = ZoneInfo("Asia/Kathmandu")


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


# ---------------------------------------------------------------------------
# Collections
# ---------------------------------------------------------------------------


def collection_image_url(collection: Collection, field: str) -> str | None:
    """The streaming path of a collection image, versioned so a replaced image
    gets a new URL (``core.media``); None when the image is not set."""
    if not getattr(collection, field):
        return None
    kind = field.removesuffix("_image")
    return versioned_media_url(f"/api/v1/content/collections/{collection.id}/images/{kind}/", collection.updated_at)


def _text(value: str) -> str:
    if "\x00" in value:
        raise serializers.ValidationError("Remove the NUL character.")
    return normalize_unicode(value).strip()


def _required_text(value: str) -> str:
    value = _text(value)
    if not value:
        raise serializers.ValidationError("This field may not be blank.")
    return value


class CollectionWriteSerializer(serializers.ModelSerializer):
    description = serializers.CharField(
        max_length=COLLECTION_DESCRIPTION_MAX_LENGTH, required=False, allow_blank=True, trim_whitespace=False
    )
    shows_from = serializers.DateTimeField(default_timezone=_NPT, required=False, allow_null=True)
    shows_until = serializers.DateTimeField(default_timezone=_NPT, required=False, allow_null=True)
    header_image = serializers.ImageField(required=False, allow_null=True)
    card_image = serializers.ImageField(required=False, allow_null=True)

    class Meta:
        model = Collection
        fields = [
            "slug",
            "label",
            "card_title",
            "page_title",
            "tagline",
            "description",
            "header_image",
            "card_image",
            "text_color",
            "action_color",
            "is_published",
            "shows_from",
            "shows_until",
            "position",
        ]
        extra_kwargs = {"slug": {"validators": []}}  # uniqueness is the service's (a 409, not a 400)

    def validate_slug(self, value: str) -> str:
        value = value.strip().lower()
        validate_collection_slug(value)
        return value

    def validate_label(self, value: str) -> str:
        return _required_text(value)

    def validate_card_title(self, value: str) -> str:
        return _required_text(value)

    def validate_page_title(self, value: str) -> str:
        return _required_text(value)

    def validate_tagline(self, value: str) -> str:
        return _text(value) if value else ""

    def validate_description(self, value: str) -> str:
        return _text(value) if value else ""

    def validate_text_color(self, value: str) -> str:
        return value.strip().upper()

    def validate_action_color(self, value: str) -> str:
        return value.strip().upper()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        for field in COLLECTION_IMAGE_FIELDS:
            if attrs.get(field) is not None:
                try:
                    image_format = validate_image_upload(attrs[field], max_bytes=IMAGE_MAX_BYTES)
                except DjangoValidationError as exc:
                    raise serializers.ValidationError({field: exc.messages}) from exc
                # Stored re-encoded without metadata (EXIF GPS, camera serial)
                # under a server-generated name, like the catalogue's images (§14).
                attrs[field] = sanitized_image_upload(attrs[field], image_format)
        return attrs


class _CollectionMediaMixin(serializers.Serializer):
    header_image_url = serializers.SerializerMethodField()
    card_image_url = serializers.SerializerMethodField()

    def get_header_image_url(self, obj: Collection) -> str | None:
        return collection_image_url(obj, "header_image")

    def get_card_image_url(self, obj: Collection) -> str | None:
        return collection_image_url(obj, "card_image")


class CollectionAdminSerializer(_CollectionMediaMixin, serializers.ModelSerializer):
    shows_from_bs = serializers.SerializerMethodField()
    shows_until_bs = serializers.SerializerMethodField()
    is_live = serializers.SerializerMethodField()
    item_count = serializers.SerializerMethodField()
    visible_item_count = serializers.SerializerMethodField()

    class Meta:
        model = Collection
        fields = [
            "id",
            "slug",
            "label",
            "card_title",
            "page_title",
            "tagline",
            "description",
            "header_image_url",
            "card_image_url",
            "text_color",
            "action_color",
            "is_published",
            "shows_from",
            "shows_from_bs",
            "shows_until",
            "shows_until_bs",
            "is_live",
            "position",
            "item_count",
            "visible_item_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_shows_from_bs(self, obj: Collection) -> dict[str, Any] | None:
        return _bs(obj.shows_from)

    def get_shows_until_bs(self, obj: Collection) -> dict[str, Any] | None:
        return _bs(obj.shows_until)

    def get_is_live(self, obj: Collection) -> bool:
        now = timezone.now()
        return bool(
            obj.is_published
            and (obj.shows_from is None or obj.shows_from <= now)
            and (obj.shows_until is None or obj.shows_until > now)
        )

    def get_item_count(self, obj: Collection) -> int:
        return getattr(obj, "item_count", 0)

    def get_visible_item_count(self, obj: Collection) -> int:
        return getattr(obj, "visible_item_count", 0)


class CollectionListQuerySerializer(serializers.Serializer):
    q = serializers.CharField(required=False, allow_blank=True, max_length=COLLECTION_SEARCH_MAX_LENGTH)

    def validate_q(self, value: str) -> str:
        return _text(value)


class CollectionItemCreateSerializer(serializers.Serializer):
    product = serializers.UUIDField()


class CollectionItemOrderSerializer(serializers.Serializer):
    items = serializers.ListField(child=serializers.UUIDField(), allow_empty=True)


class CollectionItemSerializer(serializers.ModelSerializer):
    product = serializers.SerializerMethodField()
    is_visible = serializers.SerializerMethodField()

    class Meta:
        model = CollectionItem
        fields = ["id", "product", "position", "is_visible", "created_at"]
        read_only_fields = fields

    def get_product(self, obj: CollectionItem) -> dict[str, Any]:
        product = obj.product
        return {"id": str(product.id), "name": product.name, "slug": product.slug, "status": product.status}

    def get_is_visible(self, obj: CollectionItem) -> bool:
        return bool(getattr(obj, "is_visible", False))


class CollectionCardPublicSerializer(_CollectionMediaMixin, serializers.ModelSerializer):
    """A home featured card: a live collection with at least one visible product."""

    product_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Collection
        fields = [
            "slug",
            "label",
            "card_title",
            "tagline",
            "card_image_url",
            "text_color",
            "action_color",
            "product_count",
        ]
        read_only_fields = fields


class CollectionPublicSerializer(_CollectionMediaMixin, serializers.ModelSerializer):
    """A collection page's header. Its products come from the inventory listing
    with ``?collection=<slug>``."""

    product_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Collection
        fields = [
            "slug",
            "label",
            "card_title",
            "page_title",
            "tagline",
            "description",
            "header_image_url",
            "card_image_url",
            "text_color",
            "action_color",
            "product_count",
        ]
        read_only_fields = fields
