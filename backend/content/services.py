"""Business logic for the content app (§6). Views pass validated data only."""

from __future__ import annotations

from typing import Any

from audit.services import record_event
from core.constants import ErrorCode as CoreErrorCode
from core.nepal.text import normalize_unicode
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status

from content import selectors
from content.constants import COLLECTION_IMAGE_FIELDS, COLLECTION_ITEMS_MAX, ErrorCode
from content.exceptions import ContentError
from content.models import Collection, CollectionItem, Page
from content.validators import body_safety_problems

_PAGE_FIELDS = ("slug", "title", "body", "seo_title", "seo_description", "is_published")
_TEXT_FIELDS = ("title", "body", "seo_title", "seo_description")
# Fields whose change restates the page to shoppers ("Last updated").
_CONTENT_FIELDS = ("title", "body")


def _audit(actor: Any, action: str, record: Page | Collection, summary: str) -> None:
    record_event(
        app_label="content",
        action=action,
        entity_type="page" if isinstance(record, Page) else "collection",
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
