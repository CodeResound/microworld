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
from content.constants import ErrorCode
from content.exceptions import ContentError
from content.models import Page
from content.validators import body_safety_problems

_PAGE_FIELDS = ("slug", "title", "body", "seo_title", "seo_description", "is_published")
_TEXT_FIELDS = ("title", "body", "seo_title", "seo_description")
# Fields whose change restates the page to shoppers ("Last updated").
_CONTENT_FIELDS = ("title", "body")


def _audit(actor: Any, action: str, page: Page, summary: str) -> None:
    record_event(
        app_label="content",
        action=action,
        entity_type="page",
        entity_id=str(page.id),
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
