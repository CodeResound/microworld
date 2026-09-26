"""Customer-portal JWT authentication.

A customer access token carries ``token_kind="customer"``, ``customer_id``,
and ``csid`` — and none of the staff claims — so this authenticator and the
staff ``SessionBoundJWTAuthentication`` reject each other's tokens by
construction. As on the staff surface, a valid JWT is not sufficient: every
request re-checks the server-side ``CustomerSession`` so blocking, logout,
revocation, and password change take effect immediately.
"""

from __future__ import annotations

from typing import Any

from django.utils import timezone
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken, TokenError
from rest_framework_simplejwt.tokens import AccessToken

from customers.constants import (
    CLAIM_CUSTOMER_ID,
    CLAIM_CUSTOMER_SESSION_ID,
    CLAIM_TOKEN_KIND,
    TOKEN_KIND_CUSTOMER,
)
from customers.models import Customer
from customers.selectors import get_session_by_id
from customers.services import session_predates_password_change


class CustomerJWTAuthentication(BaseAuthentication):
    """Bearer JWT authentication for the customer portal (session-bound)."""

    def authenticate(self, request: Any) -> tuple[Customer, AccessToken] | None:
        header = get_authorization_header(request).split()
        if not header or header[0].lower() != b"bearer":
            return None
        if len(header) != 2:
            raise AuthenticationFailed("Invalid Authorization header.", code="bad_header")
        try:
            token = AccessToken(header[1].decode())
        except TokenError as exc:
            raise InvalidToken("Token is invalid or expired.") from exc

        if token.get(CLAIM_TOKEN_KIND) != TOKEN_KIND_CUSTOMER:
            raise AuthenticationFailed("Not a customer token.", code="wrong_token_kind")

        session = get_session_by_id(str(token.get(CLAIM_CUSTOMER_SESSION_ID, "")))
        if session is None or not session.is_active:
            raise AuthenticationFailed("Session has been revoked.", code="session_revoked")

        now = timezone.now()
        if now >= session.expires_at or now >= session.idle_expires_at:
            raise AuthenticationFailed("Session has expired.", code="session_expired")

        customer = session.customer
        if str(customer.id) != str(token.get(CLAIM_CUSTOMER_ID, "")):
            raise AuthenticationFailed("Session does not match token subject.", code="session_mismatch")
        if not customer.is_active:
            raise AuthenticationFailed("Account is blocked.", code="account_blocked")
        if session_predates_password_change(session, customer):
            raise AuthenticationFailed("Session predates a password change.", code="session_stale")

        return customer, token

    def authenticate_header(self, request: Any) -> str:
        return 'Bearer realm="customer"'
