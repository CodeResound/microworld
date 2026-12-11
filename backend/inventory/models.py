"""Data models for the inventory app.

See ``inventory/docs/DATA_CONTRACT.md`` for the authoritative contract.
Price and stock live ONLY on ``ProductVariant``; stock on hand is the
``StockMovement`` ledger sum, cached on the variant (never authored directly).
"""

from __future__ import annotations

import uuid

from core.models import BaseModel
from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.db import models

from inventory.constants import (
    AttributeDisplay,
    AttributeValueType,
    ProductStatus,
    RelatedProductRelation,
    StockMovementReason,
)
from inventory.validators import (
    validate_attribute_code,
    validate_sku_format,
    validate_slug_format,
    validate_swatch_hex,
)


class Department(BaseModel):
    """Top-level storefront navigation split (flat, small, ordered)."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True, validators=[validate_slug_format])
    description = models.TextField(blank=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order", "name"]

    def __str__(self) -> str:
        return self.name


class ProductType(BaseModel):
    """The kind of thing a product is; owns the attribute set. Admin-facing only."""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Category(BaseModel):
    """Browsable tree beneath a department; leaves bind to a ProductType."""

    # Indexed as the leading column of idx_category_tree (department, parent, display_order).
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="categories", db_index=False)
    # Indexed as the leading column of uniq_category_name_per_parent (parent, name).
    parent = models.ForeignKey(
        "self", on_delete=models.PROTECT, related_name="children", null=True, blank=True, db_index=False
    )
    product_type = models.ForeignKey(
        ProductType, on_delete=models.PROTECT, related_name="categories", null=True, blank=True
    )
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True, validators=[validate_slug_format])
    description = models.TextField(blank=True)
    # Landing content for the storefront's filtered listing (ROADMAP.md §18).
    image = models.ImageField(upload_to="inventory/categories/", blank=True, null=True)
    meta_title = models.CharField(max_length=70, blank=True)
    meta_description = models.CharField(max_length=160, blank=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order", "name"]
        constraints = [
            models.UniqueConstraint(fields=["parent", "name"], name="uniq_category_name_per_parent"),
        ]
        indexes = [
            # Tree walks: children of a parent within a department, in display order.
            models.Index(fields=["department", "parent", "display_order"], name="idx_category_tree"),
        ]

    def __str__(self) -> str:
        return self.name


class Brand(BaseModel):
    """Manufacturer — orthogonal to the category tree."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True, validators=[validate_slug_format])
    logo = models.ImageField(upload_to="inventory/brands/", blank=True, null=True)
    description = models.TextField(blank=True)
    meta_title = models.CharField(max_length=70, blank=True)
    meta_description = models.CharField(max_length=160, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        indexes = [
            # Trigram search over brand names (§39.6).
            GinIndex(fields=["name"], name="idx_brand_name_trgm", opclasses=["gin_trgm_ops"]),
        ]

    def __str__(self) -> str:
        return self.name


class Attribute(BaseModel):
    """One typed axis of a product type (RAM, Colour). Drives facets and variant axes."""

    # Indexed as the leading column of uniq_attribute_code_per_type (product_type, code).
    product_type = models.ForeignKey(ProductType, on_delete=models.PROTECT, related_name="attributes", db_index=False)
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=50, validators=[validate_attribute_code])
    value_type = models.CharField(max_length=10, choices=AttributeValueType.choices)
    unit = models.CharField(max_length=20, blank=True)
    is_filterable = models.BooleanField(default=True)
    is_variant_axis = models.BooleanField(default=False)
    # ``swatch``: the storefront shows each value as a colour dot (AttributeValue.swatch_hex).
    display_as = models.CharField(max_length=10, choices=AttributeDisplay.choices, default=AttributeDisplay.TEXT)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "name"]
        constraints = [
            models.UniqueConstraint(fields=["product_type", "code"], name="uniq_attribute_code_per_type"),
        ]
        indexes = [
            models.Index(fields=["product_type", "display_order"], name="idx_attribute_type_order"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.product_type.name})"


class AttributeValue(BaseModel):
    """One allowed value of an attribute; numeric twin column powers range filters in SQL."""

    # Indexed as the leading column of uniq_value_per_attribute (attribute, value_text).
    attribute = models.ForeignKey(Attribute, on_delete=models.PROTECT, related_name="values", db_index=False)
    value_text = models.CharField(max_length=100)
    # Set by the service from value_text for integer/decimal attributes; null otherwise.
    value_number = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    # "#RRGGBB" for a swatch attribute's value; "" when unset.
    swatch_hex = models.CharField(max_length=7, blank=True, validators=[validate_swatch_hex])
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "value_text"]
        constraints = [
            models.UniqueConstraint(fields=["attribute", "value_text"], name="uniq_value_per_attribute"),
        ]
        indexes = [
            models.Index(fields=["attribute", "display_order"], name="idx_attrvalue_order"),
            # Numeric range filters over typed values (future ?<code>_min= params).
            models.Index(fields=["value_number"], name="idx_attrvalue_number"),
        ]

    def __str__(self) -> str:
        return f"{self.attribute.name}: {self.value_text}"


class Product(BaseModel):
    """The sellable concept. Price and stock live on its variants."""

    name = models.CharField(max_length=255, unique=True)
    slug = models.SlugField(max_length=280, unique=True, validators=[validate_slug_format])
    # Indexed as the leading column of idx_product_brand_status (brand, status).
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name="products", db_index=False)
    # Indexed as the leading column of idx_product_category_status (category, status).
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products", db_index=False)
    # Copied from category.product_type by the service and kept equal (query-path denormalization).
    product_type = models.ForeignKey(ProductType, on_delete=models.PROTECT, related_name="products")
    short_description = models.CharField(max_length=500, blank=True)
    description = models.TextField(blank=True)
    tags = models.JSONField(default=list, blank=True)
    warranty_months = models.PositiveSmallIntegerField(null=True, blank=True)
    warranty_note = models.CharField(max_length=255, blank=True)
    release_year = models.PositiveSmallIntegerField(null=True, blank=True)
    is_featured = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=ProductStatus.choices, default=ProductStatus.DRAFT)
    published_at = models.DateTimeField(null=True, blank=True)
    meta_title = models.CharField(max_length=70, blank=True)
    meta_description = models.CharField(max_length=160, blank=True)
    # An https link to a product video (an unboxing, a review); the storefront
    # decides how to show it.
    video_url = models.URLField(max_length=500, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_products",
    )
    # A copy of the published-review summary, owned by the customers app and
    # written only through services.refresh_product_rating (never authored here),
    # so cards and the listing sort need no per-product review query.
    rating_average = models.DecimalField(max_digits=3, decimal_places=2, null=True, blank=True)
    rating_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            # Public listing paths: category/brand pages filter on status.
            models.Index(fields=["status", "is_featured"], name="idx_product_status_featured"),
            models.Index(fields=["category", "status"], name="idx_product_category_status"),
            models.Index(fields=["brand", "status"], name="idx_product_brand_status"),
            # The storefront's default "newest" order over published products.
            models.Index(fields=["status", "-published_at"], name="idx_product_status_published"),
            # Trigram search over product names (§39.6).
            GinIndex(fields=["name"], name="idx_product_name_trgm", opclasses=["gin_trgm_ops"]),
        ]

    def __str__(self) -> str:
        return self.name


class ProductVariant(BaseModel):
    """The SKU-bearing purchasable unit; owns price and stock."""

    # Indexed as the leading column of uniq_variant_coordinates_per_product (product, coordinates_key).
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants", db_index=False)
    sku = models.CharField(max_length=50, unique=True, validators=[validate_sku_format])
    name_suffix = models.CharField(max_length=150, blank=True)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    compare_at_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    # Admin-only; never serialized on public surfaces.
    cost_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    # Sorted variant-axis AttributeValue UUIDs joined with "|"; service-derived.
    coordinates_key = models.CharField(max_length=400, blank=True)
    # Derived ledger sum (DATA_CONTRACT "Derived / cached values"); never endpoint-written.
    stock_cached = models.IntegerField(default=0)
    low_stock_threshold = models.PositiveSmallIntegerField(default=5)
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    barcode = models.CharField(max_length=64, blank=True)
    weight_grams = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        # ``id`` breaks ties, so the card's variant (the default, else the first)
        # is the same row in Python and in SQL (selectors.card_variant_subquery).
        ordering = ["-is_default", "name_suffix", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["product"],
                condition=models.Q(is_default=True),
                name="uniq_default_variant_per_product",
            ),
            models.UniqueConstraint(
                fields=["product", "coordinates_key"], name="uniq_variant_coordinates_per_product"
            ),
            models.CheckConstraint(condition=models.Q(price__gt=0), name="chk_variant_price_positive"),
            models.CheckConstraint(
                condition=models.Q(compare_at_price__isnull=True) | models.Q(compare_at_price__gt=models.F("price")),
                name="chk_variant_compare_at_above_price",
            ),
        ]
        indexes = [
            models.Index(fields=["price"], name="idx_variant_price"),
            models.Index(fields=["stock_cached"], name="idx_variant_stock"),
        ]

    def __str__(self) -> str:
        suffix = f" — {self.name_suffix}" if self.name_suffix else ""
        return f"{self.product.name}{suffix} [{self.sku}]"


class VariantAttributeValue(BaseModel):
    """A variant's coordinate on one variant axis (through table)."""

    # Indexed as the leading column of uniq_axis_per_variant (variant, attribute).
    variant = models.ForeignKey(ProductVariant, on_delete=models.CASCADE, related_name="coordinates", db_index=False)
    # Denormalized from attribute_value.attribute for the one-value-per-axis rule.
    attribute = models.ForeignKey(Attribute, on_delete=models.PROTECT, related_name="+")
    attribute_value = models.ForeignKey(AttributeValue, on_delete=models.PROTECT, related_name="variant_links")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["variant", "attribute"], name="uniq_axis_per_variant"),
        ]

    def __str__(self) -> str:
        return f"{self.variant.sku}: {self.attribute_value}"


class ProductAttributeValue(BaseModel):
    """Product-level attribute assignment for non-variant-axis descriptors.

    Variant-axis values live on ``VariantAttributeValue`` (per variant); this
    table carries the product-wide facts facets filter on ("Panel: IPS").
    A product matches a filter value if it is linked here OR on any active
    variant's coordinates.
    """

    # Indexed as the leading column of uniq_product_attribute_value (product, attribute_value).
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="attribute_links", db_index=False)
    # Denormalized from attribute_value.attribute for the uniqueness rule.
    attribute = models.ForeignKey(Attribute, on_delete=models.PROTECT, related_name="+")
    # Indexed as the leading column of idx_pav_value_product (attribute_value, product).
    attribute_value = models.ForeignKey(
        AttributeValue, on_delete=models.PROTECT, related_name="product_links", db_index=False
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["product", "attribute_value"], name="uniq_product_attribute_value"),
        ]
        indexes = [
            models.Index(fields=["attribute_value", "product"], name="idx_pav_value_product"),
        ]

    def __str__(self) -> str:
        return f"{self.product.name}: {self.attribute_value}"


class ProductSpecification(BaseModel):
    """One structured spec-sheet row (group / label / value), ordered. Plain text only."""

    # Indexed as the leading column of uniq_spec_row_per_product (product, group, label).
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="specifications", db_index=False)
    group = models.CharField(max_length=100)
    label = models.CharField(max_length=150)
    value = models.CharField(max_length=500)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["display_order"]
        constraints = [
            models.UniqueConstraint(fields=["product", "group", "label"], name="uniq_spec_row_per_product"),
        ]

    def __str__(self) -> str:
        return f"{self.product.name}: {self.group} / {self.label}"


def product_image_path(instance: ProductImage, filename: str) -> str:
    """`inventory/products/<product_id>/<uuid>.<ext>` — never the client's filename (§14).

    ``filename`` is already the sanitized upload's (``validators.sanitized_image_upload``),
    so ``<ext>`` is the detected format's extension, not the client's.
    """
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    return f"inventory/products/{instance.product_id}/{uuid.uuid4().hex}.{extension}"


class ProductImage(BaseModel):
    """Positioned gallery entry; one primary per product; optional variant binding."""

    # Indexed as the leading column of idx_image_order (product, display_order).
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images", db_index=False)
    variant = models.ForeignKey(ProductVariant, on_delete=models.CASCADE, related_name="images", null=True, blank=True)
    image = models.ImageField(upload_to=product_image_path)
    alt_text = models.CharField(max_length=255)
    display_order = models.PositiveSmallIntegerField(default=0)
    is_primary = models.BooleanField(default=False)

    class Meta:
        ordering = ["display_order"]
        constraints = [
            models.UniqueConstraint(
                fields=["product"],
                condition=models.Q(is_primary=True),
                name="uniq_primary_image_per_product",
            ),
        ]
        indexes = [
            models.Index(fields=["product", "display_order"], name="idx_image_order"),
        ]

    def __str__(self) -> str:
        return f"{self.product.name} image #{self.display_order}"


class StockMovement(BaseModel):
    """Append-only stock ledger row. Stock on hand = sum of a variant's movements."""

    # Indexed as the leading column of idx_movement_variant_time (variant, created_at).
    variant = models.ForeignKey(
        ProductVariant, on_delete=models.PROTECT, related_name="stock_movements", db_index=False
    )
    quantity = models.IntegerField()
    # Stock on hand right after this row. Written under the variant's row lock by
    # services.record_stock_movement, so it is exact for every row written since
    # 2026-09-26. Older rows were backfilled by migration 0002. Derived: the
    # ledger's quantities stay the source of truth, and rebuild_stock_cache
    # repairs this column along with stock_cached.
    balance_after = models.IntegerField(null=True, blank=True)
    reason = models.CharField(max_length=20, choices=StockMovementReason.choices)
    reference = models.CharField(max_length=100, blank=True)
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stock_movements",
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=~models.Q(quantity=0), name="chk_movement_quantity_nonzero"),
        ]
        indexes = [
            # Per-variant ledger reads, newest first.
            models.Index(fields=["variant", "created_at"], name="idx_movement_variant_time"),
        ]

    def __str__(self) -> str:
        sign = "+" if self.quantity > 0 else ""
        return f"{self.variant.sku}: {sign}{self.quantity} ({self.reason})"


class RelatedProduct(BaseModel):
    """Manual cross-sell link, one-directional."""

    # Indexed as the leading column of uniq_related_pair (from_product, to_product).
    from_product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="related_links", db_index=False)
    to_product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="+")
    relation = models.CharField(
        max_length=10, choices=RelatedProductRelation.choices, default=RelatedProductRelation.SIMILAR
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["from_product", "to_product"], name="uniq_related_pair"),
            models.CheckConstraint(
                condition=~models.Q(from_product=models.F("to_product")), name="chk_related_not_self"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.from_product.name} → {self.to_product.name} ({self.relation})"


class StockRiskSnapshot(BaseModel):
    """The day's closing count of variants at or below their low-stock threshold.

    Written once a day (``snapshot_stock_at_risk``, late evening Nepal time) so
    the trading report can compare today's live count with yesterday's.
    ``day`` is a Nepal-time calendar date.
    """

    day = models.DateField(unique=True)
    count = models.PositiveIntegerField()

    class Meta:
        ordering = ["-day"]

    def __str__(self) -> str:
        return f"{self.day}: {self.count} at risk"


class ProductViewDaily(BaseModel):
    """How many times one product's page was opened on one Nepal-time day.

    Counted by the public, identity-free view beacon: no visitor, session or
    device is recorded, only the product, the day and the total.
    """

    # Indexed as the leading column of uniq_product_view_day (product, day).
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="daily_views", db_index=False)
    day = models.DateField()
    count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-day"]
        constraints = [models.UniqueConstraint(fields=["product", "day"], name="uniq_product_view_day")]
        # The trading report sums one day (or a window) across every product.
        indexes = [models.Index(fields=["day"], name="idx_product_view_day")]

    def __str__(self) -> str:
        return f"{self.product_id} on {self.day}: {self.count}"
