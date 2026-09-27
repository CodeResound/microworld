"""Enums and constants for the notifications app (ROADMAP.md §17)."""

from __future__ import annotations

from datetime import timedelta

from django.db import models


class EmailCategory(models.TextChoices):
    # Verification, reset, login codes, credential notices. Never carries a
    # stored body; the secret is created by the worker at send time.
    SECURITY = "security", "Security"
    # Order lifecycle and payment receipts. Ignores marketing consent.
    TRANSACTIONAL = "transactional", "Transactional"
    # Announcements. Only to verified, opted-in customers; carries unsubscribe.
    MARKETING = "marketing", "Marketing"


class EmailStatus(models.TextChoices):
    QUEUED = "queued", "Queued"
    SENDING = "sending", "Sending"
    SENT = "sent", "Sent"
    FAILED = "failed", "Failed"
    CANCELLED = "cancelled", "Cancelled"


class AttemptOutcome(models.TextChoices):
    SENT = "sent", "Sent"
    RETRY = "retry", "Will retry"
    FAILED = "failed", "Failed"
    SKIPPED = "skipped", "Skipped"


class AccountType(models.TextChoices):
    STAFF = "staff", "Staff"
    CUSTOMER = "customer", "Customer"


class RecoveryStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    RESOLVED = "resolved", "Resolved"


class AnnouncementStatus(models.TextChoices):
    # Created; the worker has not started fanning it out.
    QUEUED = "queued", "Queued"
    # Recipients are being turned into outbox rows, a chunk per worker cycle.
    SENDING = "sending", "Sending"
    # Every recipient has an outbox row (their delivery is tracked there).
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"


class ErrorCode:
    """`APP_RESOURCE_REASON` error codes for the notifications app (§7)."""

    EMAIL_NOT_RETRYABLE = "NOTIFICATIONS_EMAIL_NOT_RETRYABLE"
    RECIPIENT_MISSING = "NOTIFICATIONS_RECIPIENT_MISSING"
    ANNOUNCEMENT_PRODUCTS_INVALID = "NOTIFICATIONS_ANNOUNCEMENT_PRODUCTS_INVALID"
    ANNOUNCEMENT_NOT_CANCELLABLE = "NOTIFICATIONS_ANNOUNCEMENT_NOT_CANCELLABLE"
    UNSUBSCRIBE_INVALID = "NOTIFICATIONS_UNSUBSCRIBE_INVALID"


# Delay before each retry of a failed send. The sixth failure is final.
RETRY_BACKOFF: tuple[timedelta, ...] = (
    timedelta(minutes=1),
    timedelta(minutes=5),
    timedelta(minutes=30),
    timedelta(hours=2),
    timedelta(hours=6),
)
# A row claimed by a worker that died mid-send is requeued after this long.
STUCK_AFTER = timedelta(minutes=10)
# Default lifetime of a security send; later ones are cancelled, not sent late.
SECURITY_DEFAULT_TTL = timedelta(minutes=30)
# Anti mail-bombing: security mail per recipient account per rolling hour.
SECURITY_CAP_PER_HOUR = 5
LOG_RETENTION_DAYS = 365
# The prefix of an anonymized customer address; never mailed.
DELETED_ADDRESS_SUFFIX = "@invalid"

# Product announcements (ROADMAP.md §17, Phase 5).
ANNOUNCEMENT_MAX_PRODUCTS = 12
ANNOUNCEMENT_SUBJECT_MAX = 120
ANNOUNCEMENT_INTRO_MAX = 1000
# Recipients turned into outbox rows per announcement per worker cycle.
ANNOUNCEMENT_CHUNK = 200
# Fan-out waits while this many chunks of marketing mail are already queued, so
# an announcement never floods the outbox faster than the worker can send it.
ANNOUNCEMENT_BACKLOG_CHUNKS = 2
ANNOUNCEMENT_TEMPLATE = "announcement"
# Salt for the signed one-click unsubscribe token (django.core.signing).
UNSUBSCRIBE_SALT = "notifications.unsubscribe.newsletter"
THROTTLE_SCOPE_UNSUBSCRIBE = "notifications_unsubscribe"
