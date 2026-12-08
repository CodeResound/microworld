"""Staff security mail, rendered at send time by the notifications worker.

The notifications app stores no body for security mail. When the worker sends
one of these messages it calls the renderer registered here for its purpose.
The renderer re-reads the account, decides whether the message still applies,
mints any one-time link (keeping only its hash), and returns the message. A
database read or backup therefore never holds a usable link.

Every renderer returns ``None`` to cancel the message when the account no
longer qualifies. Links are built only from ``ADMIN_PORTAL_BASE_URL``, never
from a request, and carry the token in the URL fragment.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.conf import settings
from notifications.handlers import RenderedEmail, register_recovery_resolver, register_security_renderer
from notifications.services import render_email

from authenticate import services
from authenticate.constants import (
    EMAIL_REVERT_TTL,
    EMAIL_VERIFY_TTL,
    MAIL_EMAIL_CHANGE_NOTICE,
    MAIL_EMAIL_VERIFY,
    MAIL_NOTICE,
    MAIL_PASSWORD_RESET,
    PASSWORD_RESET_TTL,
    RECOVERY_PASSWORD_RESET,
    NoticeKind,
    TokenPurpose,
)
from authenticate.models import User
from authenticate.selectors import get_user_with_security_state

# Annotations only: another app's model is never used at runtime here (§4).
if TYPE_CHECKING:
    from notifications.models import OutboundEmail

# Fixed wording per notice. Subjects never contain anything a user typed.
_NOTICES: dict[str, tuple[str, str]] = {
    NoticeKind.PASSWORD_CHANGED: (
        "Your password was changed",
        "Every device was signed out. Sign in again with the new password.",
    ),
    NoticeKind.MFA_ENABLED: (
        "An authenticator was added",
        "Sign-ins now need a code from the authenticator app, or one of your backup codes.",
    ),
    NoticeKind.MFA_DISABLED: (
        "Your authenticator was removed",
        "Sign-ins no longer ask for an authenticator code, and your backup codes no longer work.",
    ),
    NoticeKind.BACKUP_CODE_USED: (
        "A backup code was used to sign in",
        "",
    ),
    NoticeKind.BACKUP_CODES_REGENERATED: (
        "New backup codes were created",
        "Your previous backup codes no longer work.",
    ),
    NoticeKind.ACCOUNT_BLOCKED: (
        "Your account was blocked",
        "You cannot sign in until the store owner restores the account.",
    ),
}


def _account(email: OutboundEmail) -> User | None:
    return get_user_with_security_state(email.account_id)


def _link(path: str, raw_token: str) -> str:
    return f"{settings.ADMIN_PORTAL_BASE_URL}/{path}#token={raw_token}"


def render_password_reset(email: OutboundEmail) -> RenderedEmail | None:
    user = _account(email)
    if user is None or not services.is_email_reset_eligible(user):
        return None
    raw = services.mint_email_token(
        user=user, purpose=TokenPurpose.PASSWORD_RESET, target_email=user.email, ttl=PASSWORD_RESET_TTL
    )
    minutes = int(PASSWORD_RESET_TTL.total_seconds() // 60)
    context = {"link": _link("reset-password", raw), "username": user.username, "minutes": minutes}
    return render_email("staff_password_reset", user.email, context)


def render_email_verify(email: OutboundEmail) -> RenderedEmail | None:
    user = _account(email)
    address = email.context.get("email", "")
    if user is None or not user.is_active or not address:
        return None
    still_wanted = address == user.pending_email or (address == user.email and user.email_verified_at is None)
    if not still_wanted:
        return None
    raw = services.mint_email_token(
        user=user, purpose=TokenPurpose.EMAIL_VERIFY, target_email=address, ttl=EMAIL_VERIFY_TTL
    )
    return render_email("staff_email_verify", address, {"link": _link("verify-email", raw), "username": user.username})


def render_email_change_notice(email: OutboundEmail) -> RenderedEmail | None:
    user = _account(email)
    old_email = email.context.get("old_email", "")
    if user is None or not old_email:
        return None
    raw = services.mint_email_token(
        user=user, purpose=TokenPurpose.EMAIL_REVERT, target_email=old_email, ttl=EMAIL_REVERT_TTL
    )
    context = {
        "link": _link("revert-email", raw),
        "username": user.username,
        "new_email": email.context.get("new_email", ""),
    }
    return render_email("staff_email_change_notice", old_email, context)


def render_notice(email: OutboundEmail) -> RenderedEmail | None:
    user = _account(email)
    kind = email.context.get("kind", "")
    if user is None or not user.has_verified_email or kind not in _NOTICES:
        return None
    headline, detail = _NOTICES[kind]
    if kind == NoticeKind.BACKUP_CODE_USED:
        remaining = int(email.context.get("remaining", 0))
        detail = f"You have {remaining} backup code{'s' if remaining != 1 else ''} left."
        if remaining <= 2:
            detail += " Create a new set from your security settings soon."
    context = {"headline": headline, "detail": detail, "username": user.username}
    return render_email("staff_notice", user.email, context)


def register() -> None:
    register_security_renderer(MAIL_PASSWORD_RESET, render_password_reset)
    register_security_renderer(MAIL_EMAIL_VERIFY, render_email_verify)
    register_security_renderer(MAIL_EMAIL_CHANGE_NOTICE, render_email_change_notice)
    register_security_renderer(MAIL_NOTICE, render_notice)
    register_recovery_resolver(RECOVERY_PASSWORD_RESET, services.resolve_password_reset_request)
