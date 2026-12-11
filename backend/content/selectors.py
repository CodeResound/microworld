"""Read queries for the content app (§6: all database reads live here)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from django.db.models import BooleanField, Count, ExpressionWrapper, F, Q, QuerySet
from django.utils import timezone
from inventory.selectors import (
    get_category_by_id,
    get_product_by_id,
    public_category_q,
    publicly_visible_q,
    top_public_product_ids,
)

from content.models import BlogPost, Collection, CollectionItem, FaqItem, HeroSlide, HomeCategorySection, Page


def list_pages_admin(*, query: str = "") -> QuerySet[Page]:
    """Every page, by title, body deferred (list rows omit it); ``query``
    matches title or slug, ignoring case."""
    pages = Page.objects.defer("body")
    if query:
        pages = pages.filter(Q(title__icontains=query) | Q(slug__icontains=query))
    return pages.order_by("title", "slug")


def get_page_admin(pk: uuid.UUID) -> Page | None:
    return Page.objects.filter(pk=pk).first()


def lock_page(pk: uuid.UUID) -> Page | None:
    """The page row locked for the caller's transaction (staff writes)."""
    return Page.objects.select_for_update().filter(pk=pk).first()


def page_slug_taken(slug: str, *, exclude: uuid.UUID | None = None) -> bool:
    pages = Page.objects.filter(slug=slug)
    if exclude is not None:
        pages = pages.exclude(pk=exclude)
    return pages.exists()


def list_published_pages() -> QuerySet[Page]:
    """The published pages for the storefront footer, by title. The body is
    deferred: the list never shows it."""
    return Page.objects.filter(is_published=True).defer("body").order_by("title", "slug")


def get_published_page(slug: str) -> Page | None:
    return Page.objects.filter(is_published=True, slug=slug).first()


# ---------------------------------------------------------------------------
# Collections
# ---------------------------------------------------------------------------


def live_collection_q(at: datetime | None = None) -> Q:
    """Live: published, and inside its window where one is set (from is
    inclusive, until exclusive)."""
    moment = at or timezone.now()
    return (
        Q(is_published=True)
        & (Q(shows_from__isnull=True) | Q(shows_from__lte=moment))
        & (Q(shows_until__isnull=True) | Q(shows_until__gt=moment))
    )


def _visible_item_count() -> Count:
    """Items whose product the storefront shows (inventory's publicly_visible_q)."""
    return Count("items", filter=publicly_visible_q("items__product__"), distinct=True)


def list_collections_admin(*, query: str = "") -> QuerySet[Collection]:
    """Every collection, by position then card title, with its item count and
    visible-item count; ``query`` matches card title, label or slug."""
    collections = Collection.objects.annotate(
        item_count=Count("items", distinct=True), visible_item_count=_visible_item_count()
    )
    if query:
        collections = collections.filter(
            Q(card_title__icontains=query) | Q(label__icontains=query) | Q(slug__icontains=query)
        )
    return collections.order_by("position", "card_title", "slug")


def get_collection_admin(pk: uuid.UUID) -> Collection | None:
    return (
        Collection.objects.annotate(item_count=Count("items", distinct=True), visible_item_count=_visible_item_count())
        .filter(pk=pk)
        .first()
    )


def lock_collection(pk: uuid.UUID) -> Collection | None:
    """The collection row locked for the caller's transaction (staff writes,
    item changes: the item count and positions are read under it)."""
    return Collection.objects.select_for_update().filter(pk=pk).first()


def collection_slug_taken(slug: str, *, exclude: uuid.UUID | None = None) -> bool:
    collections = Collection.objects.filter(slug=slug)
    if exclude is not None:
        collections = collections.exclude(pk=exclude)
    return collections.exists()


def _item_is_visible() -> ExpressionWrapper:
    return ExpressionWrapper(publicly_visible_q("product__"), output_field=BooleanField())


def list_collection_items(collection_id: uuid.UUID) -> QuerySet[CollectionItem]:
    """A collection's items in order, each with its product's name, slug and
    status and whether the storefront shows it (``is_visible``)."""
    return (
        CollectionItem.objects.filter(collection_id=collection_id)
        .select_related("product")
        .annotate(is_visible=_item_is_visible())
        .order_by("position", "created_at")
    )


def get_collection_item(collection_id: uuid.UUID, item_id: uuid.UUID) -> CollectionItem | None:
    return CollectionItem.objects.filter(collection_id=collection_id, pk=item_id).first()


def get_collection_item_annotated(item_id: uuid.UUID) -> CollectionItem | None:
    return (
        CollectionItem.objects.select_related("product")
        .annotate(is_visible=_item_is_visible())
        .filter(pk=item_id)
        .first()
    )


def collection_items_for_update(collection_id: uuid.UUID) -> list[CollectionItem]:
    """A collection's items, for a reorder (the caller holds the collection lock)."""
    return list(CollectionItem.objects.filter(collection_id=collection_id))


def collection_item_count(collection_id: uuid.UUID) -> int:
    return CollectionItem.objects.filter(collection_id=collection_id).count()


def collection_has_product(collection_id: uuid.UUID, product_id: Any) -> bool:
    return CollectionItem.objects.filter(collection_id=collection_id, product_id=product_id).exists()


def next_item_position(collection_id: uuid.UUID) -> int:
    last = (
        CollectionItem.objects.filter(collection_id=collection_id)
        .order_by("-position")
        .values_list("position", flat=True)
        .first()
    )
    return 0 if last is None else last + 1


def get_product_for_collection(product_id: Any) -> Any:
    """Any product, whatever its status (inventory's ``get_product_by_id``):
    staff may stage a draft in a collection; the public page leaves it out
    until it is published."""
    return get_product_by_id(product_id)


def list_live_collections() -> QuerySet[Collection]:
    """The storefront's collection cards: live collections with at least one
    product the storefront shows, by position, each with that count."""
    return (
        Collection.objects.filter(live_collection_q())
        .annotate(product_count=_visible_item_count())
        .filter(product_count__gt=0)
        .order_by("position", "card_title", "slug")
    )


def get_live_collection(slug: str) -> Collection | None:
    """A live collection by slug, with its visible product count (a live
    collection with none still reads: its grid is simply empty)."""
    return (
        Collection.objects.filter(live_collection_q(), slug=slug).annotate(product_count=_visible_item_count()).first()
    )


def get_collection_for_media(pk: uuid.UUID) -> Collection | None:
    """The collection annotated ``is_live`` (``live_collection_q`` now), so its
    image stream reads the row and its gate in one query instead of two."""
    return (
        Collection.objects.annotate(is_live=ExpressionWrapper(live_collection_q(), output_field=BooleanField()))
        .filter(pk=pk)
        .first()
    )


def live_collection_product_ids(slug: str) -> list[Any] | None:
    """The collection provider inventory's listing calls (``?collection=``):
    the live collection's product ids in curated order, or None when no live
    collection has ``slug``. Registered in ``ContentConfig.ready``."""
    collection_id = Collection.objects.filter(live_collection_q(), slug=slug).values_list("id", flat=True).first()
    if collection_id is None:
        return None
    return list(
        CollectionItem.objects.filter(collection_id=collection_id)
        .order_by("position", "created_at")
        .values_list("product_id", flat=True)
    )


# ---------------------------------------------------------------------------
# FAQ
# ---------------------------------------------------------------------------


def list_faq_admin(*, query: str = "") -> QuerySet[FaqItem]:
    """Every FAQ item, in display order; ``query`` matches question or topic."""
    items = FaqItem.objects.all()
    if query:
        items = items.filter(Q(question__icontains=query) | Q(topic__icontains=query))
    return items.order_by("position", "created_at")


def get_faq_item(pk: uuid.UUID) -> FaqItem | None:
    return FaqItem.objects.filter(pk=pk).first()


def lock_faq_item(pk: uuid.UUID) -> FaqItem | None:
    return FaqItem.objects.select_for_update().filter(pk=pk).first()


def faq_item_count() -> int:
    return FaqItem.objects.count()


def next_faq_position() -> int:
    last = FaqItem.objects.order_by("-position").values_list("position", flat=True).first()
    return 0 if last is None else last + 1


def list_published_faq() -> QuerySet[FaqItem]:
    """The storefront FAQ: published items in display order."""
    return FaqItem.objects.filter(is_published=True).order_by("position", "created_at")


# ---------------------------------------------------------------------------
# Blog
# ---------------------------------------------------------------------------


def list_blog_posts_admin(*, query: str = "") -> QuerySet[BlogPost]:
    """Every post, newest first (drafts, never published, first by creation),
    body deferred; ``query`` matches title or slug."""
    posts = BlogPost.objects.defer("body")
    if query:
        posts = posts.filter(Q(title__icontains=query) | Q(slug__icontains=query))
    return posts.order_by(F("published_at").desc(nulls_first=True), "-created_at")


def get_blog_post_admin(pk: uuid.UUID) -> BlogPost | None:
    return BlogPost.objects.filter(pk=pk).first()


def lock_blog_post(pk: uuid.UUID) -> BlogPost | None:
    return BlogPost.objects.select_for_update().filter(pk=pk).first()


def blog_slug_taken(slug: str, *, exclude: uuid.UUID | None = None) -> bool:
    posts = BlogPost.objects.filter(slug=slug)
    if exclude is not None:
        posts = posts.exclude(pk=exclude)
    return posts.exists()


def list_published_blog_posts() -> QuerySet[BlogPost]:
    """The storefront blog list: published posts, newest first, body deferred."""
    return BlogPost.objects.filter(is_published=True).defer("body").order_by("-published_at", "-created_at")


def get_published_blog_post(slug: str) -> BlogPost | None:
    return BlogPost.objects.filter(is_published=True, slug=slug).first()


# ---------------------------------------------------------------------------
# Home hero
# ---------------------------------------------------------------------------


def _hero_is_visible() -> ExpressionWrapper:
    return ExpressionWrapper(publicly_visible_q("product__"), output_field=BooleanField())


def list_hero_slides_admin() -> QuerySet[HeroSlide]:
    """Every slide in display order, with its product and whether the storefront
    shows that product (``is_visible``)."""
    return (
        HeroSlide.objects.select_related("product")
        .annotate(is_visible=_hero_is_visible())
        .order_by("position", "created_at")
    )


def get_hero_slide_admin(pk: uuid.UUID) -> HeroSlide | None:
    return list_hero_slides_admin().filter(pk=pk).first()


def lock_hero_slide(pk: uuid.UUID) -> HeroSlide | None:
    return HeroSlide.objects.select_for_update().filter(pk=pk).first()


def hero_slide_count() -> int:
    return HeroSlide.objects.count()


def next_hero_position() -> int:
    last = HeroSlide.objects.order_by("-position").values_list("position", flat=True).first()
    return 0 if last is None else last + 1


def list_live_hero_slides() -> list[HeroSlide]:
    """The storefront hero: live slides (published, inside their window) whose
    product the storefront shows, in display order. "Live" is the collection
    rule (``live_collection_q``: published, from inclusive, until exclusive)."""
    return list(
        HeroSlide.objects.filter(live_collection_q(), publicly_visible_q("product__")).order_by(
            "position", "created_at"
        )
    )


# ---------------------------------------------------------------------------
# Home Browse sections
# ---------------------------------------------------------------------------


def list_home_sections_admin() -> QuerySet[HomeCategorySection]:
    """Every section in display order, with its category and whether the
    storefront shows that category (``is_visible``: active, under an active
    department)."""
    return (
        HomeCategorySection.objects.select_related("category")
        .annotate(is_visible=ExpressionWrapper(public_category_q("category__"), output_field=BooleanField()))
        .order_by("position", "created_at")
    )


def get_home_section_admin(pk: uuid.UUID) -> HomeCategorySection | None:
    return list_home_sections_admin().filter(pk=pk).first()


def lock_home_section(pk: uuid.UUID) -> HomeCategorySection | None:
    return HomeCategorySection.objects.select_for_update().filter(pk=pk).first()


def home_section_count() -> int:
    return HomeCategorySection.objects.count()


def next_home_section_position() -> int:
    last = HomeCategorySection.objects.order_by("-position").values_list("position", flat=True).first()
    return 0 if last is None else last + 1


def home_section_category_taken(category_id: Any, *, exclude: uuid.UUID | None = None) -> bool:
    sections = HomeCategorySection.objects.filter(category_id=category_id)
    if exclude is not None:
        sections = sections.exclude(pk=exclude)
    return sections.exists()


def get_category_for_home_section(category_id: Any) -> Any:
    """Any category, active or not (inventory's ``get_category_by_id``): staff
    may pin a hidden category; the public read leaves it out until it shows."""
    return get_category_by_id(category_id)


def list_published_home_sections() -> list[HomeCategorySection]:
    """The storefront's Browse sections: published, on a category the
    storefront shows, in display order (one query)."""
    return list(
        HomeCategorySection.objects.filter(public_category_q("category__"), is_published=True)
        .select_related("category")
        .order_by("position", "created_at")
    )


def home_section_product_ids(section: HomeCategorySection, *, limit: int) -> list[uuid.UUID]:
    """A section's product ids, ranked by inventory (featured, popular, newest)."""
    return top_public_product_ids(section.category, limit=limit)
