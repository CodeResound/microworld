"""Business logic for the content app (§6). Views pass validated data only."""

from __future__ import annotations

from typing import Any

from audit.services import record_event
from core.constants import ErrorCode as CoreErrorCode
from core.nepal.text import normalize_unicode
from django.db import IntegrityError, transaction
from django.utils import timezone
from inventory.services import public_category_summary, published_product_cards
from rest_framework import status

from content import selectors
from content.constants import (
    COLLECTION_IMAGE_FIELDS,
    COLLECTION_ITEMS_MAX,
    FAQ_ITEMS_MAX,
    HERO_SLIDES_MAX,
    HOME_SECTION_PRODUCTS,
    HOME_SECTIONS_MAX,
    ErrorCode,
)
from content.exceptions import ContentError
from content.models import BlogPost, Collection, CollectionItem, FaqItem, HeroSlide, HomeCategorySection, Page
from content.validators import body_safety_problems, youtube_video_id

_PAGE_FIELDS = ("slug", "title", "body", "seo_title", "seo_description", "is_published")
_TEXT_FIELDS = ("title", "body", "seo_title", "seo_description")
# Fields whose change restates the page to shoppers ("Last updated").
_CONTENT_FIELDS = ("title", "body")


_ENTITY_TYPES: dict[type, str] = {
    Page: "page",
    Collection: "collection",
    FaqItem: "faq_item",
    BlogPost: "blog_post",
    HeroSlide: "hero_slide",
    HomeCategorySection: "home_section",
}


def _audit(
    actor: Any,
    action: str,
    record: Page | Collection | FaqItem | BlogPost | HeroSlide | HomeCategorySection,
    summary: str,
) -> None:
    record_event(
        app_label="content",
        action=action,
        entity_type=_ENTITY_TYPES[type(record)],
        entity_id=str(record.id),
        actor_type="admin",
        actor_id=getattr(actor, "id", None),
        actor_label=getattr(actor, "username", ""),
        summary=summary,
    )


def _slug_taken() -> ContentError:
    return ContentError(
        "Another page already uses this slug.",
        code=ErrorCode.PAGE_SLUG_TAKEN,
        details={"slug": ["Already in use."]},
        http_status=status.HTTP_409_CONFLICT,
    )


def _clean(field: str, value: Any) -> Any:
    """Normalize user text (§39.2) here as well as in the serializer, so a
    direct service caller cannot bypass it."""
    if field in _TEXT_FIELDS and isinstance(value, str):
        value = normalize_unicode(value).strip()
    if field == "slug" and isinstance(value, str):
        value = value.strip().lower()
    return value


def _check_body(body: str) -> None:
    problems = body_safety_problems(body)
    if problems:
        raise ContentError(
            "The page body contains HTML or an unsafe link.",
            code=ErrorCode.PAGE_BODY_UNSAFE,
            details={"body": problems},
        )


def _save(page: Page, fields: list[str] | None) -> Page:
    """Save, turning a lost race on the unique slug into the documented refusal."""
    try:
        with transaction.atomic():
            page.save(update_fields=fields)
    except IntegrityError as exc:
        raise _slug_taken() from exc
    return page


@transaction.atomic
def create_page(*, actor: Any, **data: Any) -> Page:
    values = {field: _clean(field, data[field]) for field in _PAGE_FIELDS if field in data}
    _check_body(values.get("body", ""))
    if selectors.page_slug_taken(values["slug"]):
        raise _slug_taken()
    page = Page(last_updated_at=timezone.now(), **values)
    _save(page, None)
    _audit(actor, "page_created", page, f"Created page {page.slug}.")
    return page


@transaction.atomic
def update_page(*, actor: Any, page: Page, **data: Any) -> Page:
    """Apply a partial update on the locked row. ``last_updated_at`` moves only
    when the title or body changes."""
    locked = selectors.lock_page(page.pk)
    if locked is None:
        raise ContentError("Page not found.", code=CoreErrorCode.NOT_FOUND, http_status=status.HTTP_404_NOT_FOUND)
    page = locked
    changed: list[str] = []
    for field in _PAGE_FIELDS:
        if field not in data:
            continue
        value = _clean(field, data[field])
        if field == "body":
            _check_body(value)
        if field == "slug" and value != page.slug and selectors.page_slug_taken(value, exclude=page.pk):
            raise _slug_taken()
        if getattr(page, field) != value:
            setattr(page, field, value)
            changed.append(field)
    if not changed:
        return page
    if any(field in _CONTENT_FIELDS for field in changed):
        page.last_updated_at = timezone.now()
        changed.append("last_updated_at")
    _save(page, [*changed, "updated_at"])
    _audit(actor, "page_updated", page, f"Updated page {page.slug}: {', '.join(sorted(changed))}.")
    return page


@transaction.atomic
def delete_page(*, actor: Any, page: Page) -> None:
    locked = selectors.lock_page(page.pk)
    if locked is None:
        return
    _audit(actor, "page_deleted", locked, f"Deleted page {locked.slug}.")
    locked.delete()


# ---------------------------------------------------------------------------
# Collections
# ---------------------------------------------------------------------------

_COLLECTION_FIELDS = (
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
)
_COLLECTION_TEXT_FIELDS = ("label", "card_title", "page_title", "tagline", "description")


def _not_found(what: str) -> ContentError:
    return ContentError(f"{what} not found.", code=CoreErrorCode.NOT_FOUND, http_status=status.HTTP_404_NOT_FOUND)


def _collection_slug_taken() -> ContentError:
    return ContentError(
        "Another collection already uses this slug.",
        code=ErrorCode.COLLECTION_SLUG_TAKEN,
        details={"slug": ["Already in use."]},
        http_status=status.HTTP_409_CONFLICT,
    )


def _clean_collection(field: str, value: Any) -> Any:
    if field in _COLLECTION_TEXT_FIELDS and isinstance(value, str):
        value = normalize_unicode(value).strip()
    if field == "slug" and isinstance(value, str):
        value = value.strip().lower()
    if field in ("text_color", "action_color") and isinstance(value, str):
        value = value.strip().upper()
    return value


def _check_window(shows_from: Any, shows_until: Any) -> None:
    if shows_from is not None and shows_until is not None and shows_until <= shows_from:
        raise ContentError(
            "The collection must end after it starts.",
            code=ErrorCode.COLLECTION_WINDOW_INVALID,
            details={"shows_until": ["Must be later than shows_from."]},
        )


def _save_collection(collection: Collection, fields: list[str] | None) -> Collection:
    try:
        with transaction.atomic():
            collection.save(update_fields=fields)
    except IntegrityError as exc:
        raise _collection_slug_taken() from exc
    return collection


def _purge_after_commit(stored: Any) -> None:
    """Delete a replaced or cleared image file once the transaction commits, so
    a rolled-back write never points at a deleted file."""
    if stored:
        name, storage = stored.name, stored.storage
        transaction.on_commit(lambda: storage.delete(name))


@transaction.atomic
def create_collection(*, actor: Any, **data: Any) -> Collection:
    values = {field: _clean_collection(field, data[field]) for field in _COLLECTION_FIELDS if field in data}
    _check_window(values.get("shows_from"), values.get("shows_until"))
    if selectors.collection_slug_taken(values["slug"]):
        raise _collection_slug_taken()
    collection = Collection(**values)
    _save_collection(collection, None)
    _audit(actor, "collection_created", collection, f"Created collection {collection.slug}.")
    return collection


@transaction.atomic
def update_collection(*, actor: Any, collection: Collection, **data: Any) -> Collection:
    """Partial update on the locked row, saving only changed fields. An image
    sent as ``null`` is cleared; a replaced or cleared file is purged after
    commit."""
    locked = selectors.lock_collection(collection.pk)
    if locked is None:
        raise _not_found("Collection")
    collection = locked
    changed: list[str] = []
    purge: list[Any] = []
    for field in _COLLECTION_FIELDS:
        if field not in data:
            continue
        value = _clean_collection(field, data[field])
        if field in COLLECTION_IMAGE_FIELDS:
            current = getattr(collection, field)
            if value is None and not current:
                continue
            if current:
                purge.append((current.name, current.storage))
            setattr(collection, field, value)
            changed.append(field)
            continue
        if (
            field == "slug"
            and value != collection.slug
            and selectors.collection_slug_taken(value, exclude=collection.pk)
        ):
            raise _collection_slug_taken()
        if getattr(collection, field) != value:
            setattr(collection, field, value)
            changed.append(field)
    _check_window(collection.shows_from, collection.shows_until)
    if not changed:
        return collection
    _save_collection(collection, [*changed, "updated_at"])
    for name, storage in purge:
        transaction.on_commit(lambda name=name, storage=storage: storage.delete(name))
    _audit(
        actor, "collection_updated", collection, f"Updated collection {collection.slug}: {', '.join(sorted(changed))}."
    )
    return collection


@transaction.atomic
def delete_collection(*, actor: Any, collection: Collection) -> None:
    """Delete a collection, its items and its image files (after commit)."""
    locked = selectors.lock_collection(collection.pk)
    if locked is None:
        return
    for field in COLLECTION_IMAGE_FIELDS:
        _purge_after_commit(getattr(locked, field))
    _audit(actor, "collection_deleted", locked, f"Deleted collection {locked.slug}.")
    locked.delete()


@transaction.atomic
def add_collection_item(*, actor: Any, collection: Collection, product_id: Any) -> CollectionItem:
    """Append a product to the end of the collection. The collection row is
    locked first, so two concurrent adds get distinct positions and the cap
    holds."""
    locked = selectors.lock_collection(collection.pk)
    if locked is None:
        raise _not_found("Collection")
    product = selectors.get_product_for_collection(product_id)
    if product is None:
        raise ContentError(
            "No such product.",
            code=ErrorCode.COLLECTION_ITEM_PRODUCT_INVALID,
            details={"product": ["Unknown product."]},
        )
    if selectors.collection_has_product(locked.pk, product.pk):
        raise ContentError(
            "This product is already in the collection.",
            code=ErrorCode.COLLECTION_ITEM_DUPLICATE,
            details={"product": ["Already in this collection."]},
            http_status=status.HTTP_409_CONFLICT,
        )
    if selectors.collection_item_count(locked.pk) >= COLLECTION_ITEMS_MAX:
        raise ContentError(
            f"A collection holds at most {COLLECTION_ITEMS_MAX} products.",
            code=ErrorCode.COLLECTION_ITEMS_FULL,
            details={"product": [f"At most {COLLECTION_ITEMS_MAX} products."]},
        )
    item = CollectionItem.objects.create(
        collection=locked, product=product, position=selectors.next_item_position(locked.pk)
    )
    _audit(actor, "collection_item_added", locked, f"Added product {product.slug} to collection {locked.slug}.")
    return item


@transaction.atomic
def remove_collection_item(*, actor: Any, collection: Collection, item_id: Any) -> None:
    locked = selectors.lock_collection(collection.pk)
    if locked is None:
        raise _not_found("Collection")
    item = selectors.get_collection_item(locked.pk, item_id)
    if item is None:
        raise _not_found("Item")
    product_id = item.product_id
    item.delete()
    _audit(actor, "collection_item_removed", locked, f"Removed product {product_id} from collection {locked.slug}.")


@transaction.atomic
def reorder_collection_items(*, actor: Any, collection: Collection, item_ids: list[Any]) -> None:
    """Set the item order: ``item_ids`` must be exactly the collection's items,
    each once. Positions become 0, 1, 2, … in that order."""
    locked = selectors.lock_collection(collection.pk)
    if locked is None:
        raise _not_found("Collection")
    items = {str(item.pk): item for item in selectors.collection_items_for_update(locked.pk)}
    sent = [str(pk) for pk in item_ids]
    if len(sent) != len(set(sent)) or set(sent) != set(items):
        raise ContentError(
            "Send every item of this collection exactly once.",
            code=ErrorCode.COLLECTION_ORDER_INVALID,
            details={"items": ["Must list every item of this collection exactly once."]},
        )
    to_update = []
    for position, pk in enumerate(sent):
        item = items[pk]
        if item.position != position:
            item.position = position
            to_update.append(item)
    if not to_update:
        return
    CollectionItem.objects.bulk_update(to_update, ["position"])
    _audit(actor, "collection_items_reordered", locked, f"Reordered collection {locked.slug}.")


# ---------------------------------------------------------------------------
# FAQ
# ---------------------------------------------------------------------------

_FAQ_FIELDS = ("question", "answer", "topic", "position", "is_published")
_FAQ_TEXT_FIELDS = ("question", "answer", "topic")


def _clean_faq(field: str, value: Any) -> Any:
    if field in _FAQ_TEXT_FIELDS and isinstance(value, str):
        value = normalize_unicode(value).strip()
    return value


def _check_answer(answer: str) -> None:
    problems = body_safety_problems(answer)
    if problems:
        raise ContentError(
            "The answer contains HTML or an unsafe link.",
            code=ErrorCode.FAQ_ANSWER_UNSAFE,
            details={"answer": problems},
        )


@transaction.atomic
def create_faq_item(*, actor: Any, **data: Any) -> FaqItem:
    """Add an FAQ item; without a ``position`` it goes last. Refused past
    ``FAQ_ITEMS_MAX`` items (the storefront reads them all in one call)."""
    values = {field: _clean_faq(field, data[field]) for field in _FAQ_FIELDS if field in data}
    _check_answer(values.get("answer", ""))
    if selectors.faq_item_count() >= FAQ_ITEMS_MAX:
        raise ContentError(
            f"The FAQ holds at most {FAQ_ITEMS_MAX} items.",
            code=ErrorCode.FAQ_FULL,
            details={"question": [f"At most {FAQ_ITEMS_MAX} items."]},
        )
    if values.get("position") is None:
        values["position"] = selectors.next_faq_position()
    item = FaqItem.objects.create(**values)
    _audit(actor, "faq_item_created", item, f"Created FAQ item {item.id}.")
    return item


@transaction.atomic
def update_faq_item(*, actor: Any, item: FaqItem, **data: Any) -> FaqItem:
    locked = selectors.lock_faq_item(item.pk)
    if locked is None:
        raise _not_found("FAQ item")
    item = locked
    changed: list[str] = []
    for field in _FAQ_FIELDS:
        if field not in data:
            continue
        value = _clean_faq(field, data[field])
        if field == "answer":
            _check_answer(value)
        if getattr(item, field) != value:
            setattr(item, field, value)
            changed.append(field)
    if not changed:
        return item
    item.save(update_fields=[*changed, "updated_at"])
    _audit(actor, "faq_item_updated", item, f"Updated FAQ item {item.id}: {', '.join(sorted(changed))}.")
    return item


@transaction.atomic
def delete_faq_item(*, actor: Any, item: FaqItem) -> None:
    locked = selectors.lock_faq_item(item.pk)
    if locked is None:
        return
    _audit(actor, "faq_item_deleted", locked, f"Deleted FAQ item {locked.id}.")
    locked.delete()


# ---------------------------------------------------------------------------
# Blog
# ---------------------------------------------------------------------------

_BLOG_FIELDS = (
    "slug",
    "title",
    "excerpt",
    "body",
    "cover_image",
    "author_name",
    "seo_title",
    "seo_description",
    "is_published",
)
_BLOG_TEXT_FIELDS = ("title", "excerpt", "body", "author_name", "seo_title", "seo_description")


def _blog_slug_taken() -> ContentError:
    return ContentError(
        "Another post already uses this slug.",
        code=ErrorCode.BLOG_SLUG_TAKEN,
        details={"slug": ["Already in use."]},
        http_status=status.HTTP_409_CONFLICT,
    )


def _clean_blog(field: str, value: Any) -> Any:
    if field in _BLOG_TEXT_FIELDS and isinstance(value, str):
        value = normalize_unicode(value).strip()
    if field == "slug" and isinstance(value, str):
        value = value.strip().lower()
    return value


def _check_blog_body(body: str) -> None:
    problems = body_safety_problems(body)
    if problems:
        raise ContentError(
            "The post body contains HTML or an unsafe link.",
            code=ErrorCode.BLOG_BODY_UNSAFE,
            details={"body": problems},
        )


def _save_blog_post(post: BlogPost, fields: list[str] | None) -> BlogPost:
    try:
        with transaction.atomic():
            post.save(update_fields=fields)
    except IntegrityError as exc:
        raise _blog_slug_taken() from exc
    return post


@transaction.atomic
def create_blog_post(*, actor: Any, **data: Any) -> BlogPost:
    values = {field: _clean_blog(field, data[field]) for field in _BLOG_FIELDS if field in data}
    _check_blog_body(values.get("body", ""))
    if selectors.blog_slug_taken(values["slug"]):
        raise _blog_slug_taken()
    post = BlogPost(**values)
    if post.is_published:
        post.published_at = timezone.now()
    _save_blog_post(post, None)
    _audit(actor, "blog_post_created", post, f"Created blog post {post.slug}.")
    return post


@transaction.atomic
def update_blog_post(*, actor: Any, post: BlogPost, **data: Any) -> BlogPost:
    """Partial update on the locked row. The first publish sets
    ``published_at``; later unpublishing and republishing keep it. A cover
    sent as ``null`` is cleared; a replaced or cleared file is purged after
    commit."""
    locked = selectors.lock_blog_post(post.pk)
    if locked is None:
        raise _not_found("Post")
    post = locked
    changed: list[str] = []
    purge: list[Any] = []
    for field in _BLOG_FIELDS:
        if field not in data:
            continue
        value = _clean_blog(field, data[field])
        if field == "cover_image":
            current = post.cover_image
            if value is None and not current:
                continue
            if current:
                purge.append((current.name, current.storage))
            post.cover_image = value
            changed.append(field)
            continue
        if field == "body":
            _check_blog_body(value)
        if field == "slug" and value != post.slug and selectors.blog_slug_taken(value, exclude=post.pk):
            raise _blog_slug_taken()
        if getattr(post, field) != value:
            setattr(post, field, value)
            changed.append(field)
    if post.is_published and post.published_at is None:
        post.published_at = timezone.now()
        changed.append("published_at")
    if not changed:
        return post
    _save_blog_post(post, [*changed, "updated_at"])
    for name, storage in purge:
        transaction.on_commit(lambda name=name, storage=storage: storage.delete(name))
    _audit(actor, "blog_post_updated", post, f"Updated blog post {post.slug}: {', '.join(sorted(changed))}.")
    return post


@transaction.atomic
def delete_blog_post(*, actor: Any, post: BlogPost) -> None:
    """Delete a post and its cover image file (after commit)."""
    locked = selectors.lock_blog_post(post.pk)
    if locked is None:
        return
    _purge_after_commit(locked.cover_image)
    _audit(actor, "blog_post_deleted", locked, f"Deleted blog post {locked.slug}.")
    locked.delete()


# ---------------------------------------------------------------------------
# Home hero
# ---------------------------------------------------------------------------

_HERO_FIELDS = ("youtube_url", "quote", "display_price", "is_published", "shows_from", "shows_until", "position")


def _clean_hero(field: str, value: Any) -> Any:
    if field in ("quote", "youtube_url") and isinstance(value, str):
        value = normalize_unicode(value).strip()
    return value


def _check_hero_window(shows_from: Any, shows_until: Any) -> None:
    if shows_from is not None and shows_until is not None and shows_until <= shows_from:
        raise ContentError(
            "The slide must end after it starts.",
            code=ErrorCode.HERO_WINDOW_INVALID,
            details={"shows_until": ["Must be later than shows_from."]},
        )


def _hero_product(product_id: Any) -> Any:
    product = selectors.get_product_for_collection(product_id)
    if product is None:
        raise ContentError(
            "No such product.",
            code=ErrorCode.HERO_PRODUCT_INVALID,
            details={"product": ["Unknown product."]},
        )
    return product


@transaction.atomic
def create_hero_slide(*, actor: Any, product_id: Any, **data: Any) -> HeroSlide:
    """Add a slide; without a ``position`` it goes last. The product may be any
    status: a slide whose product the storefront does not show is left out of
    the public hero until it is. Refused past ``HERO_SLIDES_MAX`` slides."""
    values = {field: _clean_hero(field, data[field]) for field in _HERO_FIELDS if field in data}
    _check_hero_window(values.get("shows_from"), values.get("shows_until"))
    product = _hero_product(product_id)
    if selectors.hero_slide_count() >= HERO_SLIDES_MAX:
        raise ContentError(
            f"The hero holds at most {HERO_SLIDES_MAX} slides.",
            code=ErrorCode.HERO_FULL,
            details={"product": [f"At most {HERO_SLIDES_MAX} slides."]},
        )
    if values.get("position") is None:
        values["position"] = selectors.next_hero_position()
    slide = HeroSlide.objects.create(product=product, **values)
    _audit(actor, "hero_slide_created", slide, f"Created hero slide {slide.id} for product {product.slug}.")
    return slide


@transaction.atomic
def update_hero_slide(*, actor: Any, slide: HeroSlide, product_id: Any = None, **data: Any) -> HeroSlide:
    locked = selectors.lock_hero_slide(slide.pk)
    if locked is None:
        raise _not_found("Hero slide")
    slide = locked
    changed: list[str] = []
    if product_id is not None:
        product = _hero_product(product_id)
        if slide.product_id != product.pk:
            slide.product = product
            changed.append("product")
    for field in _HERO_FIELDS:
        if field not in data:
            continue
        value = _clean_hero(field, data[field])
        if getattr(slide, field) != value:
            setattr(slide, field, value)
            changed.append(field)
    _check_hero_window(slide.shows_from, slide.shows_until)
    if not changed:
        return slide
    slide.save(update_fields=[*changed, "updated_at"])
    _audit(actor, "hero_slide_updated", slide, f"Updated hero slide {slide.id}: {', '.join(sorted(changed))}.")
    return slide


@transaction.atomic
def delete_hero_slide(*, actor: Any, slide: HeroSlide) -> None:
    locked = selectors.lock_hero_slide(slide.pk)
    if locked is None:
        return
    _audit(actor, "hero_slide_deleted", locked, f"Deleted hero slide {locked.id}.")
    locked.delete()


def public_hero_slides() -> list[dict[str, Any]]:
    """The storefront hero: each live slide with its product's card, in display
    order. Cards come from inventory's ``published_product_cards`` (one
    prefetched read; §4: never its serializers); a slide whose card is missing
    (its product stopped showing since the slide query) is left out."""
    slides = selectors.list_live_hero_slides()
    cards = {card["id"]: card for card in published_product_cards([slide.product_id for slide in slides])}
    payload: list[dict[str, Any]] = []
    for slide in slides:
        card = cards.get(str(slide.product_id))
        if card is None:
            continue
        payload.append(
            {
                "id": str(slide.id),
                "youtube_url": slide.youtube_url,
                "youtube_video_id": youtube_video_id(slide.youtube_url),
                "quote": slide.quote,
                "display_price": None if slide.display_price is None else f"{slide.display_price:.2f}",
                "product": card,
            }
        )
    return payload


# ---------------------------------------------------------------------------
# Home Browse sections
# ---------------------------------------------------------------------------

_HOME_SECTION_FIELDS = ("heading", "position", "is_published")


def _clean_home_section(field: str, value: Any) -> Any:
    if field == "heading" and isinstance(value, str):
        value = normalize_unicode(value).strip()
    return value


def _home_section_category(category_id: Any, *, exclude: Any = None) -> Any:
    category = selectors.get_category_for_home_section(category_id)
    if category is None:
        raise ContentError(
            "No such category.",
            code=ErrorCode.HOME_SECTION_CATEGORY_INVALID,
            details={"category": ["Unknown category."]},
        )
    if selectors.home_section_category_taken(category.pk, exclude=exclude):
        raise _home_section_category_taken()
    return category


def _home_section_category_taken() -> ContentError:
    return ContentError(
        "This category is already pinned to the home page.",
        code=ErrorCode.HOME_SECTION_CATEGORY_TAKEN,
        details={"category": ["Already pinned."]},
        http_status=status.HTTP_409_CONFLICT,
    )


def _save_home_section(section: HomeCategorySection, fields: list[str] | None) -> HomeCategorySection:
    """Save, turning a lost race on the one-section-per-category constraint
    into the same 409 as the pre-check."""
    try:
        with transaction.atomic():
            section.save(update_fields=fields)
    except IntegrityError as exc:
        raise _home_section_category_taken() from exc
    return section


@transaction.atomic
def create_home_section(*, actor: Any, category_id: Any, **data: Any) -> HomeCategorySection:
    """Pin a category to the home Browse section; without a ``position`` it
    goes last. The category may be hidden: its section stays off the storefront
    until the category shows. Refused past ``HOME_SECTIONS_MAX`` sections."""
    values = {field: _clean_home_section(field, data[field]) for field in _HOME_SECTION_FIELDS if field in data}
    category = _home_section_category(category_id)
    if selectors.home_section_count() >= HOME_SECTIONS_MAX:
        raise ContentError(
            f"The home page holds at most {HOME_SECTIONS_MAX} Browse sections.",
            code=ErrorCode.HOME_SECTIONS_FULL,
            details={"category": [f"At most {HOME_SECTIONS_MAX} sections."]},
        )
    if values.get("position") is None:
        values["position"] = selectors.next_home_section_position()
    section = _save_home_section(HomeCategorySection(category=category, **values), None)
    _audit(actor, "home_section_created", section, f"Pinned category {category.slug} to the home page.")
    return section


@transaction.atomic
def update_home_section(
    *, actor: Any, section: HomeCategorySection, category_id: Any = None, **data: Any
) -> HomeCategorySection:
    locked = selectors.lock_home_section(section.pk)
    if locked is None:
        raise _not_found("Home section")
    section = locked
    changed: list[str] = []
    if category_id is not None and str(category_id) != str(section.category_id):
        section.category = _home_section_category(category_id, exclude=section.pk)
        changed.append("category")
    for field in _HOME_SECTION_FIELDS:
        if field not in data:
            continue
        value = _clean_home_section(field, data[field])
        if getattr(section, field) != value:
            setattr(section, field, value)
            changed.append(field)
    if not changed:
        return section
    _save_home_section(section, [*changed, "updated_at"])
    _audit(actor, "home_section_updated", section, f"Updated home section {section.id}: {', '.join(sorted(changed))}.")
    return section


@transaction.atomic
def delete_home_section(*, actor: Any, section: HomeCategorySection) -> None:
    locked = selectors.lock_home_section(section.pk)
    if locked is None:
        return
    _audit(actor, "home_section_deleted", locked, f"Unpinned home section {locked.id}.")
    locked.delete()


def public_home_sections() -> list[dict[str, Any]]:
    """The storefront's Browse sections in display order: each published
    section on a visible category, with the category's header and up to
    ``HOME_SECTION_PRODUCTS`` ProductCards (featured, then popular, then
    newest; subcategories included). A section with no listed product is left
    out. Query cost: one for the sections, one ranking query per section
    (``HOME_SECTIONS_MAX`` bounds them), and one card read for every product at
    once (inventory's ``published_product_cards``; §4: never its serializers)."""
    sections = selectors.list_published_home_sections()
    ranked = [
        (section, selectors.home_section_product_ids(section, limit=HOME_SECTION_PRODUCTS)) for section in sections
    ]
    unique_ids = list(dict.fromkeys(pk for _, ids in ranked for pk in ids))
    cards = {card["id"]: card for card in published_product_cards(unique_ids)} if unique_ids else {}
    payload: list[dict[str, Any]] = []
    for section, ids in ranked:
        products = [cards[str(pk)] for pk in ids if str(pk) in cards]
        if not products:
            continue
        category = public_category_summary(section.category)
        payload.append(
            {
                "id": str(section.id),
                "heading": section.heading or category["name"],
                "category": category,
                "products": products,
            }
        )
    return payload
