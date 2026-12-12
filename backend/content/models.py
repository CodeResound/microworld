"""Data models for the content app.

See ``content/docs/DATA_CONTRACT.md``. A Page is a standing storefront page
(return policy, warranty, terms) whose body is Markdown without HTML
(``concepts/content.txt``). A Collection is a hand-picked, ordered set of
products with the texts, colours and images of its storefront page and card.
An FaqItem is one question and answer; a BlogPost is an article with an
optional cover image. A HeroSlide is one rotating home hero slide: a product,
a YouTube video and a quote.
"""

from __future__ import annotations

from core.models import BaseModel
from django.db import models
from django.db.models import F, Q

from content.constants import (
    BLOG_AUTHOR_MAX_LENGTH,
    BLOG_EXCERPT_MAX_LENGTH,
    BLOG_SLUG_MAX_LENGTH,
    BLOG_TITLE_MAX_LENGTH,
    COLLECTION_CARD_TITLE_MAX_LENGTH,
    COLLECTION_DESCRIPTION_MAX_LENGTH,
    COLLECTION_LABEL_MAX_LENGTH,
    COLLECTION_PAGE_TITLE_MAX_LENGTH,
    COLLECTION_SLUG_MAX_LENGTH,
    COLLECTION_TAGLINE_MAX_LENGTH,
    FAQ_QUESTION_MAX_LENGTH,
    FAQ_TOPIC_MAX_LENGTH,
    HERO_DISPLAY_PRICE_DECIMAL_PLACES,
    HERO_DISPLAY_PRICE_MAX_DIGITS,
    HERO_QUOTE_MAX_LENGTH,
    HERO_YOUTUBE_URL_MAX_LENGTH,
    HOME_SECTION_HEADING_MAX_LENGTH,
    PAGE_SEO_DESCRIPTION_MAX_LENGTH,
    PAGE_SEO_TITLE_MAX_LENGTH,
    PAGE_SLUG_MAX_LENGTH,
    PAGE_TITLE_MAX_LENGTH,
)
from content.validators import (
    validate_blog_slug,
    validate_collection_slug,
    validate_hex_color,
    validate_page_slug,
    validate_youtube_url,
)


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


class Collection(BaseModel):
    """An editorial collection: the storefront's /featured/<slug> page and its
    home card. Its products are hand-picked and ordered (``CollectionItem``).

    Live while published and, where set, from ``shows_from`` up to (not
    including) ``shows_until``.
    """

    slug = models.SlugField(max_length=COLLECTION_SLUG_MAX_LENGTH, unique=True, validators=[validate_collection_slug])
    label = models.CharField(max_length=COLLECTION_LABEL_MAX_LENGTH)
    card_title = models.CharField(max_length=COLLECTION_CARD_TITLE_MAX_LENGTH)
    page_title = models.CharField(max_length=COLLECTION_PAGE_TITLE_MAX_LENGTH)
    tagline = models.CharField(max_length=COLLECTION_TAGLINE_MAX_LENGTH, blank=True)
    description = models.TextField(max_length=COLLECTION_DESCRIPTION_MAX_LENGTH, blank=True)
    header_image = models.ImageField(upload_to="content/collections/", null=True, blank=True)
    card_image = models.ImageField(upload_to="content/collections/", null=True, blank=True)
    text_color = models.CharField(max_length=7, blank=True, validators=[validate_hex_color])
    action_color = models.CharField(max_length=7, blank=True, validators=[validate_hex_color])
    is_published = models.BooleanField(default=False)
    shows_from = models.DateTimeField(null=True, blank=True)
    shows_until = models.DateTimeField(null=True, blank=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "card_title", "slug"]
        indexes = [
            # The storefront's list of live collections, in display order.
            models.Index(fields=["is_published", "position"], name="idx_collection_published_pos"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(shows_from__isnull=True)
                | Q(shows_until__isnull=True)
                | Q(shows_until__gt=F("shows_from")),
                name="chk_collection_window_order",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.card_title} ({self.slug})"


class CollectionItem(BaseModel):
    """One hand-picked product in a collection, at a position (0 first)."""

    # Indexed as the leading column of uniq_collection_item_product (collection, product).
    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name="items", db_index=False)
    # Inventory never references content (concepts/content.txt): deleting a
    # product removes it from every collection.
    product = models.ForeignKey("inventory.Product", on_delete=models.CASCADE, related_name="+")
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "created_at"]
        constraints = [
            models.UniqueConstraint(fields=["collection", "product"], name="uniq_collection_item_product"),
        ]

    def __str__(self) -> str:
        return f"{self.collection_id} #{self.position}: {self.product_id}"


class FaqItem(BaseModel):
    """One storefront FAQ entry. The answer is Markdown without HTML, like a
    page body. Public while published, in ``position`` order."""

    question = models.CharField(max_length=FAQ_QUESTION_MAX_LENGTH)
    answer = models.TextField()
    topic = models.CharField(max_length=FAQ_TOPIC_MAX_LENGTH, blank=True)
    position = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=False)

    class Meta:
        ordering = ["position", "created_at"]
        indexes = [
            # The storefront's one-call FAQ read.
            models.Index(fields=["is_published", "position"], name="idx_faq_published_pos"),
        ]

    def __str__(self) -> str:
        return self.question


class BlogPost(BaseModel):
    """A blog article, public at its slug while published. ``published_at`` is
    set the first time it is published and never moves after."""

    slug = models.SlugField(max_length=BLOG_SLUG_MAX_LENGTH, unique=True, validators=[validate_blog_slug])
    title = models.CharField(max_length=BLOG_TITLE_MAX_LENGTH)
    excerpt = models.CharField(max_length=BLOG_EXCERPT_MAX_LENGTH, blank=True)
    body = models.TextField()
    cover_image = models.ImageField(upload_to="content/blog/", null=True, blank=True)
    author_name = models.CharField(max_length=BLOG_AUTHOR_MAX_LENGTH, blank=True)
    seo_title = models.CharField(max_length=PAGE_SEO_TITLE_MAX_LENGTH, blank=True)
    seo_description = models.CharField(max_length=PAGE_SEO_DESCRIPTION_MAX_LENGTH, blank=True)
    is_published = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-published_at", "-created_at"]
        indexes = [
            # The storefront's blog list: published posts, newest first.
            models.Index(fields=["is_published", "-published_at"], name="idx_blog_published_at"),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.slug})"


class HeroSlide(BaseModel):
    """One rotating home hero slide: a product, a YouTube video and a quote,
    with an optional display-only alternate price (never charged).

    Live while published and, where set, from ``shows_from`` up to (not
    including) ``shows_until``; shown only while its product is.
    """

    # Inventory never references content: deleting a product removes its slides.
    product = models.ForeignKey("inventory.Product", on_delete=models.CASCADE, related_name="+")
    youtube_url = models.URLField(max_length=HERO_YOUTUBE_URL_MAX_LENGTH, validators=[validate_youtube_url])
    quote = models.CharField(max_length=HERO_QUOTE_MAX_LENGTH)
    display_price = models.DecimalField(
        max_digits=HERO_DISPLAY_PRICE_MAX_DIGITS,
        decimal_places=HERO_DISPLAY_PRICE_DECIMAL_PLACES,
        null=True,
        blank=True,
    )
    is_published = models.BooleanField(default=False)
    shows_from = models.DateTimeField(null=True, blank=True)
    shows_until = models.DateTimeField(null=True, blank=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "created_at"]
        indexes = [
            # The storefront's live slides in display order.
            models.Index(fields=["is_published", "position"], name="idx_hero_published_pos"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(shows_from__isnull=True)
                | Q(shows_until__isnull=True)
                | Q(shows_until__gt=F("shows_from")),
                name="chk_hero_window_order",
            ),
            models.CheckConstraint(
                condition=Q(display_price__isnull=True) | Q(display_price__gt=0),
                name="chk_hero_display_price_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"Hero slide #{self.position}: {self.product_id}"


class HomeCategorySection(BaseModel):
    """A category pinned to the storefront home's Browse section. The public
    read shows it, in ``position`` order, with the category's top products
    while it is published, the category is publicly visible and has at least one
    listed product. One section per category."""

    # Inventory never references content: deleting a category removes its section.
    # Indexed as the leading column of uniq_home_section_category (category).
    category = models.ForeignKey("inventory.Category", on_delete=models.CASCADE, related_name="+", db_index=False)
    heading = models.CharField(max_length=HOME_SECTION_HEADING_MAX_LENGTH, blank=True)
    position = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=False)

    class Meta:
        ordering = ["position", "created_at"]
        indexes = [
            # The storefront's published sections in display order.
            models.Index(fields=["is_published", "position"], name="idx_home_section_pub_pos"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["category"], name="uniq_home_section_category"),
        ]

    def __str__(self) -> str:
        return self.heading or f"Home section {self.pk}"
