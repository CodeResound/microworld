"""Business logic for the notifications app: queueing and delivering email.

Other apps queue mail with ``queue_email`` (a rendered message) or
``queue_security_email`` (no body; the secret is created at send time), and
record reset or resend requests with ``record_recovery_request``. Each call
inserts a row in the caller's transaction, which is the outbox pattern: the
email exists if and only if the business change committed, and nothing is sent
inside a request. The ``run_email_worker`` command calls the delivery functions
at the bottom of this module.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import uuid
from collections.abc import Iterable
from datetime import timedelta
from typing import Any

from audit.services import record_event
from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.db.models import Case, IntegerField, Value, When
from django.template import Context
from django.template.loader import get_template, render_to_string
from django.utils import timezone

from notifications import handlers, selectors
from notifications.clients import smtp
from notifications.constants import (
    ANNOUNCEMENT_BACKLOG_CHUNKS,
    ANNOUNCEMENT_CHUNK,
    ANNOUNCEMENT_INTRO_MAX,
    ANNOUNCEMENT_MAX_PRODUCTS,
    ANNOUNCEMENT_SUBJECT_MAX,
    ANNOUNCEMENT_TEMPLATE,
    DELETED_ADDRESS_SUFFIX,
    RETRY_BACKOFF,
    SECURITY_CAP_PER_HOUR,
    SECURITY_DEFAULT_TTL,
    STUCK_AFTER,
    UNSUBSCRIBE_SALT,
    AnnouncementStatus,
    AttemptOutcome,
    EmailCategory,
    EmailStatus,
    ErrorCode,
    RecoveryStatus,
)
from notifications.exceptions import DeliveryError, NotificationsError, UndeliverableAddressError
from notifications.handlers import RenderedEmail
from notifications.models import Announcement, DeliveryAttempt, OutboundEmail, RecoveryRequest

logger = logging.getLogger(__name__)

_TEMPLATE_DIR = "notifications/email"
# entity_type of an announcement's outbox rows.
_ANNOUNCEMENT = "announcement"


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def _base_context() -> dict[str, Any]:
    """Values every template may use. The store name comes from the company profile."""
    from company.selectors import get_company

    company = get_company()
    return {
        "store_name": company.name if company is not None else "Microworld",
        "storefront_url": settings.STOREFRONT_BASE_URL,
        "admin_portal_url": settings.ADMIN_PORTAL_BASE_URL,
    }


def render_email(
    template_key: str,
    to_email: str,
    context: dict[str, Any],
    *,
    base_context: dict[str, Any] | None = None,
) -> RenderedEmail:
    """Render ``<key>/subject.txt``, ``body.txt`` and ``body.html`` into a message.

    The subject is collapsed to one line, so no template output can add a header.
    The HTML is autoescaped; the text body is not, by design, since it is not HTML.
    ``base_context`` lets a caller rendering many messages at once pass
    ``_base_context()`` in once instead of reading the company profile per message.
    """
    full = {**(base_context if base_context is not None else _base_context()), **context}
    subject = " ".join(_render_plain(f"{_TEMPLATE_DIR}/{template_key}/subject.txt", full).split())
    return RenderedEmail(
        to_email=to_email,
        subject=subject[:255],
        body_text=_render_plain(f"{_TEMPLATE_DIR}/{template_key}/body.txt", full).strip() + "\n",
        body_html=render_to_string(f"{_TEMPLATE_DIR}/{template_key}/body.html", full),
    )


def _render_plain(name: str, context: dict[str, Any]) -> str:
    """Render a plain-text template with HTML autoescaping off (it is not HTML)."""
    return get_template(name).template.render(Context(context, autoescape=False))


def _check_address(to_email: str) -> None:
    try:
        validate_email(to_email)
    except ValidationError as exc:
        raise UndeliverableAddressError("Not a deliverable email address.") from exc


# ---------------------------------------------------------------------------
# Queueing (called by other apps, inside their own transaction)
# ---------------------------------------------------------------------------


def _insert_once(**fields: Any) -> OutboundEmail | None:
    """Insert a row unless its idempotency key already exists (then it is a no-op)."""
    if OutboundEmail.objects.filter(idempotency_key=fields["idempotency_key"]).exists():
        return None
    try:
        with transaction.atomic():
            return OutboundEmail.objects.create(**fields)
    except IntegrityError:
        # A concurrent caller inserted the same key first; that one stands.
        return None


def queue_email(
    *,
    template_key: str,
    category: str,
    to_email: str,
    context: dict[str, Any],
    idempotency_key: str,
    account_type: str = "",
    account_id: str = "",
    entity_type: str = "",
    entity_id: str = "",
    delivery: dict[str, Any] | None = None,
    base_context: dict[str, Any] | None = None,
) -> OutboundEmail | None:
    """Queue a rendered transactional or marketing message; ``None`` if already queued.

    ``to_email`` must come from an account record, never from request input.
    Security mail must use ``queue_security_email``, which stores no body.
    ``delivery`` holds non-secret parameters the worker needs when sending, such
    as the one-click ``list_unsubscribe`` URL of a marketing message.
    ``base_context`` is passed to ``render_email`` (see there).
    """
    return _insert_once(
        **_rendered_email_fields(
            template_key=template_key,
            category=category,
            to_email=to_email,
            context=context,
            idempotency_key=idempotency_key,
            account_type=account_type,
            account_id=account_id,
            entity_type=entity_type,
            entity_id=entity_id,
            delivery=delivery,
            base_context=base_context,
        )
    )


def _rendered_email_fields(
    *,
    template_key: str,
    category: str,
    to_email: str,
    context: dict[str, Any],
    idempotency_key: str,
    account_type: str,
    account_id: str,
    entity_type: str,
    entity_id: str,
    delivery: dict[str, Any] | None,
    base_context: dict[str, Any] | None,
) -> dict[str, Any]:
    """The outbox row ``queue_email`` inserts, rendered: raises
    ``UndeliverableAddressError`` for a bad address and ``ValueError`` for
    security mail, before anything is written."""
    if category == EmailCategory.SECURITY:
        raise ValueError("Security mail stores no body; use queue_security_email.")
    _check_address(to_email)
    rendered = render_email(template_key, to_email, context, base_context=base_context)
    return dict(
        category=category,
        template_key=template_key,
        to_email=to_email,
        account_type=account_type,
        account_id=account_id,
        subject=rendered.subject,
        body_text=rendered.body_text,
        body_html=rendered.body_html,
        entity_type=entity_type,
        entity_id=entity_id,
        context=delivery or {},
        idempotency_key=idempotency_key,
        next_attempt_at=timezone.now(),
    )


def queue_security_email(
    *,
    purpose: str,
    account_type: str,
    account_id: str,
    context: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    ttl: timedelta = SECURITY_DEFAULT_TTL,
) -> OutboundEmail | None:
    """Queue a security message with no body: the worker creates its secret at send time.

    ``context`` holds only non-secret parameters the renderer needs. A security
    row that is not sent before ``ttl`` elapses is cancelled, never sent late.
    """
    if handlers.get_security_renderer(purpose) is None:
        raise ValueError(f"No security renderer is registered for {purpose!r}.")
    now = timezone.now()
    return _insert_once(
        category=EmailCategory.SECURITY,
        template_key=purpose,
        purpose=purpose,
        account_type=account_type,
        account_id=account_id,
        context=context or {},
        idempotency_key=idempotency_key or f"security:{purpose}:{uuid.uuid4()}",
        next_attempt_at=now,
        expires_at=now + ttl,
    )


def identifier_hmac(identifier: str) -> str:
    """A keyed hash of a normalized identifier, for audit without keeping the value."""
    key = settings.SECRET_KEY.encode()
    return hmac.new(key, identifier.strip().lower().encode(), hashlib.sha256).hexdigest()


def record_recovery_request(*, kind: str, identifier: str, ip_address: str | None) -> RecoveryRequest:
    """Record a reset, resend or registration request, identically for every identifier.

    The caller answers 202 straight after this, so neither the response nor its
    timing depends on whether the identifier matches an account. The worker
    resolves it later through the resolver registered for ``kind``.
    """
    normalized = identifier.strip().lower()[:254]
    return RecoveryRequest.objects.create(
        kind=kind,
        identifier=normalized,
        identifier_hmac=identifier_hmac(normalized),
        ip_address=ip_address,
    )


def cancel_queued_for_account(
    *,
    account_type: str,
    account_id: str,
    category: str | None = None,
    purposes: Iterable[str] | None = None,
) -> int:
    """Cancel an account's unsent mail, for credential events and account deletion.

    ``purposes`` narrows it to security mail of those purposes, for example the
    link-bearing ones a password change must kill while a notice still goes out.
    """
    queryset = OutboundEmail.objects.filter(
        account_type=account_type,
        account_id=str(account_id),
        status__in=[EmailStatus.QUEUED, EmailStatus.SENDING],
    )
    if category is not None:
        queryset = queryset.filter(category=category)
    if purposes is not None:
        queryset = queryset.filter(purpose__in=list(purposes))
    return queryset.update(status=EmailStatus.CANCELLED, last_error="cancelled by an account event")


# ---------------------------------------------------------------------------
# Staff actions
# ---------------------------------------------------------------------------


def _audit(actor: Any, action: str, email: OutboundEmail, summary: str) -> None:
    record_event(
        app_label="notifications",
        action=action,
        entity_type="outbound_email",
        entity_id=str(email.id),
        actor_type="admin",
        actor_id=getattr(actor, "id", None),
        actor_label=getattr(actor, "username", ""),
        summary=summary,
    )


def _marketing_still_wanted(email: OutboundEmail) -> bool:
    """A failed announcement email may be resent only while its announcement is live
    and the customer is still a newsletter recipient: consent is checked again."""
    if (
        email.entity_type == _ANNOUNCEMENT
        and Announcement.objects.filter(pk=email.entity_id, status=AnnouncementStatus.CANCELLED).exists()
    ):
        return False
    return email.account_type == "customer" and handlers.get_newsletter_audience().is_recipient(email.account_id)


@transaction.atomic
def retry_email(*, actor: Any, email: OutboundEmail) -> OutboundEmail:
    """Put a failed transactional or marketing message back in the queue.

    Security messages are refused: a stale security message must not be resent,
    so the person asks again and gets a fresh secret.
    """
    email = OutboundEmail.objects.select_for_update().get(pk=email.pk)
    if email.status != EmailStatus.FAILED or email.category == EmailCategory.SECURITY:
        raise NotificationsError(
            "Only a failed transactional or marketing email can be retried.",
            code=ErrorCode.EMAIL_NOT_RETRYABLE,
        )
    if email.category == EmailCategory.MARKETING and not _marketing_still_wanted(email):
        raise NotificationsError(
            "The customer unsubscribed or the announcement was cancelled; this email cannot be resent.",
            code=ErrorCode.EMAIL_NOT_RETRYABLE,
        )
    email.status = EmailStatus.QUEUED
    email.attempts = 0
    email.next_attempt_at = timezone.now()
    email.last_error = ""
    email.save(update_fields=["status", "attempts", "next_attempt_at", "last_error", "updated_at"])
    _audit(actor, "email_retried", email, f"Requeued {email.template_key} to {email.to_email}.")
    return email


@transaction.atomic
def send_test_email(*, actor: Any) -> OutboundEmail:
    """Queue a test message to the requesting superadmin's own verified address."""
    to_email = (getattr(actor, "email", "") or "").strip()
    if not to_email or not getattr(actor, "has_verified_email", False):
        raise NotificationsError(
            "Your account has no verified email address to send the test to.",
            code=ErrorCode.RECIPIENT_MISSING,
        )
    email = queue_email(
        template_key="system_test",
        category=EmailCategory.TRANSACTIONAL,
        to_email=to_email,
        context={},
        idempotency_key=f"test:{uuid.uuid4()}",
        account_type="staff",
        account_id=str(actor.id),
    )
    assert email is not None  # a fresh uuid key cannot already exist
    _audit(actor, "test_email_queued", email, f"Test email queued to {to_email}.")
    return email


# ---------------------------------------------------------------------------
# Delivery (run_email_worker)
# ---------------------------------------------------------------------------


def requeue_stuck() -> int:
    """Requeue rows a worker claimed but never finished, for example after a crash."""
    cutoff = timezone.now() - STUCK_AFTER
    return OutboundEmail.objects.filter(status=EmailStatus.SENDING, claimed_at__lt=cutoff).update(
        status=EmailStatus.QUEUED, claimed_at=None
    )


# Claim order: security mail (login codes and links expire in minutes) first,
# then transactional, then marketing, so an announcement backlog never delays them.
_CLAIM_PRIORITY = Case(
    When(category=EmailCategory.SECURITY, then=Value(0)),
    When(category=EmailCategory.TRANSACTIONAL, then=Value(1)),
    default=Value(2),
    output_field=IntegerField(),
)


def claim_due(limit: int) -> list[Any]:
    """Claim up to ``limit`` due rows for this worker and return their ids.

    Rows are taken by category priority (security, transactional, marketing),
    then oldest ``next_attempt_at`` first. ``SKIP LOCKED`` lets several workers
    run side by side: a row being claimed by one is invisible to the others, so
    two workers never claim the same row at once. It does not make delivery
    exactly-once: a row still ``sending`` after ``STUCK_AFTER`` (a crashed or
    very slow worker) is requeued by ``requeue_stuck`` and can be claimed and
    sent again. Delivery is at-least-once.

    With ``EMAIL_DELIVERY_ENABLED`` off (no ``EMAIL_HOST`` in staging or
    production) nothing is claimed: every row stays ``queued`` until SMTP is
    configured.
    """
    if not settings.EMAIL_DELIVERY_ENABLED:
        return []
    now = timezone.now()
    with transaction.atomic():
        ids = list(
            OutboundEmail.objects.select_for_update(skip_locked=True)
            .filter(status=EmailStatus.QUEUED, next_attempt_at__lte=now)
            .order_by(_CLAIM_PRIORITY, "next_attempt_at")
            .values_list("id", flat=True)[:limit]
        )
        if ids:
            OutboundEmail.objects.filter(id__in=ids).update(status=EmailStatus.SENDING, claimed_at=now)
    return ids


def release_claims(email_ids: Iterable[Any]) -> int:
    """Hand claimed but unsent rows back to the queue, for a worker that is stopping.

    Only rows still ``sending`` move, so a row cancelled meanwhile stays
    cancelled. Returns how many were released.
    """
    return OutboundEmail.objects.filter(id__in=list(email_ids), status=EmailStatus.SENDING).update(
        status=EmailStatus.QUEUED, claimed_at=None, updated_at=timezone.now()
    )


def _finish(email: OutboundEmail, status: str, outcome: str, detail: str = "", **fields: Any) -> str:
    """Record the outcome of one try and return the row's status afterwards.

    The row changes only if it is still ``sending`` under this worker's claim
    (``email.claimed_at``, the value ``deliver`` loaded, which is the time
    ``claim_due`` stamped). Two things can take it away mid-send, and each
    decision must stand:

    * an account event cancelled it (``cancel_queued_for_account`` also cancels
      ``sending`` rows). It is never put back in the queue or marked sent, and
      no recipient address is written back onto it;
    * the send outlasted ``STUCK_AFTER``, ``requeue_stuck`` handed the row back
      and another worker claimed it (a new ``claimed_at``). The row is that
      worker's now; this one must not record its outcome over it.

    The ``DeliveryAttempt`` is recorded either way, because the try happened:
    the log must show that a message reached the relay even if its row ended up
    cancelled or re-claimed.
    """
    values = {"status": status, "last_error": detail[:255], "attempts": email.attempts, **fields}
    applied = OutboundEmail.objects.filter(
        pk=email.pk, status=EmailStatus.SENDING, claimed_at=email.claimed_at
    ).update(updated_at=timezone.now(), **values)
    if applied:
        for name, value in values.items():
            setattr(email, name, value)
    else:
        current = OutboundEmail.objects.filter(pk=email.pk).values_list("status", flat=True).first()
        if current is None:  # the row is gone; there is nothing to attach the attempt to
            return email.status
        email.status = current
        note = "row was re-claimed" if current == EmailStatus.SENDING else f"row was {current}"
        detail = f"{detail}; {note}" if detail else note
    DeliveryAttempt.objects.create(email=email, attempt_number=email.attempts, outcome=outcome, detail=detail[:255])
    return email.status


def _security_cap_reached(email: OutboundEmail) -> bool:
    since = timezone.now() - timedelta(hours=1)
    sent = OutboundEmail.objects.filter(
        account_type=email.account_type,
        account_id=email.account_id,
        category=EmailCategory.SECURITY,
        status=EmailStatus.SENT,
        sent_at__gte=since,
    ).count()
    return sent >= SECURITY_CAP_PER_HOUR


def _message_for(email: OutboundEmail) -> RenderedEmail | None:
    """The message to send, or ``None`` to skip. Security messages are minted now."""
    if email.category != EmailCategory.SECURITY:
        return RenderedEmail(email.to_email, email.subject, email.body_text, email.body_html)
    renderer = handlers.get_security_renderer(email.purpose)
    if renderer is None:
        return None
    return renderer(email)


def _headers(email: OutboundEmail) -> dict[str, str]:
    headers = {"X-Microworld-Email": str(email.id)}
    if email.category in (EmailCategory.SECURITY, EmailCategory.TRANSACTIONAL):
        headers["Auto-Submitted"] = "auto-generated"
    unsubscribe_url = email.context.get("list_unsubscribe") if email.category == EmailCategory.MARKETING else None
    if unsubscribe_url:
        # RFC 2369 + RFC 8058: mail providers show an unsubscribe button and POST
        # "List-Unsubscribe=One-Click" to the URL, with no page in between.
        headers["List-Unsubscribe"] = f"<{unsubscribe_url}>"
        headers["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    return headers


def deliver(email_id: Any) -> str:
    """Send one claimed row and record the attempt; returns the resulting status.

    The row's ``claimed_at`` as loaded here is this worker's claim; ``_finish``
    writes the outcome only while the row still carries it.
    """
    email = OutboundEmail.objects.get(pk=email_id)
    if email.status != EmailStatus.SENDING:
        return email.status
    now = timezone.now()
    email.attempts += 1
    if email.expires_at is not None and email.expires_at <= now:
        return _finish(email, EmailStatus.CANCELLED, AttemptOutcome.SKIPPED, "expired before it could be sent")
    if email.category == EmailCategory.SECURITY and _security_cap_reached(email):
        logger.warning("notifications: security cap reached for %s:%s", email.account_type, email.account_id)
        return _finish(email, EmailStatus.CANCELLED, AttemptOutcome.SKIPPED, "recipient security cap reached")
    try:
        message = _message_for(email)
    except Exception:
        logger.exception("notifications: renderer failed for email %s", email.id)
        return _finish(email, EmailStatus.FAILED, AttemptOutcome.FAILED, "renderer error")
    if message is None:
        return _finish(email, EmailStatus.CANCELLED, AttemptOutcome.SKIPPED, "not applicable at send time")
    if message.to_email.endswith(DELETED_ADDRESS_SUFFIX):
        return _finish(email, EmailStatus.CANCELLED, AttemptOutcome.SKIPPED, "recipient account deleted")
    try:
        smtp.send(message, headers=_headers(email))
    except DeliveryError as exc:
        final = email.category == EmailCategory.SECURITY or not exc.retryable or email.attempts > len(RETRY_BACKOFF)
        if final:
            return _finish(email, EmailStatus.FAILED, AttemptOutcome.FAILED, exc.detail, to_email=message.to_email)
        return _finish(
            email,
            EmailStatus.QUEUED,
            AttemptOutcome.RETRY,
            exc.detail,
            to_email=message.to_email,
            claimed_at=None,
            next_attempt_at=now + RETRY_BACKOFF[email.attempts - 1],
        )
    return _finish(email, EmailStatus.SENT, AttemptOutcome.SENT, sent_at=timezone.now(), to_email=message.to_email)


def resolve_recovery_requests(limit: int = 50) -> int:
    """Hand pending recovery requests to their resolvers, then forget the identifier."""
    resolved = 0
    for request_id in RecoveryRequest.objects.filter(status=RecoveryStatus.PENDING).values_list("id", flat=True)[
        :limit
    ]:
        with transaction.atomic():
            request = (
                RecoveryRequest.objects.select_for_update(skip_locked=True)
                .filter(pk=request_id, status=RecoveryStatus.PENDING)
                .first()
            )
            if request is None:
                continue
            resolver = handlers.get_recovery_resolver(request.kind)
            if resolver is not None:
                try:
                    with transaction.atomic():
                        resolver(request)
                except Exception:
                    logger.exception("notifications: recovery resolver failed for request %s", request.id)
            request.status = RecoveryStatus.RESOLVED
            request.resolved_at = timezone.now()
            request.identifier = ""
            request.save(update_fields=["status", "resolved_at", "identifier", "updated_at"])
            resolved += 1
    return resolved


def prune_email_log(*, older_than_days: int) -> int:
    """Delete finished messages (and their attempts) older than the retention window."""
    cutoff = timezone.now() - timedelta(days=older_than_days)
    finished = [EmailStatus.SENT, EmailStatus.FAILED, EmailStatus.CANCELLED]
    count, _ = OutboundEmail.objects.filter(status__in=finished, created_at__lt=cutoff).delete()
    RecoveryRequest.objects.filter(status=RecoveryStatus.RESOLVED, created_at__lt=cutoff).delete()
    return count


# ---------------------------------------------------------------------------
# Product announcements and one-click unsubscribe (ROADMAP.md §17, Phase 5)
# ---------------------------------------------------------------------------
#
# The only marketing mail. Staff pick published products; the worker expands
# the audience (verified, newsletter-opted-in customers, read through the
# ``NewsletterAudience`` the customers app registers in ``handlers``) into
# outbox rows a chunk at a time. Every message carries a signed unsubscribe
# link and the RFC 8058 one-click headers.


def unsubscribe_token(customer_id: Any) -> str:
    """A signed, non-expiring token naming the customer by id — never the email,
    since the payload is readable. Verifies against ``SECRET_KEY_FALLBACKS`` too,
    so rotating the key does not break links already sent."""
    return signing.dumps({"c": str(customer_id)}, salt=UNSUBSCRIBE_SALT)


def read_unsubscribe_token(token: str) -> str:
    """The customer id a token names; ``UNSUBSCRIBE_INVALID`` when it was not signed here."""
    try:
        payload = signing.loads(token, salt=UNSUBSCRIBE_SALT)
    except signing.BadSignature as exc:
        raise NotificationsError("This unsubscribe link is not valid.", code=ErrorCode.UNSUBSCRIBE_INVALID) from exc
    return str(payload.get("c", ""))


def unsubscribe(*, token: str, ip_address: str | None) -> None:
    """Turn the newsletter off for the customer a valid token names.

    Answers the same way whether that customer still exists, was already
    unsubscribed, or deleted the account; only a forged or damaged token fails.
    """
    customer_id = read_unsubscribe_token(token)
    handlers.get_newsletter_audience().unsubscribe(account_id=customer_id, ip_address=ip_address)


@transaction.atomic
def create_announcement(*, actor: Any, product_ids: list[Any], subject: str = "", intro: str = "") -> Announcement:
    """Record an announcement of published products; the worker sends it.

    Every product must be published (``ANNOUNCEMENT_PRODUCTS_INVALID`` names the
    others). The products are snapshotted as storefront cards now.
    """
    from core.nepal.text import normalize_unicode
    from inventory.services import published_product_cards

    wanted = list(dict.fromkeys(str(pk) for pk in product_ids))
    if not wanted or len(wanted) > ANNOUNCEMENT_MAX_PRODUCTS:
        raise NotificationsError(
            f"Choose between 1 and {ANNOUNCEMENT_MAX_PRODUCTS} products.",
            code=ErrorCode.ANNOUNCEMENT_PRODUCTS_INVALID,
        )
    cards = published_product_cards(wanted)
    found = {str(card["id"]) for card in cards}
    missing = [pk for pk in wanted if pk not in found]
    if missing:
        raise NotificationsError(
            "Only published products can be announced.",
            code=ErrorCode.ANNOUNCEMENT_PRODUCTS_INVALID,
            details={"product_ids": missing},
        )
    subject = " ".join(normalize_unicode(subject).split())[:ANNOUNCEMENT_SUBJECT_MAX]
    if not subject:
        subject = f"New at {_base_context()['store_name']}"
    announcement = Announcement.objects.create(
        created_by=actor if getattr(actor, "pk", None) else None,
        subject=subject,
        intro=normalize_unicode(intro).strip()[:ANNOUNCEMENT_INTRO_MAX],
        products=cards,
        audience_size=handlers.get_newsletter_audience().count(),
    )
    record_event(
        app_label="notifications",
        action="announcement_created",
        entity_type=_ANNOUNCEMENT,
        entity_id=str(announcement.id),
        actor_type="admin",
        actor_id=getattr(actor, "id", None),
        actor_label=getattr(actor, "username", ""),
        summary=f"Announcement of {len(cards)} product(s) to {announcement.audience_size} subscriber(s).",
    )
    return announcement


@transaction.atomic
def cancel_announcement(*, actor: Any, announcement: Announcement) -> Announcement:
    """Stop an announcement: no more recipients, and its unsent mail is cancelled."""
    announcement = Announcement.objects.select_for_update().get(pk=announcement.pk)
    unsent = OutboundEmail.objects.filter(
        entity_type=_ANNOUNCEMENT, entity_id=str(announcement.id), status=EmailStatus.QUEUED
    )
    finished = announcement.status == AnnouncementStatus.CANCELLED or (
        announcement.status == AnnouncementStatus.COMPLETED and not unsent.exists()
    )
    if finished:
        raise NotificationsError(
            "This announcement has already been sent or cancelled.",
            code=ErrorCode.ANNOUNCEMENT_NOT_CANCELLABLE,
        )
    cancelled = unsent.update(status=EmailStatus.CANCELLED, last_error="announcement cancelled")
    announcement.status = AnnouncementStatus.CANCELLED
    announcement.cancelled_at = timezone.now()
    announcement.save(update_fields=["status", "cancelled_at", "updated_at"])
    record_event(
        app_label="notifications",
        action="announcement_cancelled",
        entity_type=_ANNOUNCEMENT,
        entity_id=str(announcement.id),
        actor_type="admin",
        actor_id=getattr(actor, "id", None),
        actor_label=getattr(actor, "username", ""),
        summary=f"Announcement cancelled; {cancelled} unsent email(s) stopped.",
    )
    return announcement


def _announcement_context(announcement: Announcement, token: str) -> dict[str, Any]:
    products = []
    for card in announcement.products:
        image = card.get("primary_image") or {}
        products.append(
            {
                "name": card.get("name", ""),
                "brand": card.get("brand_name", ""),
                "price": card.get("price"),
                "url": f"{settings.STOREFRONT_BASE_URL}/products/{card.get('slug', '')}",
                "image_url": f"{settings.PUBLIC_API_BASE_URL}{image['url']}" if image.get("url") else "",
                "image_alt": image.get("alt_text", ""),
            }
        )
    return {
        "subject": announcement.subject,
        "intro": announcement.intro,
        "products": products,
        "unsubscribe_url": f"{settings.STOREFRONT_BASE_URL}/unsubscribe#token={token}",
    }


def _announcement_idempotency_key(announcement: Announcement, customer: Any) -> str:
    return f"announce:{announcement.id}:{customer.pk}"


def _announcement_row_fields(
    announcement: Announcement, customer: Any, base_context: dict[str, Any]
) -> dict[str, Any]:
    token = unsubscribe_token(customer.pk)
    return _rendered_email_fields(
        template_key=ANNOUNCEMENT_TEMPLATE,
        category=EmailCategory.MARKETING,
        to_email=customer.email,
        context=_announcement_context(announcement, token),
        idempotency_key=_announcement_idempotency_key(announcement, customer),
        account_type="customer",
        account_id=str(customer.pk),
        entity_type=_ANNOUNCEMENT,
        entity_id=str(announcement.id),
        delivery={"list_unsubscribe": f"{settings.PUBLIC_API_BASE_URL}/api/v1/notifications/unsubscribe/{token}/"},
        base_context=base_context,
    )


def _queue_announcement_chunk(announcement: Announcement, recipients: list[Any]) -> int:
    """Queue one email per recipient; a recipient whose address is not deliverable is skipped.

    Set-based: one query finds the recipients already queued (a chunk repeated
    after a crash), the rest are rendered in Python and written in one insert.
    An undeliverable address is caught before anything is written, so it costs
    that recipient only, not the chunk, and the address is never logged, only
    the customer id. The caller holds the announcement's row lock and every key
    names the announcement, so no other writer can insert these keys meanwhile;
    ``ignore_conflicts`` is a backstop, not the dedupe.
    """
    keys = {customer.pk: _announcement_idempotency_key(announcement, customer) for customer in recipients}
    already = set(
        OutboundEmail.objects.filter(idempotency_key__in=keys.values()).values_list("idempotency_key", flat=True)
    )
    base_context = _base_context()
    rows = []
    for customer in recipients:
        if keys[customer.pk] in already:
            continue
        try:
            rows.append(OutboundEmail(**_announcement_row_fields(announcement, customer, base_context)))
        except UndeliverableAddressError:
            logger.warning(
                "notifications: announcement %s skipped customer %s: address is not deliverable",
                announcement.id,
                customer.pk,
            )
    OutboundEmail.objects.bulk_create(rows, ignore_conflicts=True)
    return len(rows)


def expand_announcements(*, chunk: int = ANNOUNCEMENT_CHUNK) -> int:
    """Worker side: turn the next chunk of each live announcement's audience into outbox rows.

    At most one chunk per announcement per call, and none at all while
    ``ANNOUNCEMENT_BACKLOG_CHUNKS`` chunks of marketing mail are already queued:
    the fan-out waits for the worker to catch up rather than filling the outbox
    faster than it can send. Security and transactional mail are claimed ahead of
    marketing regardless (``claim_due``). The cursor makes the fan-out resumable
    after a crash, and the per-row idempotency key makes a repeated chunk
    harmless. Returns the rows queued.
    """
    backlog_limit = chunk * ANNOUNCEMENT_BACKLOG_CHUNKS
    backlog = selectors.count_queued_marketing()
    queued = 0
    live = [AnnouncementStatus.QUEUED, AnnouncementStatus.SENDING]
    for announcement_id in Announcement.objects.filter(status__in=live).values_list("id", flat=True):
        if backlog >= backlog_limit:
            break
        with transaction.atomic():
            announcement = (
                Announcement.objects.select_for_update(skip_locked=True)
                .filter(pk=announcement_id, status__in=live)
                .first()
            )
            if announcement is None:
                continue
            audience = handlers.get_newsletter_audience()
            recipients = list(audience.recipients(after_pk=announcement.cursor or None, limit=chunk))
            added = _queue_announcement_chunk(announcement, recipients)
            if recipients:
                announcement.cursor = str(recipients[-1].pk)
            announcement.queued_count += added
            if len(recipients) < chunk:
                announcement.status = AnnouncementStatus.COMPLETED
                announcement.completed_at = timezone.now()
            else:
                announcement.status = AnnouncementStatus.SENDING
            announcement.save(update_fields=["cursor", "queued_count", "status", "completed_at", "updated_at"])
            queued += added
            backlog += added
    return queued
