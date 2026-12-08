"""Read-only query logic for the authenticate app (no side effects)."""

from __future__ import annotations

from django.db import models
from django.db.models import Exists, OuterRef, QuerySet
from django.db.models.functions import Lower
from django.utils import timezone
from django_otp.plugins.otp_totp.models import TOTPDevice

from authenticate.constants import AuthorityType
from authenticate.managers import UserManager
from authenticate.models import AuthEvent, AuthSession, MfaBackupCode, User, UserSecurityState, UserToken

# Which authority tier each actor tier may manage (concept hierarchy):
# superadmin manages admins; an admin manages no one.
#
# The ladder is deliberately one tier deep, and removing the staff tier on
# 2026-08-18 collapsed all account provisioning onto superadmin. That is the
# intended posture, not a gap: the store owner holds superadmin and issues an
# admin login per person, so no admin can create, block, or reset another.
_MANAGED_TIER: dict[str, str | None] = {
    AuthorityType.SUPERADMIN: AuthorityType.ADMIN,
    AuthorityType.ADMIN: None,
}


def managed_tier_for(actor: User) -> str | None:
    """The single authority tier this actor may manage, or None."""
    return _MANAGED_TIER.get(actor.authority_type)


# All accounts use a single TOTP device under this fixed name.
TOTP_DEVICE_NAME = "default"


def get_user_by_username(username: str) -> User | None:
    """Return the active-or-blocked user for a normalized username, or None."""
    normalized = UserManager.normalize_username(username)
    return User.objects.filter(username=normalized).select_related("security_state").first()


def get_user_by_login_identifier(identifier: str) -> User | None:
    """The account a password-reset request names: a username, or a staff email.

    Emails are stored lowercased and are unique when set, so either form matches
    at most one account.
    """
    normalized = UserManager.normalize_username(identifier)
    if not normalized:
        return None
    # One indexed lookup per form rather than ``username = x OR LOWER(email) = x``:
    # with ``.first()``'s ORDER BY id, PostgreSQL answered the OR by walking the
    # primary key. A username cannot contain "@" (validators.USERNAME_PATTERN),
    # so an identifier with one is looked up as an email first; the username
    # lookup stays as a fallback for any account created outside that rule.
    # Each lookup is on a unique key, so no ordering: ``.first()`` would add
    # ORDER BY id, which the planner can satisfy by walking the primary key
    # instead of the unique index.
    if "@" in normalized:
        by_email = _users_with_email_key().filter(_email_key_match(normalized)).select_related("security_state")
        user = next(iter(by_email[:1]), None)
        if user is not None:
            return user
    return next(iter(User.objects.filter(username=normalized).select_related("security_state")[:1]), None)


def _users_with_email_key() -> QuerySet[User]:
    """Users with ``email_key`` = ``LOWER(email)``, the ``uniq_user_email_ci`` expression.

    The unique index is ``LOWER(email) WHERE NOT (email = '')`` (``models.User``
    ``Meta.constraints``). A lookup must name that expression *and* that
    predicate for PostgreSQL to serve it from the index; ``email = %s`` can use
    neither, and also missed an address stored in mixed case.
    """
    return User.objects.alias(email_key=Lower("email"))


def _email_key_match(email: str) -> models.Q:
    return models.Q(email_key=email.strip().lower()) & ~models.Q(email="")


def email_in_use(email: str, *, exclude_user_id: object = None) -> bool:
    """True when another staff account already holds ``email`` (case-insensitive)."""
    queryset = _users_with_email_key().filter(_email_key_match(email))
    if exclude_user_id is not None:
        queryset = queryset.exclude(pk=exclude_user_id)
    return queryset.exists()


def username_in_use(username: str) -> bool:
    """True when an account already holds this (normalized) username."""
    return User.objects.filter(username=UserManager.normalize_username(username)).exists()


def get_user_with_security_state(user_id: object) -> User | None:
    """Any account (active or blocked) by id, with its security state joined, or None."""
    return User.objects.select_related("security_state").filter(pk=user_id).first()


def get_user_for_update(user_id: object) -> User:
    """The account row, locked for the caller's transaction. Call inside ``atomic()``."""
    return User.objects.select_for_update().get(pk=user_id)


def count_unused_backup_codes(user: User, key_id: str) -> int:
    """Unused backup codes under the current key. Codes under a retired key no longer work."""
    return MfaBackupCode.objects.filter(user=user, key_id=key_id, used_at__isnull=True).count()


def get_unused_backup_code_id(user: User, code_hash: str, key_id: str) -> object | None:
    """Primary key of the user's unused backup code with this keyed hash, or None."""
    return (
        MfaBackupCode.objects.filter(user=user, code_hash=code_hash, key_id=key_id, used_at__isnull=True)
        .values_list("pk", flat=True)
        .first()
    )


def get_security_state_for_update(user: User) -> UserSecurityState | None:
    """The user's security state, locked for the caller's transaction, or None.

    The row every account has, so its lock is the per-user mutex: the
    second-factor limit and ``issue_session`` serialize on it. Call inside
    ``atomic()``.
    """
    return UserSecurityState.objects.select_for_update().filter(user=user).first()


def get_email_token_for_update(token_hash: str, purpose: str) -> UserToken | None:
    """An emailed-link token (any state) by hash and purpose, locked, with its user. Call inside ``atomic()``."""
    return (
        UserToken.objects.select_for_update()
        .select_related("user")
        .filter(token_hash=token_hash, purpose=purpose)
        .first()
    )


def get_active_user_by_id(user_id: str) -> User | None:
    """Return the active user with this id, or None.

    For any app that assigns work or records to a member of staff.
    Deliberately excludes deactivated accounts: a record whose owner
    can no longer log in is unowned in every sense that matters, and a client
    that assigned it would get a 200 back for work nobody will do.

    Authority-tier rules are the caller's business, not this selector's — one
    app may want to exclude Superadmins from an assignee picker while another
    does not, and encoding either preference here would push one app's policy
    onto the next.
    """
    return User.objects.filter(pk=user_id, is_active=True).first()


def get_active_admins() -> QuerySet[User]:
    """Every active account holding Admin authority, by username.

    For alerts about records nobody owns — a low-stock warning, an unassigned
    incoming order — which fan out to every active Admin.

    Deactivated accounts are excluded for the same reason
    ``get_active_user_by_id`` excludes them: writing to a queue nobody can log in
    to read is not delivery. Superadmins are excluded because they are a platform
    authority that does not participate in day-to-day store operations
    (``concepts/authenticate.txt``) — the one place this module does encode an
    authority-tier rule, and it does so because "who is an Admin" is this app's
    question, not the caller's.
    """
    return User.objects.filter(authority_type=AuthorityType.ADMIN, is_active=True).order_by("username")


def get_first_active_staff_account() -> User | None:
    """Any active staff account, preferring an Admin over a Superadmin.

    For management commands that must attribute imported or seeded rows to a
    real account (the per-app `seed_demo_*` commands, as a fallback when the
    demo admins are absent). Prefers Admin because that is the
    operational tier; falls back to Superadmin so a freshly bootstrapped
    environment — which has only a Superadmin — is not stranded.
    """
    return (
        User.objects.filter(is_active=True, is_staff=True)
        .order_by(
            models.Case(
                models.When(authority_type=AuthorityType.ADMIN, then=models.Value(0)),
                default=models.Value(1),
                output_field=models.IntegerField(),
            ),
            "created_at",
        )
        .first()
    )


def get_active_sessions_for_user(user: User) -> QuerySet[AuthSession]:
    """Every unrevoked session row for a user (one per device), live or expired.

    ``is_active`` only turns False when something revokes the row, so an
    expired session keeps it until then. Use this to revoke; use
    ``get_live_sessions_for_user`` for what is actually signed in.
    """
    return AuthSession.objects.filter(user=user, is_active=True).order_by("last_used_at")


def get_live_sessions_for_user(user: User) -> QuerySet[AuthSession]:
    """The user's signed-in sessions: unrevoked and within both lifetimes.

    What the session lists show and what ``AUTH_MAX_ACTIVE_DEVICES`` counts —
    an expired session can no longer be refreshed, so it holds no device slot.
    """
    now = timezone.now()
    return AuthSession.objects.filter(user=user, is_active=True, expires_at__gt=now, idle_expires_at__gt=now).order_by(
        "last_used_at"
    )


def get_active_sessions_for_user_for_update(user: User) -> list[AuthSession]:
    """Every unrevoked session row for a user, locked for the caller's transaction."""
    return list(AuthSession.objects.select_for_update().filter(user=user, is_active=True))


def get_active_sessions_in_family(family_id: object) -> QuerySet[AuthSession]:
    """Every unrevoked session sharing a refresh-rotation family."""
    return AuthSession.objects.filter(family_id=family_id, is_active=True)


def get_active_session_for_device(user: User, device_id: str) -> AuthSession | None:
    """The single active session bound to a given device, or None."""
    return AuthSession.objects.filter(user=user, device_id=device_id, is_active=True).first()


def get_active_session_by_refresh_hash(refresh_hash: str) -> AuthSession | None:
    """Active session whose refresh token hashes to ``refresh_hash``, or None."""
    return (
        AuthSession.objects.select_related("user", "user__security_state")
        .filter(refresh_token_hash=refresh_hash, is_active=True)
        .first()
    )


def get_active_session_by_refresh_hash_for_update(refresh_hash: str) -> AuthSession | None:
    """As above, but locking the session row for the caller's transaction.

    Rotation is a read-then-write: refresh reads the active session, retires it,
    and inserts its replacement. Without a lock two requests carrying the same
    token both read the row as active, both retire it, and both insert — and the
    second insert violates ``uniq_active_session_per_device``, surfacing as a 500
    and logging the user out. That is not an exotic interleaving: an expired
    access token makes every in-flight request 401 at once, and a client that
    refreshes on 401 fires several rotations for one token as a matter of course.

    ``of=("self",)`` locks the session row alone. ``select_related`` pulls
    ``user__security_state`` through a LEFT OUTER JOIN (a reverse one-to-one),
    and PostgreSQL refuses ``FOR UPDATE`` against the nullable side of an outer
    join — so an unqualified lock here would fail on the production engine while
    passing on SQLite. Must be called inside ``transaction.atomic()``.
    """
    return (
        AuthSession.objects.select_related("user", "user__security_state")
        .select_for_update(of=("self",))
        .filter(refresh_token_hash=refresh_hash, is_active=True)
        .first()
    )


def get_session_by_refresh_hash(refresh_hash: str) -> AuthSession | None:
    """Any session (active or not) for a refresh hash — used for reuse detection."""
    return AuthSession.objects.filter(refresh_token_hash=refresh_hash).first()


def get_session_by_id(session_id: str) -> AuthSession | None:
    """Session by primary key (the JWT ``sid``), or None.

    Carries everything the authenticator checks on every request in the one
    query: the user, their security state, and ``user_has_confirmed_mfa`` (the
    ``has_confirmed_mfa`` rule as an ``Exists`` subquery), which the
    superadmin enrolment gate needs. A separate device lookup would add a
    query to every superadmin request in the project.
    """
    return (
        AuthSession.objects.select_related("user", "user__security_state")
        .annotate(user_has_confirmed_mfa=Exists(TOTPDevice.objects.filter(user=OuterRef("user_id"), confirmed=True)))
        .filter(pk=session_id)
        .first()
    )


def get_confirmed_totp_devices(user: User) -> QuerySet[TOTPDevice]:
    """Every confirmed TOTP device for this user, whatever its name.

    **Deliberately not scoped to ``TOTP_DEVICE_NAME``.** This app's own
    enrollment only ever creates ``"default"``, but ``django_otp.plugins.otp_totp``
    is installed and registers ``TOTPDevice`` in the Django admin, so a device
    can arrive under another name. Scoping the *detection* of MFA to one name
    while ``reset_mfa``/``disable_mfa`` delete across all names left the two
    disagreeing in the dangerous direction: a confirmed device the user could
    see in the admin, believed was protecting the account, and which login
    silently ignored. Asking "does any confirmed device exist" fails closed.
    """
    return TOTPDevice.objects.filter(user=user, confirmed=True)


def get_confirmed_totp_device(user: User) -> TOTPDevice | None:
    """The user's active, confirmed TOTP device, or None (see above on naming)."""
    return get_confirmed_totp_devices(user).first()


def get_unconfirmed_totp_device(user: User) -> TOTPDevice | None:
    """The user's pending (unconfirmed) TOTP device, or None.

    Name-scoped, unlike the confirmed lookups: this addresses the enrollment
    *this app* started, and picking up a half-finished device from somewhere
    else would let ``mfa/verify/`` confirm a secret the user never scanned here.
    """
    return TOTPDevice.objects.filter(user=user, name=TOTP_DEVICE_NAME, confirmed=False).first()


def has_confirmed_mfa(user: User) -> bool:
    """Whether the user has completed MFA enrollment (derived — never stored)."""
    return get_confirmed_totp_devices(user).exists()


def get_manageable_users(actor: User) -> QuerySet[User]:
    """Accounts the actor is authorized to manage (their one managed tier).

    ``has_mfa`` is annotated so the account list's two MFA fields read one
    subquery result per row instead of issuing up to two ``TOTPDevice``
    queries per user (2026-08-17 audit, P2). Same rule as
    ``get_confirmed_totp_devices``: any confirmed device counts, whatever its
    name.
    """
    tier = managed_tier_for(actor)
    if tier is None:
        return User.objects.none()
    return (
        User.objects.filter(authority_type=tier)
        .select_related("security_state")
        .annotate(has_mfa=Exists(TOTPDevice.objects.filter(user=OuterRef("pk"), confirmed=True)))
        .order_by("username")
    )


def get_manageable_user(actor: User, user_id: str) -> User | None:
    """A single account within the actor's managed tier, or None."""
    return get_manageable_users(actor).filter(pk=user_id).first()


def get_user_session_by_id(user: User, session_id: str) -> AuthSession | None:
    """A session belonging to ``user`` by id (active or not), or None."""
    return AuthSession.objects.filter(user=user, pk=session_id).first()


def get_events_for_user(user: User) -> QuerySet[AuthEvent]:
    """Authentication audit events where ``user`` is the subject, newest first."""
    return AuthEvent.objects.filter(subject=user).select_related("actor").order_by("-created_at")
