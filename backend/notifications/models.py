"""Models for the notifications app: the email outbox and its delivery log."""

from __future__ import annotations

from core.models import BaseModel
from django.conf import settings
from django.db import models

from notifications.constants import (
    AccountType,
    AnnouncementStatus,
    AttemptOutcome,
    EmailCategory,
    EmailStatus,
    RecoveryStatus,
)


class OutboundEmail(BaseModel):
    """One message to one recipient, queued in the caller's transaction.

    A security row has no subject or body: it names the purpose and the account,
    and the worker creates the one-time secret at the moment of sending, keeping
    only its hash. A database read or backup never contains a usable link or
    code. ``to_email`` on a security row is filled in when it is sent.
    """

    category = models.CharField(max_length=15, choices=EmailCategory.choices)
    template_key = models.CharField(max_length=80)
    purpose = models.CharField(max_length=60, blank=True)
    to_email = models.EmailField(blank=True)
    account_type = models.CharField(max_length=10, choices=AccountType.choices, blank=True)
    account_id = models.CharField(max_length=64, blank=True)
    subject = models.CharField(max_length=255, blank=True)
    body_text = models.TextField(blank=True)
    body_html = models.TextField(blank=True)
    # Non-secret parameters a security renderer needs (never a token).
    context = models.JSONField(default=dict, blank=True)
    entity_type = models.CharField(max_length=40, blank=True)
    entity_id = models.CharField(max_length=64, blank=True)
    idempotency_key = models.CharField(max_length=200, unique=True)
    status = models.CharField(max_length=10, choices=EmailStatus.choices, default=EmailStatus.QUEUED)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField()
    claimed_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            # The worker's claim query: due queued rows (then sorted by category priority).
            models.Index(fields=["status", "next_attempt_at"], name="idx_email_due"),
            # The per-account security cap and the account-scoped cancel.
            models.Index(fields=["account_type", "account_id", "category"], name="idx_email_account"),
            # Delivery-log date windows.
            models.Index(fields=["created_at"], name="idx_email_created"),
            # Rows about one record: an announcement's delivery counts (every
            # announcement list and detail) and cancelling its queued mail.
            models.Index(fields=["entity_type", "entity_id", "status"], name="idx_email_entity"),
        ]

    def __str__(self) -> str:
        return f"{self.template_key} → {self.to_email or self.account_type + ':' + self.account_id} ({self.status})"


class DeliveryAttempt(BaseModel):
    """Append-only record of one try at sending one message."""

    email = models.ForeignKey(OutboundEmail, on_delete=models.CASCADE, related_name="delivery_attempts")
    attempt_number = models.PositiveSmallIntegerField()
    outcome = models.CharField(max_length=10, choices=AttemptOutcome.choices)
    detail = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.email_id} #{self.attempt_number}: {self.outcome}"


class RecoveryRequest(BaseModel):
    """A reset, resend or registration request, recorded the same way for every identifier.

    The request path only inserts this row and answers 202, so its timing and
    response never reveal whether the identifier belongs to an account. The
    worker resolves it through the handler registered for ``kind``, which may
    queue a security email or do nothing. The plain identifier is cleared once
    resolved; ``identifier_hmac`` stays for audit.
    """

    kind = models.CharField(max_length=40)
    identifier = models.CharField(max_length=254, blank=True)
    identifier_hmac = models.CharField(max_length=64, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=RecoveryStatus.choices, default=RecoveryStatus.PENDING)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["status", "created_at"], name="idx_recovery_pending")]

    def __str__(self) -> str:
        return f"{self.kind} ({self.status})"


class Announcement(BaseModel):
    """A staff request to email a set of published products to newsletter subscribers.

    The products are snapshotted as storefront cards when it is created, so the
    email shows what staff approved even if a product changes later. The worker
    expands the audience in chunks into marketing outbox rows (``entity_type``
    ``announcement``); ``cursor`` is the last customer primary key reached.
    """

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="announcements"
    )
    subject = models.CharField(max_length=120)
    intro = models.TextField(blank=True)
    products = models.JSONField(default=list)
    status = models.CharField(max_length=10, choices=AnnouncementStatus.choices, default=AnnouncementStatus.QUEUED)
    audience_size = models.PositiveIntegerField(default=0)
    queued_count = models.PositiveIntegerField(default=0)
    cursor = models.CharField(max_length=64, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"], name="idx_announcement_status")]

    def __str__(self) -> str:
        return f"{self.subject} ({self.status})"
