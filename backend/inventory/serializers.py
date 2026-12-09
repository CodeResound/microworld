"""Serializers for the inventory app.

Explicit ``fields`` lists everywhere — never ``__all__`` (the legacy system
leaked password hashes that way; LEGACY_ANALYSIS.md §1.2). User-entered text
is Unicode-normalized on write (§39.2). Public serializers never expose
``cost_price``, raw stock numbers, or draft/archived records.
"""

from __future__ import annotations

import re
import uuid
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from core.media import versioned_media_url
from core.nepal.calendar import to_bs
from core.nepal.text import NormalizedTextMixin, normalize_unicode
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from inventory.constants import (
    CARD_SWATCHES_MAX,
    CATEGORY_IMAGE_MAX_BYTES,
    CURATED_ORDERING,
    IMAGE_MAX_BYTES,
    LOGO_MAX_BYTES,
    PUBLIC_ORDERINGS,
    PUBLIC_QUERY_MAX_LENGTH,
    PUBLIC_RELEASE_YEARS_MAX,
    PUBLIC_VALUES_MAX,
    TAG_MAX_LENGTH,
    TAGS_MAX_COUNT,
    AttributeDisplay,
    Availability,
    RelatedProductRelation,
)
from inventory.models import (
    Attribute,
    AttributeValue,
    Brand,
    Category,
    Department,
    Product,
    ProductImage,
    ProductSpecification,
    ProductType,
    ProductVariant,
    RelatedProduct,
    StockMovement,
)
from inventory.selectors import (
    LiveDeal,
    collection_product_ids,
    effective_price,
    get_attribute_values_by_ids,
    get_category_by_slug_public,
    get_department_by_slug_public,
    get_numeric_filter_attribute_ids,
    group_attribute_value_ids,
    image_file_url,
    live_deals,
    primary_image_ref,
)
from inventory.validators import (
    parse_decimal_bound,
    parse_uuid,
    sanitized_image_upload,
    validate_image_upload,
    validate_query_text,
)


def _clean_image_upload(value: Any, *, max_bytes: int) -> Any:
    """Validate an uploaded image, then hand back its sanitized re-encode (§14):
    no EXIF/metadata, orientation applied, a UUID name with the detected format's
    extension (``validators.sanitized_image_upload``)."""
    image_format = validate_image_upload(value, max_bytes=max_bytes)
    return sanitized_image_upload(value, image_format)


def _admin_value_ref(link: Any) -> dict[str, Any]:
    """``{attribute_id, attribute_name, value_id, value}`` for a variant coordinate or a
    product-level link, read from the prefetched value and attribute."""
    return {
        "attribute_id": str(link.attribute_value.attribute_id),
        "attribute_name": link.attribute_value.attribute.name,
        "value_id": str(link.attribute_value_id),
        "value": link.attribute_value.value_text,
    }


def display_rating(average: Decimal | None) -> float | None:
    """A rating average as the storefront shows it everywhere (cards, product
    detail, the review list's ``meta.rating``): one decimal place, halves up."""
    if average is None:
        return None
    return float(Decimal(average).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def category_image_url(category: Category) -> str | None:
    """Public category-image path (inventory.category.image), versioned like a logo."""
    if not category.image:
        return None
    return versioned_media_url(f"/api/v1/inventory/categories/{category.id}/image/", category.updated_at)


def _validate_https_url(value: str) -> str:
    """An empty string (no link) or an https URL."""
    if value and not value.lower().startswith("https://"):
        raise serializers.ValidationError("Must be an https:// link.")
    return value


def brand_logo_url(brand: Brand) -> str | None:
    """Public logo path (inventory.brand.logo), versioned so a replaced logo gets a new URL."""
    if not brand.logo:
        return None
    return versioned_media_url(f"/api/v1/inventory/brands/{brand.id}/logo/", brand.updated_at)


def variant_availability(variant: ProductVariant) -> str:
    if variant.stock_cached <= 0:
        return Availability.OUT_OF_STOCK
    if variant.stock_cached <= variant.low_stock_threshold:
        return Availability.LOW_STOCK
    return Availability.IN_STOCK


# ---------------------------------------------------------------------------
# Taxonomy — admin
# ---------------------------------------------------------------------------


class DepartmentSerializer(NormalizedTextMixin, serializers.ModelSerializer):
    normalized_fields = ("name", "description")

    class Meta:
        model = Department
        fields = ["id", "name", "slug", "description", "display_order", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class CategorySerializer(NormalizedTextMixin, serializers.ModelSerializer):
    """``product_count``/``product_count_total`` come from ``selectors.get_categories_admin``.

    ``image`` is the write field (the stored path on read); ``image_url`` is the
    versioned streaming URL a client should render, like a brand's logo.
    """

    normalized_fields = ("name", "description", "meta_title", "meta_description")
    product_count = serializers.IntegerField(read_only=True)
    product_count_total = serializers.IntegerField(read_only=True)
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = [
            "id",
            "department",
            "parent",
            "product_type",
            "name",
            "slug",
            "description",
            "image",
            "image_url",
            "meta_title",
            "meta_description",
            "display_order",
            "is_active",
            "product_count",
            "product_count_total",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "image_url", "product_count", "product_count_total", "created_at", "updated_at"]

    def get_image_url(self, obj: Category) -> str | None:
        return category_image_url(obj)

    def validate_image(self, value: Any) -> Any:
        return _clean_image_upload(value, max_bytes=CATEGORY_IMAGE_MAX_BYTES) if value is not None else value


class BrandSerializer(NormalizedTextMixin, serializers.ModelSerializer):
    """``product_count`` comes from ``selectors.get_brands_admin``.

    ``logo`` is the write field (the stored path on read). ``logo_url`` is the
    versioned streaming URL a client should render.
    """

    normalized_fields = ("name", "description", "meta_title", "meta_description")
    product_count = serializers.IntegerField(read_only=True)
    logo_url = serializers.SerializerMethodField()

    class Meta:
        model = Brand
        fields = [
            "id",
            "name",
            "slug",
            "logo",
            "logo_url",
            "description",
            "meta_title",
            "meta_description",
            "is_active",
            "product_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "logo_url", "product_count", "created_at", "updated_at"]

    def get_logo_url(self, obj: Brand) -> str | None:
        return brand_logo_url(obj)

    def validate_logo(self, value: Any) -> Any:
        return _clean_image_upload(value, max_bytes=LOGO_MAX_BYTES) if value is not None else value


class ProductTypeSerializer(NormalizedTextMixin, serializers.ModelSerializer):
    normalized_fields = ("name", "description")

    class Meta:
        model = ProductType
        fields = ["id", "name", "description", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class AttributeSerializer(NormalizedTextMixin, serializers.ModelSerializer):
    normalized_fields = ("name",)

    class Meta:
        model = Attribute
        fields = [
            "id",
            "product_type",
            "name",
            "code",
            "value_type",
            "unit",
            "is_filterable",
            "is_variant_axis",
            "display_as",
            "display_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class AttributeValueSerializer(NormalizedTextMixin, serializers.ModelSerializer):
    """``usage_count`` comes from ``selectors.get_attribute_values_admin``."""

    normalized_fields = ("value_text",)
    usage_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = AttributeValue
        fields = [
            "id",
            "attribute",
            "value_text",
            "value_number",
            "swatch_hex",
            "display_order",
            "usage_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "value_number", "usage_count", "created_at", "updated_at"]

    def validate_swatch_hex(self, value: str) -> str:
        """Stored uppercase, so one colour is one spelling (format checked by the model validator)."""
        return value.upper()


# ---------------------------------------------------------------------------
# Products — admin
# ---------------------------------------------------------------------------


class ProductWriteSerializer(NormalizedTextMixin, serializers.ModelSerializer):
    normalized_fields = ("name", "short_description", "description", "warranty_note", "meta_title", "meta_description")

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "slug",
            "brand",
            "category",
            "short_description",
            "description",
            "tags",
            "warranty_months",
            "warranty_note",
            "release_year",
            "is_featured",
            "meta_title",
            "meta_description",
            "video_url",
        ]
        read_only_fields = ["id"]

    def validate_video_url(self, value: str) -> str:
        return _validate_https_url(value)

    def validate_tags(self, value: list[Any]) -> list[str]:
        if not isinstance(value, list) or len(value) > TAGS_MAX_COUNT:
            raise serializers.ValidationError(f"tags must be a list of at most {TAGS_MAX_COUNT} strings.")
        cleaned: list[str] = []
        for tag in value:
            if not isinstance(tag, str) or not tag.strip() or len(tag) > TAG_MAX_LENGTH:
                raise serializers.ValidationError(
                    f"Each tag must be a non-empty string of at most {TAG_MAX_LENGTH} characters."
                )
            cleaned.append(normalize_unicode(tag.strip().lower()))
        return cleaned

    def validate_release_year(self, value: int | None) -> int | None:
        if value is not None and not (1990 <= value <= 2100):
            raise serializers.ValidationError("release_year must be between 1990 and 2100.")
        return value


class UppercaseCharField(serializers.CharField):
    """A CharField that uppercases its input before its validators run."""

    def to_internal_value(self, data: Any) -> str:
        return super().to_internal_value(data).upper()


class VariantWriteSerializer(NormalizedTextMixin, serializers.ModelSerializer):
    """``sku`` is uppercased as the field parses it — before the model's
    ``UniqueValidator`` runs — so ``mba-m3`` is caught as a duplicate of a
    stored ``MBA-M3`` instead of reaching the unique index (the service stores
    SKUs uppercase). A ``validate_sku`` method would run too late for that."""

    normalized_fields = ("name_suffix",)

    attribute_value_ids = serializers.PrimaryKeyRelatedField(
        queryset=AttributeValue.objects.all(), many=True, required=False, write_only=True
    )

    def build_standard_field(self, field_name: str, model_field: Any) -> tuple[type, dict[str, Any]]:
        field_class, field_kwargs = super().build_standard_field(field_name, model_field)
        if field_name == "sku":
            field_class = UppercaseCharField  # keeps the generated max_length and validators
        return field_class, field_kwargs

    class Meta:
        model = ProductVariant
        fields = [
            "id",
            "sku",
            "name_suffix",
            "price",
            "compare_at_price",
            "cost_price",
            "low_stock_threshold",
            "is_default",
            "is_active",
            "barcode",
            "weight_grams",
            "attribute_value_ids",
        ]
        read_only_fields = ["id"]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs = super().validate(attrs)
        price = attrs.get("price", getattr(self.instance, "price", None))
        compare_at = attrs.get("compare_at_price", getattr(self.instance, "compare_at_price", None))
        if price is not None and price <= 0:
            raise serializers.ValidationError({"price": ["Price must be greater than zero."]})
        if compare_at is not None and price is not None and compare_at <= price:
            raise serializers.ValidationError({"compare_at_price": ["compare_at_price must be greater than price."]})
        return attrs


class SpecificationRowSerializer(NormalizedTextMixin, serializers.Serializer):
    normalized_fields = ("group", "label", "value")

    group = serializers.CharField(max_length=100)
    label = serializers.CharField(max_length=150)
    value = serializers.CharField(max_length=500)


class ImageUploadSerializer(NormalizedTextMixin, serializers.ModelSerializer):
    normalized_fields = ("alt_text",)

    class Meta:
        model = ProductImage
        fields = ["id", "variant", "image", "alt_text", "display_order", "is_primary"]
        read_only_fields = ["id"]

    def validate_image(self, value: Any) -> Any:
        return _clean_image_upload(value, max_bytes=IMAGE_MAX_BYTES)


class ImageUpdateSerializer(NormalizedTextMixin, serializers.ModelSerializer):
    """Metadata-only update — the file itself is immutable (delete + re-upload)."""

    normalized_fields = ("alt_text",)

    class Meta:
        model = ProductImage
        fields = ["alt_text", "display_order", "is_primary"]


class StockMovementCreateSerializer(NormalizedTextMixin, serializers.ModelSerializer):
    normalized_fields = ("note",)

    class Meta:
        model = StockMovement
        fields = ["id", "quantity", "reason", "reference", "note"]
        read_only_fields = ["id"]

    def validate_reason(self, value: str) -> str:
        # sale / cancellation_return rows are written by the orders app, not this endpoint.
        if value in ("sale", "cancellation_return"):
            raise serializers.ValidationError("This reason is reserved for order-driven movements.")
        return value


class ProductAttributeSetSerializer(serializers.Serializer):
    """``PUT products/<pk>/attributes/``: the product-level AttributeValue ids, resolved."""

    attribute_value_ids = serializers.JSONField()

    def validate_attribute_value_ids(self, value: Any) -> list[AttributeValue]:
        invalid = "Must be a list of AttributeValue ids."
        if not isinstance(value, list):
            raise serializers.ValidationError(invalid)
        try:
            parsed = {parse_uuid(item) for item in value}
        except DjangoValidationError as exc:
            raise serializers.ValidationError(invalid) from exc
        values = get_attribute_values_by_ids(parsed)
        if len(values) != len(parsed):
            raise serializers.ValidationError("One or more ids do not exist.")
        return values


class RelatedLinkCreateSerializer(serializers.Serializer):
    """``POST products/<pk>/related/``: the target product and the relation (default ``similar``)."""

    to_product = serializers.UUIDField()
    relation = serializers.ChoiceField(choices=RelatedProductRelation.choices, default=RelatedProductRelation.SIMILAR)


class RelatedLinkSerializer(serializers.ModelSerializer):
    class Meta:
        model = RelatedProduct
        fields = ["id", "from_product", "to_product", "relation"]
        read_only_fields = ["id"]


class StockMovementReadSerializer(serializers.ModelSerializer):
    created_by_username = serializers.CharField(source="created_by.username", read_only=True, default=None)

    class Meta:
        model = StockMovement
        fields = [
            "id",
            "quantity",
            "balance_after",
            "reason",
            "reference",
            "note",
            "created_by_username",
            "created_at",
        ]
        read_only_fields = fields


class VariantAdminReadSerializer(serializers.ModelSerializer):
    product_id = serializers.UUIDField(source="product.id", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    coordinates = serializers.SerializerMethodField()
    availability = serializers.SerializerMethodField()

    class Meta:
        model = ProductVariant
        fields = [
            "id",
            "product_id",
            "product_name",
            "sku",
            "name_suffix",
            "price",
            "compare_at_price",
            "cost_price",
            "stock_cached",
            "low_stock_threshold",
            "availability",
            "is_default",
            "is_active",
            "barcode",
            "weight_grams",
            "coordinates",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_coordinates(self, obj: ProductVariant) -> list[dict[str, Any]]:
        return [_admin_value_ref(link) for link in obj.coordinates.all()]

    def get_availability(self, obj: ProductVariant) -> str:
        return variant_availability(obj)


class ImageReadSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = ["id", "variant", "url", "alt_text", "display_order", "is_primary"]
        read_only_fields = fields

    def get_url(self, obj: ProductImage) -> str:
        return image_file_url(obj.id)


class SpecificationReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductSpecification
        fields = ["group", "label", "value", "display_order"]
        read_only_fields = fields


class ProductAdminListSerializer(serializers.ModelSerializer):
    """Admin catalogue row. Row figures are computed from prefetched ``variants``/``images``.

    ``price_min``/``price_max`` cover active variants, the prices a customer can
    actually buy at. ``stock_total`` covers every variant, because a deactivated
    SKU's units are still on the shelf.
    """

    brand_name = serializers.CharField(source="brand.name", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    variant_count = serializers.SerializerMethodField()
    primary_image_url = serializers.SerializerMethodField()
    price_min = serializers.SerializerMethodField()
    price_max = serializers.SerializerMethodField()
    stock_total = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "slug",
            "brand",
            "brand_name",
            "category",
            "category_name",
            "status",
            "is_featured",
            "variant_count",
            "primary_image_url",
            "price_min",
            "price_max",
            "stock_total",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_variant_count(self, obj: Product) -> int:
        return len(obj.variants.all())

    def get_primary_image_url(self, obj: Product) -> str | None:
        ref = primary_image_ref(obj)  # prefetched images; primary, else the first
        return ref["url"] if ref else None

    def _active_prices(self, obj: Product) -> list[Any]:
        return [variant.price for variant in obj.variants.all() if variant.is_active]

    def get_price_min(self, obj: Product) -> str | None:
        prices = self._active_prices(obj)
        return str(min(prices)) if prices else None

    def get_price_max(self, obj: Product) -> str | None:
        prices = self._active_prices(obj)
        return str(max(prices)) if prices else None

    def get_stock_total(self, obj: Product) -> int:
        return sum(variant.stock_cached for variant in obj.variants.all())


class ProductAdminDetailSerializer(ProductAdminListSerializer):
    variants = VariantAdminReadSerializer(many=True, read_only=True)
    images = ImageReadSerializer(many=True, read_only=True)
    specifications = SpecificationReadSerializer(many=True, read_only=True)
    attribute_links = serializers.SerializerMethodField()
    related = serializers.SerializerMethodField()

    class Meta(ProductAdminListSerializer.Meta):
        fields = ProductAdminListSerializer.Meta.fields + [
            "product_type",
            "short_description",
            "description",
            "tags",
            "warranty_months",
            "warranty_note",
            "release_year",
            "published_at",
            "meta_title",
            "meta_description",
            "video_url",
            "variants",
            "images",
            "specifications",
            "attribute_links",
            "related",
        ]
        read_only_fields = fields

    def get_attribute_links(self, obj: Product) -> list[dict[str, Any]]:
        return [_admin_value_ref(link) for link in obj.attribute_links.all()]

    def get_related(self, obj: Product) -> list[dict[str, Any]]:
        return [
            {
                "link_id": str(link.id),
                "product_id": str(link.to_product_id),
                "name": link.to_product.name,
                "slug": link.to_product.slug,
                "relation": link.relation,
            }
            for link in obj.related_links.all()
        ]


# ---------------------------------------------------------------------------
# Public storefront
# ---------------------------------------------------------------------------


class CategoryNavSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "slug",
            "parent",
            "display_order",
            "description",
            "image_url",
            "meta_title",
            "meta_description",
        ]
        read_only_fields = fields

    def get_image_url(self, obj: Category) -> str | None:
        return category_image_url(obj)


class DepartmentNavSerializer(serializers.ModelSerializer):
    categories = serializers.SerializerMethodField()

    class Meta:
        model = Department
        fields = ["id", "name", "slug", "display_order", "categories"]
        read_only_fields = fields

    def get_categories(self, obj: Department) -> list[dict[str, Any]]:
        rows = getattr(obj, "active_categories", [])
        return CategoryNavSerializer(rows, many=True).data


class BrandPublicSerializer(serializers.ModelSerializer):
    logo_url = serializers.SerializerMethodField()

    class Meta:
        model = Brand
        fields = ["id", "name", "slug", "logo_url", "description", "meta_title", "meta_description"]
        read_only_fields = fields

    def get_logo_url(self, obj: Brand) -> str | None:
        return brand_logo_url(obj)


def context_deals(serializer: serializers.Field) -> dict[Any, LiveDeal]:
    """Every live deal, read once per response and shared through the root
    serializer's context, so a page of cards or variants costs one query."""
    context = serializer.context
    deals = context.get("live_deals")
    if deals is None:
        deals = live_deals()
        context["live_deals"] = deals
    return deals


_DATETIME = serializers.DateTimeField()


def deal_payload(deal: LiveDeal | None) -> dict[str, Any] | None:
    """The public **Deal** shape (``INTEGRATION.md`` §4), or None."""
    if deal is None:
        return None
    return {
        "campaign": deal.campaign_name,
        "code": deal.campaign_code,
        "price": str(deal.price),
        "ends_at": _DATETIME.to_representation(deal.ends_at),
        "ends_at_bs": to_bs(deal.ends_at).to_dict(),
    }


def variant_deal(serializer: serializers.Field, variant: ProductVariant | None) -> dict[str, Any] | None:
    """The live deal on ``variant`` as the public Deal shape, or None."""
    if variant is None:
        return None
    _price, deal = effective_price(variant, context_deals(serializer))
    return deal_payload(deal)


class VariantPublicSerializer(serializers.ModelSerializer):
    """Public variant shape: no cost price, no raw stock count — availability only."""

    availability = serializers.SerializerMethodField()
    coordinates = serializers.SerializerMethodField()
    deal = serializers.SerializerMethodField()

    class Meta:
        model = ProductVariant
        fields = [
            "id",
            "sku",
            "name_suffix",
            "is_default",
            "price",
            "compare_at_price",
            "deal",
            "availability",
            "coordinates",
        ]
        read_only_fields = fields

    def get_availability(self, obj: ProductVariant) -> str:
        return variant_availability(obj)

    def get_deal(self, obj: ProductVariant) -> dict[str, Any] | None:
        return variant_deal(self, obj)

    def get_coordinates(self, obj: ProductVariant) -> list[dict[str, Any]]:
        coordinates = []
        for link in obj.coordinates.all():
            value = link.attribute_value
            attribute = value.attribute
            is_swatch = attribute.display_as == AttributeDisplay.SWATCH
            coordinates.append(
                {
                    "attribute": attribute.name,
                    "code": attribute.code,
                    "value": value.value_text,
                    "unit": attribute.unit,
                    "display_as": attribute.display_as,
                    "swatch_hex": value.swatch_hex if is_swatch else "",
                }
            )
        return coordinates


def card_swatches(product: Product) -> list[dict[str, str]]:
    """The distinct swatch values across a product's active variants (in stock
    or not), ordered by attribute then value display order, at most
    ``CARD_SWATCHES_MAX``. ``id`` is the attribute value's (it feeds
    ``?values=``) and ``code`` the axis's, so two swatch axes stay apart.

    Reads the variants and coordinates ``selectors.card_variants_prefetch``
    loads, so it costs no query. ``swatch_hex`` is ``""`` for a value whose
    colour staff have not set.
    """
    values: dict[Any, AttributeValue] = {}
    for variant in product.variants.all():
        for link in variant.coordinates.all():
            value = link.attribute_value
            if value.attribute.display_as == AttributeDisplay.SWATCH:
                values.setdefault(value.pk, value)
    ordered = sorted(
        values.values(),
        key=lambda value: (value.attribute.display_order, value.attribute.name, value.display_order, value.value_text),
    )
    return [
        {"id": str(value.pk), "code": value.attribute.code, "value": value.value_text, "swatch_hex": value.swatch_hex}
        for value in ordered[:CARD_SWATCHES_MAX]
    ]


class ProductCardSerializer(serializers.ModelSerializer):
    """Listing card: primary image, brand, price range, availability, rating.

    Every variant figure is read from the prefetched *active* variants, so the
    card is the same wherever it is embedded (listing, related, wishlist,
    recently viewed, announcements) with no annotation required.
    """

    brand_name = serializers.CharField(source="brand.name", read_only=True)
    category_slug = serializers.CharField(source="category.slug", read_only=True)
    default_variant = serializers.SerializerMethodField()
    price = serializers.SerializerMethodField()
    compare_at_price = serializers.SerializerMethodField()
    price_min = serializers.SerializerMethodField()
    price_max = serializers.SerializerMethodField()
    availability = serializers.SerializerMethodField()
    primary_image = serializers.SerializerMethodField()
    rating_average = serializers.SerializerMethodField()
    swatches = serializers.SerializerMethodField()
    deal = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "slug",
            "brand_name",
            "category_slug",
            "short_description",
            "is_featured",
            "default_variant",
            "price",
            "compare_at_price",
            "price_min",
            "price_max",
            "availability",
            "primary_image",
            "rating_average",
            "rating_count",
            "swatches",
            "deal",
        ]
        read_only_fields = fields

    def _default_variant(self, obj: Product) -> ProductVariant | None:
        variants = list(obj.variants.all())  # prefetched, active-only
        if not variants:
            return None
        return next((variant for variant in variants if variant.is_default), variants[0])

    def get_default_variant(self, obj: Product) -> str | None:
        variant = self._default_variant(obj)
        return str(variant.id) if variant else None

    def get_price(self, obj: Product) -> str | None:
        variant = self._default_variant(obj)
        return str(variant.price) if variant else None

    def get_price_min(self, obj: Product) -> str | None:
        prices = [variant.price for variant in obj.variants.all()]
        return str(min(prices)) if prices else None

    def get_price_max(self, obj: Product) -> str | None:
        prices = [variant.price for variant in obj.variants.all()]
        return str(max(prices)) if prices else None

    def get_rating_average(self, obj: Product) -> float | None:
        return display_rating(obj.rating_average)

    def get_compare_at_price(self, obj: Product) -> str | None:
        variant = self._default_variant(obj)
        return str(variant.compare_at_price) if variant and variant.compare_at_price is not None else None

    def get_availability(self, obj: Product) -> str:
        variants = list(obj.variants.all())
        if not variants:
            return Availability.OUT_OF_STOCK
        statuses = {variant_availability(variant) for variant in variants}
        if Availability.IN_STOCK in statuses:
            return Availability.IN_STOCK
        if Availability.LOW_STOCK in statuses:
            return Availability.LOW_STOCK
        return Availability.OUT_OF_STOCK

    def get_primary_image(self, obj: Product) -> dict[str, Any] | None:
        return primary_image_ref(obj)

    def get_swatches(self, obj: Product) -> list[dict[str, str]]:
        return card_swatches(obj)

    def get_deal(self, obj: Product) -> dict[str, Any] | None:
        """The live deal on the card's own variant (the one ``price`` and
        ``default_variant`` describe), or None (ROADMAP.md §20)."""
        return variant_deal(self, self._default_variant(obj))


class AutocompleteProductSerializer(ProductCardSerializer):
    """A search-box suggestion: enough to link to the product and show a thumbnail."""

    class Meta(ProductCardSerializer.Meta):
        fields = ["id", "name", "slug", "category_slug", "primary_image", "price"]
        read_only_fields = fields


class ProductDetailPublicSerializer(ProductCardSerializer):
    brand = BrandPublicSerializer(read_only=True)
    variants = VariantPublicSerializer(many=True, read_only=True)
    images = ImageReadSerializer(many=True, read_only=True)
    specifications = SpecificationReadSerializer(many=True, read_only=True)
    attributes = serializers.SerializerMethodField()
    related = serializers.SerializerMethodField()

    class Meta(ProductCardSerializer.Meta):
        fields = ProductCardSerializer.Meta.fields + [
            "brand",
            "description",
            "tags",
            "warranty_months",
            "warranty_note",
            "release_year",
            "meta_title",
            "meta_description",
            "video_url",
            "variants",
            "images",
            "specifications",
            "attributes",
            "related",
        ]
        read_only_fields = fields

    def get_attributes(self, obj: Product) -> list[dict[str, Any]]:
        return [
            {
                "attribute": link.attribute_value.attribute.name,
                "code": link.attribute_value.attribute.code,
                "unit": link.attribute_value.attribute.unit,
                "value": link.attribute_value.value_text,
            }
            for link in obj.attribute_links.all()
        ]

    def get_related(self, obj: Product) -> list[dict[str, Any]]:
        """Each related product as a full ProductCard, plus ``product_id`` (the
        same as ``id``, kept for existing clients) and ``relation``."""
        return [
            {
                **ProductCardSerializer(link.to_product, context=self.context).data,
                "product_id": str(link.to_product_id),
                "relation": link.relation,
            }
            for link in obj.related_links.all()
        ]


# ---------------------------------------------------------------------------
# Public listing facets (``meta.facets``; the rows come from selectors.get_listing_facets)
# ---------------------------------------------------------------------------


class FacetBrandSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    slug = serializers.CharField()
    product_count = serializers.IntegerField()


class FacetPriceSerializer(serializers.Serializer):
    """Price bounds as decimal strings to two places, like every price."""

    min = serializers.DecimalField(max_digits=12, decimal_places=2, allow_null=True)
    max = serializers.DecimalField(max_digits=12, decimal_places=2, allow_null=True)


class FacetValueSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    value_text = serializers.CharField()
    value_number = serializers.DecimalField(max_digits=12, decimal_places=3, allow_null=True)
    swatch_hex = serializers.CharField()
    product_count = serializers.IntegerField()


class AttributeFacetSerializer(serializers.Serializer):
    """One attribute's facet; ``min``/``max`` appear only on numeric attributes."""

    attribute_id = serializers.UUIDField()
    name = serializers.CharField()
    code = serializers.CharField()
    value_type = serializers.CharField()
    unit = serializers.CharField()
    display_as = serializers.CharField()
    values = FacetValueSerializer(many=True)
    min = serializers.DecimalField(max_digits=12, decimal_places=3, allow_null=True, required=False)
    max = serializers.DecimalField(max_digits=12, decimal_places=3, allow_null=True, required=False)

    def to_representation(self, instance: dict[str, Any]) -> dict[str, Any]:
        data = super().to_representation(instance)
        for bound in ("min", "max"):
            if bound not in instance:
                data.pop(bound, None)
        return data


class FacetReleaseYearSerializer(serializers.Serializer):
    year = serializers.IntegerField()
    product_count = serializers.IntegerField()


class ListingFacetsSerializer(serializers.Serializer):
    brands = FacetBrandSerializer(many=True)
    price = FacetPriceSerializer()
    release_years = FacetReleaseYearSerializer(many=True)
    attributes = AttributeFacetSerializer(many=True)


# ---------------------------------------------------------------------------
# Storefront listing — query-parameter validation
# ---------------------------------------------------------------------------


def parse_bool(raw: str | None) -> bool | None:
    """``true``/``1`` → True, ``false``/``0`` → False, absent → None; anything else raises ValueError."""
    if raw is None or raw == "":
        return None
    lowered = raw.lower()
    if lowered in ("true", "1"):
        return True
    if lowered in ("false", "0"):
        return False
    raise ValueError(raw)


def checked_text(params: Any, key: str, errors: dict[str, list[str]], *, max_length: int | None = None) -> str:
    """A text query parameter run through ``validate_query_text``; on failure the
    message goes to ``errors[key]`` and an empty string comes back."""
    try:
        return validate_query_text(params.get(key, ""), max_length=max_length)
    except DjangoValidationError as exc:
        errors[key] = exc.messages
        return ""


def checked_flag(params: Any, key: str, errors: dict[str, list[str]]) -> bool | None:
    """A boolean query parameter through ``parse_bool``, the one parser every list uses;
    an unrecognised value goes to ``errors[key]`` (a 400) instead of silently meaning false."""
    try:
        return parse_bool(params.get(key))
    except ValueError:
        errors[key] = ["Must be 'true' or 'false' (or '1' / '0')."]
        return None


def parse_public_listing_params(params: Any) -> tuple[dict[str, Any], str | None, dict[str, list[str]]]:
    """Validate the storefront listing's query params; returns (filters,
    ordering, field errors). Request validation belongs to the serializer
    layer (§6); moved here from the view (ROADMAP.md §11.6)."""
    kwargs: dict[str, Any] = {}
    errors: dict[str, list[str]] = {}
    category = None
    # Text reaches a query only after validate_query_text: a NUL byte is a
    # PostgreSQL DataError (500) otherwise (DEBUG_HISTORY.md 2026-09-27).
    category_slug = checked_text(params, "category", errors)
    if category_slug:
        category = get_category_by_slug_public(category_slug)
        if category is None:
            errors["category"] = ["Unknown category."]
    kwargs["category"] = category
    department_slug = checked_text(params, "department", errors)
    if department_slug:
        kwargs["department"] = get_department_by_slug_public(department_slug)
        if kwargs["department"] is None:
            errors["department"] = ["Unknown department."]
    for key in ("release_year", "release_year_min"):
        raw = params.get(key)
        if raw:
            if raw.isdigit() and 1900 <= int(raw) <= 2999:
                kwargs[key] = int(raw)
            else:
                errors[key] = ["Must be a four-digit year."]
    raw_years = params.get("release_years", "")
    if raw_years:
        chunks = [chunk.strip() for chunk in raw_years.split(",") if chunk.strip()]
        if not all(chunk.isdigit() and 1900 <= int(chunk) <= 2999 for chunk in chunks):
            errors["release_years"] = ["Must be a comma-separated list of four-digit years."]
        elif len(set(chunks)) > PUBLIC_RELEASE_YEARS_MAX:
            errors["release_years"] = [f"At most {PUBLIC_RELEASE_YEARS_MAX} years."]
        elif chunks:
            kwargs["release_years"] = sorted({int(chunk) for chunk in chunks})
    brands = checked_text(params, "brands", errors)
    if brands:
        kwargs["brand_slugs"] = [slug.strip() for slug in brands.split(",") if slug.strip()]
    price_field = ProductVariant._meta.get_field("price")
    for bound in ("price_min", "price_max"):
        raw = params.get(bound)
        if raw:
            try:
                kwargs[bound] = parse_decimal_bound(
                    raw, max_digits=price_field.max_digits, decimal_places=price_field.decimal_places
                )
            except DjangoValidationError as exc:
                errors[bound] = exc.messages
    kwargs["in_stock_only"] = bool(checked_flag(params, "in_stock", errors))
    kwargs["featured_only"] = bool(checked_flag(params, "featured", errors))
    kwargs["on_sale_only"] = bool(checked_flag(params, "on_sale", errors))
    checked_flag(params, "include_facets", errors)  # read by the view; validated with the rest
    kwargs["query"] = checked_text(params, "q", errors, max_length=PUBLIC_QUERY_MAX_LENGTH).strip()
    ordering = params.get("ordering") or None  # absent: newest, or relevance for a typo-tolerant match
    if ordering is not None and ordering not in PUBLIC_ORDERINGS:
        errors["ordering"] = [f"Must be one of: {', '.join(PUBLIC_ORDERINGS)}."]
    # ?collection= scopes the listing to a live collection's products (the
    # content app provides them; collection_product_ids). Its own order is the
    # default there, and only there.
    collection_slug = checked_text(params, "collection", errors)
    if collection_slug:
        product_ids = collection_product_ids(collection_slug.strip().lower())
        if product_ids is None:
            errors["collection"] = ["Unknown collection."]
        else:
            kwargs["product_ids"] = product_ids
            if ordering is None:
                ordering = CURATED_ORDERING
    if ordering == CURATED_ORDERING and not collection_slug:
        errors["ordering"] = ["'curated' needs ?collection=."]
    raw_values = params.get("values", "")
    if raw_values:
        value_ids: list[str] = []
        for chunk in raw_values.split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            try:
                uuid.UUID(chunk)
                value_ids.append(chunk)
            except ValueError:
                errors["values"] = ["Must be a comma-separated list of attribute value ids."]
                break
        if "values" not in errors and len(value_ids) > PUBLIC_VALUES_MAX:
            errors["values"] = [f"At most {PUBLIC_VALUES_MAX} attribute value ids."]
        if "values" not in errors and value_ids:
            kwargs["attribute_filters"] = group_attribute_value_ids(value_ids)
    ranges = _parse_attribute_ranges(params, category, errors)
    if ranges:
        kwargs["attribute_ranges"] = ranges
    return kwargs, ordering, errors


_ATTR_RANGE_PARAM = re.compile(r"^attr\.([a-z][a-z0-9_]*)_(min|max)$")


_ATTR_RANGE_LIMIT = 10


def _parse_attribute_ranges(
    params: Any, category: Any, errors: dict[str, list[str]]
) -> list[tuple[list[Any], Decimal | None, Decimal | None]]:
    """``?attr.<code>_min=`` / ``?attr.<code>_max=`` on numeric attributes (inclusive bounds)."""
    bounds: dict[str, dict[str, Decimal]] = {}
    number_field = AttributeValue._meta.get_field("value_number")
    for key in params:
        match = _ATTR_RANGE_PARAM.match(key)
        if match is None:
            continue
        code, side = match.groups()
        try:
            value = parse_decimal_bound(
                params[key],
                max_digits=number_field.max_digits,
                decimal_places=number_field.decimal_places,
                allow_negative=True,
            )
        except DjangoValidationError as exc:
            errors[key] = exc.messages
            continue
        bounds.setdefault(code, {})[side] = value
    if len(bounds) > _ATTR_RANGE_LIMIT:
        errors["attr"] = [f"At most {_ATTR_RANGE_LIMIT} attribute ranges."]
        return []
    product_type_id = getattr(category, "product_type_id", None)
    ranges: list[tuple[list[Any], Decimal | None, Decimal | None]] = []
    for code, sides in bounds.items():
        low, high = sides.get("min"), sides.get("max")
        if low is not None and high is not None and low > high:
            errors[f"attr.{code}_min"] = ["Must not be greater than the maximum."]
            continue
        attribute_ids = get_numeric_filter_attribute_ids(code, product_type_id=product_type_id)
        if not attribute_ids:
            errors[f"attr.{code}"] = ["Unknown numeric attribute."]
            continue
        ranges.append((attribute_ids, low, high))
    return ranges
