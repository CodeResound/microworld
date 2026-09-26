"""Read-only query logic for the inventory app (no side effects, §6).

Public storefront selectors only ever see published products / active
variants; admin selectors see everything. Every list selector is built to be
N+1-free — the access patterns are documented per endpoint in
``inventory/docs/API.md``.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db.models import Count, Exists, F, Max, Min, OuterRef, Prefetch, Q, QuerySet

from inventory.constants import AUTOCOMPLETE_LIMIT, ProductStatus
from inventory.models import (
    Attribute,
    AttributeValue,
    Brand,
    Category,
    Department,
    Product,
    ProductVariant,
    RelatedProduct,
    StockMovement,
)

# ---------------------------------------------------------------------------
# Taxonomy
# ---------------------------------------------------------------------------


def get_departments_admin() -> QuerySet[Department]:
    return Department.objects.all()


def get_departments_public() -> QuerySet[Department]:
    """Active departments with their active category trees prefetched (public nav)."""
    active_children = Prefetch(
        "categories",
        queryset=Category.objects.filter(is_active=True).select_related("parent"),
        to_attr="active_categories",
    )
    return Department.objects.filter(is_active=True).prefetch_related(active_children)


def get_categories_admin() -> QuerySet[Category]:
    return Category.objects.select_related("department", "parent", "product_type")


def get_category_by_slug_public(slug: str) -> Category | None:
    return (
        Category.objects.filter(slug=slug, is_active=True, department__is_active=True)
        .select_related("department", "parent", "product_type")
        .first()
    )


def get_category_descendant_ids(category: Category) -> list[Any]:
    """The category and all its descendants (depth ≤ 3, so two child hops)."""
    ids = [category.id]
    child_ids = list(category.children.values_list("id", flat=True))
    ids.extend(child_ids)
    if child_ids:
        ids.extend(Category.objects.filter(parent_id__in=child_ids).values_list("id", flat=True))
    return ids


def get_product_by_id(product_id: Any) -> Product | None:
    """Product by pk, any status — for cross-app callers (customers wishlist/reviews)
    that apply their own published-status rules via ``Product.status``."""
    return Product.objects.filter(pk=product_id).first()


def get_brands_admin() -> QuerySet[Brand]:
    return Brand.objects.all()


def get_brands_public() -> QuerySet[Brand]:
    return Brand.objects.filter(is_active=True)


def get_attributes_for_type(product_type_id: Any) -> QuerySet[Attribute]:
    return Attribute.objects.filter(product_type_id=product_type_id).prefetch_related("values")


# ---------------------------------------------------------------------------
# Products — admin
# ---------------------------------------------------------------------------


def _admin_product_base() -> QuerySet[Product]:
    return Product.objects.select_related("brand", "category", "product_type", "created_by")


def list_products_admin(
    *,
    status: str | None = None,
    category: Category | None = None,
    brand_id: Any | None = None,
    query: str = "",
    is_featured: bool | None = None,
) -> QuerySet[Product]:
    """Admin catalogue table: all statuses, filterable, searchable (trigram-backed icontains)."""
    queryset = _admin_product_base().prefetch_related("variants")
    if status:
        queryset = queryset.filter(status=status)
    if category is not None:
        queryset = queryset.filter(category_id__in=get_category_descendant_ids(category))
    if brand_id is not None:
        queryset = queryset.filter(brand_id=brand_id)
    if is_featured is not None:
        queryset = queryset.filter(is_featured=is_featured)
    if query:
        queryset = queryset.filter(Q(name__icontains=query) | Q(variants__sku__icontains=query)).distinct()
    return queryset


def get_product_admin(product_id: Any) -> Product | None:
    return (
        _admin_product_base()
        .prefetch_related(
            "variants__coordinates__attribute_value__attribute",
            "attribute_links__attribute_value__attribute",
            "specifications",
            "images",
            Prefetch("related_links", queryset=RelatedProduct.objects.select_related("to_product")),
        )
        .filter(pk=product_id)
        .first()
    )


# ---------------------------------------------------------------------------
# Products — public listing / filtering / search
# ---------------------------------------------------------------------------


def _public_product_base() -> QuerySet[Product]:
    return (
        Product.objects.filter(status=ProductStatus.PUBLISHED)
        .select_related("brand", "category")
        .prefetch_related(
            "images",  # default ordering (display_order); primary read in serializer
            Prefetch("variants", queryset=ProductVariant.objects.filter(is_active=True)),
        )
        .annotate(
            display_price=Min("variants__price", filter=Q(variants__is_active=True)),
            max_price=Max("variants__price", filter=Q(variants__is_active=True)),
        )
    )


def list_products_public(
    *,
    category: Category | None = None,
    brand_slugs: list[str] | None = None,
    price_min: Decimal | None = None,
    price_max: Decimal | None = None,
    in_stock_only: bool = False,
    attribute_filters: dict[Any, list[Any]] | None = None,
    query: str = "",
    ordering: str = "newest",
    featured_only: bool = False,
) -> QuerySet[Product]:
    """The storefront listing engine: category tree + brand + price + availability +
    typed attribute filters + trigram search, composable in one SQL query.

    ``attribute_filters`` maps an ``Attribute`` id to the list of accepted
    ``AttributeValue`` ids (multi-select facets OR within an attribute, AND
    across attributes). A product matches a value through its product-level
    links OR any active variant's coordinates (DATA_CONTRACT §10).
    """
    queryset = _public_product_base()
    if category is not None:
        queryset = queryset.filter(category_id__in=get_category_descendant_ids(category))
    if brand_slugs:
        queryset = queryset.filter(brand__slug__in=brand_slugs, brand__is_active=True)
    if featured_only:
        queryset = queryset.filter(is_featured=True)
    # Price and availability must be satisfied by ONE variant, not by three
    # different ones. Chaining .filter() calls across a multi-valued relation
    # opens a separate JOIN per call, so a product with a 50,000 variant and a
    # 500,000 variant matched ?price_min=100000&price_max=200000, and a product
    # could match "in stock" on a different variant than the one that matched
    # the price. An Exists() subquery binds every condition to the same row.
    # See docs/DEBUG_HISTORY.md (2026-08-18).
    variant_match = Q(is_active=True)
    if price_min is not None:
        variant_match &= Q(price__gte=price_min)
    if price_max is not None:
        variant_match &= Q(price__lte=price_max)
    if in_stock_only:
        variant_match &= Q(stock_cached__gt=0)
    if price_min is not None or price_max is not None or in_stock_only:
        queryset = queryset.filter(Exists(ProductVariant.objects.filter(variant_match, product=OuterRef("pk"))))
    for value_ids in (attribute_filters or {}).values():
        queryset = queryset.filter(
            Q(attribute_links__attribute_value_id__in=value_ids)
            | Q(
                variants__is_active=True,
                variants__coordinates__attribute_value_id__in=value_ids,
            )
        )
    if query:
        queryset = queryset.filter(
            Q(name__icontains=query)
            | Q(brand__name__icontains=query)
            | Q(category__name__icontains=query)
            | Q(tags__icontains=query)
        )
    queryset = queryset.distinct()
    order_map = {
        "newest": "-published_at",
        "price_asc": "display_price",
        "price_desc": "-display_price",
        "featured": "-is_featured",
        "name": "name",
    }
    return queryset.order_by(order_map.get(ordering, "-published_at"), "-created_at")


def get_published_product_by_slug(slug: str) -> Product | None:
    """Product detail: everything the page needs in one prefetched read."""
    return (
        Product.objects.filter(slug=slug, status=ProductStatus.PUBLISHED)
        .select_related("brand", "category", "product_type")
        .prefetch_related(
            Prefetch("variants", queryset=ProductVariant.objects.filter(is_active=True)),
            "variants__coordinates__attribute_value__attribute",
            "attribute_links__attribute_value__attribute",
            "specifications",
            "images",
            Prefetch(
                "related_links",
                queryset=RelatedProduct.objects.select_related("to_product", "to_product__brand").filter(
                    to_product__status=ProductStatus.PUBLISHED
                ),
            ),
        )
        .first()
    )


def search_autocomplete(query: str) -> list[str]:
    """Bounded name suggestions for the search box (never the legacy full dump)."""
    return list(
        Product.objects.filter(status=ProductStatus.PUBLISHED, name__icontains=query)
        .order_by("name")
        .values_list("name", flat=True)[:AUTOCOMPLETE_LIMIT]
    )


# ---------------------------------------------------------------------------
# Facets
# ---------------------------------------------------------------------------


def get_listing_facets(products: QuerySet[Product], *, category: Category | None) -> dict[str, Any]:
    """Facet payload for a listing: brand counts, price bounds, and (when the
    listing is scoped to one leaf category) the filterable attribute values
    with counts. Computed live on the already-filtered queryset (one query per
    facet family; revisit caching only if measured slow — one-level rule).
    """
    product_ids = products.values_list("id", flat=True)
    brand_rows = (
        Brand.objects.filter(products__id__in=product_ids)
        .annotate(product_count=Count("products", distinct=True))
        .values("id", "name", "slug", "product_count")
        .order_by("name")
    )
    price_bounds = ProductVariant.objects.filter(product_id__in=product_ids, is_active=True).aggregate(
        min=Min("price"), max=Max("price")
    )
    attribute_facets: list[dict[str, Any]] = []
    if category is not None and category.product_type_id is not None:
        filterable = Attribute.objects.filter(product_type_id=category.product_type_id, is_filterable=True).order_by(
            "display_order"
        )
        for attribute in filterable:
            value_rows = (
                AttributeValue.objects.filter(attribute=attribute)
                .annotate(
                    product_count=Count(
                        "product_links__product",
                        filter=Q(product_links__product_id__in=product_ids),
                        distinct=True,
                    )
                    + Count(
                        "variant_links__variant__product",
                        filter=Q(
                            variant_links__variant__product_id__in=product_ids,
                            variant_links__variant__is_active=True,
                        ),
                        distinct=True,
                    )
                )
                .filter(product_count__gt=0)
                .values("id", "value_text", "value_number", "product_count")
                .order_by("display_order", "value_text")
            )
            rows = list(value_rows)
            if rows:
                attribute_facets.append(
                    {
                        "attribute_id": attribute.id,
                        "name": attribute.name,
                        "code": attribute.code,
                        "value_type": attribute.value_type,
                        "unit": attribute.unit,
                        "values": rows,
                    }
                )
    return {
        "brands": list(brand_rows),
        "price": price_bounds,
        "attributes": attribute_facets,
    }


# ---------------------------------------------------------------------------
# Variants / stock
# ---------------------------------------------------------------------------


def get_variant_by_id(variant_id: Any) -> ProductVariant | None:
    """Variant by pk with its product joined, any status — for cross-app callers
    (orders cart/placement) that apply their own orderability rules."""
    return ProductVariant.objects.select_related("product").filter(pk=variant_id).first()


def get_variant_by_sku(sku: str) -> ProductVariant | None:
    """Variant by its unique SKU (stored uppercase) with its product joined, any
    status — for cross-app callers such as the orders demo seed."""
    return ProductVariant.objects.select_related("product").filter(sku=sku.upper()).first()


def get_variant_admin(variant_id: Any) -> ProductVariant | None:
    return (
        ProductVariant.objects.select_related("product")
        .prefetch_related("coordinates__attribute_value__attribute")
        .filter(pk=variant_id)
        .first()
    )


def list_stock_movements(variant: ProductVariant) -> QuerySet[StockMovement]:
    """Per-variant ledger, newest first (index-backed: idx_movement_variant_time)."""
    return variant.stock_movements.select_related("created_by").order_by("-created_at")


def list_low_stock_variants() -> QuerySet[ProductVariant]:
    """Active variants at/below their low-stock threshold (admin dashboard)."""
    return (
        ProductVariant.objects.filter(
            is_active=True,
            product__status=ProductStatus.PUBLISHED,
            stock_cached__lte=F("low_stock_threshold"),
        )
        .select_related("product")
        .order_by("stock_cached")
    )
