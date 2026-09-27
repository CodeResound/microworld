"""Scoped rate throttles for the authenticate endpoints.

Rates live in ``settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']``. These
complement django-axes (which does the stateful lockout); throttling caps burst
rate per IP and per submitted username before credentials are even checked.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from rest_framework.permissions import SAFE_METHODS
from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle

from authenticate.constants import (
    THROTTLE_SCOPE_EMAIL_RESEND,
    THROTTLE_SCOPE_LOGIN_IP,
    THROTTLE_SCOPE_LOGIN_USER,
    THROTTLE_SCOPE_PASSWORD_CHECK,
    THROTTLE_SCOPE_REFRESH,
    THROTTLE_SCOPE_RESET_IDENTIFIER,
    THROTTLE_SCOPE_RESET_IP,
    THROTTLE_SCOPE_TOKEN_CONFIRM,
)
from authenticate.managers import UserManager


def submitted_identity(request: Any, field: str) -> str:
    """The normalized text a throttle keys on, or ``""`` when there is none.

    Throttles run before the serializer, so ``request.data`` is still whatever
    the client sent. A JSON array body is a ``list`` and a field can hold any
    JSON value; reading either as a dict of strings raised, and the throttle
    answered an unauthenticated request with a 500 (2026-09-27). A non-object
    body or a value the serializer's ``CharField`` would reject gives ``""`` —
    no key, so the serializer's 400 is the answer. A number is keyed as its
    text, exactly as the serializer reads it, so ``5`` and ``"5"`` share a bucket.
    """
    data = request.data
    if not isinstance(data, Mapping):
        return ""
    value = data.get(field, "")
    if isinstance(value, bool) or not isinstance(value, str | int | float):
        return ""
    return UserManager.normalize_username(str(value))


class LoginIPThrottle(SimpleRateThrottle):
    """Per-IP cap on login attempts."""

    scope = THROTTLE_SCOPE_LOGIN_IP

    def get_cache_key(self, request: Any, view: Any) -> str | None:
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class LoginUsernameThrottle(SimpleRateThrottle):
    """Per-username cap on login attempts (mitigates targeting one account)."""

    scope = THROTTLE_SCOPE_LOGIN_USER

    def get_cache_key(self, request: Any, view: Any) -> str | None:
        username = submitted_identity(request, "username")
        if not username:
            return None
        return self.cache_format % {"scope": self.scope, "ident": username}


class RefreshThrottle(SimpleRateThrottle):
    """Per-IP cap on refresh calls."""

    scope = THROTTLE_SCOPE_REFRESH

    def get_cache_key(self, request: Any, view: Any) -> str | None:
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class _PerIPThrottle(SimpleRateThrottle):
    def get_cache_key(self, request: Any, view: Any) -> str | None:
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class PasswordResetIPThrottle(_PerIPThrottle):
    """Per-IP cap on password-reset requests."""

    scope = THROTTLE_SCOPE_RESET_IP


class PasswordResetIdentifierThrottle(SimpleRateThrottle):
    """Per-identifier cap on reset requests, applied before any account lookup.

    Keyed on the normalized identifier whether or not it names an account, so
    being throttled reveals nothing about which accounts exist.
    """

    scope = THROTTLE_SCOPE_RESET_IDENTIFIER

    def get_cache_key(self, request: Any, view: Any) -> str | None:
        identifier = submitted_identity(request, "identifier")
        if not identifier:
            return None
        return self.cache_format % {"scope": self.scope, "ident": identifier}


class TokenConfirmThrottle(_PerIPThrottle):
    """Per-IP cap on presenting emailed links (reset, verify, revert)."""

    scope = THROTTLE_SCOPE_TOKEN_CONFIRM


class EmailResendThrottle(UserRateThrottle):
    """Per-user cap on asking for another verification email."""

    scope = THROTTLE_SCOPE_EMAIL_RESEND


class PasswordCheckThrottle(UserRateThrottle):
    """Per-user cap on the endpoints that re-check the current password after login.

    Password change, MFA enrol and disable, backup-code regeneration, and an
    email change on ``PATCH me/`` share this one bucket (``auth_password_check``),
    so a stolen session cannot use them as an unlimited password-guessing
    oracle: axes watches only the login form (2026-09-27 audit). Reads
    (``GET``) on the same views are never counted.
    """

    scope = THROTTLE_SCOPE_PASSWORD_CHECK

    def get_cache_key(self, request: Any, view: Any) -> str | None:
        if request.method in SAFE_METHODS or not self.checks_password(request):
            return None
        return super().get_cache_key(request, view)

    def checks_password(self, request: Any) -> bool:
        """Whether this request is one that re-checks the password."""
        return True


class ProfilePasswordCheckThrottle(PasswordCheckThrottle):
    """``PATCH me/``: only an edit that can check the password is counted.

    The password is checked when ``email`` changes, and only then may
    ``current_password`` matter; a plain name or phone edit is not counted.
    Throttles run before the serializer, so this reads the raw body, the same
    way ``submitted_identity`` does.
    """

    def checks_password(self, request: Any) -> bool:
        data = request.data
        return isinstance(data, Mapping) and ("email" in data or "current_password" in data)
