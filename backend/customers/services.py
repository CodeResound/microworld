"""Business logic for the customers app.

Services receive validated data only, own every write, and wrap multi-table
writes in ``atomic()`` (§6). Customer self-service actions land in the
``ActivityEvent`` log; staff actions (block/restore/moderation) additionally
emit to the central audit (`audit.services.record_event`).
"""

from __future__ import annotations

import functools
import hashlib
import secrets
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, NoReturn

from audit.services import record_event
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import F, ProtectedError, RestrictedError
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from inventory.models import Product, ProductVariant
from inventory.selectors import is_product_publicly_visible
from inventory.services import refresh_product_rating
from notifications import services as mail
from notifications.constants import EmailCategory
from rest_framework_simplejwt.tokens import AccessToken

from customers.constants import (
    CHALLENGES_PER_HOUR,
    CLAIM_CUSTOMER_ID,
    CLAIM_CUSTOMER_SESSION_ID,
    CLAIM_TOKEN_KIND,
    CODE_DIGITS,
    CODE_FAILURE_LIMIT,
    CODE_FAILURE_WINDOW,
    CODE_MAX_ATTEMPTS,
    CODE_TTL,
    CONSENT_WORDING_VERSION,
    DELETED_EMAIL_DOMAIN,
    DELETED_NAME,
    EMAIL_TOKEN_BYTES,
    LOCKOUT_COOLOFF_MINUTES,
    LOCKOUT_FAILURE_LIMIT,
    MAIL_ACCOUNT_EXISTS,
    MAIL_CODE,
    MAIL_EMAIL_CHANGE_NOTICE,
    MAIL_NOTICE,
    MAIL_PASSWORD_RESET,
    MAIL_SECRET_PURPOSES,
    MAIL_VERIFY_EMAIL,
    MAX_ADDRESSES_PER_CUSTOMER,
    MAX_RESENDS_PER_CHALLENGE,
    RECOVERY_PASSWORD_RESET,
    REFRESH_TOKEN_BYTES,
    SESSION_RETENTION_AFTER_EXPIRY,
    STOCK_ALERT_TEMPLATE,
    TOKEN_KIND_CUSTOMER,
    TRUST_SECRET_BYTES,
    TRUSTED_DEVICE_TTL,
    UNKNOWN_LOGIN_FAILURE_TTL,
    UNVERIFIED_PURGE_AFTER,
    ActivityEventType,
    ChallengePurpose,
    ErrorCode,
    Gender,
    NoticeKind,
    PreferredChannel,
    ReviewStatus,
    SessionRevocationReason,
    TokenPurpose,
)
from customers.exceptions import AccountLockedError, AuthError, DeletionBlockedError, OtpRequiredError, RuleError
from customers.models import (
    ActivityEvent,
    Address,
    Customer,
    CustomerSession,
    CustomerToken,
    EmailChallenge,
    Review,
    StockAlert,
    TrustedDevice,
    WishlistItem,
)
from customers.selectors import (
    count_addresses,
    count_challenges_opened_since,
    customer_email_in_use,
    get_active_family_sessions,
    get_active_session_by_refresh_hash_for_update,
    get_active_session_for_device,
    get_challenge,
    get_customer_by_email,
    get_live_session_row,
    get_live_session_rows,
    get_rating_summary,
    get_session_by_refresh_hash,
    get_squatted_accounts,
    get_stock_alerts_ready,
    get_trusted_device_by_secret_hash,
    has_reviewed,
    is_on_wishlist,
    lock_challenge_for_update,
    lock_customer_for_update,
    lock_pending_stock_alert,
    lock_review_for_update,
    lock_token_for_update,
)


def _iso(moment: datetime) -> str:
    """The API's ISO form for a timestamp (DRF renders UTC as "Z")."""
    return moment.isoformat().replace("+00:00", "Z")


def sha256_hex(raw: str) -> str:
    """The stored form of every opaque secret this app hands out — refresh
    tokens, trusted-device secrets, emailed link tokens: SHA-256, hex. The one
    helper for all three (until 2026-09-27 there were three copies and a fourth
    in ``selectors``)."""
    return hashlib.sha256(raw.encode()).hexdigest()


def _claim_slot(prefix: str, limit: int, timeout: timedelta) -> int | None:
    """Claim the first free numbered cache slot under ``prefix``; None when all ``limit`` are held.

    A counter that is safe under concurrency on every cache backend: ``add`` only
    succeeds for an absent key (the database cache enforces it with the table's
    unique key, Redis with ``SET NX``), so two parallel requests never claim the
    same slot. ``incr`` is a read-modify-write on the database cache and would
    lose counts exactly as the pre-2026-08-18 lockout did. Each slot expires on
    its own, which makes a sliding window.
    """
    seconds = int(timeout.total_seconds())
    for index in range(max(limit, 0)):
        if cache.add(f"{prefix}:{index}", 1, seconds):
            return index
    return None


def _slots_held(prefix: str, limit: int) -> int:
    return len(cache.get_many([f"{prefix}:{index}" for index in range(limit)]))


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


def _consent_provenance(ip_address: str | None) -> dict[str, Any]:
    """What the store must be able to show about a consent change: where and what wording."""
    return {"ip_address": ip_address, "wording_version": CONSENT_WORDING_VERSION}


@transaction.atomic
def create_customer_account(
    *, email: str, password_hash: str, name: str, ip_address: str | None = None, **extra: Any
) -> Customer:
    """Insert the customer and its initial consent record. Sends nothing.

    ``register_customer`` wraps this for the public endpoint; the demo seed and
    tests call it directly. Raises ``IntegrityError`` if the email is taken.
    """
    customer = Customer.objects.create(email=email.strip().lower(), password=password_hash, name=name, **extra)
    log_activity(
        customer=customer,
        event_type=ActivityEventType.CONSENT_CHANGED,
        metadata={
            "newsletter_opt_in": customer.newsletter_opt_in,
            "marketing_opt_in": customer.marketing_opt_in,
            "note": "initial consents at registration",
            **_consent_provenance(ip_address),
        },
    )
    return customer


def register_customer(
    *, email: str, password: str, name: str, ip_address: str | None = None, **extra: Any
) -> Customer | None:
    """Public registration that never reveals whether the address is taken.

    A new address gets an account and a verification link; an address that
    already has an account gets a "you already have an account" email and
    nothing else changes. The password is hashed either way, so both paths cost
    the same. Returns the new customer, or ``None`` when the address was taken.
    Raises ``AuthError`` (``PASSWORD_WEAK``) before anything else.
    """
    email = email.strip().lower()
    _validate_password_strength(password)
    password_hash = make_password(password)
    existing = get_customer_by_email(email)
    if existing is None:
        try:
            with transaction.atomic():
                customer = create_customer_account(
                    email=email, password_hash=password_hash, name=name, ip_address=ip_address, **extra
                )
                _queue_secret(customer, MAIL_VERIFY_EMAIL, {"email": email})
            return customer
        except IntegrityError:
            existing = get_customer_by_email(email)  # a concurrent registration won
    if existing is not None:
        _queue_secret(existing, MAIL_ACCOUNT_EXISTS, {}, ttl=timedelta(hours=24))
    return None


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


def sign_out_session(*, customer: Customer, session_id: Any) -> bool:
    """End one of the customer's own live sessions (any device, the current one
    included). False when no such live session belongs to the customer."""
    session = get_live_session_row(customer, session_id)
    if session is None:
        return False
    revoke_session(session, SessionRevocationReason.LOGOUT)
    return True


def sign_out_other_sessions(*, customer: Customer, current_session_id: Any) -> int:
    """End every live session of the customer except the one making the request."""
    count = 0
    for session in get_live_session_rows(customer).exclude(pk=current_session_id):
        revoke_session(session, SessionRevocationReason.LOGOUT)
        count += 1
    return count


def revoke_all_sessions(customer: Customer, reason: str) -> int:
    count = 0
    for session in get_live_session_rows(customer):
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
    auth_time: datetime | None = None,
    expires_at: datetime | None = None,
) -> tuple[CustomerSession, str]:
    """Create a device-bound session. Re-login on a device replaces its session;
    a device beyond ``CUSTOMER_MAX_ACTIVE_DEVICES`` evicts the least-recently
    used one (shoppers are never refused a new phone).

    ``expires_at`` is passed by rotation to carry the sign-in's absolute expiry
    forward; a new sign-in leaves it out and gets a fresh one. The idle expiry
    is always renewed.

    Two sign-ins on one device at once (or a sign-in racing that device's
    refresh) can both miss the other's new session, and the second insert then
    hits the one-active-session-per-device constraint. The insert runs in a
    savepoint: on that collision the session committed meanwhile is replaced,
    as a re-login would, and the insert is tried once more; a second collision
    is ``CUSTOMERS_SESSION_CONFLICT``. Until 2026-09-27 the collision was a 500.
    """
    existing = get_active_session_for_device(customer, device_id)
    if existing is not None:
        revoke_session(existing, SessionRevocationReason.REPLACED_SAME_DEVICE)
    active = get_live_session_rows(customer)
    overflow = active.count() - settings.CUSTOMER_MAX_ACTIVE_DEVICES + 1
    if overflow > 0:
        for stale in active[:overflow]:
            revoke_session(stale, SessionRevocationReason.DEVICE_LIMIT)
    raw_refresh = secrets.token_urlsafe(REFRESH_TOKEN_BYTES)
    idle_expires_at, fresh_expires_at = _session_lifetimes()
    if expires_at is None:
        expires_at = fresh_expires_at
    now = timezone.now()
    session_kwargs: dict[str, Any] = {
        "customer": customer,
        "device_id": device_id,
        "device_name": device_name,
        "refresh_token_hash": sha256_hex(raw_refresh),
        "is_active": True,
        "expires_at": expires_at,
        "idle_expires_at": idle_expires_at,
        "last_used_at": now,
        "auth_time": auth_time or now,
        "ip_address": ip_address,
        "user_agent": user_agent[:255],
    }
    if family_id is not None:
        session_kwargs["family_id"] = family_id
    try:
        with transaction.atomic():
            return CustomerSession.objects.create(**session_kwargs), raw_refresh
    except IntegrityError:
        pass
    concurrent = get_active_session_for_device(customer, device_id)
    if concurrent is not None:
        revoke_session(concurrent, SessionRevocationReason.REPLACED_SAME_DEVICE)
    try:
        with transaction.atomic():
            return CustomerSession.objects.create(**session_kwargs), raw_refresh
    except IntegrityError:
        raise RuleError(
            "Another sign-in on this device is in progress. Try again.", code=ErrorCode.SESSION_CONFLICT
        ) from None


def session_predates_password_change(session: CustomerSession, customer: Customer) -> bool:
    """True when the session's credentials were proven before the last password change.

    Uses ``auth_time``, which rotation carries forward, so a session rotated
    after a reset from an older login is refused too.
    """
    if customer.password_changed_at is None:
        return False
    return (session.auth_time or session.created_at) < customer.password_changed_at


def _complete_login(
    customer: Customer, *, device_id: str, device_name: str, ip_address: str | None, user_agent: str
) -> tuple[CustomerSession, str, str]:
    """The success path shared by a trusted-device login and a confirmed code."""
    with transaction.atomic():
        now = timezone.now()
        customer.failed_login_count = 0
        customer.lockout_until = None
        customer.otp_failures = 0
        customer.otp_failures_since = None
        customer.last_login_at = now
        customer.save(
            update_fields=[
                "failed_login_count",
                "lockout_until",
                "otp_failures",
                "otp_failures_since",
                "last_login_at",
                "updated_at",
            ]
        )
        session, raw_refresh = issue_customer_session(
            customer=customer,
            device_id=device_id,
            device_name=device_name,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        log_activity(customer=customer, event_type=ActivityEventType.LOGIN)
    return session, build_customer_access_token(customer, session), raw_refresh


@functools.cache
def _dummy_password_hash() -> str:
    """One throwaway hash, made on first use and kept for the process.

    An unknown email is checked against it, so it costs one ``check_password``
    like a real account. Until 2026-09-27 it cost a ``make_password`` as well —
    two hashes against one, a timing oracle for which addresses have accounts.
    """
    return make_password(secrets.token_urlsafe(32))


def _unknown_login_key(email: str) -> str:
    """The cache key for an email with no account: a keyed hash, never the address."""
    digest = salted_hmac("customers.unknown_login", email.strip().lower(), algorithm="sha256").hexdigest()
    return f"customers:unknown_login:{digest}"


def _fail_unknown_login(email: str, password: str, now: datetime) -> NoReturn:
    """Refuse an email with no account exactly as a real account is refused.

    Same order of checks and the same answers: a lock in force is refused
    before the password is looked at, then one hash is checked, the failure
    counted, and the fifth in a row locks the address for the same 15 minutes
    with the same ``CUSTOMERS_ACCOUNT_LOCKED``. Without this, five wrong
    passwords told an attacker whether the address had an account.
    """
    key = _unknown_login_key(email)
    locked_until = cache.get(f"{key}:lock")
    if locked_until is not None and now < locked_until:
        raise AccountLockedError(_iso(locked_until))
    check_password(password, _dummy_password_hash())
    slot = _claim_slot(f"{key}:fail", LOCKOUT_FAILURE_LIMIT, UNKNOWN_LOGIN_FAILURE_TTL)
    if slot is None or slot + 1 >= LOCKOUT_FAILURE_LIMIT:
        cooloff = timedelta(minutes=LOCKOUT_COOLOFF_MINUTES)
        # One second of slack: the database cache stores whole-second expiries.
        cache.set(f"{key}:lock", now + cooloff, int(cooloff.total_seconds()) + 1)
        cache.delete_many([f"{key}:fail:{index}" for index in range(LOCKOUT_FAILURE_LIMIT)])
    raise AuthError("Invalid email or password.", code=ErrorCode.CREDENTIALS_INVALID)


def login_customer(
    *,
    email: str,
    password: str,
    device_id: str,
    device_name: str = "",
    trust_secret: str = "",
    ip_address: str | None = None,
    user_agent: str = "",
) -> tuple[Customer, CustomerSession, str, str]:
    """Verify credentials under the lockout rules; returns (customer, session,
    access_token, raw_refresh_token).

    A correct password is not enough on a device the customer has not trusted,
    or on any device when they asked for a code every time: then a code is
    emailed and ``OtpRequiredError`` carries the challenge id. A blocked account is
    refused before any code is sent. The lockout counter and ``last_login_at``
    are reset only when a session is actually issued.

    Deliberately NOT wrapped in ``atomic()`` as a whole: the failure-path
    writes (the lockout counter, the challenge) must COMMIT even though the call
    ends in a raise — an exception inside one enclosing transaction would roll
    them back.

    An email with no account is refused by ``_fail_unknown_login`` with the
    same work, answers and lockout as a real one, so neither the response nor
    its timing says whether the address has an account.
    """
    customer = get_customer_by_email(email)
    now = timezone.now()
    if customer is None:
        _fail_unknown_login(email, password, now)
    if customer.lockout_until is not None and now < customer.lockout_until:
        raise AccountLockedError(_iso(customer.lockout_until))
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
    device = (
        None
        if customer.always_require_otp or not trust_secret
        else get_trusted_device_by_secret_hash(customer, device_id, sha256_hex(trust_secret))
    )
    if device is None:
        challenge = open_challenge(
            customer=customer, purpose=ChallengePurpose.LOGIN, device_id=device_id, device_name=device_name
        )
        # Same ISO form as every other timestamp in the API (DRF renders UTC as "Z").
        raise OtpRequiredError(str(challenge.id), _iso(challenge.expires_at))
    TrustedDevice.objects.filter(pk=device.pk).update(last_seen_at=now)
    session, access, raw_refresh = _complete_login(
        customer, device_id=device_id, device_name=device_name, ip_address=ip_address, user_agent=user_agent
    )
    return customer, session, access, raw_refresh


def verify_login_code(
    *,
    challenge_id: Any,
    code: str,
    device_id: str,
    trust_device: bool = False,
    ip_address: str | None = None,
    user_agent: str = "",
) -> tuple[Customer, CustomerSession, str, str, str | None]:
    """Finish a login with its emailed code; returns (customer, session, access,
    refresh, trust_secret or None).

    The code must come from the device that asked for it. Entering it proves the
    inbox, so it also verifies the email it was sent to. With ``trust_device``
    the device may skip the code for 90 days; the returned secret is its proof.
    """
    challenge = _check_code(challenge_id=challenge_id, code=code, purpose=ChallengePurpose.LOGIN, device_id=device_id)
    customer = challenge.customer
    _mark_verified_by_code(customer, challenge)
    session, access, raw_refresh = _complete_login(
        customer,
        device_id=challenge.device_id,
        device_name=challenge.device_name,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    secret = _trust_device(customer, challenge.device_id, challenge.device_name) if trust_device else None
    return customer, session, access, raw_refresh, secret


def refresh_customer_session(*, raw_refresh: str) -> tuple[Customer, CustomerSession, str, str]:
    """Rotate a refresh token; reuse of a retired token revokes the whole family.

    Reuse means a token retired *by rotation* (``rotated``) presented again —
    the one case where two holders of one token exist. A token whose session
    ended any other way (sign-out, eviction, expiry, a password change) is
    simply invalid, as on the staff surface. Until 2026-09-27 every inactive
    token counted as reuse, and an expired session was recorded as ``rotated``.

    The failure-path revocations (family revocation on reuse, blocked/expired
    cleanup) must COMMIT even though the call ends in a raise, so no exception
    is raised inside the ``atomic()`` block — failures are recorded there and
    raised after it commits.
    """
    refresh_hash = sha256_hex(raw_refresh)
    failure: AuthError | None = None
    with transaction.atomic():
        session = get_active_session_by_refresh_hash_for_update(refresh_hash)
        if session is None:
            stale = get_session_by_refresh_hash(refresh_hash)
            if stale is not None and stale.revoked_reason == SessionRevocationReason.ROTATED:
                for family_session in get_active_family_sessions(stale.family_id):
                    revoke_session(family_session, SessionRevocationReason.ROTATED_REUSE)
                failure = AuthError("Refresh token reuse detected.", code=ErrorCode.REFRESH_REUSED)
            else:
                failure = AuthError("Refresh token is invalid.", code=ErrorCode.REFRESH_INVALID)
        else:
            now = timezone.now()
            customer = session.customer
            if now >= session.expires_at or now >= session.idle_expires_at:
                revoke_session(session, SessionRevocationReason.EXPIRED)
                failure = AuthError("Session has expired.", code=ErrorCode.REFRESH_INVALID)
            elif not customer.is_active:
                revoke_session(session, SessionRevocationReason.BLOCKED)
                failure = AuthError("This account has been blocked.", code=ErrorCode.ACCOUNT_BLOCKED)
            elif session_predates_password_change(session, customer):
                revoke_session(session, SessionRevocationReason.PASSWORD_CHANGE)
                failure = AuthError("Session predates a password change.", code=ErrorCode.REFRESH_INVALID)
            else:
                revoke_session(session, SessionRevocationReason.ROTATED)
                new_session, raw_new_refresh = issue_customer_session(
                    customer=customer,
                    device_id=session.device_id,
                    device_name=session.device_name,
                    ip_address=session.ip_address,
                    user_agent=session.user_agent,
                    family_id=session.family_id,
                    auth_time=session.auth_time or session.created_at,
                    # The absolute limit runs from sign-in, not from the last
                    # rotation (as on staff: authenticate._rotate_locked_session).
                    # Until 2026-09-27 each rotation restarted it, so a session
                    # refreshed within every idle window never expired.
                    expires_at=session.expires_at,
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
    _after_credential_event(customer)
    queue_notice(customer, NoticeKind.PASSWORD_CHANGED)


# ---------------------------------------------------------------------------
# Profile / consents
# ---------------------------------------------------------------------------

_CONSENT_FIELDS = ("newsletter_opt_in", "marketing_opt_in", "preferred_channel")


@transaction.atomic
def update_profile(*, customer: Customer, ip_address: str | None = None, **data: Any) -> Customer:
    """Update profile + consents; every consent change is logged (provable opt-in).

    The log records the IP and the consent wording version, so the store can show
    where and against what text each opt-in was given.
    """
    consent_changes: dict[str, Any] = {}
    for field in _CONSENT_FIELDS:
        if field in data and data[field] != getattr(customer, field):
            consent_changes[field] = {"from": getattr(customer, field), "to": data[field]}
    for field, value in data.items():
        setattr(customer, field, value)
    # Only what the request changed: ``customer`` is the request's user, loaded
    # at authentication, and a full save wrote its stale copy of every other
    # column back over a concurrent block, reset or email change (2026-09-27).
    customer.save(update_fields=[*data, "updated_at"])
    if consent_changes:
        log_activity(
            customer=customer,
            event_type=ActivityEventType.CONSENT_CHANGED,
            metadata={**consent_changes, **_consent_provenance(ip_address)},
        )
    if "newsletter_opt_in" in consent_changes and not customer.newsletter_opt_in:
        # Opting out stops announcement mail already queued, not only future ones.
        mail.cancel_queued_for_account(account_type=_ACCOUNT_TYPE, account_id=str(customer.id), category="marketing")
    return customer


# ---------------------------------------------------------------------------
# Addresses
# ---------------------------------------------------------------------------


@transaction.atomic
def create_address(*, customer: Customer, **data: Any) -> Address:
    """Add an address. The first one becomes both defaults.

    Runs under the customer's row lock, so two requests at once cannot both
    pass the limit or both become the first address (whose default flags then
    collide on the one-default constraint — a 500 until 2026-09-27).
    """
    lock_customer_for_update(customer.pk)
    if count_addresses(customer) >= MAX_ADDRESSES_PER_CUSTOMER:
        raise RuleError(
            f"At most {MAX_ADDRESSES_PER_CUSTOMER} addresses are allowed.",
            code=ErrorCode.ADDRESS_LIMIT_REACHED,
        )
    if count_addresses(customer) == 0:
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
    """Change an address; a default flag set here moves off the other address.
    Under the customer's row lock, like ``create_address``."""
    lock_customer_for_update(customer.pk)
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
def add_to_wishlist(*, customer: Customer, product: Product, variant: ProductVariant | None = None) -> WishlistItem:
    """Save a product, or one variant of it, to the wishlist. The product and
    the variant each have their own entry; saving either twice is refused."""
    # The storefront's own rule (inventory), not ``status`` alone: a published
    # product under a withdrawn brand or category is not on sale either.
    if not is_product_publicly_visible(product.pk):
        raise RuleError("This product is not available.", code=ErrorCode.WISHLIST_PRODUCT_UNAVAILABLE)
    if variant is not None and (variant.product_id != product.pk or not variant.is_active):
        raise RuleError("That variant is not on sale for this product.", code=ErrorCode.WISHLIST_VARIANT_INVALID)
    if is_on_wishlist(customer, product, variant):
        raise RuleError("Already on the wishlist.", code=ErrorCode.WISHLIST_DUPLICATE)
    # The check above answers the common case; the unique constraints answer
    # the race where two requests pass it together (2026-09-27: that was a 500).
    # The savepoint keeps PostgreSQL's transaction usable after the failed insert.
    try:
        with transaction.atomic():
            item = WishlistItem.objects.create(customer=customer, product=product, variant=variant)
    except IntegrityError:
        raise RuleError("Already on the wishlist.", code=ErrorCode.WISHLIST_DUPLICATE) from None
    log_activity(customer=customer, event_type=ActivityEventType.WISHLIST_ADDED, product=product)
    return item


@transaction.atomic
def remove_from_wishlist(*, customer: Customer, item: WishlistItem) -> None:
    product = item.product
    item.delete()
    log_activity(customer=customer, event_type=ActivityEventType.WISHLIST_REMOVED, product=product)


# ---------------------------------------------------------------------------
# Back-in-stock alerts
# ---------------------------------------------------------------------------


def create_stock_alert(*, customer: Customer, variant: ProductVariant) -> StockAlert:
    """Ask to be emailed when an out-of-stock variant is back.

    Only for a verified email (the alert is an email), on a variant that is
    on sale but out of stock; one pending alert per customer and variant.
    """
    if customer.email_verified_at is None:
        raise RuleError(
            "Verify your email address to get back-in-stock alerts.", code=ErrorCode.STOCK_ALERT_EMAIL_UNVERIFIED
        )
    if not variant.is_active or not is_product_publicly_visible(variant.product_id):
        raise RuleError("This item is not on sale.", code=ErrorCode.STOCK_ALERT_VARIANT_UNAVAILABLE)
    if variant.stock_cached > 0:
        raise RuleError("This item is in stock.", code=ErrorCode.STOCK_ALERT_IN_STOCK)
    try:
        with transaction.atomic():
            return StockAlert.objects.create(customer=customer, variant=variant)
    except IntegrityError:
        raise RuleError("You will already be told when this is back.", code=ErrorCode.STOCK_ALERT_DUPLICATE) from None


def delete_stock_alert(*, alert: StockAlert) -> None:
    alert.delete()


def send_stock_alerts(*, now: datetime | None = None) -> int:
    """Email every pending alert whose variant is back: active, on a product the
    storefront shows, with stock on hand. Skips (and keeps pending) alerts of
    blocked, deleted or no-longer-verified accounts. Each alert is stamped
    ``notified_at`` in the same transaction as its outbox row, and the row's
    idempotency key is the alert id, so a crash between them cannot mail twice.
    Returns how many were queued. Run by the ``send_stock_alerts`` job.
    """
    now = now or timezone.now()
    sent = 0
    for alert in get_stock_alerts_ready():
        with transaction.atomic():
            locked = lock_pending_stock_alert(alert.pk)
            if locked is None:
                continue  # removed or sent by a concurrent run
            variant = alert.variant
            product = variant.product
            mail.queue_email(
                template_key=STOCK_ALERT_TEMPLATE,
                category=EmailCategory.TRANSACTIONAL,
                to_email=alert.customer.email,
                context={
                    "name": alert.customer.name[:40],
                    "product_name": f"{product.name} {variant.name_suffix}".strip(),
                    "price": variant.price,
                    "product_url": f"{settings.STOREFRONT_BASE_URL}/products/{product.slug}",
                },
                idempotency_key=f"stock_alert:{alert.pk}",
                account_type=_ACCOUNT_TYPE,
                account_id=str(alert.customer_id),
                entity_type="stock_alert",
                entity_id=str(alert.pk),
            )
            locked.notified_at = now
            locked.save(update_fields=["notified_at", "updated_at"])
            sent += 1
    return sent


# ---------------------------------------------------------------------------
# Reviews
# ---------------------------------------------------------------------------


@transaction.atomic
def submit_review(*, customer: Customer, product: Product, **data: Any) -> Review:
    if not is_product_publicly_visible(product.pk):
        raise RuleError("This product cannot be reviewed.", code=ErrorCode.REVIEW_PRODUCT_UNAVAILABLE)
    duplicate = RuleError(
        "You have already reviewed this product — edit your review instead.",
        code=ErrorCode.REVIEW_DUPLICATE,
    )
    if has_reviewed(customer, product):
        raise duplicate
    # As in ``add_to_wishlist``: the unique constraint settles a concurrent
    # duplicate that passed the check (2026-09-27: that was a 500).
    try:
        with transaction.atomic():
            review = Review.objects.create(customer=customer, product=product, **data)
    except IntegrityError:
        raise duplicate from None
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
    refresh_rating_copy(review.product_id)
    return review


@transaction.atomic
def delete_review(*, review: Review) -> None:
    product_id = review.product_id
    review.delete()
    refresh_rating_copy(product_id)


def refresh_rating_copy(product_id: Any) -> None:
    """Keep inventory's copy of the product's published-review summary current.
    Called after every change that can move the published set: submitting does
    not (a new review is pending); editing, deleting and moderating can, and so
    does removing a customer with reviews (the demo seed's ``--remove``)."""
    refresh_product_rating(product_id=product_id, read_summary=get_rating_summary)


@transaction.atomic
def moderate_review(
    *, actor: Any, review: Review, approve: bool, note: str = "", expected_updated_at: datetime | None = None
) -> Review:
    """Publish or reject a pending review — the version the moderator read.

    ``expected_updated_at`` is the review's ``updated_at`` as the moderation
    queue showed it (the staff endpoint requires it); without it, the caller's
    own copy (``review.updated_at``) is the version. The row is locked and the
    version compared, so text the customer edited after it was read (an edit
    puts it back to pending) is refused with ``CUSTOMERS_REVIEW_CHANGED``
    rather than approved unseen. Until 2026-09-27 only the status was checked,
    on an unlocked row.
    """
    expected = expected_updated_at or review.updated_at
    locked = lock_review_for_update(review.pk)
    if locked is None or locked.status != ReviewStatus.PENDING:
        raise RuleError("Only a pending review can be moderated.", code=ErrorCode.REVIEW_STATUS_INVALID)
    if locked.updated_at != expected:
        raise RuleError(
            "The review changed after it was loaded. Reload it and moderate again.", code=ErrorCode.REVIEW_CHANGED
        )
    review.status = ReviewStatus.PUBLISHED if approve else ReviewStatus.REJECTED
    review.moderated_by = actor
    review.moderated_at = timezone.now()
    review.moderation_note = note
    review.save(update_fields=["status", "moderated_by", "moderated_at", "moderation_note", "updated_at"])
    refresh_rating_copy(review.product_id)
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
    if customer.is_deleted:
        raise RuleError("This account was deleted by its owner.", code=ErrorCode.CUSTOMER_DELETED)
    if not customer.is_active:
        raise RuleError("Customer is already blocked.", code=ErrorCode.CUSTOMER_ALREADY_BLOCKED)
    customer.is_active = False
    customer.blocked_reason = reason
    customer.save(update_fields=["is_active", "blocked_reason", "updated_at"])
    revoke_all_sessions(customer, SessionRevocationReason.BLOCKED)
    _after_credential_event(customer)
    _staff_audit(actor, "customer_blocked", customer, f"Blocked customer '{customer.email}'.", reason=reason)
    return customer


@transaction.atomic
def restore_customer(*, actor: Any, customer: Customer, reason: str = "") -> Customer:
    if customer.is_deleted:
        raise RuleError("This account was deleted by its owner.", code=ErrorCode.CUSTOMER_DELETED)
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


# ---------------------------------------------------------------------------
# Email security (ROADMAP.md §17, Phase 3)
# ---------------------------------------------------------------------------
#
# Mail goes through the notifications outbox. A security message stores no
# body: the renderers in ``email_handlers`` create any link or code when the
# worker sends it, and keep only its hash. Nothing is sent inside a request.

_ACCOUNT_TYPE = "customer"


def _queue_secret(customer: Customer, purpose: str, context: dict[str, Any], *, ttl: timedelta = CODE_TTL * 3) -> None:
    mail.queue_security_email(
        purpose=purpose, account_type=_ACCOUNT_TYPE, account_id=str(customer.id), context=context, ttl=ttl
    )


def queue_notice(customer: Customer, kind: str) -> None:
    """A notice with no link, to a verified address only."""
    if customer.is_email_verified and not customer.is_deleted:
        _queue_secret(customer, MAIL_NOTICE, {"kind": kind}, ttl=timedelta(hours=24))


def _after_credential_event(customer: Customer) -> None:
    """Kill every outstanding link, code and trusted device, sent or still queued.

    Called on a password change or reset, a verified email change, a block and a
    deletion. "This wasn't me" links survive (``TokenPurpose.EMAIL_REVERT``);
    they lapse only by ``email_change_settled``.
    """
    CustomerToken.objects.filter(customer=customer).exclude(purpose=TokenPurpose.EMAIL_REVERT).delete()
    EmailChallenge.objects.filter(customer=customer, consumed_at__isnull=True).delete()
    TrustedDevice.objects.filter(customer=customer).delete()
    mail.cancel_queued_for_account(
        account_type=_ACCOUNT_TYPE, account_id=str(customer.id), purposes=MAIL_SECRET_PURPOSES
    )


# --- emailed codes ------------------------------------------------------------


def _code_hmac(challenge_id: Any, code: str) -> str:
    """Keyed hash of a code; a database read alone cannot brute-force 10^6 codes."""
    return salted_hmac("customers.email_challenge", f"{challenge_id}:{code}", algorithm="sha256").hexdigest()


def open_challenge(
    *,
    customer: Customer,
    purpose: str,
    device_id: str = "",
    device_name: str = "",
    payload: dict[str, Any] | None = None,
) -> EmailChallenge:
    """Create a code challenge and queue its email.

    At most 5 codes an hour, new challenges and resends together.
    """
    now = timezone.now()
    if _codes_sent_this_hour(customer, now) >= CHALLENGES_PER_HOUR:
        raise _codes_rate_limited()
    with transaction.atomic():
        challenge = EmailChallenge.objects.create(
            customer=customer,
            purpose=purpose,
            device_id=device_id,
            device_name=device_name,
            payload=payload or {},
            expires_at=now + CODE_TTL,
        )
        _queue_secret(customer, MAIL_CODE, {"challenge_id": str(challenge.id)}, ttl=CODE_TTL)
    return challenge


def _codes_rate_limited() -> RuleError:
    return RuleError("Too many codes were requested. Try again later.", code=ErrorCode.OTP_RATE_LIMITED)


def _resend_budget_key(customer: Customer) -> str:
    return f"customers:code_resends:{customer.pk}"


def _codes_sent_this_hour(customer: Customer, now: datetime) -> int:
    """New challenges (rows) plus resends (cache slots, each held for an hour)."""
    opened = count_challenges_opened_since(customer, now - timedelta(hours=1))
    return opened + _slots_held(_resend_budget_key(customer), CHALLENGES_PER_HOUR)


def mint_challenge_code(challenge: EmailChallenge) -> str:
    """Create the code at send time; store only its HMAC. A resend replaces the code."""
    code = f"{secrets.randbelow(10**CODE_DIGITS):0{CODE_DIGITS}d}"
    EmailChallenge.objects.filter(pk=challenge.pk).update(
        code_hmac=_code_hmac(challenge.pk, code), sent_to=challenge.customer.email, updated_at=timezone.now()
    )
    return code


def _challenge_is_live(challenge: EmailChallenge, now: datetime) -> bool:
    customer = challenge.customer
    return (
        challenge.consumed_at is None
        and challenge.expires_at > now
        and challenge.attempts < CODE_MAX_ATTEMPTS
        and customer.is_active
        and not customer.is_deleted
    )


def resend_challenge(*, challenge_id: Any, device_id: str | None = None, customer: Customer | None = None) -> None:
    """Email a fresh code for a live challenge. The attempt count is not reset.

    A challenge is resent at most ``MAX_RESENDS_PER_CHALLENGE`` times, and each
    resend spends one of the account's ``CHALLENGES_PER_HOUR`` codes. Until
    2026-09-27 neither applied, so one challenge could mail the inbox as fast as
    the per-IP throttle allowed.
    """
    now = timezone.now()
    challenge = get_challenge(challenge_id)
    if (
        challenge is None
        or not _challenge_is_live(challenge, now)
        or (device_id is not None and challenge.device_id != device_id)
        or (customer is not None and challenge.customer_id != customer.id)
    ):
        raise RuleError("This code request has expired. Start again.", code=ErrorCode.CHALLENGE_INVALID)
    owner = challenge.customer
    budget = _resend_budget_key(owner)
    opened = count_challenges_opened_since(owner, now - timedelta(hours=1))
    if opened + _slots_held(budget, CHALLENGES_PER_HOUR) >= CHALLENGES_PER_HOUR:
        raise _codes_rate_limited()
    per_challenge = f"customers:challenge_resends:{challenge.pk}"
    resend = _claim_slot(per_challenge, MAX_RESENDS_PER_CHALLENGE, CODE_TTL)
    if resend is None:
        raise _codes_rate_limited()
    # A slot within what the new challenges left, so parallel resends cannot overshoot.
    if _claim_slot(budget, CHALLENGES_PER_HOUR - opened, timedelta(hours=1)) is None:
        cache.delete(f"{per_challenge}:{resend}")  # nothing was sent, so this resend is not spent
        raise _codes_rate_limited()
    _queue_secret(owner, MAIL_CODE, {"challenge_id": str(challenge.id)}, ttl=CODE_TTL)


def _record_code_failure(customer_pk: Any, now: datetime) -> None:
    """Count a wrong code for the account; ten in an hour set the login lockout."""
    with transaction.atomic():
        customer = lock_customer_for_update(customer_pk)
        if customer is None:
            return
        if customer.otp_failures_since is None or now - customer.otp_failures_since > CODE_FAILURE_WINDOW:
            customer.otp_failures, customer.otp_failures_since = 0, now
        customer.otp_failures += 1
        if customer.otp_failures >= CODE_FAILURE_LIMIT:
            customer.lockout_until = now + timedelta(minutes=LOCKOUT_COOLOFF_MINUTES)
            customer.otp_failures, customer.otp_failures_since = 0, None
        customer.save(update_fields=["otp_failures", "otp_failures_since", "lockout_until", "updated_at"])


def _check_code(
    *,
    challenge_id: Any,
    code: str,
    purpose: str,
    device_id: str | None = None,
    customer: Customer | None = None,
) -> EmailChallenge:
    """Consume a challenge if ``code`` is right; otherwise count the miss and raise.

    The failure writes must commit although the call raises, so the error is
    raised after the transaction that recorded it.
    """
    now = timezone.now()
    failure: RuleError | None = None
    with transaction.atomic():
        challenge = lock_challenge_for_update(challenge_id, purpose)
        if (
            challenge is None
            or not _challenge_is_live(challenge, now)
            or (device_id is not None and challenge.device_id != device_id)
            or (customer is not None and challenge.customer_id != customer.id)
        ):
            raise RuleError("This code request has expired. Start again.", code=ErrorCode.CHALLENGE_INVALID)
        owner = challenge.customer
        if owner.lockout_until is not None and now < owner.lockout_until:
            raise AccountLockedError(_iso(owner.lockout_until))
        if challenge.code_hmac and constant_time_compare(challenge.code_hmac, _code_hmac(challenge.pk, code.strip())):
            challenge.consumed_at = now
            challenge.save(update_fields=["consumed_at", "updated_at"])
            return challenge
        EmailChallenge.objects.filter(pk=challenge.pk).update(attempts=F("attempts") + 1)
        failure = RuleError("The code is wrong or has expired.", code=ErrorCode.OTP_INVALID)
    _record_code_failure(challenge.customer_id, now)
    raise failure


def _mark_verified_by_code(customer: Customer, challenge: EmailChallenge) -> None:
    """A correct code proves the inbox it went to."""
    if customer.email_verified_at is None and challenge.sent_to and challenge.sent_to == customer.email:
        customer.email_verified_at = timezone.now()
        customer.save(update_fields=["email_verified_at", "updated_at"])


# --- trusted devices ----------------------------------------------------------


def _trust_device(customer: Customer, device_id: str, device_name: str) -> str:
    """Trust a device for 90 days; return the secret its cookie must present."""
    raw = secrets.token_urlsafe(TRUST_SECRET_BYTES)
    now = timezone.now()
    TrustedDevice.objects.update_or_create(
        customer=customer,
        device_id=device_id,
        defaults={
            "secret_hash": sha256_hex(raw),
            "device_name": device_name,
            "last_seen_at": now,
            "trusted_until": now + TRUSTED_DEVICE_TTL,
        },
    )
    return raw


def forget_trusted_device(*, device: TrustedDevice) -> None:
    device.delete()


# --- emailed links ------------------------------------------------------------


def mint_email_token(*, customer: Customer, purpose: str, target_email: str, ttl: timedelta) -> str:
    """Create a one-time link token, keeping only its hash. Called at send time.

    A new verify or reset link replaces the unused one of its kind and is bound
    to the password epoch. Revert links are never replaced or bound.
    """
    epoch = None
    if purpose != TokenPurpose.EMAIL_REVERT:
        CustomerToken.objects.filter(customer=customer, purpose=purpose, used_at__isnull=True).delete()
        epoch = customer.password_changed_at
    raw = secrets.token_urlsafe(EMAIL_TOKEN_BYTES)
    CustomerToken.objects.create(
        customer=customer,
        purpose=purpose,
        token_hash=sha256_hex(raw),
        target_email=target_email,
        credential_epoch=epoch,
        expires_at=timezone.now() + ttl,
    )
    return raw


def email_change_settled(customer: Customer, *, previous_email: str, changed_since: datetime) -> bool:
    """Whether a "this wasn't me" link for ``previous_email`` has lapsed (owner decision 2026-09-27).

    Both must hold: the new address was verified (the account has moved off
    ``previous_email``; an email changes only when its new address is verified)
    AND the password was changed after the email change (``changed_since``: the
    change request, or the link's creation). Until both hold the link keeps
    working through every credential event, so a reset alone cannot cancel the
    owner's way back.
    """
    return (
        customer.email != previous_email
        and customer.password_changed_at is not None
        and customer.password_changed_at > changed_since
    )


def _token_matches_account(token: CustomerToken) -> bool:
    customer = token.customer
    if customer.is_deleted:
        return False
    if token.purpose == TokenPurpose.EMAIL_REVERT:
        return not email_change_settled(customer, previous_email=token.target_email, changed_since=token.created_at)
    if not customer.is_active or token.credential_epoch != customer.password_changed_at:
        return False
    if token.purpose == TokenPurpose.PASSWORD_RESET:
        return token.target_email == customer.email
    return token.target_email == customer.pending_email or (
        token.target_email == customer.email and customer.email_verified_at is None
    )


def _current_token(raw_token: str, purpose: str) -> CustomerToken:
    """Lock and return a live, matching token, or raise ``TOKEN_INVALID``. Call inside atomic."""
    token = lock_token_for_update(sha256_hex(raw_token), purpose)
    if (
        token is None
        or token.used_at is not None
        or token.expires_at <= timezone.now()
        or not _token_matches_account(token)
    ):
        raise RuleError("This link is invalid or has expired. Ask for a new one.", code=ErrorCode.TOKEN_INVALID)
    return token


def _consume(token: CustomerToken) -> None:
    if CustomerToken.objects.filter(pk=token.pk, used_at__isnull=True).update(used_at=timezone.now()) != 1:
        raise RuleError("This link is invalid or has expired. Ask for a new one.", code=ErrorCode.TOKEN_INVALID)


# --- email verification and change -------------------------------------------


def resend_verification(customer: Customer) -> str:
    """Send a fresh link to the pending address, else to an unverified current one."""
    address = customer.pending_email or (customer.email if customer.email_verified_at is None else "")
    if not address:
        raise RuleError("There is no unverified email address.", code=ErrorCode.EMAIL_NOTHING_TO_VERIFY)
    _queue_secret(customer, MAIL_VERIFY_EMAIL, {"email": address})
    return address


def confirm_email_verification(*, raw_token: str) -> Customer:
    """Verify an address from its link; a pending address becomes the account's email."""
    with transaction.atomic():
        token = _current_token(raw_token, TokenPurpose.VERIFY_EMAIL)
        customer = token.customer
        changed = token.target_email == customer.pending_email
        if changed and customer_email_in_use(token.target_email, exclude_pk=customer.pk):
            raise RuleError("That address already belongs to another account.", code=ErrorCode.EMAIL_TAKEN)
        _consume(token)
        if changed:
            customer.email, customer.pending_email = token.target_email, ""
        customer.email_verified_at = timezone.now()
        try:
            with transaction.atomic():
                customer.save(update_fields=["email", "pending_email", "email_verified_at", "updated_at"])
        except IntegrityError as exc:
            raise RuleError("That address already belongs to another account.", code=ErrorCode.EMAIL_TAKEN) from exc
        if changed:
            _after_credential_event(customer)
            queue_notice(customer, NoticeKind.EMAIL_CHANGED)
    return customer


def request_email_change(*, customer: Customer, new_email: str, current_password: str) -> Customer:
    """Propose a new address; it replaces the current one only once verified.

    The answer never says whether another account holds the address: the new
    address gets either a verification link or, if it is taken, a plain notice.
    A verified current address gets a notice with a 7-day "this wasn't me" link.
    Sending the current address again cancels a pending change.
    """
    if not check_password(current_password, customer.password):
        raise AuthError("Current password is incorrect.", code=ErrorCode.PASSWORD_INCORRECT)
    new = new_email.strip().lower()
    with transaction.atomic():
        CustomerToken.objects.filter(
            customer=customer, purpose=TokenPurpose.VERIFY_EMAIL, used_at__isnull=True
        ).delete()
        mail.cancel_queued_for_account(
            account_type=_ACCOUNT_TYPE, account_id=str(customer.id), purposes=[MAIL_VERIFY_EMAIL]
        )
        customer.pending_email = "" if new == customer.email else new
        customer.save(update_fields=["pending_email", "updated_at"])
        if customer.pending_email:
            _queue_secret(customer, MAIL_VERIFY_EMAIL, {"email": new})
            if customer.is_email_verified:
                _queue_secret(
                    customer,
                    MAIL_EMAIL_CHANGE_NOTICE,
                    {"old_email": customer.email, "new_email": new},
                    ttl=timedelta(hours=24),
                )
    return customer


def revert_email_change(*, raw_token: str) -> Customer:
    """ "This wasn't me": restore the previous address and shut every door.

    Signs out every device, forgets trusted devices, kills every link and code,
    and makes the password unusable, so whoever changed the address is locked
    out. The owner then sets a new password with "Forgot password" at the
    restored address. Works for 7 days, through every credential event, until
    the change is settled: the new address verified and the password changed
    after the email change (``email_change_settled``); then ``TOKEN_INVALID``.
    """
    with transaction.atomic():
        token = _current_token(raw_token, TokenPurpose.EMAIL_REVERT)
        _consume(token)
        customer = lock_customer_for_update(token.customer_id)
        now = timezone.now()
        if not customer_email_in_use(token.target_email, exclude_pk=customer.pk):
            customer.email, customer.email_verified_at = token.target_email, now
        customer.pending_email = ""
        customer.password = make_password(None)
        customer.password_changed_at = now
        customer.failed_login_count, customer.lockout_until = 0, None
        customer.save()
        revoke_all_sessions(customer, SessionRevocationReason.EMAIL_CHANGE_REVERTED)
        _after_credential_event(customer)
        CustomerToken.objects.filter(customer=customer).delete()
        record_event(
            app_label="customers",
            action="email_change_reverted",
            entity_type="customer",
            entity_id=str(customer.id),
            summary="An email change was reverted from the previous address.",
        )
    return customer


# --- password reset -----------------------------------------------------------


def request_password_reset(*, email: str, ip_address: str | None = None) -> None:
    """Record a reset request; identical work and answer for every address."""
    mail.record_recovery_request(kind=RECOVERY_PASSWORD_RESET, identifier=email, ip_address=ip_address)


def resolve_password_reset_request(request: Any) -> None:
    """Worker side: queue a reset link for an active account with that email."""
    customer = get_customer_by_email(request.identifier)
    if customer is None or not customer.is_active or customer.is_deleted:
        return
    _queue_secret(customer, MAIL_PASSWORD_RESET, {})


def confirm_password_reset(*, raw_token: str, new_password: str) -> Customer:
    """Set a new password from a reset link.

    Signs out every device, clears the lockout, verifies the email (the link
    proved the inbox), cancels a pending email change, and kills every other
    link, code and trusted device. If the address was unverified until now,
    whoever registered it first may not have been its owner, so their addresses
    and consents are cleared. A weak password leaves the link usable.
    """
    with transaction.atomic():
        token = _current_token(raw_token, TokenPurpose.PASSWORD_RESET)
        _validate_password_strength(new_password)
        _consume(token)
        customer = lock_customer_for_update(token.customer_id)
        now = timezone.now()
        was_unverified = customer.email_verified_at is None
        customer.password = make_password(new_password)
        customer.password_changed_at = now
        customer.failed_login_count, customer.lockout_until = 0, None
        customer.otp_failures, customer.otp_failures_since = 0, None
        customer.email_verified_at = customer.email_verified_at or now
        customer.pending_email = ""
        if was_unverified:
            customer.addresses.all().delete()
            if customer.newsletter_opt_in or customer.marketing_opt_in:
                log_activity(
                    customer=customer,
                    event_type=ActivityEventType.CONSENT_CHANGED,
                    metadata={
                        "newsletter_opt_in": {"from": customer.newsletter_opt_in, "to": False},
                        "marketing_opt_in": {"from": customer.marketing_opt_in, "to": False},
                        "note": "cleared when a password reset first verified the address",
                        **_consent_provenance(None),
                    },
                )
            customer.newsletter_opt_in = customer.marketing_opt_in = False
        customer.save()
        revoke_all_sessions(customer, SessionRevocationReason.PASSWORD_CHANGE)
        _after_credential_event(customer)
        queue_notice(customer, NoticeKind.PASSWORD_CHANGED)
    return customer


# --- the "always ask for a code" setting --------------------------------------


def unsubscribe_newsletter(*, customer_id: Any, ip_address: str | None = None) -> bool:
    """Turn the newsletter off from a one-click unsubscribe link; True when it changed.

    Records the change like any consent change (IP, wording version, and that it
    came from the link), and cancels any announcement mail still queued for the
    customer. Unknown or deleted customers change nothing.
    """
    with transaction.atomic():
        customer = lock_customer_for_update(customer_id)
        if customer is None or customer.is_deleted or not customer.newsletter_opt_in:
            return False
        customer.newsletter_opt_in = False
        customer.save(update_fields=["newsletter_opt_in", "updated_at"])
        log_activity(
            customer=customer,
            event_type=ActivityEventType.CONSENT_CHANGED,
            metadata={
                "newsletter_opt_in": {"from": True, "to": False},
                "via": "unsubscribe_link",
                **_consent_provenance(ip_address),
            },
        )
        mail.cancel_queued_for_account(account_type=_ACCOUNT_TYPE, account_id=str(customer.id), category="marketing")
    return True


def request_otp_setting(*, customer: Customer, enabled: bool) -> EmailChallenge | None:
    """Start changing ``always_require_otp``; ``None`` when it already has that value."""
    if customer.always_require_otp == enabled:
        return None
    return open_challenge(customer=customer, purpose=ChallengePurpose.OTP_SETTING, payload={"enabled": enabled})


def confirm_otp_setting(*, customer: Customer, challenge_id: Any, code: str) -> Customer:
    challenge = _check_code(
        challenge_id=challenge_id, code=code, purpose=ChallengePurpose.OTP_SETTING, customer=customer
    )
    _mark_verified_by_code(customer, challenge)
    customer.always_require_otp = bool(challenge.payload.get("enabled"))
    customer.save(update_fields=["always_require_otp", "updated_at"])
    queue_notice(customer, NoticeKind.OTP_SETTING_CHANGED)
    return customer


# --- account deletion ---------------------------------------------------------
#
# Another module can veto a deletion without this module importing it: orders
# registers a guard at start-up that names the customer's open orders. This
# keeps the customers → orders direction free of a dependency (orders already
# depends on customers).

DeletionGuard = Callable[[Customer], list[str]]
_DELETION_GUARDS: list[DeletionGuard] = []


def register_deletion_guard(guard: DeletionGuard) -> None:
    if guard not in _DELETION_GUARDS:
        _DELETION_GUARDS.append(guard)


# Verified buyers. orders knows who bought what; it registers a checker here
# at start-up (orders/apps.py) so this app never imports orders, which already
# depends on customers.

PurchaseChecker = Callable[[Any, list[Any]], set[Any]]
_PURCHASE_CHECKERS: list[PurchaseChecker] = []


def register_purchase_checker(checker: PurchaseChecker) -> None:
    if checker not in _PURCHASE_CHECKERS:
        _PURCHASE_CHECKERS.append(checker)


def verified_buyer_ids(product_id: Any, customer_ids: list[Any]) -> set[Any]:
    """The customers among ``customer_ids`` with a delivered order containing
    the product (the review list's "verified buyer"). Empty without a checker."""
    if not customer_ids:
        return set()
    found: set[Any] = set()
    for checker in _PURCHASE_CHECKERS:
        found |= checker(product_id, customer_ids)
    return found


def open_obligations(customer: Customer) -> list[str]:
    """References (order numbers) that must be settled before the account can go."""
    blockers: list[str] = []
    for guard in _DELETION_GUARDS:
        blockers.extend(guard(customer))
    return sorted(set(blockers))


def request_account_deletion(*, customer: Customer, password: str) -> EmailChallenge:
    if not check_password(password, customer.password):
        raise AuthError("Current password is incorrect.", code=ErrorCode.PASSWORD_INCORRECT)
    blockers = open_obligations(customer)
    if blockers:
        raise DeletionBlockedError(blockers)
    return open_challenge(customer=customer, purpose=ChallengePurpose.DELETE_ACCOUNT)


def confirm_account_deletion(*, customer: Customer, challenge_id: Any, code: str) -> None:
    """Anonymize the account after its emailed code.

    Name, email, phone, birth date and consents are scrambled or cleared;
    addresses, wishlist, activity, devices, links and codes are deleted; every
    session ends and queued mail is cancelled. Orders keep their shipping
    snapshot for the store's books, and reviews stay, shown as "Former customer".

    The open-obligation guards run after the customer row is locked
    (``lock_customer_for_update``), inside the transaction that anonymizes, so
    an order placed meanwhile by a checkout holding the same lock is seen.
    Until 2026-09-27 they ran before the lock and a checkout could slip between.
    The code is checked first, outside, because its failure count must commit.
    """
    _check_code(challenge_id=challenge_id, code=code, purpose=ChallengePurpose.DELETE_ACCOUNT, customer=customer)
    with transaction.atomic():
        customer = lock_customer_for_update(customer.pk)
        blockers = open_obligations(customer)
        if blockers:
            raise DeletionBlockedError(blockers)
        customer.email = f"deleted-{uuid.uuid4().hex}@{DELETED_EMAIL_DOMAIN}"
        customer.name = DELETED_NAME
        customer.phone = ""
        customer.gender = Gender.UNSPECIFIED
        customer.date_of_birth = None
        customer.newsletter_opt_in = customer.marketing_opt_in = False
        customer.preferred_channel = PreferredChannel.EMAIL
        customer.password = make_password(None)
        customer.is_active = False
        customer.blocked_reason = ""
        customer.email_verified_at = None
        customer.pending_email = ""
        customer.always_require_otp = False
        customer.failed_login_count, customer.lockout_until = 0, None
        customer.otp_failures, customer.otp_failures_since = 0, None
        customer.deleted_at = timezone.now()
        customer.save()
        customer.addresses.all().delete()
        customer.wishlist_items.all().delete()
        customer.stock_alerts.all().delete()
        customer.activity_events.all().delete()
        CustomerToken.objects.filter(customer=customer).delete()
        EmailChallenge.objects.filter(customer=customer).delete()
        TrustedDevice.objects.filter(customer=customer).delete()
        revoke_all_sessions(customer, SessionRevocationReason.ACCOUNT_DELETED)
        mail.cancel_queued_for_account(account_type=_ACCOUNT_TYPE, account_id=str(customer.id))
        record_event(
            app_label="customers",
            action="account_deleted",
            entity_type="customer",
            entity_id=str(customer.id),
            summary="A customer deleted their account; it was anonymized.",
        )


# --- housekeeping -------------------------------------------------------------


def purge_expired_security_records(*, now: datetime | None = None) -> dict[str, int]:
    """Delete dead links, codes, trusted devices and old sessions, and squatted accounts.

    Sessions are deleted ``SESSION_RETENTION_AFTER_EXPIRY`` (90 days) after
    their absolute expiry: until then they are the login trail, and by then no
    refresh token of theirs can work.

    An account is purged when its email was never verified, nobody ever signed
    in to it, and it is older than 7 days: whoever registered it never proved
    the address was theirs. It is kept when a registered deletion guard names an
    open obligation, or when another module still references it through a
    protected link (an order, settled or not). Asking the guards and letting the
    database refuse keeps this app from naming orders — until 2026-09-27 the
    query filtered on ``orders__isnull`` and failed without the orders app.
    """
    now = now or timezone.now()
    tokens, _ = CustomerToken.objects.filter(expires_at__lt=now).delete()
    challenges, _ = EmailChallenge.objects.filter(expires_at__lt=now - timedelta(days=1)).delete()
    devices, _ = TrustedDevice.objects.filter(trusted_until__lt=now).delete()
    sessions, _ = CustomerSession.objects.filter(expires_at__lt=now - SESSION_RETENTION_AFTER_EXPIRY).delete()
    purged = 0
    for customer in get_squatted_accounts(created_before=now - UNVERIFIED_PURGE_AFTER):
        if open_obligations(customer):
            continue
        try:
            with transaction.atomic():
                customer.delete()
        except (ProtectedError, RestrictedError):
            continue
        purged += 1
    return {
        "tokens": tokens,
        "challenges": challenges,
        "trusted_devices": devices,
        "sessions": sessions,
        "unverified_accounts": purged,
    }
