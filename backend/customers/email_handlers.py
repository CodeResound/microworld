"""Customer security mail, rendered at send time by the notifications worker.

The outbox stores no body for these messages. When the worker sends one it
calls the renderer registered here for its purpose; the renderer re-reads the
account, decides whether the message still applies, creates any link or code
(keeping only its hash), and returns the message. Every renderer returns
``None`` to cancel a message that no longer applies.

Links are built only from ``STOREFRONT_BASE_URL``, never from a request, with
the token in the URL fragment. Customer names never appear in these emails.

This module also registers the newsletter audience (``CustomerNewsletterAudience``):
the notifications announcement fan-out reads who opted in, and its one-click
unsubscribe turns the consent off, only through that provider, so notifications
never imports this app.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from django.conf import settings
from notifications.handlers import (
    RenderedEmail,
    register_newsletter_audience,
    register_recovery_resolver,
    register_security_renderer,
)
from notifications.services import render_email

from customers import services
from customers.constants import (
    CODE_TTL,
    EMAIL_REVERT_TTL,
    MAIL_ACCOUNT_EXISTS,
    MAIL_CODE,
    MAIL_EMAIL_CHANGE_NOTICE,
    MAIL_NOTICE,
    MAIL_PASSWORD_RESET,
    MAIL_VERIFY_EMAIL,
    PASSWORD_RESET_TTL,
    RECOVERY_PASSWORD_RESET,
    VERIFY_EMAIL_TTL,
    ChallengePurpose,
    NoticeKind,
    TokenPurpose,
)
from customers.models import Customer
from customers.selectors import (
    count_newsletter_recipients,
    customer_email_in_use,
    get_challenge,
    get_customer_by_id,
    get_newsletter_recipients,
    is_newsletter_recipient,
)

# Annotations only: another app's model is never used at runtime here (§4).
if TYPE_CHECKING:
    from notifications.models import OutboundEmail

_CODE_HEADLINES: dict[str, str] = {
    ChallengePurpose.LOGIN: "Your sign-in code",
    ChallengePurpose.OTP_SETTING: "Your code to change your sign-in settings",
    ChallengePurpose.DELETE_ACCOUNT: "Your code to delete your account",
}

_NOTICES: dict[str, tuple[str, str]] = {
    NoticeKind.PASSWORD_CHANGED: (
        "Your password was changed",
        "Every device was signed out. Sign in again with the new password.",
    ),
    NoticeKind.EMAIL_CHANGED: (
        "Your email address was changed",
        "This address now signs in to your account and receives its emails.",
    ),
    NoticeKind.OTP_SETTING_CHANGED: (
        "Your sign-in code setting was changed",
        "You can review it in your account's security settings.",
    ),
}


def _account(email: OutboundEmail) -> Customer | None:
    customer = get_customer_by_id(email.account_id)
    if customer is None or customer.is_deleted:
        return None
    return customer


def _link(path: str, raw_token: str) -> str:
    return f"{settings.STOREFRONT_BASE_URL}/{path}#token={raw_token}"


def render_verify_email(email: OutboundEmail) -> RenderedEmail | None:
    customer = _account(email)
    address = email.context.get("email", "")
    if customer is None or not customer.is_active or not address:
        return None
    is_pending = address == customer.pending_email
    if not (is_pending or (address == customer.email and customer.email_verified_at is None)):
        return None
    if is_pending and customer_email_in_use(address, exclude_pk=customer.pk):
        # Tell the owner of that inbox, without handing anyone a link.
        return render_email("customer_email_in_use", address, {"storefront_url": settings.STOREFRONT_BASE_URL})
    raw = services.mint_email_token(
        customer=customer, purpose=TokenPurpose.VERIFY_EMAIL, target_email=address, ttl=VERIFY_EMAIL_TTL
    )
    return render_email("customer_verify_email", address, {"link": _link("verify-email", raw)})


def render_account_exists(email: OutboundEmail) -> RenderedEmail | None:
    customer = _account(email)
    if customer is None:
        return None
    base = settings.STOREFRONT_BASE_URL
    context = {"login_url": f"{base}/login", "reset_url": f"{base}/forgot-password"}
    return render_email("customer_account_exists", customer.email, context)


def render_code(email: OutboundEmail) -> RenderedEmail | None:
    challenge = get_challenge(email.context.get("challenge_id"))
    # The challenge must belong to the account the message was queued for, and
    # still be waiting for its code.
    if challenge is None or str(challenge.customer_id) != email.account_id:
        return None
    if challenge.consumed_at is not None or challenge.customer.is_deleted or not challenge.customer.is_active:
        return None
    code = services.mint_challenge_code(challenge)
    context = {
        "code": code,
        "headline": _CODE_HEADLINES.get(challenge.purpose, "Your code"),
        "minutes": int(CODE_TTL.total_seconds() // 60),
    }
    return render_email("customer_code", challenge.customer.email, context)


def render_password_reset(email: OutboundEmail) -> RenderedEmail | None:
    customer = _account(email)
    if customer is None or not customer.is_active:
        return None
    raw = services.mint_email_token(
        customer=customer, purpose=TokenPurpose.PASSWORD_RESET, target_email=customer.email, ttl=PASSWORD_RESET_TTL
    )
    minutes = int(PASSWORD_RESET_TTL.total_seconds() // 60)
    return render_email(
        "customer_password_reset", customer.email, {"link": _link("reset-password", raw), "minutes": minutes}
    )


def render_email_change_notice(email: OutboundEmail) -> RenderedEmail | None:
    customer = _account(email)
    old_email = email.context.get("old_email", "")
    if customer is None or not old_email:
        return None
    # Sent late, after the change was verified and the password changed since
    # it was requested: the link would be dead on arrival (owner decision D-a,
    # 2026-09-27), so no link is minted and the message is cancelled.
    if services.email_change_settled(customer, previous_email=old_email, changed_since=email.created_at):
        return None
    raw = services.mint_email_token(
        customer=customer, purpose=TokenPurpose.EMAIL_REVERT, target_email=old_email, ttl=EMAIL_REVERT_TTL
    )
    context = {"link": _link("revert-email", raw), "new_email": email.context.get("new_email", "")}
    return render_email("customer_email_change_notice", old_email, context)


def render_notice(email: OutboundEmail) -> RenderedEmail | None:
    customer = _account(email)
    kind = email.context.get("kind", "")
    if customer is None or not customer.is_email_verified or kind not in _NOTICES:
        return None
    headline, detail = _NOTICES[kind]
    return render_email("customer_notice", customer.email, {"headline": headline, "detail": detail})


class CustomerNewsletterAudience:
    """The newsletter audience notifications reads: active, not deleted, email
    verified, opted in (``selectors._newsletter_audience``). ``account_id`` is
    the customer id; unsubscribing records the consent change like any other."""

    def is_recipient(self, account_id: Any) -> bool:
        return is_newsletter_recipient(account_id)

    def count(self) -> int:
        return count_newsletter_recipients()

    def recipients(self, *, after_pk: Any, limit: int) -> list[Customer]:
        return get_newsletter_recipients(after_pk=after_pk, limit=limit)

    def unsubscribe(self, *, account_id: Any, ip_address: str | None) -> bool:
        return services.unsubscribe_newsletter(customer_id=account_id, ip_address=ip_address)


def register() -> None:
    register_security_renderer(MAIL_VERIFY_EMAIL, render_verify_email)
    register_security_renderer(MAIL_ACCOUNT_EXISTS, render_account_exists)
    register_security_renderer(MAIL_CODE, render_code)
    register_security_renderer(MAIL_PASSWORD_RESET, render_password_reset)
    register_security_renderer(MAIL_EMAIL_CHANGE_NOTICE, render_email_change_notice)
    register_security_renderer(MAIL_NOTICE, render_notice)
    register_recovery_resolver(RECOVERY_PASSWORD_RESET, services.resolve_password_reset_request)
    register_newsletter_audience(CustomerNewsletterAudience())
