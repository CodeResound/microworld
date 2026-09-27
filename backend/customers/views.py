"""Thin views for the customers app (§6).

Three surfaces: public account endpoints (register/login/refresh — no auth,
scoped throttles), customer self-service (CustomerJWTAuthentication; every
query ownership-scoped so another customer's record is indistinguishable from
absent), and staff admin oversight (interim §9 `is_staff` gate). Business
logic lives in ``services.py``; queries in ``selectors.py``.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from typing import Any

from core.network import client_ip
from core.pagination import StandardPagination
from core.responses import PublicCacheMixin, error_response, success_response
from django.conf import settings
from inventory.selectors import get_product_by_id, get_variant_by_id
from inventory.serializers import display_rating
from rest_framework import status
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle, SimpleRateThrottle
from rest_framework.views import APIView

from customers import selectors, services
from customers.authentication import CustomerJWTAuthentication
from customers.constants import (
    CLAIM_CUSTOMER_SESSION_ID,
    REVIEW_ORDERINGS,
    REVIEW_STATUS_ALL,
    THROTTLE_SCOPE_ACTIVITY,
    THROTTLE_SCOPE_CODE,
    THROTTLE_SCOPE_EMAIL_CHANGE,
    THROTTLE_SCOPE_EMAIL_RESEND,
    THROTTLE_SCOPE_LOGIN,
    THROTTLE_SCOPE_PASSWORD_CHECK,
    THROTTLE_SCOPE_REFRESH,
    THROTTLE_SCOPE_REGISTER,
    THROTTLE_SCOPE_RESET_EMAIL,
    THROTTLE_SCOPE_RESET_IP,
    THROTTLE_SCOPE_TOKEN_CONFIRM,
    TRUSTED_DEVICE_TTL,
    ErrorCode,
    ReviewStatus,
)
from customers.exceptions import AccountLockedError, AuthError, CustomersError, DeletionBlockedError, OtpRequiredError
from customers.models import Customer
from customers.serializers import (
    ActivityEventAdminSerializer,
    ActivityTrackSerializer,
    AddressSerializer,
    BlockSerializer,
    ChallengeResendSerializer,
    ChangePasswordSerializer,
    CodeConfirmSerializer,
    CustomerAdminDetailSerializer,
    CustomerAdminListSerializer,
    CustomerSessionSerializer,
    DeleteAccountSerializer,
    EmailChangeSerializer,
    LoginSerializer,
    LoginVerifySerializer,
    ModerateSerializer,
    OtpSettingSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    ProfileSerializer,
    RecentlyViewedSerializer,
    RefreshSerializer,
    RegisterSerializer,
    RestoreSerializer,
    ReviewModerationSerializer,
    ReviewOwnSerializer,
    ReviewPublicSerializer,
    ReviewSubmitSerializer,
    ReviewWriteSerializer,
    StockAlertCreateSerializer,
    StockAlertSerializer,
    TokenSerializer,
    TrustedDeviceSerializer,
    WishlistAddSerializer,
    WishlistItemSerializer,
)


def _require_customer(request: Request) -> Customer:
    if not isinstance(request.user, Customer):
        raise NotAuthenticated("Customer authentication required.")
    return request.user


def _require_staff(request: Request) -> None:
    """Interim access check (§9): admin oversight is staff-only."""
    if not request.user.is_authenticated:
        raise NotAuthenticated("Authentication required.")
    if not request.user.is_staff:
        raise PermissionDenied("Staff access required.")


# Codes whose status is not the class default (AuthError 401, RuleError 400).
_STATUS_BY_CODE: dict[str, int] = {
    ErrorCode.ACCOUNT_LOCKED: status.HTTP_429_TOO_MANY_REQUESTS,
    ErrorCode.OTP_RATE_LIMITED: status.HTTP_429_TOO_MANY_REQUESTS,
    ErrorCode.PASSWORD_WEAK: status.HTTP_400_BAD_REQUEST,
    ErrorCode.PASSWORD_INCORRECT: status.HTTP_400_BAD_REQUEST,
    ErrorCode.EMAIL_TAKEN: status.HTTP_409_CONFLICT,
    ErrorCode.DELETION_BLOCKED: status.HTTP_409_CONFLICT,
    ErrorCode.STOCK_ALERT_EMAIL_UNVERIFIED: status.HTTP_403_FORBIDDEN,
    ErrorCode.CUSTOMER_DELETED: status.HTTP_409_CONFLICT,
    ErrorCode.REVIEW_CHANGED: status.HTTP_409_CONFLICT,
    ErrorCode.SESSION_CONFLICT: status.HTTP_409_CONFLICT,
}


def _domain_error(exc: CustomersError) -> Response:
    default = status.HTTP_401_UNAUTHORIZED if isinstance(exc, AuthError) else status.HTTP_400_BAD_REQUEST
    details: dict[str, Any] | None = None
    if isinstance(exc, OtpRequiredError):
        details = {"challenge_id": exc.challenge_id, "expires_at": exc.expires_at}
    elif isinstance(exc, AccountLockedError):
        details = {"locked_until": exc.locked_until}
    elif isinstance(exc, DeletionBlockedError):
        details = {"order_numbers": exc.order_numbers}
    elif exc.code == ErrorCode.PASSWORD_INCORRECT:
        details = {"current_password": ["Incorrect."]}
    return error_response(exc.code, exc.message, details=details, http_status=_STATUS_BY_CODE.get(exc.code, default))


def _optional_uuid(source: Any, key: str, message: str) -> tuple[str | None, dict[str, list[str]]]:
    """An optional UUID parameter: (value or None, field errors)."""
    raw = source.get(key)
    if raw in (None, ""):
        return None, {}
    try:
        uuid.UUID(str(raw))
    except (ValueError, TypeError):
        return None, {key: [message]}
    return str(raw), {}


def _client_meta(request: Request) -> dict[str, Any]:
    # Proxy-aware (NUM_PROXIES), matching what the throttles count.
    return {
        "ip_address": client_ip(request),
        "user_agent": request.META.get("HTTP_USER_AGENT", ""),
    }


# ---------------------------------------------------------------------------
# Cookie transport (staging/production) and the Origin check
# ---------------------------------------------------------------------------
#
# Development returns the refresh token and the trusted-device secret in the
# body. Staging and production (AUTH_REFRESH_COOKIE_ENABLED) keep both in
# Secure, HttpOnly, SameSite=Lax cookies scoped to /api/v1/customers/, which
# JavaScript can never read.


def _cookies_enabled() -> bool:
    return bool(settings.AUTH_REFRESH_COOKIE_ENABLED)


def _set_cookie(response: Response, name: str, value: str, *, max_age: int | None = None) -> None:
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        secure=settings.AUTH_REFRESH_COOKIE_SECURE,
        httponly=True,
        samesite=settings.AUTH_REFRESH_COOKIE_SAMESITE,
        path=settings.CUSTOMER_COOKIE_PATH,
    )


def _emit_refresh(response: Response, raw: str) -> None:
    if _cookies_enabled():
        _set_cookie(response, settings.CUSTOMER_REFRESH_COOKIE_NAME, raw)
    else:
        response.data["data"]["refresh"] = raw


def _emit_trust(response: Response, raw: str | None) -> None:
    if raw is None:
        return
    if _cookies_enabled():
        _set_cookie(
            response, settings.CUSTOMER_DEVICE_COOKIE_NAME, raw, max_age=int(TRUSTED_DEVICE_TTL.total_seconds())
        )
    else:
        response.data["data"]["trust_token"] = raw


def _clear_refresh(response: Response) -> None:
    if _cookies_enabled():
        response.delete_cookie(settings.CUSTOMER_REFRESH_COOKIE_NAME, path=settings.CUSTOMER_COOKIE_PATH)


def _refresh_token(request: Request, validated: dict[str, Any]) -> str:
    if _cookies_enabled():
        return request.COOKIES.get(settings.CUSTOMER_REFRESH_COOKIE_NAME, "")
    return validated.get("refresh", "")


def _trust_secret(request: Request, validated: dict[str, Any]) -> str:
    if _cookies_enabled():
        return request.COOKIES.get(settings.CUSTOMER_DEVICE_COOKIE_NAME, "")
    return validated.get("trust_token", "")


def _origin_refused(request: Request) -> Response | None:
    """When the refresh travels in a cookie, only an allow-listed Origin may use it.

    SameSite=Lax still lets a sibling subdomain send the cookie, so the Origin
    header is checked too. Applied to every view that reads or sets the
    customer cookies: login and login/verify (which set them — a cross-site
    form could otherwise sign the browser in to an attacker's account, login
    CSRF; 2026-09-27), refresh and logout. Not applied in development, where no
    cookie is used.
    """
    if not _cookies_enabled():
        return None
    origin = request.headers.get("Origin", "")
    if origin and origin in getattr(settings, "CORS_ALLOWED_ORIGINS", []):
        return None
    return error_response(
        ErrorCode.ORIGIN_NOT_ALLOWED,
        "This request did not come from an allowed site.",
        http_status=status.HTTP_403_FORBIDDEN,
    )


class _PerCustomerThrottle(SimpleRateThrottle):
    """A fixed scope counted per signed-in customer, as ``ScopedRateThrottle`` counts.

    A view can carry only one ``throttle_scope``; a view that needs two budgets
    lists one subclass per scope. Keyed on the customer (the client IP before
    authentication succeeds, which the view then refuses with 401).
    """

    def get_cache_key(self, request: Request, view: Any) -> str | None:
        user = request.user
        ident = user.pk if user is not None and user.is_authenticated else self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class _PasswordCheckThrottle(_PerCustomerThrottle):
    """Every endpoint that re-checks the current password after login shares this budget."""

    scope = THROTTLE_SCOPE_PASSWORD_CHECK


class _EmailChangeThrottle(_PerCustomerThrottle):
    """Email change mails two addresses per request, so it has a budget of its own too."""

    scope = THROTTLE_SCOPE_EMAIL_CHANGE


def _session_response(customer: Customer, access: str, refresh: str, message: str) -> Response:
    response = success_response({"access": access, "customer": ProfileSerializer(customer).data}, message=message)
    _emit_refresh(response, refresh)
    return response


# ---------------------------------------------------------------------------
# Public account endpoints
# ---------------------------------------------------------------------------


class RegisterView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_REGISTER

    def post(self, request: Request) -> Response:
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.register_customer(**serializer.validated_data, ip_address=_client_meta(request)["ip_address"])
        except CustomersError as exc:
            return _domain_error(exc)
        # The same answer whether or not the address already had an account.
        return success_response(
            message="Check your email to finish creating your account.",
            http_status=status.HTTP_202_ACCEPTED,
        )


class LoginView(APIView):
    """POST /api/v1/customers/login/ — public. JSON only (a cross-site HTML form
    cannot send it) and, with cookie transport, an allow-listed Origin."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_LOGIN

    def post(self, request: Request) -> Response:
        refused = _origin_refused(request)
        if refused is not None:
            return refused
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        trust = _trust_secret(request, data)
        data.pop("trust_token", None)
        try:
            customer, _session, access, refresh = services.login_customer(
                **data, trust_secret=trust, **_client_meta(request)
            )
        except CustomersError as exc:
            return _domain_error(exc)
        return _session_response(customer, access, refresh, "Logged in.")


class LoginVerifyView(APIView):
    """POST /api/v1/customers/login/verify/ — public. Finish a login with its
    emailed code. JSON only and Origin-checked, like login."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_CODE

    def post(self, request: Request) -> Response:
        refused = _origin_refused(request)
        if refused is not None:
            return refused
        serializer = LoginVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            customer, _session, access, refresh, trust = services.verify_login_code(
                **serializer.validated_data, **_client_meta(request)
            )
        except CustomersError as exc:
            return _domain_error(exc)
        response = _session_response(customer, access, refresh, "Logged in.")
        _emit_trust(response, trust)
        return response


class LoginResendView(APIView):
    """POST /api/v1/customers/login/resend/ — public. Email a fresh code for a live login."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_CODE

    def post(self, request: Request) -> Response:
        serializer = ChallengeResendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.resend_challenge(**serializer.validated_data)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(message="A new code is on its way.", http_status=status.HTTP_202_ACCEPTED)


class RefreshView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_REFRESH

    def post(self, request: Request) -> Response:
        refused = _origin_refused(request)
        if refused is not None:
            return refused
        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw = _refresh_token(request, serializer.validated_data)
        if not raw:
            return error_response(
                ErrorCode.REFRESH_INVALID, "No refresh credential supplied.", http_status=status.HTTP_401_UNAUTHORIZED
            )
        try:
            _customer, _session, access, refresh = services.refresh_customer_session(raw_refresh=raw)
        except CustomersError as exc:
            response = _domain_error(exc)
            _clear_refresh(response)
            return response
        response = success_response({"access": access})
        _emit_refresh(response, refresh)
        return response


class LogoutView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        _require_customer(request)
        refused = _origin_refused(request)
        if refused is not None:
            return refused
        session = selectors.get_session_by_id(str(request.auth.get("csid", "")))
        if session is not None:
            services.logout_customer(session=session)
        response = success_response(message="Logged out.")
        _clear_refresh(response)
        return response


# ---------------------------------------------------------------------------
# Customer self-service
# ---------------------------------------------------------------------------


class MeView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        return success_response(ProfileSerializer(customer).data)

    def patch(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = ProfileSerializer(customer, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        services.update_profile(
            customer=customer, ip_address=_client_meta(request)["ip_address"], **serializer.validated_data
        )
        return success_response(ProfileSerializer(customer).data)


class PasswordChangeView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [_PasswordCheckThrottle]

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.change_password(customer=customer, **serializer.validated_data)
        except CustomersError as exc:
            return _domain_error(exc)
        response = success_response(message="Password changed. Please log in again.")
        _clear_refresh(response)
        return response


# ---------------------------------------------------------------------------
# Email links, recovery and account security (ROADMAP.md §17, Phase 3)
# ---------------------------------------------------------------------------
#
# The link pages are public: the customer may be signed out or on another
# device. The token travels in the POST body, taken by the storefront from the
# URL fragment, so opening a link consumes nothing.


class VerifyEmailView(APIView):
    """POST /api/v1/customers/verify-email/ — public. Confirm an address from its link."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_TOKEN_CONFIRM

    def post(self, request: Request) -> Response:
        serializer = TokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.confirm_email_verification(raw_token=serializer.validated_data["token"])
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(message="Email address confirmed.")


class VerifyEmailResendView(APIView):
    """POST /api/v1/customers/me/verify-email/resend/ — send another verification link."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_EMAIL_RESEND

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        try:
            address = services.resend_verification(customer)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(
            {"email": address}, message="A verification link is on its way.", http_status=status.HTTP_202_ACCEPTED
        )


class _ResetEmailThrottle(SimpleRateThrottle):
    """Per submitted email, applied before any lookup and counted whether or not an account has it."""

    scope = THROTTLE_SCOPE_RESET_EMAIL

    def get_cache_key(self, request: Request, view: Any) -> str | None:
        # Runs before the serializer, so the body may be anything JSON allows. A
        # non-object body raised here (``list.get``) — a 500 until 2026-09-27.
        # No key for it or for a non-text email: the serializer's 400 answers.
        data = request.data
        value = data.get("email", "") if isinstance(data, Mapping) else ""
        email = value.strip().lower() if isinstance(value, str) else ""
        if not email:
            return None
        return self.cache_format % {"scope": self.scope, "ident": email}


class PasswordResetView(APIView):
    """POST /api/v1/customers/password/reset/ — public. Always 202, whatever the email."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle, _ResetEmailThrottle]
    throttle_scope = THROTTLE_SCOPE_RESET_IP

    def post(self, request: Request) -> Response:
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.request_password_reset(
            email=serializer.validated_data["email"], ip_address=_client_meta(request)["ip_address"]
        )
        return success_response(
            message="If an account uses that email, a reset link is on its way.",
            http_status=status.HTTP_202_ACCEPTED,
        )


class PasswordResetConfirmView(APIView):
    """POST /api/v1/customers/password/reset/confirm/ — public. Set a new password from the link."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_TOKEN_CONFIRM

    def post(self, request: Request) -> Response:
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.confirm_password_reset(
                raw_token=serializer.validated_data["token"],
                new_password=serializer.validated_data["new_password"],
            )
        except CustomersError as exc:
            return _domain_error(exc)
        response = success_response(message="Password changed. Sign in with the new password.")
        _clear_refresh(response)
        return response


class EmailRevertView(APIView):
    """POST /api/v1/customers/email/revert/ — public. "This wasn't me" from the previous address."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_TOKEN_CONFIRM

    def post(self, request: Request) -> Response:
        serializer = TokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.revert_email_change(raw_token=serializer.validated_data["token"])
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(
            message="Your previous email address is back and every device was signed out. "
            "Use 'Forgot password' to choose a new password."
        )


class EmailChangeView(APIView):
    """POST /api/v1/customers/me/email/ — ask to move the account to a new address."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [_PasswordCheckThrottle, _EmailChangeThrottle]

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = EmailChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            customer = services.request_email_change(customer=customer, **serializer.validated_data)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(
            ProfileSerializer(customer).data,
            message="Check the new address for a confirmation link.",
            http_status=status.HTTP_202_ACCEPTED,
        )


class SessionListView(APIView):
    """GET /api/v1/customers/me/sessions/ — where the customer is signed in."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        sessions = selectors.get_active_sessions(customer)
        context = {"current_session_id": request.auth.get(CLAIM_CUSTOMER_SESSION_ID, "")}
        return success_response(CustomerSessionSerializer(sessions, many=True, context=context).data)


class SessionDetailView(APIView):
    """DELETE /api/v1/customers/me/sessions/<id>/ — sign one session out."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def delete(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        if not services.sign_out_session(customer=customer, session_id=pk):
            raise NotFound
        response = success_response(message="Signed out.")
        if str(pk) == str(request.auth.get(CLAIM_CUSTOMER_SESSION_ID, "")):
            _clear_refresh(response)  # this device signed itself out
        return response


class SessionRevokeOthersView(APIView):
    """POST /api/v1/customers/me/sessions/revoke-others/ — sign out every other session."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        count = services.sign_out_other_sessions(
            customer=customer, current_session_id=request.auth.get(CLAIM_CUSTOMER_SESSION_ID, "")
        )
        return success_response({"revoked": count}, message="Signed out everywhere else.")


class TrustedDeviceListView(APIView):
    """GET /api/v1/customers/me/devices/ — devices that skip the login code."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        return success_response(TrustedDeviceSerializer(selectors.get_trusted_devices(customer), many=True).data)


class TrustedDeviceDetailView(APIView):
    """DELETE /api/v1/customers/me/devices/<id>/ — stop trusting a device."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def delete(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        device = selectors.get_trusted_device(customer, pk)
        if device is None:
            raise NotFound
        services.forget_trusted_device(device=device)
        return success_response(message="The device will be asked for a code next time.")


class OtpSettingView(APIView):
    """POST /api/v1/customers/me/security/otp/ — start changing "always ask for a code"."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = OtpSettingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            challenge = services.request_otp_setting(customer=customer, enabled=serializer.validated_data["enabled"])
        except CustomersError as exc:
            return _domain_error(exc)
        if challenge is None:
            return success_response(ProfileSerializer(customer).data, message="Nothing to change.")
        return success_response(
            {"challenge_id": str(challenge.id), "expires_at": challenge.expires_at},
            message="A code is on its way to your email.",
            http_status=status.HTTP_202_ACCEPTED,
        )


class OtpSettingConfirmView(APIView):
    """POST /api/v1/customers/me/security/otp/confirm/ — apply it with the emailed code."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_CODE

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = CodeConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            customer = services.confirm_otp_setting(customer=customer, **serializer.validated_data)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(ProfileSerializer(customer).data, message="Setting changed.")


class DeleteAccountView(APIView):
    """POST /api/v1/customers/me/delete/ — start deleting the account (password, then a code)."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [_PasswordCheckThrottle]

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = DeleteAccountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            challenge = services.request_account_deletion(
                customer=customer, password=serializer.validated_data["password"]
            )
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(
            {"challenge_id": str(challenge.id), "expires_at": challenge.expires_at},
            message="A code is on its way to your email.",
            http_status=status.HTTP_202_ACCEPTED,
        )


class DeleteAccountConfirmView(APIView):
    """POST /api/v1/customers/me/delete/confirm/ — delete (anonymize) the account with the code."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_CODE

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = CodeConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.confirm_account_deletion(customer=customer, **serializer.validated_data)
        except CustomersError as exc:
            return _domain_error(exc)
        response = success_response(message="Your account was deleted.")
        _clear_refresh(response)
        return response


class AddressView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        return success_response(AddressSerializer(selectors.get_addresses(customer), many=True).data)

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = AddressSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            address = services.create_address(customer=customer, **serializer.validated_data)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(AddressSerializer(address).data, http_status=status.HTTP_201_CREATED)


class AddressDetailView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def patch(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        address = selectors.get_address(customer, pk)
        if address is None:
            raise NotFound
        serializer = AddressSerializer(address, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        address = services.update_address(customer=customer, address=address, **serializer.validated_data)
        return success_response(AddressSerializer(address).data)

    def delete(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        address = selectors.get_address(customer, pk)
        if address is None:
            raise NotFound
        services.delete_address(address=address)
        return success_response(message="Deleted.")


class WishlistView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        product_id, errors = _optional_uuid(request.query_params, "product", "Must be a product id.")
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        rows = selectors.get_wishlist(customer, product_id=product_id)
        return success_response(WishlistItemSerializer(rows, many=True).data)

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = WishlistAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = get_product_by_id(serializer.validated_data["product"])
        if product is None:
            raise NotFound
        variant = None
        variant_id = serializer.validated_data["variant"]
        if variant_id is not None:
            variant = get_variant_by_id(variant_id)
            if variant is None:
                raise NotFound
        try:
            item = services.add_to_wishlist(customer=customer, product=product, variant=variant)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(WishlistItemSerializer(item).data, http_status=status.HTTP_201_CREATED)


class StockAlertListView(APIView):
    """GET/POST /api/v1/customers/me/stock-alerts/ — back-in-stock alerts."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        return success_response(StockAlertSerializer(selectors.get_own_stock_alerts(customer), many=True).data)

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = StockAlertCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        variant = get_variant_by_id(serializer.validated_data["variant"])
        if variant is None:
            raise NotFound
        try:
            alert = services.create_stock_alert(customer=customer, variant=variant)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(StockAlertSerializer(alert).data, http_status=status.HTTP_201_CREATED)


class StockAlertDetailView(APIView):
    """DELETE /api/v1/customers/me/stock-alerts/<id>/ — cancel or clear an alert."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def delete(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        alert = selectors.get_own_stock_alert(customer, pk)
        if alert is None:
            raise NotFound
        services.delete_stock_alert(alert=alert)
        return success_response(message="Removed.")


class WishlistDetailView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def delete(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        item = selectors.get_wishlist_item(customer, pk)
        if item is None:
            raise NotFound
        services.remove_from_wishlist(customer=customer, item=item)
        return success_response(message="Removed.")


class MyReviewsView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        product_id, errors = _optional_uuid(request.query_params, "product", "Must be a product id.")
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        reviews = selectors.get_own_reviews(customer, product_id=product_id)
        return success_response(ReviewOwnSerializer(reviews, many=True).data)

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = ReviewSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        product = get_product_by_id(data.pop("product"))
        if product is None:
            raise NotFound
        try:
            review = services.submit_review(customer=customer, product=product, **data)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(ReviewOwnSerializer(review).data, http_status=status.HTTP_201_CREATED)


class MyReviewDetailView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def patch(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        review = selectors.get_own_review(customer, pk)
        if review is None:
            raise NotFound
        serializer = ReviewWriteSerializer(review, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        review = services.edit_review(customer=customer, review=review, **serializer.validated_data)
        return success_response(ReviewOwnSerializer(review).data)

    def delete(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        review = selectors.get_own_review(customer, pk)
        if review is None:
            raise NotFound
        services.delete_review(review=review)
        return success_response(message="Deleted.")


class ActivityTrackView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_ACTIVITY

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = ActivityTrackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        product = None
        if data.get("product"):
            # Only products the storefront shows are trackable; a hidden id is
            # indistinguishable from absent, so recently viewed can never
            # surface a card the storefront 404s.
            product = selectors.get_storefront_product(data["product"])
            if product is None:
                raise NotFound
        services.log_activity(
            customer=customer,
            event_type=data["event_type"],
            product=product,
            search_query=data.get("search_query", ""),
        )
        return success_response(message="Recorded.", http_status=status.HTTP_201_CREATED)


class RecentlyViewedView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        return success_response(RecentlyViewedSerializer(selectors.get_recently_viewed(customer), many=True).data)


# ---------------------------------------------------------------------------
# Public reviews
# ---------------------------------------------------------------------------


class ProductReviewsPublicView(PublicCacheMixin, APIView):
    """Published reviews of one product + the derived rating aggregate in meta."""

    authentication_classes: list = []  # public: a sent token is ignored, never refused
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_read"

    def get(self, request: Request) -> Response:
        product_id = request.query_params.get("product", "")
        try:
            uuid.UUID(product_id)
        except (ValueError, TypeError):
            return error_response("VALIDATION_ERROR", "Invalid input.", details={"product": ["Must be a product id."]})
        ordering = request.query_params.get("ordering") or "newest"
        raw_rating = request.query_params.get("rating") or ""
        errors: dict[str, list[str]] = {}
        if ordering not in REVIEW_ORDERINGS:
            errors["ordering"] = [f"Must be one of: {', '.join(REVIEW_ORDERINGS)}."]
        if raw_rating and raw_rating not in ("1", "2", "3", "4", "5"):
            errors["rating"] = ["Must be a whole number from 1 to 5."]
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        rows = selectors.get_published_reviews_for_product(
            product_id, ordering=ordering, rating=int(raw_rating) if raw_rating else None
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        verified = services.verified_buyer_ids(product_id, [review.customer_id for review in page])
        data = ReviewPublicSerializer(page, many=True, context={"verified_customer_ids": verified}).data
        response = paginator.get_paginated_response(data)
        average, count = selectors.get_rating_aggregate(product_id)
        response.data["meta"]["rating"] = {
            "average": display_rating(average),
            "count": count,
            "breakdown": selectors.get_rating_breakdown(product_id),
        }
        return response


# ---------------------------------------------------------------------------
# Admin oversight
# ---------------------------------------------------------------------------


class CustomerAdminListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        status_param = request.query_params.get("status", "")
        if status_param not in ("", "active", "blocked"):
            return error_response(
                "VALIDATION_ERROR",
                "Invalid input.",
                details={"status": ["Must be 'active' or 'blocked' (omit for all)."]},
            )
        rows = selectors.search_customers(request.query_params.get("q", "").strip(), status=status_param)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        return paginator.get_paginated_response(CustomerAdminListSerializer(page, many=True).data)


class CustomerAdminDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        customer = selectors.get_customer_by_id(pk)
        if customer is None:
            raise NotFound
        return success_response(CustomerAdminDetailSerializer(customer).data)


class CustomerBlockView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        customer = selectors.get_customer_by_id(pk)
        if customer is None:
            raise NotFound
        serializer = BlockSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.block_customer(actor=request.user, customer=customer, **serializer.validated_data)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(CustomerAdminDetailSerializer(customer).data)


class CustomerRestoreView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        customer = selectors.get_customer_by_id(pk)
        if customer is None:
            raise NotFound
        serializer = RestoreSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.restore_customer(actor=request.user, customer=customer, **serializer.validated_data)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(CustomerAdminDetailSerializer(customer).data)


class CustomerActivityAdminView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        customer = selectors.get_customer_by_id(pk)
        if customer is None:
            raise NotFound
        rows = selectors.get_activity_for_customer(customer)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        return paginator.get_paginated_response(ActivityEventAdminSerializer(page, many=True).data)


class CustomerWishlistAdminView(APIView):
    """GET /api/v1/customers/admin/<id>/wishlist/ — one customer's wishlist (staff)."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        customer = selectors.get_customer_by_id(pk)
        if customer is None:
            raise NotFound
        return success_response(
            WishlistItemSerializer(selectors.get_wishlist(customer, include_hidden=True), many=True).data
        )


class ReviewModerationQueueView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        errors: dict[str, list[str]] = {}
        status_param = request.query_params.get("status", ReviewStatus.PENDING)
        if status_param != REVIEW_STATUS_ALL and status_param not in ReviewStatus.values:
            errors["status"] = [f"Must be one of: {', '.join([*ReviewStatus.values, REVIEW_STATUS_ALL])}."]
        customer_id = None
        if request.query_params.get("customer"):
            try:
                customer_id = uuid.UUID(request.query_params["customer"])
            except ValueError:
                errors["customer"] = ["Must be a UUID."]
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        rows = selectors.get_moderation_queue(
            None if status_param == REVIEW_STATUS_ALL else status_param, customer_id=customer_id
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        return paginator.get_paginated_response(ReviewModerationSerializer(page, many=True).data)


class ReviewModerateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        review = selectors.get_review_by_id(pk)
        if review is None:
            raise NotFound
        serializer = ModerateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            review = services.moderate_review(actor=request.user, review=review, **serializer.validated_data)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(ReviewModerationSerializer(review).data)
