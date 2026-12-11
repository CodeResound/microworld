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
    ChallengePurpose,
    Gender,
    PreferredChannel,
    ReviewStatus,
    SessionRevocationReason,
    TokenPurpose,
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
    # Email security (ROADMAP.md §17, Phase 3). Checkout needs a verified email.
    email_verified_at = models.DateTimeField(null=True, blank=True)
    # A requested new address, until its owner opens the verification link.
    pending_email = models.EmailField(max_length=254, blank=True)
    # Ask for an emailed code at every login, not only on untrusted devices.
    always_require_otp = models.BooleanField(default=False)
    # Wrong emailed codes across all challenges, feeding the account lockout.
    otp_failures = models.PositiveSmallIntegerField(default=0)
    otp_failures_since = models.DateTimeField(null=True, blank=True)
    # Set when the customer deleted the account; the row is anonymized, not removed.
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            # Trigram search over customer names (§39.6 — admin customer lookup).
            GinIndex(fields=["name"], name="idx_customer_name_trgm", opclasses=["gin_trgm_ops"]),
            # The same staff lookup also matches email and phone with icontains
            # (customers and orders selectors); a btree cannot serve that.
            GinIndex(fields=["email"], name="idx_customer_email_trgm", opclasses=["gin_trgm_ops"]),
            GinIndex(fields=["phone"], name="idx_customer_phone_trgm", opclasses=["gin_trgm_ops"]),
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

    @property
    def is_customer(self) -> bool:
        """The marker ``core.permissions.IsCustomer`` checks; staff users lack it."""
        return True

    @property
    def is_email_verified(self) -> bool:
        return self.email_verified_at is not None

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None


class CustomerSession(BaseModel):
    """Server-side revocable refresh session (mirror of authenticate.AuthSession's design)."""

    # Indexed as the leading column of idx_csession_customer_active (customer, is_active).
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="sessions", db_index=False)
    device_id = models.CharField(max_length=100)
    device_name = models.CharField(max_length=150, blank=True)
    refresh_token_hash = models.CharField(max_length=128, unique=True)
    family_id = models.UUIDField(default=uuid.uuid4, editable=False)
    is_active = models.BooleanField(default=True)
    expires_at = models.DateTimeField()
    idle_expires_at = models.DateTimeField()
    last_used_at = models.DateTimeField()
    # When the credentials behind the session were proven. Copied unchanged
    # through rotation, so a session rotated after a password change from an
    # older login is refused. Null on rows before 2026-09-26 (created_at stands in).
    auth_time = models.DateTimeField(null=True, blank=True)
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
            # Refresh-token reuse: every active session of one family.
            models.Index(fields=["family_id"], name="idx_csession_family"),
            # purge_expired_security_records: sessions long past their expiry.
            models.Index(fields=["expires_at"], name="idx_csession_expires"),
        ]

    def __str__(self) -> str:
        return f"{self.customer.email} @ {self.device_id} ({'active' if self.is_active else 'revoked'})"


class CustomerToken(BaseModel):
    """A one-time emailed link (verify, reset, revert). Only its hash is stored.

    Minted by the notifications worker at send time. Verify and reset tokens are
    bound to ``target_email`` and to the password epoch, so a change of either
    kills them; consumed by a conditional update, so each works once.
    """

    # Indexed as the leading column of idx_ctoken_customer_purpose (customer, purpose).
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="tokens", db_index=False)
    purpose = models.CharField(max_length=20, choices=TokenPurpose.choices)
    token_hash = models.CharField(max_length=64, unique=True)
    target_email = models.EmailField(max_length=254)
    credential_epoch = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["customer", "purpose"], name="idx_ctoken_customer_purpose"),
            # purge_expired_security_records: expired links of every customer.
            models.Index(fields=["expires_at"], name="idx_ctoken_expires"),
        ]

    def __str__(self) -> str:
        return f"{self.purpose}<{self.customer_id}>"


class EmailChallenge(BaseModel):
    """An emailed 6-digit code that confirms one action (login, a setting, deletion).

    The code is created by the notifications worker when the email is sent; only
    its keyed HMAC is kept. A login challenge is bound to the device that asked.
    ``id`` is the ``challenge_id`` the client sends back with the code.
    """

    # Indexed as the leading column of idx_challenge_customer_time (customer, created_at).
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="challenges", db_index=False)
    purpose = models.CharField(max_length=20, choices=ChallengePurpose.choices)
    device_id = models.CharField(max_length=100, blank=True)
    device_name = models.CharField(max_length=150, blank=True)
    # What the confirmed action will do, e.g. {"enabled": true}. Never a secret.
    payload = models.JSONField(default=dict, blank=True)
    code_hmac = models.CharField(max_length=64, blank=True)
    # The address the current code went to (a login code also verifies it).
    sent_to = models.EmailField(max_length=254, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["customer", "created_at"], name="idx_challenge_customer_time"),
            # The expired-challenge purge (services.purge_expired_security_records).
            models.Index(fields=["expires_at"], name="idx_challenge_expires"),
        ]

    def __str__(self) -> str:
        return f"{self.purpose}<{self.customer_id}>"


class TrustedDevice(BaseModel):
    """A device that may skip the login code for 90 days.

    Trust needs the secret held in the device's HttpOnly cookie: ``device_id``
    is only an identifier the client makes up, so on its own it proves nothing.
    """

    # Indexed as the leading column of uniq_trusted_device_per_customer (customer, device_id).
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="trusted_devices", db_index=False)
    device_id = models.CharField(max_length=100)
    device_name = models.CharField(max_length=150, blank=True)
    secret_hash = models.CharField(max_length=64, unique=True)
    last_seen_at = models.DateTimeField()
    trusted_until = models.DateTimeField()

    class Meta:
        ordering = ["-last_seen_at"]
        constraints = [
            models.UniqueConstraint(fields=["customer", "device_id"], name="uniq_trusted_device_per_customer")
        ]

    def __str__(self) -> str:
        return f"{self.customer_id} @ {self.device_id}"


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
    """Customer × product bookmark, optionally naming one variant."""

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="wishlist_items")
    product = models.ForeignKey("inventory.Product", on_delete=models.CASCADE, related_name="wishlisted_by")
    # Set when the shopper saved a specific variant, so it can go straight to
    # the cart. Always a variant of ``product`` (checked by the service).
    variant = models.ForeignKey(
        "inventory.ProductVariant", on_delete=models.CASCADE, null=True, blank=True, related_name="wishlisted_by"
    )

    class Meta:
        ordering = ["-created_at"]
        # Unique per (customer, product, variant). Two partial constraints,
        # because a NULL variant never collides with another NULL in a plain
        # unique constraint: one product-level entry, and one per variant.
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "product"],
                condition=models.Q(variant__isnull=True),
                name="uniq_wishlist_product",
            ),
            models.UniqueConstraint(
                fields=["customer", "product", "variant"],
                condition=models.Q(variant__isnull=False),
                name="uniq_wishlist_variant",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.customer.email} ♥ {self.product.name}"


class Review(BaseModel):
    """One customer's review of one product, with a moderation lifecycle."""

    # Indexed as the leading column of uniq_review_per_customer_product (customer, product).
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="reviews", db_index=False)
    # Indexed as the leading column of idx_review_product_status (product, status).
    product = models.ForeignKey("inventory.Product", on_delete=models.PROTECT, related_name="reviews", db_index=False)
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

    # Indexed as the leading column of idx_activity_customer_time (customer, created_at).
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="activity_events", db_index=False)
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
            # prune_activity_events: rows older than the retention window, any customer
            # (idx_activity_customer_time leads with customer, so it cannot serve this).
            models.Index(fields=["created_at"], name="idx_activity_time"),
        ]

    def __str__(self) -> str:
        return f"{self.customer.email}: {self.event_type}"


class StockAlert(BaseModel):
    """ "Tell me when this is back in stock": one customer, one variant.

    Pending while ``notified_at`` is null. The ``send_stock_alerts`` job emails
    the customer once the variant is in stock and on sale, then stamps it; a
    notified alert stays until the customer removes it.
    """

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="stock_alerts")
    variant = models.ForeignKey("inventory.ProductVariant", on_delete=models.CASCADE, related_name="stock_alerts")
    notified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # One pending alert per customer and variant; a notified one does
            # not block asking again after the next sell-out.
            models.UniqueConstraint(
                fields=["customer", "variant"],
                condition=models.Q(notified_at__isnull=True),
                name="uniq_pending_stock_alert",
            ),
        ]
        indexes = [
            # The job's scan: pending alerts by variant.
            models.Index(
                fields=["variant"], condition=models.Q(notified_at__isnull=True), name="idx_stock_alert_pending"
            ),
        ]

    def __str__(self) -> str:
        state = "notified" if self.notified_at else "pending"
        return f"{self.customer.email} ⟶ {self.variant.sku} ({state})"
