"""Data models for the customers app.

See ``customers/docs/DATA_CONTRACT.md`` for the authoritative contract.
Customer identity is deliberately separate from the staff ``authenticate.User``
— different lifecycle (self-signup vs provisioned), different session table,
disjoint JWT claims.
"""

from __future__ import annotations

import uuid

from core.models import BaseModel
from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from customers.constants import (
    ActivityEventType,
    Gender,
    PreferredChannel,
    ReviewStatus,
    SessionRevocationReason,
)


class Customer(BaseModel):
    """The public-portal identity and consent record."""

    email = models.EmailField(max_length=254, unique=True)
    password = models.CharField(max_length=255)
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20, blank=True)
    gender = models.CharField(max_length=12, choices=Gender.choices, default=Gender.UNSPECIFIED)
    date_of_birth = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    blocked_reason = models.CharField(max_length=255, blank=True)
    newsletter_opt_in = models.BooleanField(default=False)
    marketing_opt_in = models.BooleanField(default=False)
    preferred_channel = models.CharField(
        max_length=10, choices=PreferredChannel.choices, default=PreferredChannel.EMAIL
    )
    failed_login_count = models.PositiveSmallIntegerField(default=0)
    lockout_until = models.DateTimeField(null=True, blank=True)
    password_changed_at = models.DateTimeField(null=True, blank=True)
    last_login_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            # Trigram search over customer names (§39.6 — admin customer lookup).
            GinIndex(fields=["name"], name="idx_customer_name_trgm", opclasses=["gin_trgm_ops"]),
        ]

    def __str__(self) -> str:
        return self.email

    @property
    def is_authenticated(self) -> bool:
        """DRF duck-typing: a Customer instance on request.user counts as authenticated."""
        return True

    @property
    def is_staff(self) -> bool:
        """A customer is never staff — keeps admin-surface checks fail-closed."""
        return False


class CustomerSession(BaseModel):
    """Server-side revocable refresh session (mirror of authenticate.AuthSession's design)."""

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="sessions")
    device_id = models.CharField(max_length=100)
    device_name = models.CharField(max_length=150, blank=True)
    refresh_token_hash = models.CharField(max_length=128, unique=True)
    family_id = models.UUIDField(default=uuid.uuid4, editable=False)
    is_active = models.BooleanField(default=True)
    expires_at = models.DateTimeField()
    idle_expires_at = models.DateTimeField()
    last_used_at = models.DateTimeField()
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_reason = models.CharField(max_length=30, choices=SessionRevocationReason.choices, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "device_id"],
                condition=models.Q(is_active=True),
                name="uniq_active_customer_session_per_device",
            ),
        ]
        indexes = [
            models.Index(fields=["customer", "is_active"], name="idx_csession_customer_active"),
        ]

    def __str__(self) -> str:
        return f"{self.customer.email} @ {self.device_id} ({'active' if self.is_active else 'revoked'})"


class Address(BaseModel):
    """Address book entry; orders snapshot the chosen address at placement."""

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="addresses")
    label = models.CharField(max_length=50)
    recipient_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20)
    street = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    district = models.CharField(max_length=100)
    landmark = models.CharField(max_length=255, blank=True)
    is_default_shipping = models.BooleanField(default=False)
    is_default_billing = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_default_shipping", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["customer"],
                condition=models.Q(is_default_shipping=True),
                name="uniq_default_shipping_per_customer",
            ),
            models.UniqueConstraint(
                fields=["customer"],
                condition=models.Q(is_default_billing=True),
                name="uniq_default_billing_per_customer",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.customer.email}: {self.label}"


class WishlistItem(BaseModel):
    """Customer × product bookmark."""

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="wishlist_items")
    product = models.ForeignKey("inventory.Product", on_delete=models.CASCADE, related_name="wishlisted_by")

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["customer", "product"], name="uniq_wishlist_pair"),
        ]

    def __str__(self) -> str:
        return f"{self.customer.email} ♥ {self.product.name}"


class Review(BaseModel):
    """One customer's review of one product, with a moderation lifecycle."""

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="reviews")
    product = models.ForeignKey("inventory.Product", on_delete=models.PROTECT, related_name="reviews")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    title = models.CharField(max_length=100, blank=True)
    body = models.CharField(max_length=2000)
    status = models.CharField(max_length=10, choices=ReviewStatus.choices, default=ReviewStatus.PENDING)
    is_edited = models.BooleanField(default=False)
    # When the customer last edited it. Not updated_at, because moderation also
    # bumps that. Null on reviews never edited, and on reviews edited before
    # 2026-09-26 that were moderated since (migration 0002 could not recover
    # those times).
    edited_at = models.DateTimeField(null=True, blank=True)
    moderated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="moderated_reviews",
    )
    moderated_at = models.DateTimeField(null=True, blank=True)
    moderation_note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["customer", "product"], name="uniq_review_per_customer_product"),
            models.CheckConstraint(condition=models.Q(rating__gte=1, rating__lte=5), name="chk_review_rating_range"),
        ]
        indexes = [
            # Public list path (published reviews of one product).
            models.Index(fields=["product", "status"], name="idx_review_product_status"),
            # Moderation queue (pending, oldest first).
            models.Index(fields=["status", "created_at"], name="idx_review_status_time"),
        ]

    def __str__(self) -> str:
        return f"{self.customer.email} on {self.product.name}: {self.rating}★ ({self.status})"


class ActivityEvent(BaseModel):
    """Append-only customer behaviour/preference log (12-month retention)."""

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="activity_events")
    event_type = models.CharField(max_length=20, choices=ActivityEventType.choices)
    product = models.ForeignKey(
        "inventory.Product",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    search_query = models.CharField(max_length=200, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["customer", "created_at"], name="idx_activity_customer_time"),
            models.Index(fields=["event_type"], name="idx_activity_type"),
            # Recently-viewed path: one customer's product_viewed rows, newest first.
            models.Index(fields=["customer", "event_type", "created_at"], name="idx_activity_recent_viewed"),
        ]

    def __str__(self) -> str:
        return f"{self.customer.email}: {self.event_type}"
