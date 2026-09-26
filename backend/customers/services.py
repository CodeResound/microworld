"""Business logic for the customers app.

Services receive validated data only, own every write, and wrap multi-table
writes in ``atomic()`` (§6). Customer self-service actions land in the
``ActivityEvent`` log; staff actions (block/restore/moderation) additionally
emit to the central audit (`audit.services.record_event`).
"""

from __future__ import annotations

import hashlib
import secrets
from typing import Any

from audit.services import record_event
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from inventory.constants import ProductStatus
from inventory.models import Product
from rest_framework_simplejwt.tokens import AccessToken

from customers.constants import (
    CLAIM_CUSTOMER_ID,
    CLAIM_CUSTOMER_SESSION_ID,
    CLAIM_TOKEN_KIND,
    LOCKOUT_COOLOFF_MINUTES,
    LOCKOUT_FAILURE_LIMIT,
    MAX_ADDRESSES_PER_CUSTOMER,
    REFRESH_TOKEN_BYTES,
    TOKEN_KIND_CUSTOMER,
    ActivityEventType,
    ErrorCode,
    ReviewStatus,
    SessionRevocationReason,
)
from customers.exceptions import AuthError, RuleError
from customers.models import (
    ActivityEvent,
    Address,
    Customer,
    CustomerSession,
    Review,
    WishlistItem,
)
from customers.selectors import (
    get_active_session_by_refresh_hash_for_update,
    get_customer_by_email,
    get_session_by_refresh_hash,
)


def _hash_refresh(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _staff_audit(actor: Any, action: str, customer: Customer, summary: str, **extra: Any) -> None:
    record_event(
        app_label="customers",
        action=action,
        entity_type="customer",
        entity_id=str(customer.id),
        actor_type="admin",
        actor_id=getattr(actor, "id", None),
        actor_label=getattr(actor, "username", ""),
        summary=summary,
        **extra,
    )


def log_activity(
    *,
    customer: Customer,
    event_type: str,
    product: Product | None = None,
    search_query: str = "",
    metadata: dict[str, Any] | None = None,
) -> ActivityEvent:
    """Append one behaviour event (the preference log; append-only)."""
    return ActivityEvent.objects.create(
        customer=customer,
        event_type=event_type,
        product=product,
        search_query=search_query,
        metadata=metadata or {},
    )


# ---------------------------------------------------------------------------
# Registration / login / sessions
# ---------------------------------------------------------------------------


def _validate_password_strength(raw_password: str) -> None:
    try:
        validate_password(raw_password)
    except DjangoValidationError as exc:
        raise AuthError("; ".join(exc.messages), code=ErrorCode.PASSWORD_WEAK) from exc


@transaction.atomic
def register_customer(*, email: str, password: str, name: str, **extra: Any) -> Customer:
    email = email.strip().lower()
    if get_customer_by_email(email) is not None:
        raise RuleError("An account with this email already exists.", code=ErrorCode.EMAIL_TAKEN)
    _validate_password_strength(password)
    customer = Customer.objects.create(email=email, password=make_password(password), name=name, **extra)
    log_activity(
        customer=customer,
        event_type=ActivityEventType.CONSENT_CHANGED,
        metadata={
            "newsletter_opt_in": customer.newsletter_opt_in,
            "marketing_opt_in": customer.marketing_opt_in,
            "note": "initial consents at registration",
        },
    )
    return customer


def build_customer_access_token(customer: Customer, session: CustomerSession) -> str:
    """Signed access JWT with customer-only claims (disjoint from staff claims)."""
    token = AccessToken()
    token[CLAIM_TOKEN_KIND] = TOKEN_KIND_CUSTOMER
    token[CLAIM_CUSTOMER_ID] = str(customer.id)
    token[CLAIM_CUSTOMER_SESSION_ID] = str(session.id)
    return str(token)


def _session_lifetimes() -> tuple[Any, Any]:
    now = timezone.now()
    return now + settings.AUTH_SESSION_IDLE_LIFETIME, now + settings.AUTH_SESSION_ABSOLUTE_LIFETIME


def revoke_session(session: CustomerSession, reason: str) -> None:
    if not session.is_active:
        return
    session.is_active = False
    session.revoked_at = timezone.now()
    session.revoked_reason = reason
    session.save(update_fields=["is_active", "revoked_at", "revoked_reason", "updated_at"])


def revoke_all_sessions(customer: Customer, reason: str) -> int:
    count = 0
    for session in CustomerSession.objects.filter(customer=customer, is_active=True):
        revoke_session(session, reason)
        count += 1
    return count


@transaction.atomic
def issue_customer_session(
    *,
    customer: Customer,
    device_id: str,
    device_name: str = "",
    ip_address: str | None = None,
    user_agent: str = "",
    family_id: Any | None = None,
) -> tuple[CustomerSession, str]:
    """Create a device-bound session. Re-login on a device replaces its session;
    a device beyond ``CUSTOMER_MAX_ACTIVE_DEVICES`` evicts the least-recently
    used one (shoppers are never refused a new phone)."""
    existing = CustomerSession.objects.filter(customer=customer, device_id=device_id, is_active=True).first()
    if existing is not None:
        revoke_session(existing, SessionRevocationReason.REPLACED_SAME_DEVICE)
    active = CustomerSession.objects.filter(customer=customer, is_active=True).order_by("last_used_at")
    overflow = active.count() - settings.CUSTOMER_MAX_ACTIVE_DEVICES + 1
    if overflow > 0:
        for stale in active[:overflow]:
            revoke_session(stale, SessionRevocationReason.DEVICE_LIMIT)
    raw_refresh = secrets.token_urlsafe(REFRESH_TOKEN_BYTES)
    idle_expires_at, expires_at = _session_lifetimes()
    now = timezone.now()
    session_kwargs: dict[str, Any] = {
        "customer": customer,
        "device_id": device_id,
        "device_name": device_name,
        "refresh_token_hash": _hash_refresh(raw_refresh),
        "is_active": True,
        "expires_at": expires_at,
        "idle_expires_at": idle_expires_at,
        "last_used_at": now,
        "ip_address": ip_address,
        "user_agent": user_agent[:255],
    }
    if family_id is not None:
        session_kwargs["family_id"] = family_id
    session = CustomerSession.objects.create(**session_kwargs)
    return session, raw_refresh


def login_customer(
    *,
    email: str,
    password: str,
    device_id: str,
    device_name: str = "",
    ip_address: str | None = None,
    user_agent: str = "",
) -> tuple[Customer, CustomerSession, str, str]:
    """Verify credentials under the lockout rules; returns (customer, session,
    access_token, raw_refresh_token).

    Deliberately NOT wrapped in ``atomic()`` as a whole: the failure-path
    writes (the lockout counter) must COMMIT even though the call ends in a
    raise — an exception inside one enclosing transaction would roll the
    counter back and the lockout could never engage. Only the success path
    (profile update + session issue + activity row) is atomic.
    """
    customer = get_customer_by_email(email)
    if customer is None:
        # Equalize work vs a real account before failing (no enumeration timing).
        check_password(password, make_password("timing-equalizer"))
        raise AuthError("Invalid email or password.", code=ErrorCode.CREDENTIALS_INVALID)
    now = timezone.now()
    if customer.lockout_until is not None and now < customer.lockout_until:
        raise AuthError("Too many failed attempts; try again later.", code=ErrorCode.ACCOUNT_LOCKED)
    if not check_password(password, customer.password):
        # Increment in the database, not in Python. Read-modify-write here meant
        # N parallel wrong-password attempts all read the same count and wrote
        # back the same +1, so the limiter was defeated simply by issuing the
        # guesses concurrently. See docs/DEBUG_HISTORY.md (2026-08-18).
        Customer.objects.filter(pk=customer.pk).update(failed_login_count=F("failed_login_count") + 1, updated_at=now)
        customer.refresh_from_db(fields=["failed_login_count"])
        if customer.failed_login_count >= LOCKOUT_FAILURE_LIMIT:
            customer.lockout_until = now + timezone.timedelta(minutes=LOCKOUT_COOLOFF_MINUTES)
            customer.failed_login_count = 0
            Customer.objects.filter(pk=customer.pk).update(
                failed_login_count=0, lockout_until=customer.lockout_until, updated_at=now
            )
        raise AuthError("Invalid email or password.", code=ErrorCode.CREDENTIALS_INVALID)
    if not customer.is_active:
        raise AuthError("This account has been blocked.", code=ErrorCode.ACCOUNT_BLOCKED)
    with transaction.atomic():
        customer.failed_login_count = 0
        customer.lockout_until = None
        customer.last_login_at = now
        customer.save(update_fields=["failed_login_count", "lockout_until", "last_login_at", "updated_at"])
        session, raw_refresh = issue_customer_session(
            customer=customer,
            device_id=device_id,
            device_name=device_name,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        log_activity(customer=customer, event_type=ActivityEventType.LOGIN)
    return customer, session, build_customer_access_token(customer, session), raw_refresh


def refresh_customer_session(*, raw_refresh: str) -> tuple[Customer, CustomerSession, str, str]:
    """Rotate a refresh token; reuse of a retired token revokes the whole family.

    The failure-path revocations (family revocation on reuse, blocked/expired
    cleanup) must COMMIT even though the call ends in a raise, so no exception
    is raised inside the ``atomic()`` block — failures are recorded there and
    raised after it commits.
    """
    refresh_hash = _hash_refresh(raw_refresh)
    failure: AuthError | None = None
    with transaction.atomic():
        session = get_active_session_by_refresh_hash_for_update(refresh_hash)
        if session is None:
            stale = get_session_by_refresh_hash(refresh_hash)
            if stale is not None:
                for family_session in CustomerSession.objects.filter(family_id=stale.family_id, is_active=True):
                    revoke_session(family_session, SessionRevocationReason.ROTATED_REUSE)
                failure = AuthError("Refresh token reuse detected.", code=ErrorCode.REFRESH_REUSED)
            else:
                failure = AuthError("Refresh token is invalid.", code=ErrorCode.REFRESH_INVALID)
        else:
            now = timezone.now()
            customer = session.customer
            if now >= session.expires_at or now >= session.idle_expires_at:
                revoke_session(session, SessionRevocationReason.ROTATED)
                failure = AuthError("Session has expired.", code=ErrorCode.REFRESH_INVALID)
            elif not customer.is_active:
                revoke_session(session, SessionRevocationReason.BLOCKED)
                failure = AuthError("This account has been blocked.", code=ErrorCode.ACCOUNT_BLOCKED)
            else:
                revoke_session(session, SessionRevocationReason.ROTATED)
                new_session, raw_new_refresh = issue_customer_session(
                    customer=customer,
                    device_id=session.device_id,
                    device_name=session.device_name,
                    ip_address=session.ip_address,
                    user_agent=session.user_agent,
                    family_id=session.family_id,
                )
                return (
                    customer,
                    new_session,
                    build_customer_access_token(customer, new_session),
                    raw_new_refresh,
                )
    raise failure


def logout_customer(*, session: CustomerSession) -> None:
    revoke_session(session, SessionRevocationReason.LOGOUT)


@transaction.atomic
def change_password(*, customer: Customer, current_password: str, new_password: str) -> None:
    if not check_password(current_password, customer.password):
        raise AuthError("Current password is incorrect.", code=ErrorCode.PASSWORD_INCORRECT)
    _validate_password_strength(new_password)
    customer.password = make_password(new_password)
    customer.password_changed_at = timezone.now()
    customer.save(update_fields=["password", "password_changed_at", "updated_at"])
    revoke_all_sessions(customer, SessionRevocationReason.PASSWORD_CHANGE)


# ---------------------------------------------------------------------------
# Profile / consents
# ---------------------------------------------------------------------------

_CONSENT_FIELDS = ("newsletter_opt_in", "marketing_opt_in", "preferred_channel")


@transaction.atomic
def update_profile(*, customer: Customer, **data: Any) -> Customer:
    """Update profile + consents; every consent change is logged (provable opt-in)."""
    consent_changes: dict[str, Any] = {}
    for field in _CONSENT_FIELDS:
        if field in data and data[field] != getattr(customer, field):
            consent_changes[field] = {"from": getattr(customer, field), "to": data[field]}
    for field, value in data.items():
        setattr(customer, field, value)
    customer.save()
    if consent_changes:
        log_activity(customer=customer, event_type=ActivityEventType.CONSENT_CHANGED, metadata=consent_changes)
    return customer


# ---------------------------------------------------------------------------
# Addresses
# ---------------------------------------------------------------------------


@transaction.atomic
def create_address(*, customer: Customer, **data: Any) -> Address:
    if customer.addresses.count() >= MAX_ADDRESSES_PER_CUSTOMER:
        raise RuleError(
            f"At most {MAX_ADDRESSES_PER_CUSTOMER} addresses are allowed.",
            code=ErrorCode.ADDRESS_LIMIT_REACHED,
        )
    if not customer.addresses.exists():
        data["is_default_shipping"] = True
        data["is_default_billing"] = True
    else:
        if data.get("is_default_shipping"):
            customer.addresses.filter(is_default_shipping=True).update(is_default_shipping=False)
        if data.get("is_default_billing"):
            customer.addresses.filter(is_default_billing=True).update(is_default_billing=False)
    return Address.objects.create(customer=customer, **data)


@transaction.atomic
def update_address(*, customer: Customer, address: Address, **data: Any) -> Address:
    if data.get("is_default_shipping"):
        customer.addresses.exclude(pk=address.pk).filter(is_default_shipping=True).update(is_default_shipping=False)
    if data.get("is_default_billing"):
        customer.addresses.exclude(pk=address.pk).filter(is_default_billing=True).update(is_default_billing=False)
    for field, value in data.items():
        setattr(address, field, value)
    address.save()
    return address


def delete_address(*, address: Address) -> None:
    address.delete()


# ---------------------------------------------------------------------------
# Wishlist
# ---------------------------------------------------------------------------


@transaction.atomic
def add_to_wishlist(*, customer: Customer, product: Product) -> WishlistItem:
    if product.status != ProductStatus.PUBLISHED:
        raise RuleError("This product is not available.", code=ErrorCode.WISHLIST_PRODUCT_UNAVAILABLE)
    if customer.wishlist_items.filter(product=product).exists():
        raise RuleError("Already on the wishlist.", code=ErrorCode.WISHLIST_DUPLICATE)
    item = WishlistItem.objects.create(customer=customer, product=product)
    log_activity(customer=customer, event_type=ActivityEventType.WISHLIST_ADDED, product=product)
    return item


@transaction.atomic
def remove_from_wishlist(*, customer: Customer, item: WishlistItem) -> None:
    product = item.product
    item.delete()
    log_activity(customer=customer, event_type=ActivityEventType.WISHLIST_REMOVED, product=product)


# ---------------------------------------------------------------------------
# Reviews
# ---------------------------------------------------------------------------


@transaction.atomic
def submit_review(*, customer: Customer, product: Product, **data: Any) -> Review:
    if product.status != ProductStatus.PUBLISHED:
        raise RuleError("This product cannot be reviewed.", code=ErrorCode.REVIEW_PRODUCT_UNAVAILABLE)
    if customer.reviews.filter(product=product).exists():
        raise RuleError(
            "You have already reviewed this product — edit your review instead.",
            code=ErrorCode.REVIEW_DUPLICATE,
        )
    review = Review.objects.create(customer=customer, product=product, **data)
    log_activity(customer=customer, event_type=ActivityEventType.REVIEW_SUBMITTED, product=product)
    return review


@transaction.atomic
def edit_review(*, customer: Customer, review: Review, **data: Any) -> Review:
    """Editing resets moderation: the changed text must be re-approved."""
    for field, value in data.items():
        setattr(review, field, value)
    review.status = ReviewStatus.PENDING
    review.is_edited = True
    review.edited_at = timezone.now()
    review.moderated_by = None
    review.moderated_at = None
    review.moderation_note = ""
    review.save()
    return review


def delete_review(*, review: Review) -> None:
    review.delete()


@transaction.atomic
def moderate_review(*, actor: Any, review: Review, approve: bool, note: str = "") -> Review:
    if review.status != ReviewStatus.PENDING:
        raise RuleError("Only a pending review can be moderated.", code=ErrorCode.REVIEW_STATUS_INVALID)
    review.status = ReviewStatus.PUBLISHED if approve else ReviewStatus.REJECTED
    review.moderated_by = actor
    review.moderated_at = timezone.now()
    review.moderation_note = note
    review.save(update_fields=["status", "moderated_by", "moderated_at", "moderation_note", "updated_at"])
    _staff_audit(
        actor,
        "review_moderated",
        review.customer,
        f"{'Published' if approve else 'Rejected'} review on '{review.product.name}'.",
        metadata={"review_id": str(review.id), "decision": review.status},
    )
    return review


# ---------------------------------------------------------------------------
# Admin oversight
# ---------------------------------------------------------------------------


@transaction.atomic
def block_customer(*, actor: Any, customer: Customer, reason: str) -> Customer:
    if not customer.is_active:
        raise RuleError("Customer is already blocked.", code=ErrorCode.CUSTOMER_ALREADY_BLOCKED)
    customer.is_active = False
    customer.blocked_reason = reason
    customer.save(update_fields=["is_active", "blocked_reason", "updated_at"])
    revoke_all_sessions(customer, SessionRevocationReason.BLOCKED)
    _staff_audit(actor, "customer_blocked", customer, f"Blocked customer '{customer.email}'.", reason=reason)
    return customer


@transaction.atomic
def restore_customer(*, actor: Any, customer: Customer, reason: str = "") -> Customer:
    if customer.is_active:
        raise RuleError("Customer is not blocked.", code=ErrorCode.CUSTOMER_NOT_BLOCKED)
    customer.is_active = True
    customer.blocked_reason = ""
    customer.failed_login_count = 0
    customer.lockout_until = None
    customer.save(update_fields=["is_active", "blocked_reason", "failed_login_count", "lockout_until", "updated_at"])
    _staff_audit(actor, "customer_restored", customer, f"Restored customer '{customer.email}'.", reason=reason)
    return customer


def prune_activity_events(*, older_than_days: int) -> int:
    """Retention enforcement (the one sanctioned ActivityEvent delete path)."""
    cutoff = timezone.now() - timezone.timedelta(days=older_than_days)
    deleted, _ = ActivityEvent.objects.filter(created_at__lt=cutoff).delete()
    return deleted
