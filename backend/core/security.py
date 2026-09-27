"""Opaque-secret and session primitives shared by the two sign-in surfaces (§2).

``authenticate`` (staff) and ``customers`` (storefront) each issue refresh
tokens, emailed-link tokens and — customers only — trusted-device secrets, and
each stores only a digest of what it hands out. Until 2026-09-27 both apps
carried their own copy of these helpers (``authenticate.services.hash_token``,
``customers.services.sha256_hex``, two ``_session_lifetimes``, two password-epoch
checks). They live here once so the two surfaces cannot drift apart.

Only pure primitives belong here: nothing reads or writes a model. How many
bytes a token carries, which model stores it, and when a token is refused stay
with the owning app.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime

from django.conf import settings
from django.utils import timezone


def new_opaque_token(nbytes: int) -> str:
    """A fresh URL-safe random secret carrying ``nbytes`` bytes of entropy.

    Handed to the client once and never stored raw: persist
    ``hash_opaque_token`` of it instead.
    """
    return secrets.token_urlsafe(nbytes)


def hash_opaque_token(raw_token: str) -> str:
    """SHA-256 hex digest of a raw opaque secret — the only form ever persisted.

    A plain digest is enough because every value hashed here is a
    high-entropy random secret from ``new_opaque_token``. Low-entropy secrets
    (backup codes, one-time codes) need a keyed hash and do not belong here.
    """
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def session_lifetimes(now: datetime | None = None) -> tuple[datetime, datetime]:
    """``(idle_expires_at, expires_at)`` for a session starting at ``now``.

    Both surfaces read the same settings: ``AUTH_SESSION_IDLE_LIFETIME`` and
    ``AUTH_SESSION_ABSOLUTE_LIFETIME``. ``now`` defaults to the current time.
    """
    start = timezone.now() if now is None else now
    return start + settings.AUTH_SESSION_IDLE_LIFETIME, start + settings.AUTH_SESSION_ABSOLUTE_LIFETIME


def credentials_predate_password_change(
    *, auth_time: datetime | None, created_at: datetime, password_changed_at: datetime | None
) -> bool:
    """True when credentials proven at ``auth_time`` predate the last password change.

    ``auth_time`` is when the password (or code) was last proven for the
    session; refresh rotation carries it forward, so a session rotated after a
    reset from a login made before it is still refused. A session without one
    falls back to ``created_at``. No recorded password change means nothing
    predates it.
    """
    if password_changed_at is None:
        return False
    return (auth_time or created_at) < password_changed_at
