"""Django admin registrations for the inventory app (§13).

The Django admin is an inspection surface for the catalogue. Every write that
carries a rule lives in ``services.py`` and is reached through the API: the
category tree, a product's status and category, variant defaults, SKUs,
coordinates and activation, attribute shapes and numeric twins, and every
uploaded file (validation, metadata stripping, WebP copies, file purges). The
admin shows those fields read-only and cannot add or delete the rows whose
creation or removal the services guard, so it cannot bypass them. Plain text
that no rule depends on (names, descriptions, SEO text, display order, the
prices of an existing variant) stays editable here, and the model constraints
still apply to it.
"""

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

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
    VariantAttributeValue,
)


class _NoAddDeleteAdmin(admin.ModelAdmin):
    """Rows created and removed only through the API services."""

    def has_add_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "display_order", "is_active")
    search_fields = ("name", "slug")
    list_filter = ("is_active",)


@admin.register(Category)
class CategoryAdmin(_NoAddDeleteAdmin):
    """Tree placement, type binding and the image file are service-owned (tree rules, type lock, file purge)."""

    list_display = ("name", "slug", "department", "parent", "product_type", "display_order", "is_active")
    search_fields = ("name", "slug")
    list_filter = ("department", "is_active")
    readonly_fields = ("department", "parent", "product_type", "image")


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    """The logo file is service-owned (validation, metadata stripping, purge); a delete here would orphan it."""

    list_display = ("name", "slug", "is_active")
    search_fields = ("name", "slug")
    list_filter = ("is_active",)
    readonly_fields = ("logo",)

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


@admin.register(ProductType)
class ProductTypeAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(Attribute)
class AttributeAdmin(admin.ModelAdmin):
    """An attribute's shape is locked once used (``services._check_attribute_update``)."""

    list_display = ("name", "code", "product_type", "value_type", "is_filterable", "is_variant_axis")
    search_fields = ("name", "code")
    list_filter = ("product_type", "value_type", "is_filterable", "is_variant_axis")

    def get_readonly_fields(self, request: HttpRequest, obj: Any = None) -> tuple[str, ...]:
        # A new attribute has no values or links yet, so the add form may shape it.
        return ("product_type", "value_type", "is_variant_axis") if obj is not None else ()


@admin.register(AttributeValue)
class AttributeValueAdmin(admin.ModelAdmin):
    """``value_number`` is derived from ``value_text`` against the attribute by the service."""

    list_display = ("attribute", "value_text", "value_number", "display_order")
    search_fields = ("value_text",)
    list_filter = ("attribute__product_type",)
    readonly_fields = ("attribute", "value_text", "value_number")

    def has_add_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 0
    can_delete = False
    fields = ("sku", "name_suffix", "price", "compare_at_price", "stock_cached", "is_default", "is_active")
    readonly_fields = fields

    def has_add_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


@admin.register(Product)
class ProductAdmin(_NoAddDeleteAdmin):
    """Status moves through publish/archive; a category move re-copies the type and prunes links."""

    list_display = ("name", "brand", "category", "status", "is_featured", "created_at")
    search_fields = ("name", "slug", "variants__sku")
    list_filter = ("status", "is_featured", "brand", "category")
    readonly_fields = ("status", "category", "product_type", "published_at", "created_by")
    inlines = [ProductVariantInline]


@admin.register(ProductVariant)
class ProductVariantAdmin(_NoAddDeleteAdmin):
    """Default, activation, SKU case and coordinates are service rules; stock is the ledger's."""

    list_display = ("sku", "product", "name_suffix", "price", "stock_cached", "is_default", "is_active")
    search_fields = ("sku", "product__name")
    list_filter = ("is_active", "is_default")
    readonly_fields = ("product", "sku", "is_default", "is_active", "coordinates_key", "stock_cached")


@admin.register(VariantAttributeValue)
class VariantAttributeValueAdmin(_NoAddDeleteAdmin):
    """Coordinates are written together with the variant's ``coordinates_key``; inspection only."""

    list_display = ("variant", "attribute", "attribute_value")
    search_fields = ("variant__sku",)

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


@admin.register(ProductSpecification)
class ProductSpecificationAdmin(admin.ModelAdmin):
    list_display = ("product", "group", "label", "value", "display_order")
    search_fields = ("product__name", "group", "label")


@admin.register(ProductImage)
class ProductImageAdmin(_NoAddDeleteAdmin):
    """Uploads are validated, stripped and get WebP copies; deletes purge files and move the primary."""

    list_display = ("product", "variant", "alt_text", "display_order", "is_primary")
    search_fields = ("product__name", "alt_text")
    list_filter = ("is_primary",)
    readonly_fields = ("product", "variant", "image", "is_primary")


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("variant", "quantity", "reason", "reference", "created_by", "created_at")
    search_fields = ("variant__sku", "reference")
    list_filter = ("reason",)
    readonly_fields = ("variant", "quantity", "reason", "reference", "note", "created_by")

    def has_add_permission(self, request: HttpRequest) -> bool:  # ledger writes go through the service
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:  # append-only (DATA_CONTRACT §13)
        return False


@admin.register(RelatedProduct)
class RelatedProductAdmin(admin.ModelAdmin):
    list_display = ("from_product", "to_product", "relation")
    search_fields = ("from_product__name", "to_product__name")
    list_filter = ("relation",)
