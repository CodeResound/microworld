"""Business logic for the authenticate app.

All credential checks, session lifecycle, device limits, and audit writes live
here. Views pass validated data in and receive plain objects/dicts back.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta
from typing import Any

from core.nepal.text import normalize_unicode
from django.conf import settings
from django.contrib.auth import authenticate as django_authenticate
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.utils import timezone
from django_otp.plugins.otp_totp.models import TOTPDevice
from notifications import services as mail

from authenticate.constants import (
    BACKUP_CODE_ALPHABET,
    BACKUP_CODE_COUNT,
    BACKUP_CODE_LENGTH,
    CLAIM_AUTHORITY_TYPE,
    CLAIM_MUST_CHANGE_PASSWORD,
    CLAIM_SESSION_ID,
    EMAIL_TOKEN_BYTES,
    MAIL_EMAIL_CHANGE_NOTICE,
    MAIL_EMAIL_VERIFY,
    MAIL_LINK_PURPOSES,
    MAIL_NOTICE,
    MAIL_PASSWORD_RESET,
    MFA_FAILURE_LIMIT,
    MFA_FAILURE_WINDOW,
    MFA_LOCK_PERIOD,
    RECOVERY_PASSWORD_RESET,
    REFRESH_TOKEN_BYTES,
    AuthEventType,
    AuthorityType,
    CredentialSetupStep,
    NoticeKind,
    ProvisionedVia,
    SessionRevocationReason,
    TokenPurpose,
)
from authenticate.exceptions import (
    DeviceLimitError,
    EmailTakenError,
    InvalidAuthorityError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    MfaAlreadyEnrolledError,
    MfaInvalidError,
    MfaLockedError,
    MfaMandatoryError,
    MfaNotEnrolledError,
    MfaRequiredError,
    NothingToVerifyError,
    NotManageableError,
    PasswordIncorrectError,
    RefreshTokenReuseError,
    SessionNotFoundError,
    TokenInvalidError,
    UsernameTakenError,
)
from authenticate.managers import UserManager
from authenticate.models import AuthEvent, AuthSession, MfaBackupCode, User, UserSecurityState, UserToken
from authenticate.selectors import (
    TOTP_DEVICE_NAME,
    count_unused_backup_codes,
    email_in_use,
    get_active_session_by_refresh_hash_for_update,
    get_active_sessions_for_user,
    get_active_sessions_for_user_for_update,
    get_active_sessions_in_family,
    get_confirmed_totp_device,
    get_confirmed_totp_devices,
    get_email_token_for_update,
    get_live_sessions_for_user,
    get_manageable_user,
    get_security_state_for_update,
    get_session_by_refresh_hash,
    get_unconfirmed_totp_device,
    get_unused_backup_code_id,
    get_user_by_login_identifier,
    get_user_by_username,
    get_user_for_update,
    get_user_session_by_id,
    has_confirmed_mfa,
    managed_tier_for,
    username_in_use,
)
from authenticate.validators import validate_password_strength

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Opaque-token helpers
# ---------------------------------------------------------------------------


def generate_refresh_token() -> str:
    """Return a fresh opaque URL-safe refresh token (never stored raw)."""
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_token(raw_token: str) -> str:
    """SHA-256 hex digest of a raw opaque token — the only form persisted.

    One helper for both kinds this app stores by hash: refresh tokens
    (``AuthSession.refresh_token_hash``) and emailed-link tokens
    (``UserToken.token_hash``). Both are high-entropy random values, so a plain
    digest is enough; a keyed hash is for low-entropy secrets (backup codes).
    """
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------


def record_auth_event(
    *,
    event_type: str,
    subject_username: str,
    success: bool,
    actor: User | None = None,
    subject: User | None = None,
    reason: str = "",
    ip_address: str | None = None,
    user_agent: str = "",
    device_id: str = "",
    metadata: dict[str, Any] | None = None,
) -> AuthEvent:
    """Append one immutable auth event, and also emit it to the central audit.

    ``AuthEvent`` is authoritative for this app's own review endpoint; the central
    audit emission is federated and best-effort — a failure there is logged, never
    raised, so it can never break the triggering authentication action.
    Never pass secrets in any field.
    """
    event = AuthEvent.objects.create(
        event_type=event_type,
        actor=actor,
        subject=subject,
        subject_username=subject_username[:150],
        success=success,
        reason=reason[:100],
        ip_address=ip_address,
        user_agent=user_agent,
        device_id=device_id[:255],
        metadata=metadata or {},
    )
    _emit_to_central_audit(
        event_type=event_type,
        subject_username=subject_username,
        success=success,
        actor=actor,
        subject=subject,
        reason=reason,
        ip_address=ip_address,
        device_id=device_id,
    )
    return event


def _emit_to_central_audit(
    *,
    event_type: str,
    subject_username: str,
    success: bool,
    actor: User | None,
    subject: User | None,
    reason: str,
    ip_address: str | None,
    device_id: str,
) -> None:
    """Best-effort federated emit to the central audit log (never raises).

    The ``record_event`` call is wrapped in its own ``atomic`` block, which is
    what actually makes "never raises" true. Five of this module's callers are
    ``@transaction.atomic`` and this runs inline inside them, so on PostgreSQL a
    failed INSERT here aborts the *enclosing* transaction: every later statement
    errors, and the eventual COMMIT silently degrades to a ROLLBACK. Catching the
    exception does not undo that — the account creation would be discarded while
    the endpoint still answered 201. The savepoint contains the damage to this
    statement, so the promise the docstring makes holds on the production engine
    and not only on SQLite, where the abort semantics differ and the suite runs.
    """
    try:
        from audit.services import record_event

        with transaction.atomic():
            record_event(
                app_label="authenticate",
                action=event_type,
                actor_type=actor.authority_type if actor else "system",
                actor_id=str(actor.id) if actor else None,
                actor_label=(actor.username if actor else subject_username),
                entity_type="authenticate.user",
                entity_id=str(subject.id) if subject else None,
                reason=reason,
                ip_address=ip_address,
                success=success,
                summary=f"{event_type} for {subject_username}",
                metadata={"device_id": device_id} if device_id else {},
            )
    except Exception:  # noqa: BLE001 — audit emission must never break auth
        logger.warning("Failed to emit auth event to central audit", exc_info=True)


# ---------------------------------------------------------------------------
# Account creation
# ---------------------------------------------------------------------------


def _apply_name_fields(fields: dict[str, Any]) -> dict[str, Any]:
    """Normalize the account's name fields on write (§39.2)."""
    for key in ("display_name", "full_name"):
        if fields.get(key):
            fields[key] = normalize_unicode(fields[key])
    return fields


@transaction.atomic
def create_account(
    *,
    username: str,
    password: str,
    authority_type: str,
    provisioned_via: str,
    actor: User | None = None,
    must_change_password: bool = True,
    **profile: Any,
) -> User:
    """Create a User + its UserSecurityState in one transaction.

    Shared by the bootstrap command and (future) admin account-creation flows.
    """
    profile = _apply_name_fields(profile)
    if profile.get("email"):
        # Set directly only by the shell commands and demo seeding; it starts
        # unverified. The API sets addresses through ``request_email_change``.
        profile["email"] = profile["email"].strip().lower()
    user = User.objects.create_user(
        username=username,
        password=password,
        authority_type=authority_type,
        **profile,
    )
    UserSecurityState.objects.create(
        user=user,
        must_change_password=must_change_password,
        provisioned_via=provisioned_via,
    )
    return user


# ---------------------------------------------------------------------------
# Login / sessions
# ---------------------------------------------------------------------------


def authenticate_user(request: Any, username: str, password: str) -> User | None:
    """Verify credentials through Django's auth (so django-axes observes attempts).

    Returns the user on success or ``None`` on any failure (wrong password,
    unknown user, blocked, or axes lockout) — uniformly, with no enumeration.
    ModelBackend runs a constant-time dummy hash for unknown users.
    """
    normalized = UserManager.normalize_username(username)
    try:
        user = django_authenticate(request, username=normalized, password=password)
    except PermissionDenied:
        # Raised by AxesStandaloneBackend when the (username, ip) pair is locked.
        return None
    return user


def _session_lifetimes() -> tuple[Any, Any]:
    now = timezone.now()
    return now + settings.AUTH_SESSION_IDLE_LIFETIME, now + settings.AUTH_SESSION_ABSOLUTE_LIFETIME


def build_access_token(user: User, session: AuthSession, must_change_password: bool) -> str:
    """Build a signed access JWT bound to a session (carries sid + authority claims)."""
    from rest_framework_simplejwt.tokens import AccessToken

    token = AccessToken.for_user(user)
    token[CLAIM_SESSION_ID] = str(session.id)
    token[CLAIM_AUTHORITY_TYPE] = user.authority_type
    token[CLAIM_MUST_CHANGE_PASSWORD] = must_change_password
    return str(token)


def revoke_session(session: AuthSession, reason: str) -> None:
    """Deactivate a single session (idempotent)."""
    if not session.is_active:
        return
    session.is_active = False
    session.revoked_at = timezone.now()
    session.revoked_reason = reason
    session.save(update_fields=["is_active", "revoked_at", "revoked_reason", "updated_at"])


def revoke_family(family_id: Any, reason: str) -> int:
    """Revoke every active session sharing a rotation family. Returns count."""
    count = 0
    for session in get_active_sessions_in_family(family_id):
        revoke_session(session, reason)
        count += 1
    return count


def revoke_all_user_sessions(user: User, reason: str) -> int:
    """Revoke every active session for a user (e.g. on password change/block)."""
    count = 0
    for session in get_active_sessions_for_user(user):
        revoke_session(session, reason)
        count += 1
    return count


def revoke_other_user_sessions(user: User, keep_session_id: str | None, reason: str) -> int:
    """Revoke every active session for a user except ``keep_session_id``. Returns count.

    For a credential event made *from* a session that should survive it (MFA
    enrolment): the device that proved the new factor stays signed in, and every
    other device, which proved nothing, is signed out.
    """
    count = 0
    for session in get_active_sessions_for_user(user):
        if keep_session_id is not None and str(session.id) == str(keep_session_id):
            continue
        revoke_session(session, reason)
        count += 1
    return count


@transaction.atomic
def issue_session(
    *,
    user: User,
    device_id: str,
    device_name: str = "",
    ip_address: str | None = None,
    user_agent: str = "",
) -> tuple[AuthSession, str]:
    """Create a device-bound session, enforcing per-device and device-count rules.

    - Re-login from the same device revokes that device's active session.
    - A new device beyond ``AUTH_MAX_ACTIVE_DEVICES`` raises ``DeviceLimitError``.
      Only live sessions count: one past either expiry cannot be refreshed, and
      before 2026-09-27 such rows (which stay ``is_active`` until revoked) filled
      the limit until every new device was refused.

    Serialized per user on the security-state row lock before anything is
    counted. Locking only the existing session rows (as before 2026-09-27)
    locks nothing on a first login, so two logins at once both passed the
    count: past the device cap, or, from one device, into
    ``uniq_active_session_per_device`` as an ``IntegrityError``.
    Returns ``(session, raw_refresh_token)``; the raw token is returned once only.
    """
    _get_or_create_security_state(user, lock=True)
    return _issue_session_locked(
        user=user, device_id=device_id, device_name=device_name, ip_address=ip_address, user_agent=user_agent
    )


def _issue_session_locked(
    *,
    user: User,
    device_id: str,
    device_name: str,
    ip_address: str | None,
    user_agent: str,
) -> tuple[AuthSession, str]:
    """``issue_session`` for a caller already holding the per-user lock, inside its transaction.

    ``DeviceLimitError`` is raised before anything is written.
    """
    active = get_active_sessions_for_user_for_update(user)
    same_device = next((s for s in active if s.device_id == device_id), None)
    if same_device is not None:
        revoke_session(same_device, SessionRevocationReason.REPLACED_SAME_DEVICE)
    elif get_live_sessions_for_user(user).count() >= settings.AUTH_MAX_ACTIVE_DEVICES:
        raise DeviceLimitError

    raw_token = generate_refresh_token()
    idle_expires_at, expires_at = _session_lifetimes()
    session = AuthSession.objects.create(
        user=user,
        device_id=device_id,
        device_name=device_name,
        refresh_token_hash=hash_token(raw_token),
        ip_address=ip_address,
        user_agent=user_agent,
        auth_time=timezone.now(),
        idle_expires_at=idle_expires_at,
        expires_at=expires_at,
    )
    return session, raw_token


def touch_session_last_used(session: AuthSession, now: datetime) -> None:
    """Keep ``last_used_at`` honest, at a bounded cost (called by the request authenticator).

    The column is declared ``auto_now_add`` and nothing ever wrote it, so it held
    the session's *creation* time while being labelled "last used" on the screen
    where a user decides whether a device is still theirs — the one place a wrong
    answer matters. Writing it on every authenticated request would put an UPDATE
    in front of every call in the project, so it is refreshed only once its value
    is older than ``AUTH_SESSION_LAST_USED_RESOLUTION``.

    ``QuerySet.update`` rather than ``save``: it is one statement, it skips the
    ``auto_now`` on ``updated_at`` (session *use* is not session *modification*),
    and it does not disturb the instance the request is about to authenticate on.
    """
    resolution = getattr(settings, "AUTH_SESSION_LAST_USED_RESOLUTION", timedelta(minutes=5))
    if session.last_used_at and now - session.last_used_at < resolution:
        return
    AuthSession.objects.filter(pk=session.pk).update(last_used_at=now)
    session.last_used_at = now


def session_predates_password_change(session: AuthSession, state: UserSecurityState | None) -> bool:
    """True when the credentials behind ``session`` were proven before the last password change.

    Uses ``auth_time``, which refresh rotation carries forward, so a session
    rotated after a reset from a login made before it is still refused. That
    closes the race where a refresh commits just after a reset revoked every
    session it could see.
    """
    if state is None or state.password_changed_at is None:
        return False
    return (session.auth_time or session.created_at) < state.password_changed_at


def login(
    *,
    request: Any,
    username: str,
    password: str,
    device_id: str,
    device_name: str = "",
    otp_code: str = "",
    backup_code: str = "",
    ip_address: str | None = None,
    user_agent: str = "",
) -> dict[str, Any]:
    """Full login: verify credentials (+ MFA), issue a session, return tokens + user.

    The second factor is an authenticator code or, in its place, a single-use
    backup code. Raises ``InvalidCredentialsError`` (uniform), ``MfaRequiredError``,
    ``MfaInvalidError``, ``MfaLockedError``, or ``DeviceLimitError``.

    The second factor, the device count, and the session insert run in one
    transaction under the per-user lock. A device refusal rolls the second
    factor back to a savepoint, so a backup code is spent only by a login that
    opens a session (until 2026-09-27 it was spent first and then lost).
    """
    user = authenticate_user(request, username, password)
    if user is None:
        record_auth_event(
            event_type=AuthEventType.LOGIN_FAILURE,
            subject_username=UserManager.normalize_username(username),
            success=False,
            reason="invalid_credentials",
            ip_address=ip_address,
            user_agent=user_agent,
            device_id=device_id,
        )
        raise InvalidCredentialsError

    # MFA step — only reachable AFTER a correct password, so it never leaks MFA
    # status to an attacker who does not already hold valid credentials.
    has_mfa = has_confirmed_mfa(user)
    if has_mfa and not otp_code and not backup_code:
        raise MfaRequiredError

    method, outcome = "", _FACTOR_OK
    session: AuthSession | None = None
    raw_token = ""
    with transaction.atomic():
        security_state = _get_or_create_security_state(user, lock=True)
        before_factor = transaction.savepoint_create()
        if has_mfa:
            method, outcome = _check_second_factor_locked(
                security_state, user, otp_code=otp_code, backup_code=backup_code, allow_backup=True
            )
        if outcome == _FACTOR_OK:
            try:
                session, raw_token = _issue_session_locked(
                    user=user,
                    device_id=device_id,
                    device_name=device_name,
                    ip_address=ip_address,
                    user_agent=user_agent,
                )
            except DeviceLimitError:
                transaction.savepoint_rollback(before_factor)

    _raise_unless_second_factor_passed(
        user, method, outcome, ip_address=ip_address, user_agent=user_agent, device_id=device_id
    )
    if session is None:
        record_auth_event(
            event_type=AuthEventType.LOGIN_FAILURE,
            subject=user,
            subject_username=user.username,
            success=False,
            reason="device_limit_reached",
            ip_address=ip_address,
            user_agent=user_agent,
            device_id=device_id,
        )
        raise DeviceLimitError
    if method == "backup":
        _after_backup_code_used(user, ip_address=ip_address, user_agent=user_agent, device_id=device_id)

    must_change = security_state.must_change_password
    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])

    record_auth_event(
        event_type=AuthEventType.LOGIN_SUCCESS,
        actor=user,
        subject=user,
        subject_username=user.username,
        success=True,
        reason="forced_password_change_pending" if must_change else "",
        ip_address=ip_address,
        user_agent=user_agent,
        device_id=device_id,
    )
    attach_security_profile(user, security_state=security_state, has_mfa=has_mfa)
    return {
        "access": build_access_token(user, session, must_change),
        "refresh": raw_token,
        "session": session,
        "user": user,
        "must_change_password": must_change,
        "mfa_enrollment_required": is_mfa_mandatory(user) and not has_mfa,
    }


def attach_security_profile(user: User, *, security_state: UserSecurityState | None, has_mfa: bool) -> None:
    """Cache what the ``User`` read shape needs on ``user``, so rendering it costs no query.

    ``CurrentUserSerializer`` reads ``has_mfa`` (the same name the account list
    annotates) and ``security_state``. Login and the request authenticator
    already hold both, and before 2026-09-27 the serializer fetched them again:
    the device check twice and the security state lazily, three queries on
    every ``me/`` and ``login/``.
    """
    user.has_mfa = has_mfa
    if security_state is not None:
        user.security_state = security_state


def refresh_session(
    *,
    raw_token: str,
    ip_address: str | None = None,
    user_agent: str = "",
) -> dict[str, Any]:
    """Rotate a refresh session: issue a new access + refresh, retire the old.

    Reuse of a retired token revokes the whole family (``RefreshTokenReuseError``).
    A session past either expiry, of a blocked user, or older than the last
    password change is revoked and refused (``InvalidRefreshTokenError``).

    The refusal's revocation must COMMIT even though the call ends in a raise,
    so nothing is raised inside the ``atomic()`` block after a write: the
    refusal is recorded there and raised after it commits (the pattern of
    ``customers.services.refresh_customer_session``). Until 2026-09-27 the
    raise came from inside the block and rolled the revocation back.
    """
    token_hash = hash_token(raw_token)

    # The rotation runs inside one transaction holding a row lock on the session
    # (see ``get_active_session_by_refresh_hash_for_update``). The audit write
    # and the token build are deliberately left outside it: neither needs the
    # lock, and holding a row lock across them would serialize every refresh for
    # a device behind an ``AuthEvent`` insert.
    refused = False
    with transaction.atomic():
        session = get_active_session_by_refresh_hash_for_update(token_hash)
        if session is None:
            rotated = _handle_missing_active_session(token_hash)
        else:
            rotated = _rotate_locked_session(session, ip_address=ip_address, user_agent=user_agent)
            refused = rotated is None

    if refused:
        raise InvalidRefreshTokenError
    if rotated is None:
        # ``_handle_missing_active_session`` decided this is a reuse; the family
        # is already dead. Audited out here so the write is not holding a lock.
        stale = get_session_by_refresh_hash(token_hash)
        record_auth_event(
            event_type=AuthEventType.SESSION_REVOKED,
            subject=stale.user if stale else None,
            subject_username=stale.user.username if stale else "",
            success=False,
            reason="refresh_reuse_detected",
            ip_address=ip_address,
            user_agent=user_agent,
            device_id=stale.device_id if stale else "",
        )
        raise RefreshTokenReuseError

    old_session, new_session, new_raw = rotated

    security_state = _get_or_create_security_state(new_session.user)
    must_change = security_state.must_change_password
    record_auth_event(
        event_type=AuthEventType.SESSION_REFRESHED,
        actor=new_session.user,
        subject=new_session.user,
        subject_username=new_session.user.username,
        success=True,
        ip_address=ip_address,
        user_agent=user_agent,
        device_id=old_session.device_id,
    )
    return {
        "access": build_access_token(new_session.user, new_session, must_change),
        "refresh": new_raw,
        "session": new_session,
        "user": new_session.user,
        "must_change_password": must_change,
    }


def _handle_missing_active_session(token_hash: str) -> None:
    """Classify a token with no active session: reuse, or simply invalid.

    Returns ``None`` to mean "reuse — the family has been revoked, the caller
    should raise ``RefreshTokenReuseError``", and raises
    ``InvalidRefreshTokenError`` otherwise. Reuse detection fires only for a
    *rotated* (retired-by-refresh) token: a session revoked for any other reason
    (logout, block, a prior family kill) is simply invalid, not a fresh reuse.
    """
    stale = get_session_by_refresh_hash(token_hash)
    if stale is not None and not stale.is_active and stale.revoked_reason == SessionRevocationReason.ROTATED:
        revoke_family(stale.family_id, SessionRevocationReason.ROTATED_REUSE)
        return None
    raise InvalidRefreshTokenError


def _rotate_locked_session(
    session: AuthSession,
    *,
    ip_address: str | None,
    user_agent: str,
) -> tuple[AuthSession, AuthSession, str] | None:
    """Retire ``session`` and insert its replacement. Caller holds the row lock.

    Returns ``(old_session, new_session, raw_refresh_token)``, or ``None`` when
    the session is refused: it has then been revoked, and the caller raises
    ``InvalidRefreshTokenError`` once the transaction has committed.
    """
    now = timezone.now()
    if now >= session.expires_at or now >= session.idle_expires_at or not session.user.is_active:
        revoke_session(session, SessionRevocationReason.ADMIN_REVOKED)
        return None
    if session_predates_password_change(session, getattr(session.user, "security_state", None)):
        revoke_session(session, SessionRevocationReason.PASSWORD_CHANGE)
        return None

    # Retire the old session FIRST so the one-active-session-per-device unique
    # constraint is never momentarily violated by two active rows.
    session.is_active = False
    session.revoked_at = now
    session.revoked_reason = SessionRevocationReason.ROTATED
    session.save(update_fields=["is_active", "revoked_at", "revoked_reason", "updated_at"])

    new_raw = generate_refresh_token()
    new_session = AuthSession.objects.create(
        user=session.user,
        device_id=session.device_id,
        device_name=session.device_name,
        refresh_token_hash=hash_token(new_raw),
        family_id=session.family_id,
        previous_session=session,
        ip_address=ip_address,
        user_agent=user_agent,
        auth_time=session.auth_time or session.created_at,
        idle_expires_at=now + settings.AUTH_SESSION_IDLE_LIFETIME,
        expires_at=session.expires_at,
    )
    return session, new_session, new_raw


def logout(session: AuthSession, *, ip_address: str | None = None, user_agent: str = "") -> None:
    """Revoke the current session (logout of this device)."""
    revoke_session(session, SessionRevocationReason.LOGOUT)
    record_auth_event(
        event_type=AuthEventType.LOGOUT,
        actor=session.user,
        subject=session.user,
        subject_username=session.user.username,
        success=True,
        ip_address=ip_address,
        user_agent=user_agent,
        device_id=session.device_id,
    )


# ---------------------------------------------------------------------------
# Password management
# ---------------------------------------------------------------------------


def change_own_password(
    *,
    user: User,
    current_password: str,
    new_password: str,
    ip_address: str | None = None,
    user_agent: str = "",
) -> None:
    """Change a user's own password after confirming the current one.

    Validates strength (Django validators), stamps ``password_changed_at``,
    clears ``must_change_password``, and revokes ALL sessions (client re-logs in).
    Raises ``PasswordIncorrectError``; strength errors propagate as
    ``django.core.exceptions.ValidationError``.
    """
    if not user.check_password(current_password):
        record_auth_event(
            event_type=AuthEventType.PASSWORD_CHANGE,
            actor=user,
            subject=user,
            subject_username=user.username,
            success=False,
            reason="current_password_incorrect",
            ip_address=ip_address,
            user_agent=user_agent,
        )
        raise PasswordIncorrectError

    validate_password_strength(new_password, user=user)

    security_state = _get_or_create_security_state(user)
    was_forced = security_state.must_change_password

    with transaction.atomic():
        user.set_password(new_password)
        user.save(update_fields=["password"])
        security_state.must_change_password = False
        security_state.password_changed_at = timezone.now()
        security_state.save(update_fields=["must_change_password", "password_changed_at", "updated_at"])
        revoke_all_user_sessions(user, SessionRevocationReason.PASSWORD_CHANGE)
        _after_credential_event(user)
        queue_security_notice(user, NoticeKind.PASSWORD_CHANGED)

    record_auth_event(
        event_type=AuthEventType.FORCED_PASSWORD_CHANGE if was_forced else AuthEventType.PASSWORD_CHANGE,
        actor=user,
        subject=user,
        subject_username=user.username,
        success=True,
        ip_address=ip_address,
        user_agent=user_agent,
    )


# ---------------------------------------------------------------------------
# MFA (TOTP via django-otp)
# ---------------------------------------------------------------------------


def verify_totp_code(user: User, code: str) -> bool:
    """True when ``code`` is current for any of the user's confirmed devices.

    Checks every confirmed device rather than only the first, because
    ``get_confirmed_totp_devices`` no longer restricts itself to this app's own
    device name — and a user holding two confirmed devices must be able to
    authenticate with either, not only whichever the database returned first.

    Each ``verify_token`` carries django-otp's own throttling and replay
    protection, so iterating does not widen the guessing window per device.
    """
    return any(device.verify_token(code) for device in get_confirmed_totp_devices(user))


def is_mfa_mandatory(user: User) -> bool:
    """MFA is mandatory for superadmin accounts (concept-locked policy)."""
    return user.authority_type == AuthorityType.SUPERADMIN


def mfa_enrollment_required(user: User) -> bool:
    """True when MFA is mandatory for this user but not yet enrolled (derived)."""
    return is_mfa_mandatory(user) and not has_confirmed_mfa(user)


def pending_credential_setup(user: User, *, must_change_password: bool, has_mfa: bool) -> str | None:
    """The setup step this account must finish before the staff API opens, or None.

    A temporary password is replaced first; then a superadmin (MFA mandatory)
    with no confirmed authenticator enrols one. The caller supplies both facts
    so the authenticator can answer from the row it already loaded
    (``get_session_by_id``) without another query. Returns a
    ``CredentialSetupStep`` value.
    """
    if must_change_password:
        return CredentialSetupStep.PASSWORD_CHANGE
    if is_mfa_mandatory(user) and not has_mfa:
        return CredentialSetupStep.MFA_ENROLLMENT
    return None


def begin_mfa_enrollment(user: User, current_password: str) -> dict[str, str]:
    """Start TOTP enrollment: create a fresh unconfirmed device and return its
    secret (base32) + otpauth URL. The secret is returned ONCE, here only.

    Requires the current password: a session alone must not be able to bind an
    authenticator to the account, since whoever holds that authenticator holds
    the second factor from then on (2026-09-27 audit).

    Raises ``MfaAlreadyEnrolledError`` if MFA is already active and
    ``PasswordIncorrectError`` if the password is wrong.
    """
    if has_confirmed_mfa(user):
        raise MfaAlreadyEnrolledError
    if not user.check_password(current_password):
        raise PasswordIncorrectError
    # Drop any stale pending device so re-enrollment always starts clean.
    TOTPDevice.objects.filter(user=user, name=TOTP_DEVICE_NAME, confirmed=False).delete()
    device = TOTPDevice.objects.create(user=user, name=TOTP_DEVICE_NAME, confirmed=False)
    return {
        "secret": base64.b32encode(device.bin_key).decode("ascii"),
        "otpauth_url": device.config_url,
    }


def confirm_mfa_enrollment(
    user: User,
    code: str,
    *,
    current_session_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str = "",
) -> list[str]:
    """Confirm a pending TOTP enrollment with a current code, activating MFA.

    Signs out every other session of the user (``revoked_reason=mfa_change``)
    and keeps ``current_session_id``, the one that just proved the new factor:
    a session opened before the account had a second factor must not outlive
    its arrival. Returns the ten backup codes, in plain text, this one time only.
    Raises ``MfaAlreadyEnrolledError``, ``MfaNotEnrolledError``, or ``MfaInvalidError``.
    """
    if has_confirmed_mfa(user):
        raise MfaAlreadyEnrolledError
    device = get_unconfirmed_totp_device(user)
    if device is None:
        raise MfaNotEnrolledError
    if not device.verify_token(code):
        record_auth_event(
            event_type=AuthEventType.MFA_VERIFICATION_FAILURE,
            actor=user,
            subject=user,
            subject_username=user.username,
            success=False,
            reason="invalid_totp_code_enrollment",
            ip_address=ip_address,
            user_agent=user_agent,
        )
        raise MfaInvalidError
    with transaction.atomic():
        device.confirmed = True
        device.save(update_fields=["confirmed"])
        codes = issue_backup_codes(user)
        revoked = revoke_other_user_sessions(user, current_session_id, SessionRevocationReason.MFA_CHANGE)
        queue_security_notice(user, NoticeKind.MFA_ENABLED)
    record_auth_event(
        event_type=AuthEventType.MFA_ENABLED,
        actor=user,
        subject=user,
        subject_username=user.username,
        success=True,
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={"sessions_revoked": revoked},
    )
    record_auth_event(
        event_type=AuthEventType.BACKUP_CODES_ISSUED,
        actor=user,
        subject=user,
        subject_username=user.username,
        success=True,
        reason="enrollment",
        ip_address=ip_address,
        user_agent=user_agent,
    )
    return codes


def disable_mfa(
    user: User,
    current_password: str,
    code: str,
    *,
    ip_address: str | None = None,
    user_agent: str = "",
) -> None:
    """Disable the user's own MFA after confirming password + a live authenticator code.

    A backup code is not accepted here. Superadmin MFA is mandatory and cannot be
    self-disabled (``MfaMandatoryError``). Deletes the backup codes and revokes
    all sessions on success. Raises ``MfaNotEnrolledError``,
    ``PasswordIncorrectError``, ``MfaLockedError``, or ``MfaInvalidError``.
    """
    if is_mfa_mandatory(user):
        raise MfaMandatoryError
    device = get_confirmed_totp_device(user)
    if device is None:
        raise MfaNotEnrolledError
    if not user.check_password(current_password):
        raise PasswordIncorrectError
    check_second_factor(
        user,
        otp_code=code,
        failure_reason="invalid_totp_code_disable",
        ip_address=ip_address,
        user_agent=user_agent,
    )
    with transaction.atomic():
        TOTPDevice.objects.filter(user=user).delete()
        MfaBackupCode.objects.filter(user=user).delete()
        revoke_all_user_sessions(user, SessionRevocationReason.MFA_CHANGE)
        _after_credential_event(user)
        queue_security_notice(user, NoticeKind.MFA_DISABLED)
    record_auth_event(
        event_type=AuthEventType.MFA_DISABLED,
        actor=user,
        subject=user,
        subject_username=user.username,
        success=True,
        ip_address=ip_address,
        user_agent=user_agent,
    )


def reset_mfa(
    user: User,
    *,
    actor: User | None = None,
    reason: str = "",
    ip_address: str | None = None,
    user_agent: str = "",
) -> int:
    """Remove all of a user's TOTP devices and revoke their sessions (recovery path).

    Used by the deployment-level superadmin MFA recovery command and (later) admin
    cross-user reset. Returns the number of devices removed.
    """
    with transaction.atomic():
        removed, _ = TOTPDevice.objects.filter(user=user).delete()
        MfaBackupCode.objects.filter(user=user).delete()
        revoke_all_user_sessions(user, SessionRevocationReason.MFA_CHANGE)
        _after_credential_event(user)
        queue_security_notice(user, NoticeKind.MFA_DISABLED)
    record_auth_event(
        event_type=AuthEventType.MFA_RESET,
        actor=actor,
        subject=user,
        subject_username=user.username,
        success=True,
        reason=reason[:100],
        ip_address=ip_address,
        user_agent=user_agent,
    )
    return removed


# ---------------------------------------------------------------------------
# Account & session management (Phase 3) — inline authority-hierarchy checks
# ---------------------------------------------------------------------------

_PROVISIONED_BY_ACTOR: dict[str, str] = {
    AuthorityType.SUPERADMIN: ProvisionedVia.SUPERADMIN_CREATED,
    AuthorityType.ADMIN: ProvisionedVia.ADMIN_CREATED,
}


def _generate_temp_password() -> str:
    return secrets.token_urlsafe(18)


def get_managed_target(actor: User, user_id: str) -> User:
    """Return a target within the actor's managed tier, or raise ``NotManageableError``.

    Conflates not-found and not-manageable so an actor cannot probe accounts
    outside their authority.
    """
    target = get_manageable_user(actor, user_id)
    if target is None:
        raise NotManageableError
    return target


@transaction.atomic
def create_managed_account(
    *,
    actor: User,
    username: str,
    authority_type: str,
    password: str | None = None,
    ip_address: str | None = None,
    user_agent: str = "",
    **profile: Any,
) -> tuple[User, str | None]:
    """Create a subordinate account. Superadmin→admin is the only rung left;
    an admin manages no one, so this always raises for an admin actor.

    Returns ``(user, temp_password_or_None)`` — the temp password is returned once
    only when generated. Raises ``InvalidAuthorityError``/``UsernameTakenError``/
    ``EmailTakenError``; strength errors propagate as
    ``django.core.exceptions.ValidationError``, as in ``admin_reset_password``
    (until 2026-09-27 a supplied password was never strength-checked here).
    """
    if managed_tier_for(actor) != authority_type:
        raise InvalidAuthorityError
    normalized = UserManager.normalize_username(username)
    if username_in_use(normalized):
        raise UsernameTakenError
    email = (profile.pop("email", "") or "").strip().lower()
    if email and email_in_use(email):
        raise EmailTakenError

    generated = password is None
    if generated:
        password = _generate_temp_password()
    # An unsaved instance, so the similarity validator can compare the password
    # with the name and address the account is about to get.
    candidate = User(
        username=normalized,
        email=email,
        display_name=profile.get("display_name", ""),
        full_name=profile.get("full_name", ""),
    )
    validate_password_strength(password, user=candidate)
    user = create_account(
        username=normalized,
        password=password,
        authority_type=authority_type,
        provisioned_via=_PROVISIONED_BY_ACTOR[actor.authority_type],
        must_change_password=True,
        **profile,
    )
    if email:
        # The address waits as pending until its owner opens the verification link.
        request_email_change(actor=actor, target=user, new_email=email, ip_address=ip_address, user_agent=user_agent)
    record_auth_event(
        event_type=AuthEventType.ACCOUNT_CREATED,
        actor=actor,
        subject=user,
        subject_username=user.username,
        success=True,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    return user, (password if generated else None)


_EDITABLE_ACCOUNT_FIELDS = ("display_name", "full_name", "email", "phone")


@transaction.atomic
def update_managed_account(
    *,
    actor: User,
    target: User,
    fields: dict[str, Any],
    ip_address: str | None = None,
    user_agent: str = "",
) -> User:
    """Update permitted profile fields of a managed account (never username/authority/status).

    A new ``email`` never overwrites the current one: it goes through
    ``request_email_change``, which holds it as pending until verified. Raises
    ``EmailTakenError`` when another account already has that address.
    """
    clean = {k: v for k, v in fields.items() if k in _EDITABLE_ACCOUNT_FIELDS}
    clean = _apply_name_fields(clean)
    new_email = clean.pop("email", None)
    if new_email is not None and new_email.strip().lower() != target.email:
        request_email_change(
            actor=actor, target=target, new_email=new_email, ip_address=ip_address, user_agent=user_agent
        )
    for key, value in clean.items():
        setattr(target, key, value)
    target.save(update_fields=[*clean.keys(), "updated_at"])
    if new_email is not None:
        clean["email"] = new_email
    record_auth_event(
        event_type=AuthEventType.ACCOUNT_UPDATED,
        actor=actor,
        subject=target,
        subject_username=target.username,
        success=True,
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={"fields": sorted(clean.keys())},
    )
    return target


def update_own_profile(
    *,
    user: User,
    fields: dict[str, Any],
    current_password: str | None = None,
    ip_address: str | None = None,
    user_agent: str = "",
) -> User:
    """Update the caller's own profile fields (`PATCH /me/`).

    The same four fields, normalization, and `account_updated` event as an
    administrative edit, with actor and subject both the caller. Changing
    `email` also requires the current password. The address is where the
    account can be reached, so someone holding only a stolen session must not
    be able to redirect it. Raises ``PasswordIncorrectError`` if that password
    is missing or wrong.

    Not wrapped in ``atomic`` on purpose: the failed-attempt event has to survive
    the raise that follows it. The write itself is atomic inside
    ``update_managed_account``.
    """
    email_changes = "email" in fields and fields["email"].strip().lower() != user.email
    if email_changes and not (current_password and user.check_password(current_password)):
        record_auth_event(
            event_type=AuthEventType.ACCOUNT_UPDATED,
            actor=user,
            subject=user,
            subject_username=user.username,
            success=False,
            reason="current_password_incorrect",
            ip_address=ip_address,
            user_agent=user_agent,
        )
        raise PasswordIncorrectError
    return update_managed_account(
        actor=user,
        target=user,
        fields=fields,
        ip_address=ip_address,
        user_agent=user_agent,
    )


@transaction.atomic
def block_account(
    *,
    actor: User,
    target: User,
    reason: str = "",
    ip_address: str | None = None,
    user_agent: str = "",
) -> None:
    """Block a managed account: deactivate, record block metadata, revoke sessions."""
    target.is_active = False
    target.save(update_fields=["is_active", "updated_at"])
    state = _get_or_create_security_state(target)
    state.blocked_at = timezone.now()
    state.blocked_by = actor
    state.blocked_reason = normalize_unicode(reason) if reason else ""
    state.save(update_fields=["blocked_at", "blocked_by", "blocked_reason", "updated_at"])
    revoke_all_user_sessions(target, SessionRevocationReason.BLOCKED)
    _after_credential_event(target)
    queue_security_notice(target, NoticeKind.ACCOUNT_BLOCKED)
    record_auth_event(
        event_type=AuthEventType.ACCOUNT_BLOCKED,
        actor=actor,
        subject=target,
        subject_username=target.username,
        success=True,
        reason=reason[:100],
        ip_address=ip_address,
        user_agent=user_agent,
    )


@transaction.atomic
def restore_account(
    *,
    actor: User | None,
    target: User,
    ip_address: str | None = None,
    user_agent: str = "",
) -> None:
    """Restore a blocked account: reactivate and clear block metadata."""
    target.is_active = True
    target.save(update_fields=["is_active", "updated_at"])
    state = _get_or_create_security_state(target)
    state.blocked_at = None
    state.blocked_by = None
    state.blocked_reason = ""
    state.save(update_fields=["blocked_at", "blocked_by", "blocked_reason", "updated_at"])
    record_auth_event(
        event_type=AuthEventType.ACCOUNT_RESTORED,
        actor=actor,
        subject=target,
        subject_username=target.username,
        success=True,
        ip_address=ip_address,
        user_agent=user_agent,
    )


@transaction.atomic
def admin_reset_password(
    *,
    actor: User,
    target: User,
    new_password: str | None = None,
    ip_address: str | None = None,
    user_agent: str = "",
) -> str | None:
    """Administratively reset a managed account's password.

    Sets a temporary password, forces a change at next login, and revokes all of
    the target's sessions. Returns the temp password once when generated.
    Strength errors propagate as ``django.core.exceptions.ValidationError``.
    """
    generated = new_password is None
    if generated:
        new_password = _generate_temp_password()
    validate_password_strength(new_password, user=target)

    target.set_password(new_password)
    target.save(update_fields=["password"])
    state = _get_or_create_security_state(target)
    state.must_change_password = True
    state.password_changed_at = timezone.now()
    state.save(update_fields=["must_change_password", "password_changed_at", "updated_at"])
    revoke_all_user_sessions(target, SessionRevocationReason.PASSWORD_CHANGE)
    _after_credential_event(target)
    queue_security_notice(target, NoticeKind.PASSWORD_CHANGED)
    record_auth_event(
        event_type=AuthEventType.ADMIN_PASSWORD_RESET,
        actor=actor,
        subject=target,
        subject_username=target.username,
        success=True,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    return new_password if generated else None


def admin_reset_mfa(
    *,
    actor: User,
    target: User,
    ip_address: str | None = None,
    user_agent: str = "",
) -> int:
    """Administratively remove a managed account's MFA (reuses ``reset_mfa``)."""
    return reset_mfa(
        target,
        actor=actor,
        reason="admin_reset",
        ip_address=ip_address,
        user_agent=user_agent,
    )


def revoke_target_sessions(
    *,
    actor: User,
    target: User,
    session_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str = "",
) -> int:
    """Revoke one (by id) or all active sessions of a managed account."""
    if session_id:
        session = get_user_session_by_id(target, session_id)
        if session is None:
            raise SessionNotFoundError
        revoke_session(session, SessionRevocationReason.ADMIN_REVOKED)
        count = 1
    else:
        count = revoke_all_user_sessions(target, SessionRevocationReason.ADMIN_REVOKED)
    record_auth_event(
        event_type=AuthEventType.SESSION_REVOKED,
        actor=actor,
        subject=target,
        subject_username=target.username,
        success=True,
        reason="admin_revoked",
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={"count": count, "scope": "one" if session_id else "all"},
    )
    return count


def revoke_own_sessions(
    *,
    user: User,
    session_id: str | None = None,
    current_session_id: str | None = None,
    others_only: bool = False,
    ip_address: str | None = None,
    user_agent: str = "",
) -> tuple[int, bool]:
    """Revoke one of the user's own sessions, all others, or all.

    Returns ``(count, current_revoked)``: whether the calling session was among
    those revoked, which is when its refresh credential is dead and the client's
    refresh cookie should go. Writes a ``session_revoked`` event, as the
    administrative variant does. Raises ``SessionNotFoundError`` if a given
    ``session_id`` is not the user's.
    """

    def is_current(session: AuthSession) -> bool:
        return current_session_id is not None and str(session.id) == str(current_session_id)

    if session_id:
        session = get_user_session_by_id(user, session_id)
        if session is None or not session.is_active:
            raise SessionNotFoundError
        revoke_session(session, SessionRevocationReason.LOGOUT)
        count, scope, current_revoked = 1, "one", is_current(session)
    else:
        count, current_revoked = 0, False
        for session in get_active_sessions_for_user(user):
            if others_only and is_current(session):
                continue
            revoke_session(session, SessionRevocationReason.LOGOUT)
            count += 1
            current_revoked = current_revoked or is_current(session)
        scope = "others" if others_only else "all"
    record_auth_event(
        event_type=AuthEventType.SESSION_REVOKED,
        actor=user,
        subject=user,
        subject_username=user.username,
        success=True,
        reason="self_revoked",
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={"count": count, "scope": scope},
    )
    return count, current_revoked


# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------


def bootstrap_superadmin(
    *,
    username: str,
    password: str,
    display_name: str = "",
    email: str = "",
) -> tuple[User, bool]:
    """Create the initial superadmin. Idempotent: re-running returns the existing
    superadmin without creating a duplicate.

    Returns ``(user, created)``. Raises ``ValueError`` if the username exists but
    is not a superadmin.
    """
    normalized = UserManager.normalize_username(username)
    existing = get_user_by_username(normalized)
    if existing is not None:
        if existing.authority_type != AuthorityType.SUPERADMIN:
            raise ValueError(f"Username {normalized!r} already exists and is not a superadmin.")
        return existing, False

    user = create_account(
        username=normalized,
        password=password,
        authority_type=AuthorityType.SUPERADMIN,
        provisioned_via=ProvisionedVia.BOOTSTRAP_COMMAND,
        must_change_password=True,
        display_name=display_name or normalized,
        email=email,
    )
    record_auth_event(
        event_type=AuthEventType.SUPERADMIN_BOOTSTRAP,
        subject=user,
        subject_username=user.username,
        success=True,
        reason="bootstrap_command",
    )
    return user, True


def _get_or_create_security_state(user: User, *, lock: bool = False) -> UserSecurityState:
    """The user's security state, created if missing.

    ``lock=True`` returns it locked for the caller's transaction (call inside
    ``atomic()``): the per-user mutex of the second-factor limit and of
    ``issue_session``.
    """
    if lock:
        state = get_security_state_for_update(user)
        if state is not None:
            return state
    state, _ = UserSecurityState.objects.get_or_create(
        user=user,
        defaults={"provisioned_via": ProvisionedVia.ADMIN_CREATED},
    )
    if lock:
        return get_security_state_for_update(user) or state
    return state


# ---------------------------------------------------------------------------
# Security mail, credential events (ROADMAP.md §17, Phase 2)
# ---------------------------------------------------------------------------
#
# Mail goes through the notifications outbox. A security message stores no
# body: the renderers in ``email_handlers`` build it, and mint any link, when
# the worker sends it. Nothing here sends mail inside the request.

_STAFF = "staff"


def queue_security_notice(user: User, kind: str, **extra: Any) -> None:
    """Queue a notice (no link) to the user's verified address, if they have one."""
    if not user.has_verified_email:
        return
    mail.queue_security_email(
        purpose=MAIL_NOTICE,
        account_type=_STAFF,
        account_id=str(user.id),
        context={"kind": kind, **extra},
        ttl=timedelta(hours=24),
    )


def _after_credential_event(user: User) -> None:
    """Kill every outstanding reset or verification link, sent or still queued.

    Called on a password change or reset, an email change, a block, and an MFA
    change. Revert links survive by design (``TokenPurpose.EMAIL_REVERT``).
    """
    UserToken.objects.filter(user=user).exclude(purpose=TokenPurpose.EMAIL_REVERT).delete()
    mail.cancel_queued_for_account(account_type=_STAFF, account_id=str(user.id), purposes=MAIL_LINK_PURPOSES)


def _clear_login_lockout(user: User) -> None:
    """Clear django-axes failures for this username only, never the IP (shared by others)."""
    from axes.utils import reset as axes_reset

    axes_reset(username=user.username)


# ---------------------------------------------------------------------------
# Second factor: one attempt limit shared by authenticator and backup codes
# ---------------------------------------------------------------------------


def check_second_factor(
    user: User,
    *,
    otp_code: str = "",
    backup_code: str = "",
    allow_backup: bool = False,
    failure_reason: str = "",
    ip_address: str | None = None,
    user_agent: str = "",
    device_id: str = "",
) -> str:
    """Verify an authenticator code, or a backup code where allowed; return which.

    Five wrong codes within 15 minutes lock the step for 15 minutes. The count is
    kept in the database, so it holds across worker processes, unlike the
    cache-backed login throttles. Raises ``MfaLockedError`` or ``MfaInvalidError``.

    The lock check, the verification, and the failure count all run under the
    row lock on the user's security state. Until 2026-09-27 the lock was read
    before any lock was held, so requests sent together all read "unlocked"
    and each got a guess past the limit.
    """
    with transaction.atomic():
        state = _get_or_create_security_state(user, lock=True)
        method, outcome = _check_second_factor_locked(
            state, user, otp_code=otp_code, backup_code=backup_code, allow_backup=allow_backup
        )
    _raise_unless_second_factor_passed(
        user,
        method,
        outcome,
        failure_reason=failure_reason,
        ip_address=ip_address,
        user_agent=user_agent,
        device_id=device_id,
    )
    return method


# Outcomes of one second-factor attempt (module-private; never stored or exposed).
_FACTOR_OK = "ok"
_FACTOR_LOCKED = "locked"
_FACTOR_INVALID = "invalid"
_FACTOR_INVALID_NOW_LOCKED = "invalid_now_locked"


def _check_second_factor_locked(
    state: UserSecurityState,
    user: User,
    *,
    otp_code: str,
    backup_code: str,
    allow_backup: bool,
) -> tuple[str, str]:
    """Verify one code while the caller holds the lock on ``state``; count a failure.

    Returns ``(method, outcome)``. Never raises, so the caller's transaction
    commits the failure count (and django-otp's own throttle) before anything is
    refused: the refusal is raised by ``_raise_unless_second_factor_passed``.
    """
    now = timezone.now()
    if state.mfa_locked_until is not None and state.mfa_locked_until > now:
        return "", _FACTOR_LOCKED
    if backup_code and allow_backup:
        method, ok = "backup", use_backup_code(user, backup_code)
    else:
        method, ok = "totp", bool(otp_code) and verify_totp_code(user, otp_code)
    if ok:
        if state.mfa_failures:
            UserSecurityState.objects.filter(pk=state.pk).update(mfa_failures=0, mfa_failures_since=None)
        return method, _FACTOR_OK
    return method, _FACTOR_INVALID_NOW_LOCKED if _record_second_factor_failure(state, now) else _FACTOR_INVALID


def _raise_unless_second_factor_passed(
    user: User,
    method: str,
    outcome: str,
    *,
    failure_reason: str = "",
    ip_address: str | None = None,
    user_agent: str = "",
    device_id: str = "",
) -> None:
    """Audit and raise a failed attempt (after its count has committed); no-op on success."""
    if outcome == _FACTOR_OK:
        return
    if outcome == _FACTOR_LOCKED:
        raise MfaLockedError
    record_auth_event(
        event_type=AuthEventType.MFA_VERIFICATION_FAILURE,
        actor=user,
        subject=user,
        subject_username=user.username,
        success=False,
        reason=failure_reason or f"invalid_{method}_code",
        ip_address=ip_address,
        user_agent=user_agent,
        device_id=device_id,
    )
    if outcome == _FACTOR_INVALID_NOW_LOCKED:
        record_auth_event(
            event_type=AuthEventType.MFA_LOCKED,
            subject=user,
            subject_username=user.username,
            success=False,
            reason="too_many_second_factor_failures",
            ip_address=ip_address,
            user_agent=user_agent,
            device_id=device_id,
        )
    raise MfaInvalidError


def _record_second_factor_failure(state: UserSecurityState, now: datetime) -> bool:
    """Count one wrong code on ``state``, which the caller holds locked; True if it locked the step."""
    if state.mfa_failures_since is None or now - state.mfa_failures_since > MFA_FAILURE_WINDOW:
        state.mfa_failures = 0
        state.mfa_failures_since = now
    state.mfa_failures += 1
    locked = state.mfa_failures >= MFA_FAILURE_LIMIT
    if locked:
        state.mfa_locked_until = now + MFA_LOCK_PERIOD
        state.mfa_failures = 0
        state.mfa_failures_since = None
    state.save(update_fields=["mfa_failures", "mfa_failures_since", "mfa_locked_until", "updated_at"])
    return locked


# ---------------------------------------------------------------------------
# Backup codes
# ---------------------------------------------------------------------------


def _backup_code_hash(code: str) -> str:
    normalized = "".join(code.split()).replace("-", "").lower()
    key = settings.MFA_BACKUP_CODE_KEY.encode()
    return hmac.new(key, normalized.encode(), hashlib.sha256).hexdigest()


def _new_backup_code() -> str:
    raw = "".join(secrets.choice(BACKUP_CODE_ALPHABET) for _ in range(BACKUP_CODE_LENGTH))
    half = BACKUP_CODE_LENGTH // 2
    return f"{raw[:half]}-{raw[half:]}"


def issue_backup_codes(user: User) -> list[str]:
    """Replace the user's backup codes with ten new ones; return them in plain text once."""
    codes = [_new_backup_code() for _ in range(BACKUP_CODE_COUNT)]
    key_id = settings.MFA_BACKUP_CODE_KEY_ID
    MfaBackupCode.objects.filter(user=user).delete()
    MfaBackupCode.objects.bulk_create(
        [MfaBackupCode(user=user, code_hash=_backup_code_hash(code), key_id=key_id) for code in codes]
    )
    return codes


def use_backup_code(user: User, code: str) -> bool:
    """Spend one backup code. A conditional update makes each code work exactly once."""
    if not code.strip():
        return False
    candidate = get_unused_backup_code_id(user, _backup_code_hash(code), settings.MFA_BACKUP_CODE_KEY_ID)
    if candidate is None:
        return False
    return MfaBackupCode.objects.filter(pk=candidate, used_at__isnull=True).update(used_at=timezone.now()) == 1


def backup_codes_remaining(user: User) -> int:
    return count_unused_backup_codes(user, settings.MFA_BACKUP_CODE_KEY_ID)


def _after_backup_code_used(user: User, *, ip_address: str | None, user_agent: str, device_id: str) -> None:
    remaining = backup_codes_remaining(user)
    record_auth_event(
        event_type=AuthEventType.BACKUP_CODE_USED,
        actor=user,
        subject=user,
        subject_username=user.username,
        success=True,
        ip_address=ip_address,
        user_agent=user_agent,
        device_id=device_id,
        metadata={"remaining": remaining},
    )
    queue_security_notice(user, NoticeKind.BACKUP_CODE_USED, remaining=remaining)


def regenerate_backup_codes(
    user: User,
    *,
    current_password: str,
    otp_code: str,
    ip_address: str | None = None,
    user_agent: str = "",
) -> list[str]:
    """Replace the backup codes after the password and a live authenticator code.

    A backup code is not accepted: losing the authenticator and then minting a
    fresh set from one leftover code would make the codes self-renewing. Raises
    ``MfaNotEnrolledError``, ``PasswordIncorrectError``, ``MfaLockedError`` or
    ``MfaInvalidError``.
    """
    if not has_confirmed_mfa(user):
        raise MfaNotEnrolledError
    if not user.check_password(current_password):
        raise PasswordIncorrectError
    check_second_factor(
        user,
        otp_code=otp_code,
        failure_reason="invalid_totp_code_backup_regenerate",
        ip_address=ip_address,
        user_agent=user_agent,
    )
    with transaction.atomic():
        codes = issue_backup_codes(user)
        queue_security_notice(user, NoticeKind.BACKUP_CODES_REGENERATED)
    record_auth_event(
        event_type=AuthEventType.BACKUP_CODES_ISSUED,
        actor=user,
        subject=user,
        subject_username=user.username,
        success=True,
        reason="regenerated",
        ip_address=ip_address,
        user_agent=user_agent,
    )
    return codes


# ---------------------------------------------------------------------------
# Emailed links (reset, verify, revert)
# ---------------------------------------------------------------------------


def mint_email_token(*, user: User, purpose: str, target_email: str, ttl: timedelta) -> str:
    """Create a one-time link token and store only its hash. Called at send time.

    A new reset or verification link replaces any unused one of the same kind.
    Revert links are never replaced: after two changes in a row, the first
    owner's link must still work. Reset and verify links are bound to the
    password epoch, so a password change kills them.
    """
    if purpose != TokenPurpose.EMAIL_REVERT:
        UserToken.objects.filter(user=user, purpose=purpose, used_at__isnull=True).delete()
    raw = secrets.token_urlsafe(EMAIL_TOKEN_BYTES)
    epoch = None
    if purpose != TokenPurpose.EMAIL_REVERT:
        epoch = _get_or_create_security_state(user).password_changed_at
    UserToken.objects.create(
        user=user,
        purpose=purpose,
        token_hash=hash_token(raw),
        target_email=target_email,
        credential_epoch=epoch,
        expires_at=timezone.now() + ttl,
    )
    return raw


def _token_matches_account(token: UserToken) -> bool:
    """Whether the account still looks the way it did when the link was sent."""
    user = token.user
    if token.purpose == TokenPurpose.EMAIL_REVERT:
        return True
    if not user.is_active:
        return False
    if token.credential_epoch != _get_or_create_security_state(user).password_changed_at:
        return False
    if token.purpose == TokenPurpose.PASSWORD_RESET:
        return user.has_verified_email and token.target_email == user.email
    return token.target_email == user.pending_email or (
        token.target_email == user.email and user.email_verified_at is None
    )


def _current_token(raw_token: str, purpose: str) -> UserToken:
    """Lock and return a live, matching token, or raise ``TokenInvalidError``. Call inside atomic."""
    token = get_email_token_for_update(hash_token(raw_token), purpose)
    if token is None or token.used_at is not None or token.expires_at <= timezone.now():
        raise TokenInvalidError
    if not _token_matches_account(token):
        raise TokenInvalidError
    return token


def _consume(token: UserToken) -> None:
    """Mark the token used; a second consumer of the same token gets ``TokenInvalidError``."""
    if UserToken.objects.filter(pk=token.pk, used_at__isnull=True).update(used_at=timezone.now()) != 1:
        raise TokenInvalidError


# ---------------------------------------------------------------------------
# Password reset by email
# ---------------------------------------------------------------------------


def is_email_reset_eligible(user: User) -> bool:
    """Email reset is only for active accounts with a verified email and a confirmed authenticator."""
    return user.is_active and user.has_verified_email and has_confirmed_mfa(user)


def request_password_reset(*, identifier: str, ip_address: str | None = None, user_agent: str = "") -> None:
    """Record a reset request. Identical work and answer whether or not the account exists.

    The notifications worker resolves it later (``resolve_password_reset_request``).
    Only a keyed hash of the identifier is audited, since people sometimes type a
    password into that field.
    """
    request = mail.record_recovery_request(kind=RECOVERY_PASSWORD_RESET, identifier=identifier, ip_address=ip_address)
    record_auth_event(
        event_type=AuthEventType.PASSWORD_RESET_REQUESTED,
        subject_username="",
        success=True,
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={"identifier_hmac": request.identifier_hmac},
    )


def resolve_password_reset_request(request: Any) -> None:
    """Worker side: queue a reset link if the identifier names an eligible account."""
    user = get_user_by_login_identifier(request.identifier)
    if user is None or not is_email_reset_eligible(user):
        return
    mail.queue_security_email(purpose=MAIL_PASSWORD_RESET, account_type=_STAFF, account_id=str(user.id))


def confirm_password_reset(
    *,
    raw_token: str,
    new_password: str,
    ip_address: str | None = None,
    user_agent: str = "",
) -> User:
    """Set a new password from a reset link.

    Revokes every session, clears the login lockout, kills every other link,
    and emails a notice. The second-factor lock is deliberately left alone, so a
    reset cannot be used to reset the code-guessing limit. Raises
    ``TokenInvalidError``; strength errors propagate as Django's ``ValidationError``
    and leave the link unused.
    """
    with transaction.atomic():
        token = _current_token(raw_token, TokenPurpose.PASSWORD_RESET)
        user = token.user
        validate_password_strength(new_password, user=user)
        _consume(token)
        user.set_password(new_password)
        user.save(update_fields=["password"])
        state = _get_or_create_security_state(user, lock=True)
        state.must_change_password = False
        state.password_changed_at = timezone.now()
        state.save(update_fields=["must_change_password", "password_changed_at", "updated_at"])
        revoke_all_user_sessions(user, SessionRevocationReason.PASSWORD_CHANGE)
        _after_credential_event(user)
        queue_security_notice(user, NoticeKind.PASSWORD_CHANGED)
    _clear_login_lockout(user)
    record_auth_event(
        event_type=AuthEventType.PASSWORD_RESET,
        actor=user,
        subject=user,
        subject_username=user.username,
        success=True,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    return user


# ---------------------------------------------------------------------------
# Email verification and change
# ---------------------------------------------------------------------------


def request_email_change(
    *,
    actor: User,
    target: User,
    new_email: str,
    ip_address: str | None = None,
    user_agent: str = "",
) -> User:
    """Propose a new address for ``target``; it becomes current only when verified.

    The new address gets a verification link. When the old address was verified,
    it gets a notice with a 7-day revert link. An empty ``new_email`` removes the
    address at once (the old verified address is still told). Raises
    ``EmailTakenError`` when another account holds the address.
    """
    new = new_email.strip().lower()
    old_email, old_verified = target.email, target.has_verified_email
    if new == old_email:
        if target.pending_email:
            target.pending_email = ""
            target.save(update_fields=["pending_email", "updated_at"])
        return target
    if new and email_in_use(new, exclude_user_id=target.pk):
        raise EmailTakenError
    with transaction.atomic():
        if new:
            target.pending_email = new
        else:
            target.email, target.email_verified_at, target.pending_email = "", None, ""
        target.save(update_fields=["email", "email_verified_at", "pending_email", "updated_at"])
        UserToken.objects.filter(user=target, purpose=TokenPurpose.EMAIL_VERIFY, used_at__isnull=True).delete()
        mail.cancel_queued_for_account(account_type=_STAFF, account_id=str(target.id), purposes=[MAIL_EMAIL_VERIFY])
        if new:
            mail.queue_security_email(
                purpose=MAIL_EMAIL_VERIFY,
                account_type=_STAFF,
                account_id=str(target.id),
                context={"email": new},
            )
        if old_verified:
            mail.queue_security_email(
                purpose=MAIL_EMAIL_CHANGE_NOTICE,
                account_type=_STAFF,
                account_id=str(target.id),
                context={"old_email": old_email, "new_email": new},
                ttl=timedelta(hours=24),
            )
    record_auth_event(
        event_type=AuthEventType.EMAIL_CHANGE_REQUESTED,
        actor=actor,
        subject=target,
        subject_username=target.username,
        success=True,
        reason="removed" if not new else "",
        ip_address=ip_address,
        user_agent=user_agent,
    )
    return target


def resend_email_verification(user: User) -> str:
    """Send a fresh verification link to the pending address, or to an unverified current one."""
    address = user.pending_email or (user.email if user.email and user.email_verified_at is None else "")
    if not address:
        raise NothingToVerifyError
    mail.queue_security_email(
        purpose=MAIL_EMAIL_VERIFY,
        account_type=_STAFF,
        account_id=str(user.id),
        context={"email": address},
    )
    return address


def confirm_email_verification(*, raw_token: str, ip_address: str | None = None, user_agent: str = "") -> User:
    """Verify an address from its link. A pending address becomes the current one.

    Raises ``TokenInvalidError``, or ``EmailTakenError`` if another account
    claimed the address in the meantime (the link stays usable).
    """
    with transaction.atomic():
        token = _current_token(raw_token, TokenPurpose.EMAIL_VERIFY)
        user = token.user
        changed = token.target_email == user.pending_email
        if changed and email_in_use(token.target_email, exclude_user_id=user.pk):
            raise EmailTakenError
        _consume(token)
        if changed:
            user.email, user.pending_email = token.target_email, ""
        user.email_verified_at = timezone.now()
        try:
            with transaction.atomic():
                user.save(update_fields=["email", "pending_email", "email_verified_at", "updated_at"])
        except IntegrityError as exc:
            raise EmailTakenError from exc
        if changed:
            _after_credential_event(user)
    record_auth_event(
        event_type=AuthEventType.EMAIL_VERIFIED,
        actor=user,
        subject=user,
        subject_username=user.username,
        success=True,
        reason="changed" if changed else "confirmed",
        ip_address=ip_address,
        user_agent=user_agent,
    )
    return user


_REVERT_BLOCK_REASON = "Email change reverted from the previous address. Awaiting Superadmin review."


def revert_email_change(*, raw_token: str, ip_address: str | None = None, user_agent: str = "") -> User:
    """ "This wasn't me": restore the previous address and block the account for review.

    Works for 7 days and survives a password change, so an attacker who changed
    the address and then reset the password cannot shut the owner out. Raises
    ``TokenInvalidError``.
    """
    with transaction.atomic():
        token = _current_token(raw_token, TokenPurpose.EMAIL_REVERT)
        _consume(token)
        user = get_user_for_update(token.user_id)
        if not email_in_use(token.target_email, exclude_user_id=user.pk):
            user.email, user.email_verified_at = token.target_email, timezone.now()
        user.pending_email = ""
        user.is_active = False
        user.save(update_fields=["email", "email_verified_at", "pending_email", "is_active", "updated_at"])
        state = _get_or_create_security_state(user)
        state.blocked_at, state.blocked_by, state.blocked_reason = timezone.now(), None, _REVERT_BLOCK_REASON
        state.save(update_fields=["blocked_at", "blocked_by", "blocked_reason", "updated_at"])
        revoke_all_user_sessions(user, SessionRevocationReason.BLOCKED)
        UserToken.objects.filter(user=user).delete()
        mail.cancel_queued_for_account(account_type=_STAFF, account_id=str(user.id), purposes=MAIL_LINK_PURPOSES)
    for event_type in (AuthEventType.EMAIL_CHANGE_REVERTED, AuthEventType.ACCOUNT_BLOCKED):
        record_auth_event(
            event_type=event_type,
            subject=user,
            subject_username=user.username,
            success=True,
            reason="email_change_reverted",
            ip_address=ip_address,
            user_agent=user_agent,
        )
    return user


def purge_expired_tokens(*, now: datetime | None = None) -> int:
    """Delete staff email-link tokens past their expiry (used ones are inert, but kept no longer)."""
    now = now or timezone.now()
    deleted, _ = UserToken.objects.filter(expires_at__lt=now).delete()
    return deleted
