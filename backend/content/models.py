"""Data models for the content app.

See ``content/docs/DATA_CONTRACT.md``. A Page is a standing storefront page
(return policy, warranty, terms) whose body is Markdown without HTML
(``concepts/content.txt``).
"""

from __future__ import annotations

from core.models import BaseModel
from django.db import models

from content.constants import (
    PAGE_SEO_DESCRIPTION_MAX_LENGTH,
    PAGE_SEO_TITLE_MAX_LENGTH,
    PAGE_SLUG_MAX_LENGTH,
    PAGE_TITLE_MAX_LENGTH,
)
from content.validators import validate_page_slug


class Page(BaseModel):
    """A policy or help page, public at its slug while published."""

    slug = models.SlugField(max_length=PAGE_SLUG_MAX_LENGTH, unique=True, validators=[validate_page_slug])
    title = models.CharField(max_length=PAGE_TITLE_MAX_LENGTH)
    body = models.TextField()
    seo_title = models.CharField(max_length=PAGE_SEO_TITLE_MAX_LENGTH, blank=True)
    seo_description = models.CharField(max_length=PAGE_SEO_DESCRIPTION_MAX_LENGTH, blank=True)
    is_published = models.BooleanField(default=False)
    # The "Last updated" a shopper sees: moved only when the title or body
    # changes, so publishing or an SEO edit does not restate a policy's date.
    last_updated_at = models.DateTimeField()

    class Meta:
        ordering = ["title", "slug"]
        indexes = [
            # The footer's list of published pages.
            models.Index(fields=["is_published", "title"], name="idx_page_published_title"),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.slug})"
