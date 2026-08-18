"""Django admin registrations for the inventory app (§13).

Operations staff can inspect everything here; the ledger and derived fields
are read-only so the admin can never bypass the service-layer rules.
"""

from django.contrib import admin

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


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "display_order", "is_active")
    search_fields = ("name", "slug")
    list_filter = ("is_active",)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "department", "parent", "product_type", "display_order", "is_active")
    search_fields = ("name", "slug")
    list_filter = ("department", "is_active")


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_active")
    search_fields = ("name", "slug")
    list_filter = ("is_active",)


@admin.register(ProductType)
class ProductTypeAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)


@admin.register(Attribute)
class AttributeAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "product_type", "value_type", "is_filterable", "is_variant_axis")
    search_fields = ("name", "code")
    list_filter = ("product_type", "value_type", "is_filterable", "is_variant_axis")


@admin.register(AttributeValue)
class AttributeValueAdmin(admin.ModelAdmin):
    list_display = ("attribute", "value_text", "value_number", "display_order")
    search_fields = ("value_text",)
    list_filter = ("attribute__product_type",)
    readonly_fields = ("value_number",)


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 0
    readonly_fields = ("stock_cached", "coordinates_key")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "brand", "category", "status", "is_featured", "created_at")
    search_fields = ("name", "slug", "variants__sku")
    list_filter = ("status", "is_featured", "brand", "category")
    readonly_fields = ("product_type", "published_at", "created_by")
    inlines = [ProductVariantInline]


@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    list_display = ("sku", "product", "name_suffix", "price", "stock_cached", "is_default", "is_active")
    search_fields = ("sku", "product__name")
    list_filter = ("is_active", "is_default")
    readonly_fields = ("stock_cached", "coordinates_key")


@admin.register(VariantAttributeValue)
class VariantAttributeValueAdmin(admin.ModelAdmin):
    list_display = ("variant", "attribute", "attribute_value")
    search_fields = ("variant__sku",)


@admin.register(ProductSpecification)
class ProductSpecificationAdmin(admin.ModelAdmin):
    list_display = ("product", "group", "label", "value", "display_order")
    search_fields = ("product__name", "group", "label")


@admin.register(ProductImage)
class ProductImageAdmin(admin.ModelAdmin):
    list_display = ("product", "variant", "alt_text", "display_order", "is_primary")
    search_fields = ("product__name", "alt_text")
    list_filter = ("is_primary",)


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("variant", "quantity", "reason", "reference", "created_by", "created_at")
    search_fields = ("variant__sku", "reference")
    list_filter = ("reason",)
    readonly_fields = ("variant", "quantity", "reason", "reference", "note", "created_by")

    def has_add_permission(self, request) -> bool:  # ledger writes go through the service
        return False

    def has_delete_permission(self, request, obj=None) -> bool:  # append-only (§DATA_CONTRACT 12)
        return False


@admin.register(RelatedProduct)
class RelatedProductAdmin(admin.ModelAdmin):
    list_display = ("from_product", "to_product", "relation")
    search_fields = ("from_product__name", "to_product__name")
    list_filter = ("relation",)
