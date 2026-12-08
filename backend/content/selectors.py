"""Read queries for the content app (§6: all database reads live here)."""

from __future__ import annotations

import uuid

from django.db.models import Q, QuerySet

from content.models import Page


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
