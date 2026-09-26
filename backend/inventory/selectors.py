"""Read-only query logic for the inventory app (no side effects, §6).

Public storefront selectors only ever see published products / active
variants; admin selectors see everything. Every list selector is built to be
N+1-free — the access patterns are documented per endpoint in
``inventory/docs/API.md``.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from core.querying import narrow_to_window
from django.contrib.postgres.search import TrigramWordSimilarity
from django.db import connection
from django.db.models import (
    Count,
    Exists,
    F,
    IntegerField,
    Max,
    Min,
    OuterRef,
    Prefetch,
    Q,
    QuerySet,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce, Greatest

from inventory.constants import (
    AUTOCOMPLETE_LIMIT,
    AUTOCOMPLETE_TAXONOMY_LIMIT,
    SEARCH_SIMILARITY_THRESHOLD,
    AttributeValueType,
    ProductStatus,
)
from inventory.models import (
    Attribute,
    AttributeValue,
    Brand,
    Category,
    Department,
    Product,
    ProductAttributeValue,
    ProductType,
    ProductVariant,
    ProductViewDaily,
    RelatedProduct,
    StockMovement,
    StockRiskSnapshot,
    VariantAttributeValue,
)


def _product_count(condition: Q) -> Coalesce:
    """A per-row count of distinct products matching ``condition`` (an ``OuterRef`` filter).

    Built as a correlated subquery, not a JOIN + ``Count``, so it cannot be
    inflated by other joins on the outer queryset, and ``distinct`` absorbs a
    product that matches ``condition`` through more than one path. Every product
    status counts: the admin figures describe the catalogue, not the storefront.
    """
    counted = (
        Product.objects.filter(condition)
        .order_by()
        .annotate(_group=Value(1))
        .values("_group")
        .annotate(total=Count("pk", distinct=True))
        .values("total")
    )
    return Coalesce(Subquery(counted, output_field=IntegerField()), Value(0))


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
    """Categories with ``product_count`` (direct) and ``product_count_total`` (with descendants).

    The tree is at most three levels deep (``MAX_CATEGORY_DEPTH``), so "this
    category or any descendant" is exactly three parent hops. The total matches
    what ``GET products/?category=<id>`` counts.
    """
    return Category.objects.select_related("department", "parent", "product_type").annotate(
        product_count=_product_count(Q(category=OuterRef("pk"))),
        product_count_total=_product_count(
            Q(category=OuterRef("pk"))
            | Q(category__parent=OuterRef("pk"))
            | Q(category__parent__parent=OuterRef("pk"))
        ),
    )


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
    """Brands with ``product_count`` (every status)."""
    return Brand.objects.annotate(product_count=_product_count(Q(brand=OuterRef("pk"))))


def get_brands_public() -> QuerySet[Brand]:
    return Brand.objects.filter(is_active=True)


def get_brand_by_slug_public(slug: str) -> Brand | None:
    return Brand.objects.filter(slug=slug, is_active=True).first()


def get_attributes_for_type(product_type_id: Any) -> QuerySet[Attribute]:
    return Attribute.objects.filter(product_type_id=product_type_id).prefetch_related("values")


def get_attributes_admin() -> QuerySet[Attribute]:
    return Attribute.objects.select_related("product_type")


def get_product_types_admin() -> QuerySet[ProductType]:
    return ProductType.objects.all()


def get_attribute_values_admin(*, attribute_id: Any | None = None) -> QuerySet[AttributeValue]:
    """Attribute values with ``usage_count``: how many products use each value.

    A product uses a value through a product-level link or through any of its
    variants' coordinates. Each product is counted once however many of its
    variants carry the value.
    """
    queryset = AttributeValue.objects.select_related("attribute").annotate(
        usage_count=_product_count(
            Q(attribute_links__attribute_value=OuterRef("pk"))
            | Q(variants__coordinates__attribute_value=OuterRef("pk"))
        )
    )
    if attribute_id:
        queryset = queryset.filter(attribute_id=attribute_id)
    return queryset


# ---------------------------------------------------------------------------
# Products — admin
# ---------------------------------------------------------------------------


def _admin_product_base() -> QuerySet[Product]:
    return Product.objects.select_related("brand", "category", "product_type", "created_by")


# `?ordering=` values accepted by the admin product list, mapped to columns.
ADMIN_PRODUCT_ORDERING = {
    "name": "name",
    "-name": "-name",
    "created_at": "created_at",
    "-created_at": "-created_at",
    "updated_at": "updated_at",
    "-updated_at": "-updated_at",
}


def list_products_admin(
    *,
    status: str | None = None,
    category: Category | None = None,
    brand_id: Any | None = None,
    query: str = "",
    is_featured: bool | None = None,
    ordering: str = "-created_at",
) -> QuerySet[Product]:
    """Admin catalogue table: all statuses, filterable, searchable (trigram-backed icontains).

    ``variants`` and ``images`` are prefetched for the row's price range, stock
    total and thumbnail. Prefetches are separate queries, so they cannot be
    inflated by the ``variants__sku`` search join the way a JOIN aggregate
    would be. ``id`` breaks ties so pagination is stable under any ordering.
    """
    queryset = _admin_product_base().prefetch_related("variants", "images")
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
    return queryset.order_by(ADMIN_PRODUCT_ORDERING.get(ordering, "-created_at"), "id")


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


def publicly_visible_q(prefix: str = "") -> Q:
    """What the storefront may show: a published product under an active brand
    and an active category. ``prefix`` reaches it through a relation, e.g.
    ``"product__"`` from a wishlist row, so other apps apply the same rule."""
    return Q(
        **{
            f"{prefix}status": ProductStatus.PUBLISHED,
            f"{prefix}brand__is_active": True,
            f"{prefix}category__is_active": True,
        }
    )


def _public_product_base() -> QuerySet[Product]:
    return (
        Product.objects.filter(publicly_visible_q())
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
    attribute_ranges: list[tuple[list[Any], Decimal | None, Decimal | None]] | None = None,
    query: str = "",
    ordering: str | None = None,
    featured_only: bool = False,
) -> QuerySet[Product]:
    """The storefront listing engine: category tree + brand + price + availability +
    typed attribute filters + trigram search, composable in one SQL query.

    ``attribute_filters`` maps an ``Attribute`` id to the list of accepted
    ``AttributeValue`` ids (multi-select facets OR within an attribute, AND
    across attributes). A product matches a value through its product-level
    links OR any active variant's coordinates (DATA_CONTRACT §10).

    ``attribute_ranges`` holds ``(attribute ids, low, high)`` bounds on a
    numeric attribute's ``value_number`` (either bound may be None). A product
    matches when one of its product-level values or one active variant's
    coordinate for those attributes lies within the bounds; several ranges AND.

    ``query`` is a substring match first. Only when that finds nothing does a
    typo-tolerant trigram match on product and brand names run (PostgreSQL
    only), ranked by similarity unless the caller chose an ``ordering``.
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
    for attribute_ids, low, high in attribute_ranges or []:
        in_range = Q(attribute_id__in=attribute_ids)
        if low is not None:
            in_range &= Q(attribute_value__value_number__gte=low)
        if high is not None:
            in_range &= Q(attribute_value__value_number__lte=high)
        queryset = queryset.filter(
            Exists(ProductAttributeValue.objects.filter(in_range, product=OuterRef("pk")))
            | Exists(
                VariantAttributeValue.objects.filter(
                    in_range, variant__product=OuterRef("pk"), variant__is_active=True
                )
            )
        )
    is_fuzzy = False
    if query:
        substring = queryset.filter(
            Q(name__icontains=query)
            | Q(brand__name__icontains=query)
            | Q(category__name__icontains=query)
            | Q(tags__icontains=query)
        )
        if connection.vendor == "postgresql" and not substring.exists():
            queryset = queryset.annotate(
                search_similarity=Greatest(
                    TrigramWordSimilarity(query, "name"), TrigramWordSimilarity(query, "brand__name")
                )
            ).filter(search_similarity__gte=SEARCH_SIMILARITY_THRESHOLD)
            is_fuzzy = True
        else:
            queryset = substring
    queryset = queryset.distinct()
    order_map = {
        "newest": "-published_at",
        "price_asc": "display_price",
        "price_desc": "-display_price",
        "featured": "-is_featured",
        "name": "name",
    }
    if is_fuzzy and ordering is None:
        return queryset.order_by("-search_similarity", "-created_at")
    return queryset.order_by(order_map.get(ordering or "newest", "-published_at"), "-created_at")


def get_numeric_filter_attribute_ids(code: str, *, product_type_id: Any = None) -> list[uuid.UUID]:
    """Ids of the filterable integer/decimal attributes with this ``code``.

    Codes are unique per product type only, so an unscoped listing ranges over
    every type's attribute of that code; a type-bound category narrows it.
    """
    attributes = Attribute.objects.filter(
        code=code, is_filterable=True, value_type__in=(AttributeValueType.INTEGER, AttributeValueType.DECIMAL)
    )
    if product_type_id is not None:
        attributes = attributes.filter(product_type_id=product_type_id)
    return list(attributes.values_list("id", flat=True))


def group_attribute_value_ids(value_ids: list[str]) -> dict[Any, list[Any]]:
    """Attribute value ids grouped by their attribute (the listing's facet multiselect)."""
    grouped: dict[Any, list[Any]] = {}
    for attribute_id, value_id in AttributeValue.objects.filter(pk__in=value_ids).values_list("attribute_id", "id"):
        grouped.setdefault(attribute_id, []).append(value_id)
    return grouped


def get_published_products_by_ids(product_ids: list[Any]) -> list[Product]:
    """The published products among ``product_ids``, card-ready (the public base's
    prefetches), in the order given. Unknown or unpublished ids are left out; the
    caller compares lengths to tell. Used by the notifications announcement."""
    found = {str(product.pk): product for product in _public_product_base().filter(pk__in=product_ids)}
    return [found[str(pk)] for pk in product_ids if str(pk) in found]


def get_published_product_id_by_slug(slug: str) -> uuid.UUID | None:
    """The id of a published product, or None: a bare lookup for the view beacon."""
    return Product.objects.filter(publicly_visible_q(), slug=slug).values_list("id", flat=True).first()


def get_published_product_by_slug(slug: str) -> Product | None:
    """Product detail: everything the page needs in one prefetched read."""
    return (
        Product.objects.filter(publicly_visible_q(), slug=slug)
        .select_related("brand", "category", "product_type")
        .prefetch_related(
            Prefetch("variants", queryset=ProductVariant.objects.filter(is_active=True)),
            "variants__coordinates__attribute_value__attribute",
            "attribute_links__attribute_value__attribute",
            "specifications",
            "images",
            # Related products render as full cards: brand, category, images
            # and active variants come with them (no per-card query).
            Prefetch(
                "related_links",
                queryset=RelatedProduct.objects.select_related(
                    "to_product", "to_product__brand", "to_product__category"
                )
                .filter(publicly_visible_q("to_product__"))
                .prefetch_related(
                    "to_product__images",
                    Prefetch("to_product__variants", queryset=ProductVariant.objects.filter(is_active=True)),
                ),
            ),
        )
        .first()
    )


def search_autocomplete(query: str) -> dict[str, list[Any]]:
    """Bounded, linkable suggestions for the search box (never the legacy full dump).

    ``products``: up to ``AUTOCOMPLETE_LIMIT`` visible products, card-ready
    (the public base's prefetches) — substring matches by name first; with
    none, the closest names by trigram similarity. ``categories`` and
    ``brands``: up to ``AUTOCOMPLETE_TAXONOMY_LIMIT`` active ones whose name
    contains the term.
    """
    visible = _public_product_base()
    products = list(visible.filter(name__icontains=query).order_by("name")[:AUTOCOMPLETE_LIMIT])
    if not products and connection.vendor == "postgresql":
        products = list(
            visible.annotate(search_similarity=TrigramWordSimilarity(query, "name"))
            .filter(search_similarity__gte=SEARCH_SIMILARITY_THRESHOLD)
            .order_by("-search_similarity", "name")[:AUTOCOMPLETE_LIMIT]
        )
    categories = list(
        Category.objects.filter(is_active=True, department__is_active=True, name__icontains=query)
        .order_by("name")
        .values("name", "slug")[:AUTOCOMPLETE_TAXONOMY_LIMIT]
    )
    brands = list(
        Brand.objects.filter(is_active=True, name__icontains=query)
        .order_by("name")
        .values("name", "slug")[:AUTOCOMPLETE_TAXONOMY_LIMIT]
    )
    return {"products": products, "categories": categories, "brands": brands}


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


def _variant_admin_base() -> QuerySet[ProductVariant]:
    return ProductVariant.objects.select_related("product").prefetch_related("coordinates__attribute_value__attribute")


def get_variant_admin(variant_id: Any) -> ProductVariant | None:
    return _variant_admin_base().filter(pk=variant_id).first()


def list_variants_admin(
    *,
    query: str = "",
    is_active: bool | None = None,
    product_status: str | None = None,
    on_offer: bool = False,
) -> QuerySet[ProductVariant]:
    """Every variant across the catalogue, for line pickers, stock pickers and the offers feed.

    ``query`` matches the SKU or the product name (``icontains``). ``on_offer``
    keeps variants with a ``compare_at_price``; the model's check constraint
    already guarantees it is above ``price``. Ordered by product name, then SKU.
    """
    queryset = _variant_admin_base()
    if query:
        queryset = queryset.filter(Q(sku__icontains=query) | Q(product__name__icontains=query))
    if is_active is not None:
        queryset = queryset.filter(is_active=is_active)
    if product_status:
        queryset = queryset.filter(product__status=product_status)
    if on_offer:
        queryset = queryset.filter(compare_at_price__isnull=False)
    return queryset.order_by("product__name", "sku")


def list_stock_movements(
    variant: ProductVariant,
    *,
    reason: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> QuerySet[StockMovement]:
    """Per-variant ledger, newest first (index-backed: idx_movement_variant_time).

    ``date_from``/``date_to`` are inclusive NPT days (``core.querying``).
    """
    queryset = variant.stock_movements.select_related("created_by")
    if reason:
        queryset = queryset.filter(reason=reason)
    queryset = narrow_to_window(queryset, field="created_at", date_from=date_from, date_to=date_to)
    return queryset.order_by("-created_at")


def _at_risk() -> Q:
    """Active, published variants at or below their low-stock threshold."""
    return Q(is_active=True, product__status=ProductStatus.PUBLISHED, stock_cached__lte=F("low_stock_threshold"))


def list_low_stock_variants() -> QuerySet[ProductVariant]:
    """Active variants at/below their low-stock threshold (admin dashboard)."""
    return (
        ProductVariant.objects.filter(_at_risk())
        .select_related("product")
        .prefetch_related("coordinates__attribute_value__attribute")
        .order_by("stock_cached")
    )


def count_stock_at_risk() -> int:
    """How many variants ``list_low_stock_variants`` would list, without loading them."""
    return ProductVariant.objects.filter(_at_risk()).count()


def get_stock_risk_snapshot(day: date) -> int | None:
    """The closing stock-at-risk count recorded for a Nepal-time ``day``, or None if none was taken."""
    return StockRiskSnapshot.objects.filter(day=day).values_list("count", flat=True).first()


def count_product_views(*, date_from: date, date_to: date) -> int:
    """Product-page opens across every product between two Nepal-time days, inclusive.

    One indexed sum over ``ProductViewDaily`` (``idx_product_view_day``).
    """
    total = ProductViewDaily.objects.filter(day__gte=date_from, day__lte=date_to).aggregate(total=Sum("count"))[
        "total"
    ]
    return total or 0
