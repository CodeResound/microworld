"""Enums and error codes for the inventory app."""

from django.db import models


class AttributeValueType(models.TextChoices):
    TEXT = "text", "Text"
    INTEGER = "integer", "Integer"
    DECIMAL = "decimal", "Decimal"
    BOOLEAN = "boolean", "Boolean"


class AttributeDisplay(models.TextChoices):
    """How the storefront presents an attribute's values (``swatch``: a colour dot per value)."""

    TEXT = "text", "Text"
    SWATCH = "swatch", "Swatch"


class ProductStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PUBLISHED = "published", "Published"
    ARCHIVED = "archived", "Archived"


class StockMovementReason(models.TextChoices):
    INITIAL = "initial", "Initial Stock"
    GOODS_RECEIVED = "goods_received", "Goods Received"
    SALE = "sale", "Sale"
    CANCELLATION_RETURN = "cancellation_return", "Cancellation / Return"
    CORRECTION = "correction", "Correction"
    DAMAGE = "damage", "Damage / Write-off"


class RelatedProductRelation(models.TextChoices):
    ACCESSORY = "accessory", "Accessory"
    SIMILAR = "similar", "Similar"


class Availability(models.TextChoices):
    """Derived availability signal — serialized only, never stored (DATA_CONTRACT §13)."""

    IN_STOCK = "in_stock", "In Stock"
    LOW_STOCK = "low_stock", "Low Stock"
    OUT_OF_STOCK = "out_of_stock", "Out of Stock"


class ErrorCode:
    """`APP_RESOURCE_REASON` error codes for the inventory app (§7)."""

    DEPARTMENT_IN_USE = "INVENTORY_DEPARTMENT_IN_USE"
    CATEGORY_IN_USE = "INVENTORY_CATEGORY_IN_USE"
    CATEGORY_TREE_INVALID = "INVENTORY_CATEGORY_TREE_INVALID"
    CATEGORY_TYPE_LOCKED = "INVENTORY_CATEGORY_TYPE_LOCKED"
    BRAND_IN_USE = "INVENTORY_BRAND_IN_USE"
    PRODUCT_TYPE_IN_USE = "INVENTORY_PRODUCT_TYPE_IN_USE"
    ATTRIBUTE_TYPE_LOCKED = "INVENTORY_ATTRIBUTE_TYPE_LOCKED"
    ATTRIBUTE_IN_USE = "INVENTORY_ATTRIBUTE_IN_USE"
    ATTRIBUTE_VALUE_INVALID = "INVENTORY_ATTRIBUTE_VALUE_INVALID"
    ATTRIBUTE_VALUE_IN_USE = "INVENTORY_ATTRIBUTE_VALUE_IN_USE"
    PRODUCT_CATEGORY_INVALID = "INVENTORY_PRODUCT_CATEGORY_INVALID"
    PRODUCT_STATUS_INVALID = "INVENTORY_PRODUCT_STATUS_INVALID"
    PRODUCT_PUBLISH_BLOCKED = "INVENTORY_PRODUCT_PUBLISH_BLOCKED"
    PRODUCT_DELETE_BLOCKED = "INVENTORY_PRODUCT_DELETE_BLOCKED"
    VARIANT_COORDINATES_INVALID = "INVENTORY_VARIANT_COORDINATES_INVALID"
    VARIANT_COORDINATES_TAKEN = "INVENTORY_VARIANT_COORDINATES_TAKEN"
    VARIANT_DELETE_BLOCKED = "INVENTORY_VARIANT_DELETE_BLOCKED"
    IMAGE_VARIANT_MISMATCH = "INVENTORY_IMAGE_VARIANT_MISMATCH"
    STOCK_INSUFFICIENT = "INVENTORY_STOCK_INSUFFICIENT"
    STOCK_QUANTITY_INVALID = "INVENTORY_STOCK_QUANTITY_INVALID"
    PRODUCT_SPEC_DUPLICATE = "INVENTORY_PRODUCT_SPEC_DUPLICATE"
    RELATED_SELF_LINK = "INVENTORY_RELATED_SELF_LINK"
    RELATED_DUPLICATE = "INVENTORY_RELATED_DUPLICATE"


# Upload limits (§14; enforced in validators.validate_image_upload).
IMAGE_MAX_BYTES = 5 * 1024 * 1024
LOGO_MAX_BYTES = 2 * 1024 * 1024
CATEGORY_IMAGE_MAX_BYTES = 5 * 1024 * 1024
# Widths of the WebP copies written beside each product image (?w= on the
# image stream). Only widths narrower than the original are written.
IMAGE_DERIVATIVE_WIDTHS = (320, 640, 1024)
IMAGE_DERIVATIVE_QUALITY = 80
IMAGE_ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")
# Stored extension per detected format: a file is named for what it is, never
# for what the client called it (validators.sanitized_image_upload).
IMAGE_FORMAT_EXTENSIONS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
# Quality of the metadata-stripping re-encode of an uploaded JPEG/WEBP original.
IMAGE_REENCODE_QUALITY = 90
# Decompression-bomb guard: width x height read from the header, before any
# full decode. Far above any real product photo (a 24 MP camera frame is
# 6000 x 4000) and well under Pillow's own 89 MP warning threshold.
IMAGE_MAX_PIXELS = 40_000_000

# Public listing / search input caps (a bounded query per request).
PUBLIC_QUERY_MAX_LENGTH = 200
# ?values= attribute value ids per request (each distinct attribute is one
# Exists() group in the listing query).
PUBLIC_VALUES_MAX = 50

# Structural limits.
CATEGORY_MAX_DEPTH = 3
TAGS_MAX_COUNT = 20
TAG_MAX_LENGTH = 30
AUTOCOMPLETE_LIMIT = 10
# Matching categories and brands shown under the product suggestions.
AUTOCOMPLETE_TAXONOMY_LIMIT = 5
# Typo tolerance: when a search's substring match finds nothing, names whose
# pg_trgm word similarity to the query reaches this score match instead.
# 0.5 keeps "lenvo" -> Lenovo and "thinkpda" -> ThinkPad (0.5 / 0.67) while an
# unrelated word scores well below it (measured 2026-09-26).
SEARCH_SIMILARITY_THRESHOLD = 0.5
# ?ordering=popular ranks by product-page views over this many Nepal-time days,
# today included (the anonymous view counter, ProductViewDaily).
POPULARITY_WINDOW_DAYS = 30
# The public listing's accepted ?ordering= values.
PUBLIC_ORDERINGS = (
    "newest",
    "price_asc",
    "price_desc",
    "featured",
    "name",
    "rating",
    "popular",
    "discount",
    "curated",
)
# Valid only with ?collection= (the collection's own order), and its default there.
CURATED_ORDERING = "curated"
# ?release_years= accepts at most this many years.
PUBLIC_RELEASE_YEARS_MAX = 10
# A product card lists at most this many colour swatches.
CARD_SWATCHES_MAX = 6
