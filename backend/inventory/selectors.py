"""Read-only query logic for the inventory app (no side effects, §6).

Public storefront selectors only ever see published products / active
variants; admin selectors see everything. Every list selector is built to be
N+1-free — the access patterns are documented per endpoint in
``inventory/docs/API.md``.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from core.nepal.calendar import nepal_today
from core.querying import narrow_to_window
from django.contrib.postgres.search import TrigramWordSimilarity
from django.db import connection
from django.db.models import (
    BooleanField,
    Case,
    Count,
    DecimalField,
    Exists,
    ExpressionWrapper,
    F,
    FloatField,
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
    When,
)
from django.db.models.functions import Cast, Coalesce, Greatest
from django.utils import timezone

from inventory.constants import (
    AUTOCOMPLETE_LIMIT,
    AUTOCOMPLETE_TAXONOMY_LIMIT,
    CATEGORY_MAX_DEPTH,
    POPULARITY_WINDOW_DAYS,
    SEARCH_SIMILARITY_THRESHOLD,
    AttributeDisplay,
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
    ProductImage,
    ProductType,
    ProductVariant,
    ProductViewDaily,
    RelatedProduct,
    StockMovement,
    StockRiskSnapshot,
    VariantAttributeValue,
)


def _distinct_count(queryset: QuerySet[Any], field: str) -> Coalesce:
    """``COUNT(DISTINCT field)`` over ``queryset`` (already filtered on an ``OuterRef``), as a
    correlated scalar subquery that is 0 rather than NULL when nothing matches."""
    counted = (
        queryset.order_by()
        .annotate(_group=Value(1))
        .values("_group")
        .annotate(total=Count(field, distinct=True))
        .values("total")
    )
    return Coalesce(Subquery(counted, output_field=IntegerField()), Value(0))


def _product_count(condition: Q) -> Coalesce:
    """A per-row count of distinct products matching ``condition`` (an ``OuterRef`` filter).

    Built as a correlated subquery, not a JOIN + ``Count``, so it cannot be
    inflated by other joins on the outer queryset, and ``distinct`` absorbs a
    product that matches ``condition`` through more than one path. Every product
    status counts: the admin figures describe the catalogue, not the storefront.
    """
    return _distinct_count(Product.objects.filter(condition), "pk")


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


def get_category_subtree_height(category: Category) -> int:
    """Levels below ``category``: 0 for a leaf, 1 with children, 2 with grandchildren.

    One ``EXISTS`` per level, stopping at the first empty one. Counts one level
    past what the depth rule allows, so a tree that is already too deep still
    reports a height the tree check refuses.
    """
    height, lookup = 0, "parent"
    while height <= CATEGORY_MAX_DEPTH and Category.objects.filter(**{lookup: category}).exists():
        height += 1
        lookup = f"parent__{lookup}"
    return height


def get_category_descendant_ids(category: Category) -> list[Any]:
    """The category and all its descendants (depth ≤ 3, so two child hops)."""
    ids = [category.id]
    child_ids = list(category.children.values_list("id", flat=True))
    ids.extend(child_ids)
    if child_ids:
        ids.extend(Category.objects.filter(parent_id__in=child_ids).values_list("id", flat=True))
    return ids


def category_subtree_ids(category: Category) -> QuerySet[Category]:
    """``get_category_descendant_ids`` as a lazy subquery (depth ≤ 3, so the
    category, its children and its grandchildren). Filtering on it costs no
    round trip of its own: a faceted listing applies the category filter once
    per facet group, and the eager list cost one or two queries every time."""
    return Category.objects.filter(Q(pk=category.pk) | Q(parent=category) | Q(parent__parent=category)).values("id")


def get_category_by_id(category_id: Any) -> Category | None:
    """Category by pk, active or not, with its department: for cross-app callers
    (content's home Browse sections) that apply ``public_category_q`` themselves."""
    return Category.objects.select_related("department").filter(pk=category_id).first()


def public_category_q(prefix: str = "") -> Q:
    """What the storefront shows of a category: active, under an active
    department (the category half of ``publicly_visible_q``). ``prefix`` reaches
    it through a relation, e.g. ``"category__"`` from another app's row."""
    return Q(**{f"{prefix}is_active": True, f"{prefix}department__is_active": True})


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


def get_attribute_values_by_ids(value_ids: set[uuid.UUID]) -> list[AttributeValue]:
    """The attribute values among ``value_ids``, attribute joined; unknown ids are
    left out (the caller compares lengths to tell)."""
    return list(AttributeValue.objects.select_related("attribute").filter(pk__in=value_ids))


def get_attribute_values_admin(*, attribute_id: Any | None = None) -> QuerySet[AttributeValue]:
    """Attribute values with ``usage_count``: how many products use each value.

    A product uses a value through a product-level link or through any of its
    variants' coordinates. Each product is counted once however many of its
    variants carry the value, and once if it reaches the value both ways.

    Two correlated subqueries, each driven by ``attribute_value_id``: the
    product links (``idx_pav_value_product``) plus the coordinates of products
    that have no such link (the FK index on ``attribute_value``, and the same
    PAV index for the ``NOT EXISTS``). Until 2026-09-27 this was one subquery
    over ``Product`` with an OR across both join paths, a scan of every product
    per value row on an unpaginated list (``DEBUG_HISTORY.md``).
    """
    linked = ProductAttributeValue.objects.filter(attribute_value=OuterRef("pk"))
    coordinated = VariantAttributeValue.objects.filter(attribute_value=OuterRef("pk")).exclude(
        Exists(
            ProductAttributeValue.objects.filter(
                product=OuterRef("variant__product"), attribute_value=OuterRef("attribute_value")
            )
        )
    )
    queryset = AttributeValue.objects.select_related("attribute").annotate(
        usage_count=_distinct_count(linked, "product") + _distinct_count(coordinated, "variant__product")
    )
    if attribute_id:
        queryset = queryset.filter(attribute_id=attribute_id)
    return queryset


def is_attribute_in_use(attribute_id: Any) -> bool:
    """Whether any product link or variant coordinate uses one of the attribute's values."""
    return (
        ProductAttributeValue.objects.filter(attribute_id=attribute_id).exists()
        or VariantAttributeValue.objects.filter(attribute_id=attribute_id).exists()
    )


def is_attribute_value_in_use(value_id: Any) -> bool:
    """Whether any product link or variant coordinate uses this value."""
    return (
        ProductAttributeValue.objects.filter(attribute_value_id=value_id).exists()
        or VariantAttributeValue.objects.filter(attribute_value_id=value_id).exists()
    )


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


def image_file_url(image_id: Any) -> str:
    """Public path of the image-streaming endpoint (inventory.image.file)."""
    return f"/api/v1/inventory/images/{image_id}/file/"


# ---------------------------------------------------------------------------
# Live deals (ROADMAP.md §20). promotions owns campaigns; it registers a
# provider here at start-up (promotions/apps.py), so this app never imports
# promotions, which depends on it. Cards, variants, cart lines and orders all
# read a variant's deal through ``live_deals``, so they agree on one answer.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LiveDeal:
    """A variant's deal at one moment: the price and the campaign offering it."""

    variant_id: Any
    price: Decimal
    campaign_name: str
    campaign_code: str
    ends_at: datetime


# (variant ids, or None for every live deal; the moment) -> the deals live then.
DealProvider = Callable[[list[Any] | None, datetime], Iterable[LiveDeal]]
_DEAL_PROVIDERS: list[DealProvider] = []


def register_deal_provider(provider: DealProvider) -> None:
    if provider not in _DEAL_PROVIDERS:
        _DEAL_PROVIDERS.append(provider)


def live_deals(variant_ids: Iterable[Any] | None = None, *, at: datetime | None = None) -> dict[Any, LiveDeal]:
    """The deal live at ``at`` (default now) on each variant, keyed by variant id.

    ``variant_ids=None`` asks for every live deal: campaigns are hand-picked, so
    that set stays small, and one read serves a whole page of cards. When two
    deals cover one variant (concurrent admin edits can leave an overlap the
    write-time check missed), the lowest price wins, then the earlier end, then
    the campaign code, so every reader picks the same one. No provider, no deals.
    """
    ids: list[Any] | None = None
    if variant_ids is not None:
        ids = list(dict.fromkeys(variant_ids))
        if not ids:
            return {}
    moment = at or timezone.now()
    best: dict[Any, LiveDeal] = {}
    for provider in _DEAL_PROVIDERS:
        for deal in provider(ids, moment):
            current = best.get(deal.variant_id)
            if current is None or (deal.price, deal.ends_at, deal.campaign_code) < (
                current.price,
                current.ends_at,
                current.campaign_code,
            ):
                best[deal.variant_id] = deal
    return best


# (collection slug) -> the ordered product ids of the LIVE collection with that
# slug, or None when no live collection has it. Registered by the content app
# (ContentConfig.ready), so the listing can scope itself to a collection while
# inventory never imports content (concepts/content.txt: inventory does not
# know collections exist).
CollectionProvider = Callable[[str], list[Any] | None]
_COLLECTION_PROVIDERS: list[CollectionProvider] = []


def register_collection_provider(provider: CollectionProvider) -> None:
    if provider not in _COLLECTION_PROVIDERS:
        _COLLECTION_PROVIDERS.append(provider)


def collection_product_ids(slug: str) -> list[Any] | None:
    """The live collection's product ids in its curated order, or None when no
    provider knows a live collection by ``slug`` (the listing's ``collection``
    parameter). Not-visible products are still in the list; the listing's own
    public filter drops them."""
    for provider in _COLLECTION_PROVIDERS:
        product_ids = provider(slug)
        if product_ids is not None:
            return product_ids
    return None


def effective_price(variant: ProductVariant, deals: dict[Any, LiveDeal]) -> tuple[Decimal, LiveDeal | None]:
    """What a variant costs now, and the deal that sets it (None at the regular price).

    A deal applies only while its price is below the regular price: if the
    regular price later falls to or below it, the shopper pays the regular
    price (concepts/promotions.txt, pricing rule 1).
    """
    deal = deals.get(variant.id)
    if deal is not None and deal.price < variant.price:
        return deal.price, deal
    return variant.price, None


def primary_image_ref(product: Product) -> dict[str, Any] | None:
    """``{url, alt_text}`` of a product's primary image (else its first by
    display order), read from prefetched ``images``; None when it has none.
    Shared by inventory's cards and the orders module's cart and order lines."""
    images = list(product.images.all())
    if not images:
        return None
    primary = next((image for image in images if image.is_primary), images[0])
    return {"url": image_file_url(primary.id), "alt_text": primary.alt_text}


def publicly_visible_q(prefix: str = "") -> Q:
    """What the storefront may show: a published product under an active brand,
    an active category and an active department (DATA_CONTRACT §1: an inactive
    department takes everything under it off the public surface). ``prefix``
    reaches it through a relation, e.g. ``"product__"`` from a wishlist row, so
    other apps apply the same rule."""
    return Q(
        **{
            f"{prefix}status": ProductStatus.PUBLISHED,
            f"{prefix}brand__is_active": True,
            f"{prefix}category__is_active": True,
            f"{prefix}category__department__is_active": True,
        }
    )


def is_product_publicly_visible(product_id: Any) -> bool:
    """Whether the storefront may show this product (``publicly_visible_q``):
    the gate of its public image stream."""
    return Product.objects.filter(publicly_visible_q(), pk=product_id).exists()


def product_images_with_visibility() -> QuerySet[ProductImage]:
    """Product images annotated ``product_is_public`` (``is_product_publicly_visible``
    of their product), so the public image stream reads the row and its gate in
    one query instead of two."""
    return ProductImage.objects.annotate(
        product_is_public=Exists(Product.objects.filter(publicly_visible_q(), pk=OuterRef("product_id")))
    )


def card_variants_prefetch(prefix: str = "") -> Prefetch:
    """The active variants a product card reads (its price row, availability
    and swatches), each with its coordinates' values and attributes, so a page
    of cards costs one query per level, never one per card.

    ``prefix`` reaches the product through a relation (``"product__"`` from a
    wishlist row, ``"to_product__"`` from a related link). Every place that
    serializes a ``ProductCardSerializer`` uses this, the customers module
    included.
    """
    return Prefetch(
        f"{prefix}variants",
        queryset=ProductVariant.objects.filter(is_active=True).prefetch_related(
            Prefetch(
                "coordinates",
                queryset=VariantAttributeValue.objects.select_related("attribute_value__attribute"),
            )
        ),
    )


def card_variant_subquery() -> QuerySet[ProductVariant]:
    """The variant a product card prices itself from, correlated to the outer
    product row: its active default variant, else its first active one by the
    model ordering (``ProductCardSerializer._default_variant``, in SQL). Slice
    ``[:1]`` after picking the column."""
    return ProductVariant.objects.filter(product=OuterRef("pk"), is_active=True).order_by(
        "-is_default", "name_suffix", "id"
    )


def _public_product_base() -> QuerySet[Product]:
    return (
        Product.objects.filter(publicly_visible_q())
        .select_related("brand", "category")
        .prefetch_related(
            "images",  # default ordering (display_order); primary read in serializer
            card_variants_prefetch(),
        )
    )


def _lowest_active_price() -> Subquery:
    """A product's lowest active-variant price, correlated to the outer product
    row (NULL when it has none). Only the price orderings need it, so it is a
    subquery rather than an aggregate over a join: the join plus GROUP BY made
    every listing, its count and every card lookup group and de-duplicate whole
    product rows for a figure nothing else reads."""
    lowest = (
        ProductVariant.objects.filter(product=OuterRef("pk"), is_active=True)
        .order_by()
        .values("product")
        .annotate(lowest=Min("price"))
        .values("lowest")
    )
    return Subquery(lowest, output_field=DecimalField(max_digits=12, decimal_places=2))


def _filter_public_products(
    queryset: QuerySet[Product],
    *,
    fuzzy: bool = False,
    category: Category | None = None,
    department: Department | None = None,
    brand_slugs: list[str] | None = None,
    price_min: Decimal | None = None,
    price_max: Decimal | None = None,
    in_stock_only: bool = False,
    on_sale_only: bool = False,
    release_year: int | None = None,
    release_year_min: int | None = None,
    release_years: list[int] | None = None,
    attribute_filters: dict[Any, list[Any]] | None = None,
    attribute_ranges: list[tuple[list[Any], Decimal | None, Decimal | None]] | None = None,
    query: str = "",
    featured_only: bool = False,
    product_ids: list[Any] | None = None,
) -> QuerySet[Product]:
    """Every storefront listing filter, AND-combined, on ``queryset``.

    ``product_ids`` scopes the listing to those products (a collection's,
    ``collection_product_ids``); an empty list matches nothing.

    ``attribute_filters`` maps an ``Attribute`` id to the list of accepted
    ``AttributeValue`` ids (multi-select facets OR within an attribute, AND
    across attributes). A product matches a value through its product-level
    links OR any active variant's coordinates (DATA_CONTRACT §10).

    ``attribute_ranges`` holds ``(attribute ids, low, high)`` bounds on a
    numeric attribute's ``value_number`` (either bound may be None). A product
    matches when one of its product-level values or one active variant's
    coordinate for those attributes lies within the bounds; several ranges AND.

    ``query`` is a substring match; with ``fuzzy`` it is instead a trigram
    word-similarity match on product and brand names (``public_search_is_fuzzy``
    decides which, once per request). Facets call this again with one group's
    own filter left out, so every group counts disjunctively.
    """
    if product_ids is not None:
        queryset = queryset.filter(pk__in=product_ids)
    if category is not None:
        queryset = queryset.filter(category_id__in=category_subtree_ids(category))
    if department is not None:
        queryset = queryset.filter(category__department=department)
    if brand_slugs:
        queryset = queryset.filter(brand__slug__in=brand_slugs, brand__is_active=True)
    if featured_only:
        queryset = queryset.filter(is_featured=True)
    if release_year is not None:
        queryset = queryset.filter(release_year=release_year)
    if release_year_min is not None:
        queryset = queryset.filter(release_year__gte=release_year_min)
    if release_years:
        queryset = queryset.filter(release_year__in=release_years)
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
    if on_sale_only:
        # "On sale" is what the card shows: the variant it prices itself from
        # is discounted and in stock. Not "any variant", which returned cards
        # with no strike-through (owner, 2026-12-08; ROADMAP.md §19.1).
        card_on_sale = ExpressionWrapper(
            Q(compare_at_price__gt=F("price"), stock_cached__gt=0), output_field=BooleanField()
        )
        queryset = queryset.annotate(
            card_on_sale=Subquery(card_variant_subquery().annotate(sale=card_on_sale).values("sale")[:1])
        ).filter(card_on_sale=True)
    # One Exists() pair per attribute group, like the ranges below. A chained
    # .filter() on the multi-valued attribute_links / variants__coordinates
    # relations opened a fresh set of LEFT JOINs per group, multiplying rows
    # with every attribute ticked (docs/DEBUG_HISTORY.md, 2026-09-27).
    for value_ids in (attribute_filters or {}).values():
        queryset = queryset.filter(
            Exists(ProductAttributeValue.objects.filter(product=OuterRef("pk"), attribute_value_id__in=value_ids))
            | Exists(
                VariantAttributeValue.objects.filter(
                    variant__product=OuterRef("pk"), variant__is_active=True, attribute_value_id__in=value_ids
                )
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
    if query and fuzzy:
        queryset = queryset.annotate(
            search_similarity=Greatest(
                TrigramWordSimilarity(query, "name"), TrigramWordSimilarity(query, "brand__name")
            )
        ).filter(search_similarity__gte=SEARCH_SIMILARITY_THRESHOLD)
    elif query:
        matches = Q(name__icontains=query) | Q(brand__name__icontains=query) | Q(category__name__icontains=query)
        if _searchable_as_tag_text(query):
            matches |= Q(tags__icontains=query)
        queryset = queryset.filter(matches)
    return queryset


def _searchable_as_tag_text(query: str) -> bool:
    """Whether ``query`` can be matched against the tags' JSON text without
    matching the JSON itself.

    ``tags__icontains`` compiles to a ``LIKE`` over the column's JSON text
    (``["apple", "ultrabook"]``), so ``[`` or ``"`` matched every product, an
    empty tag list included. Every piece of JSON syntax that sits next to tag
    text is a quote (``["``, ``", "``, ``"]``), and escapes start with a
    backslash, so a query with neither can only match inside one tag's text.
    It also needs a letter or digit: punctuation alone (``[``, ``, ``) is not a
    tag search (DEBUG_HISTORY.md 2026-09-27).
    """
    return '"' not in query and "\\" not in query and any(char.isalnum() for char in query)


def public_search_is_fuzzy(**filters: Any) -> bool:
    """Whether a listing's ``query`` needs the typo-tolerant fallback: it does
    when its substring match, under every other filter, finds nothing. Always
    False without a query, and on a database without pg_trgm (SQLite)."""
    if not filters.get("query") or connection.vendor != "postgresql":
        return False
    return not _filter_public_products(Product.objects.filter(publicly_visible_q()), **filters).exists()


def _popularity() -> Coalesce:
    """A product's page views over the last ``POPULARITY_WINDOW_DAYS`` Nepal-time
    days, today included (0 without any), for ``annotate``."""
    since = nepal_today() - timedelta(days=POPULARITY_WINDOW_DAYS - 1)
    views = (
        ProductViewDaily.objects.filter(product=OuterRef("pk"), day__gte=since)
        .values("product")
        .annotate(total=Sum("count"))
        .values("total")
    )
    return Coalesce(Subquery(views, output_field=IntegerField()), 0)


def top_public_product_ids(category: Category, *, limit: int) -> list[uuid.UUID]:
    """The ids of the ``limit`` storefront products a home Browse section shows
    for ``category``: the category and its subcategories (the listing's category
    filter), featured first, then by page views over the popularity window,
    then newest. One query."""
    products = _filter_public_products(Product.objects.filter(publicly_visible_q()), category=category)
    return list(
        products.annotate(popularity=_popularity())
        .order_by("-is_featured", "-popularity", "-published_at", "-created_at")
        .values_list("id", flat=True)[:limit]
    )


def list_products_public(*, ordering: str | None = None, fuzzy: bool = False, **filters: Any) -> QuerySet[Product]:
    """The storefront listing engine: ``_filter_public_products`` over the
    card-ready public base, sorted.

    ``ordering`` absent means newest, except that a fuzzy search ranks by
    similarity. ``rating`` puts rated products first by average, then by review
    count; ``popular`` sorts by page views over the last 30 Nepal-time days;
    ``discount`` by the card's percentage off, products without one last;
    ``curated`` keeps the order of ``product_ids`` (a collection's own order).
    """
    # No .distinct(): every multi-valued filter is an Exists() subquery and the
    # remaining joins are foreign keys, so no product row can repeat.
    queryset = _filter_public_products(_public_product_base(), fuzzy=fuzzy, **filters)
    if ordering == "curated":
        positions = [When(pk=pk, then=Value(index)) for index, pk in enumerate(filters.get("product_ids") or [])]
        if positions:
            return queryset.annotate(
                curated_position=Case(*positions, default=Value(len(positions)), output_field=IntegerField())
            ).order_by("curated_position", "-created_at")
        return queryset.order_by("-published_at", "-created_at")
    if fuzzy and ordering is None:
        return queryset.order_by("-search_similarity", "-created_at")
    if ordering == "rating":
        return queryset.order_by(F("rating_average").desc(nulls_last=True), "-rating_count", "-created_at")
    if ordering == "discount":
        # Float, not decimal: SQLite may store a whole-number price as an
        # integer and divide integers. The figure only sorts; it is never shown.
        percent_off = ExpressionWrapper(
            Cast(F("compare_at_price") - F("price"), FloatField()) / Cast(F("compare_at_price"), FloatField()),
            output_field=FloatField(),
        )
        card_discount = Subquery(card_variant_subquery().annotate(off=percent_off).values("off")[:1])
        return queryset.annotate(card_discount=card_discount).order_by(
            F("card_discount").desc(nulls_last=True), "-created_at"
        )
    if ordering == "popular":
        return queryset.annotate(popularity=_popularity()).order_by("-popularity", "-created_at")
    if ordering in ("price_asc", "price_desc"):
        queryset = queryset.annotate(display_price=_lowest_active_price())
    order_map = {
        "newest": "-published_at",
        "price_asc": "display_price",
        "price_desc": "-display_price",
        "featured": "-is_featured",
        "name": "name",
    }
    if ordering is not None and ordering not in order_map:
        # PUBLIC_ORDERINGS (validated by the view) and this function must agree:
        # an accepted value with no branch here is a bug, not a silent fallback
        # to "newest" (ROADMAP.md §11.6).
        raise ValueError(f"Unhandled public ordering: {ordering!r}")
    return queryset.order_by(order_map[ordering or "newest"], "-created_at")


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
            card_variants_prefetch(),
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
                .prefetch_related("to_product__images", card_variants_prefetch("to_product__")),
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


def get_department_by_slug_public(slug: str) -> Department | None:
    return Department.objects.filter(slug=slug, is_active=True).first()


def _facet_value_rows(attribute_ids: list[Any], product_ids: QuerySet[Any]) -> dict[Any, list[dict[str, Any]]]:
    """Per attribute, its values that occur on ``product_ids`` with a product
    count each (a value set on the product or on one of its active variants),
    in display order. One grouped query for any number of attributes; values
    with no product are left out, and so is an attribute with none."""
    if not attribute_ids:
        return {}
    value_rows = (
        AttributeValue.objects.filter(attribute_id__in=attribute_ids)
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
        .values("id", "attribute_id", "value_text", "value_number", "swatch_hex", "product_count")
        .order_by("attribute_id", "display_order", "value_text")
    )
    grouped: dict[Any, list[dict[str, Any]]] = {}
    for row in value_rows:
        grouped.setdefault(row.pop("attribute_id"), []).append(row)
    return grouped


def get_listing_facets(filters: dict[str, Any], *, fuzzy: bool = False) -> dict[str, Any]:
    """Facet payload for a listing, counted **disjunctively**: each group is
    computed over the listing's filters minus that group's own, so ticking one
    brand keeps its siblings countable and the price bounds do not collapse
    to the chosen range.

    - ``brands``: counts without the ``brands`` filter.
    - ``price``: min/max over active variants without the price bounds.
    - ``release_years``: ``{year, product_count}`` per release year present,
      newest first, without any release-year filter.
    - ``attributes``: the filterable attributes of the listing's product type
      (the category's, else the one type every result shares), each counted
      without its own values and ranges; numeric ones add ``min``/``max`` over
      the values present.

    One query each for brands, price and release years; without a category, one
    to find the shared product type; one for the type's filterable attributes;
    one grouped query for every attribute the request does not filter on; and
    one more per attribute it does filter on (ROADMAP.md §3.6). Live and
    uncached (one-level rule).
    """
    visible = Product.objects.filter(publicly_visible_q())

    def ids_without(**overrides: Any) -> QuerySet[Any]:
        scoped = {**filters, **overrides}
        return _filter_public_products(visible, fuzzy=fuzzy, **scoped).values("id")

    brand_rows = (
        Brand.objects.filter(products__id__in=ids_without(brand_slugs=None))
        .annotate(product_count=Count("products", distinct=True))
        .values("id", "name", "slug", "product_count")
        .order_by("name")
    )
    price_bounds = ProductVariant.objects.filter(
        product_id__in=ids_without(price_min=None, price_max=None), is_active=True
    ).aggregate(min=Min("price"), max=Max("price"))
    year_rows = (
        Product.objects.filter(
            pk__in=ids_without(release_year=None, release_year_min=None, release_years=None),
            release_year__isnull=False,
        )
        .values("release_year")
        .annotate(product_count=Count("id"))
        .order_by("-release_year")
    )

    category = filters.get("category")
    product_type_id = getattr(category, "product_type_id", None)
    if product_type_id is None:
        type_ids = list(
            _filter_public_products(visible, fuzzy=fuzzy, **filters)
            .values_list("product_type_id", flat=True)
            .distinct()[:2]
        )
        product_type_id = type_ids[0] if len(type_ids) == 1 else None

    attribute_facets: list[dict[str, Any]] = []
    if product_type_id is not None:
        filterable = list(
            Attribute.objects.filter(product_type_id=product_type_id, is_filterable=True).order_by("display_order")
        )
        value_filters = filters.get("attribute_filters") or {}
        ranges = filters.get("attribute_ranges") or []
        # Disjunctive counting needs a product set per attribute *the shopper is
        # filtering on* (all filters but its own). Every other attribute shares
        # the full filter set, so one grouped query counts all of them at once:
        # the query count grows with the filters sent, not with how many
        # filterable attributes the type has (ROADMAP.md §3.6).
        active = {
            attribute.id
            for attribute in filterable
            if attribute.id in value_filters or any(attribute.id in entry[0] for entry in ranges)
        }
        rows_by_attribute = _facet_value_rows([a.id for a in filterable if a.id not in active], ids_without())
        for attribute in filterable:
            if attribute.id in active:
                product_ids = ids_without(
                    attribute_filters={key: value for key, value in value_filters.items() if key != attribute.id},
                    attribute_ranges=[entry for entry in ranges if attribute.id not in entry[0]],
                )
                rows_by_attribute.update(_facet_value_rows([attribute.id], product_ids))
        for attribute in filterable:
            rows = rows_by_attribute.get(attribute.id, [])
            if not rows:
                continue
            if attribute.display_as != AttributeDisplay.SWATCH:
                for row in rows:
                    row["swatch_hex"] = ""
            facet: dict[str, Any] = {
                "attribute_id": attribute.id,
                "name": attribute.name,
                "code": attribute.code,
                "value_type": attribute.value_type,
                "unit": attribute.unit,
                "display_as": attribute.display_as,
                "values": rows,
            }
            if attribute.value_type in (AttributeValueType.INTEGER, AttributeValueType.DECIMAL):
                numbers = [row["value_number"] for row in rows if row["value_number"] is not None]
                facet["min"] = min(numbers) if numbers else None
                facet["max"] = max(numbers) if numbers else None
            attribute_facets.append(facet)
    return {
        "brands": list(brand_rows),
        "price": price_bounds,
        "release_years": [{"year": row["release_year"], "product_count": row["product_count"]} for row in year_rows],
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


def variant_coordinates_taken(product_id: Any, coordinates_key: str, *, exclude_pk: Any = None) -> bool:
    """Whether another variant of the product already has this coordinate combination."""
    queryset = ProductVariant.objects.filter(product_id=product_id, coordinates_key=coordinates_key)
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)
    return queryset.exists()


def sku_taken(sku: str, *, exclude_pk: Any = None) -> bool:
    """Whether a variant other than ``exclude_pk`` already holds this SKU (stored uppercase)."""
    queryset = ProductVariant.objects.filter(sku=sku.upper())
    if exclude_pk is not None:
        queryset = queryset.exclude(pk=exclude_pk)
    return queryset.exists()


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
