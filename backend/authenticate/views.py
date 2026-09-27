"""Thin views for the authenticate app.

Views receive the request, validate input, call a service, translate domain
exceptions into the standard error envelope, and shape the response. No business
logic lives here.
"""

from __future__ import annotations

from typing import Any

from core.network import client_ip
from core.pagination import StandardPagination
from core.permissions import require_superadmin
from core.responses import error_response, success_response
from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from authenticate import services
from authenticate.constants import ALL_CREDENTIAL_SETUP_STEPS, CredentialSetupStep, ErrorCode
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
from authenticate.selectors import (
    get_events_for_user,
    get_live_sessions_for_user,
    get_manageable_users,
)
from authenticate.serializers import (
    AccountAdminSerializer,
    AccountCreateSerializer,
    AccountUpdateSerializer,
    AdminResetPasswordSerializer,
    AuthEventSerializer,
    BackupCodesRegenerateSerializer,
    BlockAccountSerializer,
    CurrentUserSerializer,
    LoginSerializer,
    MfaDisableSerializer,
    MfaEnrollSerializer,
    MfaVerifySerializer,
    OwnProfileUpdateSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RefreshSerializer,
    RevokeOwnSessionsSerializer,
    RevokeTargetSessionsSerializer,
    SessionSerializer,
    TokenSerializer,
)
from authenticate.throttling import (
    EmailResendThrottle,
    LoginIPThrottle,
    LoginUsernameThrottle,
    PasswordCheckThrottle,
    PasswordResetIdentifierThrottle,
    PasswordResetIPThrottle,
    ProfilePasswordCheckThrottle,
    RefreshThrottle,
    TokenConfirmThrottle,
)


def _client_ip(request: Request) -> str | None:
    # Proxy-aware via NUM_PROXIES — keeps audit rows in step with what the
    # throttles and axes attribute the request to (2026-08-17 audit, S7).
    return client_ip(request)


def _user_agent(request: Request) -> str:
    return request.META.get("HTTP_USER_AGENT", "")[:2000]


def _emit_refresh(response: Response, raw_token: str) -> None:
    """Return the refresh token via HttpOnly cookie (prod) or response body (dev)."""
    if settings.AUTH_REFRESH_COOKIE_ENABLED:
        response.set_cookie(
            settings.AUTH_REFRESH_COOKIE_NAME,
            raw_token,
            secure=settings.AUTH_REFRESH_COOKIE_SECURE,
            httponly=settings.AUTH_REFRESH_COOKIE_HTTPONLY,
            samesite=settings.AUTH_REFRESH_COOKIE_SAMESITE,
            path=settings.AUTH_REFRESH_COOKIE_PATH,
        )
    else:
        response.data["data"]["refresh"] = raw_token


def _clear_refresh_cookie(response: Response) -> None:
    if settings.AUTH_REFRESH_COOKIE_ENABLED:
        response.delete_cookie(
            settings.AUTH_REFRESH_COOKIE_NAME,
            path=settings.AUTH_REFRESH_COOKIE_PATH,
        )


def _mfa_locked() -> Response:
    # A lock, not a rate limit, so no Retry-After (like the customer login lockout).
    return error_response(
        ErrorCode.MFA_LOCKED,
        "Too many wrong codes. Try again in 15 minutes.",
        http_status=status.HTTP_429_TOO_MANY_REQUESTS,
    )


def _token_invalid() -> Response:
    return error_response(
        ErrorCode.TOKEN_INVALID,
        "This link is invalid or has expired. Ask for a new one.",
        http_status=status.HTTP_400_BAD_REQUEST,
    )


def _email_taken() -> Response:
    return error_response(
        ErrorCode.EMAIL_TAKEN,
        "That email address is already used by another account.",
        details={"email": ["Already in use."]},
        http_status=status.HTTP_409_CONFLICT,
    )


# Credential gates (``authentication.py``): while an account must change its
# password or (superadmin) enrol an authenticator, the authenticator refuses every
# staff request with a 403 unless the view lists the step here, per HTTP method.
# Only the views a user needs to finish the step, or to leave, are listed.
_MFA_ENROLLMENT_ONLY = frozenset({CredentialSetupStep.MFA_ENROLLMENT})

# Views that re-check the current password add the per-user password-check
# throttle on top of the project defaults (anon/user), rather than replacing them.
_PASSWORD_CHECK_THROTTLES = [*APIView.throttle_classes, PasswordCheckThrottle]


def _resolve_refresh_token(request: Request, validated: dict[str, Any]) -> str:
    """Prefer the HttpOnly cookie (prod); fall back to the request body (dev)."""
    if settings.AUTH_REFRESH_COOKIE_ENABLED:
        return request.COOKIES.get(settings.AUTH_REFRESH_COOKIE_NAME, "")
    return validated.get("refresh", "")


class LoginView(APIView):
    """POST /api/v1/auth/login/ — public. Verify credentials, open a device session."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginIPThrottle, LoginUsernameThrottle]

    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            result = services.login(
                request=request,
                username=data["username"],
                password=data["password"],
                device_id=data["device_id"],
                device_name=data.get("device_name", ""),
                otp_code=data.get("otp_code", ""),
                backup_code=data.get("backup_code", ""),
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        except InvalidCredentialsError:
            return error_response(
                ErrorCode.CREDENTIALS_INVALID,
                "Invalid username or password.",
                http_status=status.HTTP_401_UNAUTHORIZED,
            )
        except MfaRequiredError:
            return error_response(
                ErrorCode.MFA_REQUIRED,
                "An authenticator code is required to complete login.",
                http_status=status.HTTP_401_UNAUTHORIZED,
            )
        except MfaInvalidError:
            return error_response(
                ErrorCode.MFA_INVALID,
                "The authenticator code or backup code is invalid or expired.",
                http_status=status.HTTP_401_UNAUTHORIZED,
            )
        except MfaLockedError:
            return _mfa_locked()
        except DeviceLimitError:
            return error_response(
                ErrorCode.DEVICE_LIMIT_REACHED,
                "You are signed in on the maximum number of devices. Log out of another device first.",
                http_status=status.HTTP_409_CONFLICT,
            )

        response = success_response(
            data={
                "access": result["access"],
                "must_change_password": result["must_change_password"],
                "mfa_enrollment_required": result["mfa_enrollment_required"],
                "user": CurrentUserSerializer(result["user"]).data,
            },
            message="Login successful.",
        )
        _emit_refresh(response, result["refresh"])
        return response


class RefreshView(APIView):
    """POST /api/v1/auth/refresh/ — public. Rotate a refresh session."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [RefreshThrottle]

    def post(self, request: Request) -> Response:
        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw_token = _resolve_refresh_token(request, serializer.validated_data)

        if not raw_token:
            return error_response(
                ErrorCode.REFRESH_INVALID,
                "No refresh credential supplied.",
                http_status=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            result = services.refresh_session(
                raw_token=raw_token,
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        except RefreshTokenReuseError:
            response = error_response(
                ErrorCode.REFRESH_REUSED,
                "Refresh token reuse detected; all sessions for this device family were revoked.",
                http_status=status.HTTP_401_UNAUTHORIZED,
            )
            _clear_refresh_cookie(response)
            return response
        except InvalidRefreshTokenError:
            response = error_response(
                ErrorCode.REFRESH_INVALID,
                "Refresh credential is invalid or expired.",
                http_status=status.HTTP_401_UNAUTHORIZED,
            )
            _clear_refresh_cookie(response)
            return response

        response = success_response(
            data={
                "access": result["access"],
                "must_change_password": result["must_change_password"],
            },
            message="Token refreshed.",
        )
        _emit_refresh(response, result["refresh"])
        return response


class LogoutView(APIView):
    """POST /api/v1/auth/logout/ — authenticated. Revoke the current session."""

    permission_classes = [IsAuthenticated]
    allowed_during_credential_setup = {"POST": ALL_CREDENTIAL_SETUP_STEPS}

    def post(self, request: Request) -> Response:
        session = getattr(request.user, "auth_session", None)
        if session is not None:
            services.logout(
                session,
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        response = success_response(message="Logged out.")
        _clear_refresh_cookie(response)
        return response


class CurrentUserView(APIView):
    """GET/PATCH /api/v1/auth/me/ — authenticated. Read or edit the current user.

    GET stays open at the credential gates (it is how a client learns which step
    is pending); PATCH does not. An email change re-checks the password, so it is
    counted by the per-user password-check throttle.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = [*APIView.throttle_classes, ProfilePasswordCheckThrottle]
    allowed_during_credential_setup = {"GET": ALL_CREDENTIAL_SETUP_STEPS}

    def get(self, request: Request) -> Response:
        return success_response(
            data=CurrentUserSerializer(request.user).data,
            message="Current user.",
        )

    def patch(self, request: Request) -> Response:
        serializer = OwnProfileUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        fields = dict(serializer.validated_data)
        current_password = fields.pop("current_password", None)
        try:
            updated = services.update_own_profile(
                user=request.user,
                fields=fields,
                current_password=current_password,
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        except PasswordIncorrectError:
            return error_response(
                ErrorCode.PASSWORD_INCORRECT,
                "Changing your email requires your current password.",
                details={"current_password": ["Missing or incorrect."]},
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        except EmailTakenError:
            return _email_taken()
        return success_response(data=CurrentUserSerializer(updated).data, message="Profile updated.")


class PasswordChangeView(APIView):
    """POST /api/v1/auth/password/change/ — authenticated self-service.

    Allowed while `must_change_password` is set (this is how a user clears it),
    and at the MFA enrolment gate too.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = _PASSWORD_CHECK_THROTTLES
    allowed_during_credential_setup = {"POST": ALL_CREDENTIAL_SETUP_STEPS}

    def post(self, request: Request) -> Response:
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            services.change_own_password(
                user=request.user,
                current_password=data["current_password"],
                new_password=data["new_password"],
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        except PasswordIncorrectError:
            return error_response(
                ErrorCode.PASSWORD_INCORRECT,
                "Current password is incorrect.",
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        except DjangoValidationError as exc:
            return error_response(
                ErrorCode.PASSWORD_WEAK,
                "New password does not meet strength requirements.",
                details={"new_password": list(exc.messages)},
                http_status=status.HTTP_400_BAD_REQUEST,
            )

        response = success_response(
            message="Password changed. Please log in again.",
        )
        _clear_refresh_cookie(response)
        return response


class MfaEnrollView(APIView):
    """POST /api/v1/auth/mfa/enroll/ — authenticated. Begin TOTP enrollment.

    Requires the current password. Returns the secret + otpauth URL once; the
    client shows a QR / manual key, then confirms with a code via `mfa/verify/`.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = _PASSWORD_CHECK_THROTTLES
    allowed_during_credential_setup = {"POST": _MFA_ENROLLMENT_ONLY}

    def post(self, request: Request) -> Response:
        serializer = MfaEnrollSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = services.begin_mfa_enrollment(request.user, serializer.validated_data["current_password"])
        except MfaAlreadyEnrolledError:
            return error_response(
                ErrorCode.MFA_ALREADY_ENROLLED,
                "MFA is already enabled for this account.",
                http_status=status.HTTP_409_CONFLICT,
            )
        except PasswordIncorrectError:
            return error_response(
                ErrorCode.PASSWORD_INCORRECT,
                "Current password is incorrect.",
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        return success_response(
            data={"secret": result["secret"], "otpauth_url": result["otpauth_url"]},
            message="Scan the code in an authenticator app, then confirm.",
        )


class MfaVerifyView(APIView):
    """POST /api/v1/auth/mfa/verify/ — authenticated. Confirm/activate MFA.

    Signs out the user's other sessions; this one stays signed in.
    """

    permission_classes = [IsAuthenticated]
    allowed_during_credential_setup = {"POST": _MFA_ENROLLMENT_ONLY}

    def post(self, request: Request) -> Response:
        serializer = MfaVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        current = getattr(request.user, "auth_session", None)
        try:
            backup_codes = services.confirm_mfa_enrollment(
                request.user,
                serializer.validated_data["code"],
                current_session_id=str(current.id) if current else None,
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        except MfaAlreadyEnrolledError:
            return error_response(
                ErrorCode.MFA_ALREADY_ENROLLED,
                "MFA is already enabled for this account.",
                http_status=status.HTTP_409_CONFLICT,
            )
        except MfaNotEnrolledError:
            return error_response(
                ErrorCode.MFA_NOT_ENROLLED,
                "Start enrollment before confirming a code.",
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        except MfaInvalidError:
            return error_response(
                ErrorCode.MFA_INVALID,
                "The authenticator code is invalid or expired.",
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        # The backup codes are shown this once; only their keyed hashes are kept.
        return success_response(data={"backup_codes": backup_codes}, message="MFA enabled.")


class MfaDisableView(APIView):
    """POST /api/v1/auth/mfa/disable/ — authenticated self-service.

    Superadmin MFA is mandatory and cannot be self-disabled. Revokes all sessions.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = _PASSWORD_CHECK_THROTTLES

    def post(self, request: Request) -> Response:
        serializer = MfaDisableSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            services.disable_mfa(
                request.user,
                data["current_password"],
                data["code"],
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        except MfaMandatoryError:
            return error_response(
                ErrorCode.MFA_MANDATORY,
                "MFA is mandatory for this account and cannot be disabled.",
                http_status=status.HTTP_403_FORBIDDEN,
            )
        except MfaNotEnrolledError:
            return error_response(
                ErrorCode.MFA_NOT_ENROLLED,
                "MFA is not enabled for this account.",
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        except PasswordIncorrectError:
            return error_response(
                ErrorCode.PASSWORD_INCORRECT,
                "Current password is incorrect.",
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        except MfaInvalidError:
            return error_response(
                ErrorCode.MFA_INVALID,
                "The authenticator code is invalid or expired.",
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        except MfaLockedError:
            return _mfa_locked()
        response = success_response(message="MFA disabled. Please log in again.")
        _clear_refresh_cookie(response)
        return response


class BackupCodesView(APIView):
    """GET/POST /api/v1/auth/mfa/backup-codes/ — how many are left; replace the set.

    POST re-checks the password, so it is throttled per user; GET is not counted.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = _PASSWORD_CHECK_THROTTLES

    def get(self, request: Request) -> Response:
        return success_response(
            data={"remaining": services.backup_codes_remaining(request.user)},
            message="Backup codes.",
        )

    def post(self, request: Request) -> Response:
        serializer = BackupCodesRegenerateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            codes = services.regenerate_backup_codes(
                request.user,
                current_password=data["current_password"],
                otp_code=data["code"],
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        except MfaNotEnrolledError:
            return error_response(
                ErrorCode.MFA_NOT_ENROLLED,
                "MFA is not enabled for this account.",
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        except PasswordIncorrectError:
            return error_response(
                ErrorCode.PASSWORD_INCORRECT,
                "Current password is incorrect.",
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        except MfaInvalidError:
            return error_response(
                ErrorCode.MFA_INVALID,
                "The authenticator code is invalid or expired.",
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        except MfaLockedError:
            return _mfa_locked()
        return success_response(data={"backup_codes": codes}, message="New backup codes created.")


# ---------------------------------------------------------------------------
# Password reset and email verification by emailed link (ROADMAP.md §17)
# ---------------------------------------------------------------------------
#
# The link pages are public: the person may not be signed in, or may open the
# link on another device. The token travels in the POST body, taken by the
# frontend from the URL fragment, so opening the link consumes nothing.


class PasswordResetRequestView(APIView):
    """POST /api/v1/auth/password/reset/ — public. Always 202, whatever the identifier."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetIPThrottle, PasswordResetIdentifierThrottle]

    def post(self, request: Request) -> Response:
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.request_password_reset(
            identifier=serializer.validated_data["identifier"],
            ip_address=_client_ip(request),
            user_agent=_user_agent(request),
        )
        return success_response(
            message="If that account can be recovered by email, a reset link is on its way.",
            http_status=status.HTTP_202_ACCEPTED,
        )


class PasswordResetConfirmView(APIView):
    """POST /api/v1/auth/password/reset/confirm/ — public. Set a new password from the link."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [TokenConfirmThrottle]

    def post(self, request: Request) -> Response:
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            services.confirm_password_reset(
                raw_token=data["token"],
                new_password=data["new_password"],
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        except TokenInvalidError:
            return _token_invalid()
        except DjangoValidationError as exc:
            return error_response(
                ErrorCode.PASSWORD_WEAK,
                "New password does not meet strength requirements.",
                details={"new_password": list(exc.messages)},
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        response = success_response(message="Password changed. Sign in with the new password.")
        _clear_refresh_cookie(response)
        return response


class EmailVerifyView(APIView):
    """POST /api/v1/auth/email/verify/ — public. Confirm an address from its link."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [TokenConfirmThrottle]

    def post(self, request: Request) -> Response:
        serializer = TokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.confirm_email_verification(
                raw_token=serializer.validated_data["token"],
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        except TokenInvalidError:
            return _token_invalid()
        except EmailTakenError:
            return _email_taken()
        return success_response(message="Email address confirmed.")


class EmailRevertView(APIView):
    """POST /api/v1/auth/email/revert/ — public. "This wasn't me": undo an email change and block."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [TokenConfirmThrottle]

    def post(self, request: Request) -> Response:
        serializer = TokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.revert_email_change(
                raw_token=serializer.validated_data["token"],
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        except TokenInvalidError:
            return _token_invalid()
        return success_response(
            message="The previous email address is back and the account is blocked until the store owner reviews it."
        )


class EmailVerifyResendView(APIView):
    """POST /api/v1/auth/me/email/verify/resend/ — send another verification link."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [EmailResendThrottle]

    def post(self, request: Request) -> Response:
        try:
            address = services.resend_email_verification(request.user)
        except NothingToVerifyError:
            return error_response(
                ErrorCode.EMAIL_NOTHING_TO_VERIFY,
                "There is no unverified email address on this account.",
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        return success_response(
            data={"email": address},
            message="A verification link is on its way.",
            http_status=status.HTTP_202_ACCEPTED,
        )


# ---------------------------------------------------------------------------
# Phase 3 — account & session management
# ---------------------------------------------------------------------------
#
# Every handler below calls `require_superadmin` first. Since the staff tier was
# removed, only a superadmin manages accounts, and the registry marks all eleven
# keys `requires_superadmin`. Running the gate before any lookup or validation
# gives an admin the same 403 on every route. Previously they got 403 on
# `users/` and 404 on `users/<id>/*`. The 404 inside `_resolve_target` still
# covers a superadmin addressing an account outside their tier, such as another
# superadmin.


def _resolve_target(request: Request, user_id: str) -> tuple[object | None, Response | None]:
    """Return (target, None) or (None, 404 response) if not in the actor's authority."""
    try:
        return services.get_managed_target(request.user, user_id), None
    except NotManageableError:
        return None, error_response(
            ErrorCode.USER_NOT_FOUND,
            "User not found.",
            http_status=status.HTTP_404_NOT_FOUND,
        )


class AccountListCreateView(APIView):
    """GET/POST /api/v1/auth/users/ — list or create accounts within your tier."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        # An admin is refused, not handed an empty page: `get_manageable_users`
        # returns none() for them, and `200 []` would look like "no accounts".
        require_superadmin(request)
        queryset = get_manageable_users(request.user)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request)
        serializer = AccountAdminSerializer(page if page is not None else queryset, many=True)
        if page is not None:
            return paginator.get_paginated_response(serializer.data)
        return success_response(data=serializer.data, message="Accounts retrieved.")

    def post(self, request: Request) -> Response:
        # Authority first, fields second. Validating first would answer an
        # unauthorized caller with a 400 listing the fields and rules of an
        # endpoint they may not use. Deny before describing.
        require_superadmin(request)

        serializer = AccountCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            user, temp_password = services.create_managed_account(
                actor=request.user,
                username=data["username"],
                authority_type=data["authority_type"],
                password=data.get("password"),
                display_name=data.get("display_name", ""),
                full_name=data.get("full_name", ""),
                email=data.get("email", ""),
                phone=data.get("phone", ""),
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        except InvalidAuthorityError:
            return error_response(
                ErrorCode.INVALID_AUTHORITY,
                "You may not create an account of that authority level.",
                http_status=status.HTTP_403_FORBIDDEN,
            )
        except UsernameTakenError:
            return error_response(
                ErrorCode.USERNAME_TAKEN,
                "That username is already in use.",
                http_status=status.HTTP_409_CONFLICT,
            )
        except EmailTakenError:
            return _email_taken()
        except DjangoValidationError as exc:
            return error_response(
                ErrorCode.PASSWORD_WEAK,
                "Password does not meet strength requirements.",
                details={"password": list(exc.messages)},
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        payload = {"user": AccountAdminSerializer(user).data}
        if temp_password is not None:
            payload["temporary_password"] = temp_password
        return success_response(data=payload, message="Account created.", http_status=status.HTTP_201_CREATED)


class AccountDetailView(APIView):
    """GET/PATCH /api/v1/auth/users/<id>/ — read or edit a managed account."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, user_id: str) -> Response:
        require_superadmin(request)
        target, err = _resolve_target(request, user_id)
        if err:
            return err
        return success_response(data=AccountAdminSerializer(target).data, message="Account retrieved.")

    def patch(self, request: Request, user_id: str) -> Response:
        require_superadmin(request)
        target, err = _resolve_target(request, user_id)
        if err:
            return err
        serializer = AccountUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            updated = services.update_managed_account(
                actor=request.user,
                target=target,
                fields=serializer.validated_data,
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        except EmailTakenError:
            return _email_taken()
        return success_response(data=AccountAdminSerializer(updated).data, message="Account updated.")


class AccountBlockView(APIView):
    """POST /api/v1/auth/users/<id>/block/ — block a managed account."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request, user_id: str) -> Response:
        require_superadmin(request)
        target, err = _resolve_target(request, user_id)
        if err:
            return err
        serializer = BlockAccountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.block_account(
            actor=request.user,
            target=target,
            reason=serializer.validated_data.get("reason", ""),
            ip_address=_client_ip(request),
            user_agent=_user_agent(request),
        )
        return success_response(message="Account blocked.")


class AccountRestoreView(APIView):
    """POST /api/v1/auth/users/<id>/restore/ — restore a blocked account."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request, user_id: str) -> Response:
        require_superadmin(request)
        target, err = _resolve_target(request, user_id)
        if err:
            return err
        services.restore_account(
            actor=request.user,
            target=target,
            ip_address=_client_ip(request),
            user_agent=_user_agent(request),
        )
        return success_response(message="Account restored.")


class AccountResetPasswordView(APIView):
    """POST /api/v1/auth/users/<id>/reset-password/ — administrative password reset."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request, user_id: str) -> Response:
        require_superadmin(request)
        target, err = _resolve_target(request, user_id)
        if err:
            return err
        serializer = AdminResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            temp_password = services.admin_reset_password(
                actor=request.user,
                target=target,
                new_password=serializer.validated_data.get("password"),
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        except DjangoValidationError as exc:
            return error_response(
                ErrorCode.PASSWORD_WEAK,
                "Password does not meet strength requirements.",
                details={"password": list(exc.messages)},
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        payload = {"temporary_password": temp_password} if temp_password is not None else {}
        return success_response(data=payload, message="Password reset. The user must change it at next login.")


class AccountResetMfaView(APIView):
    """POST /api/v1/auth/users/<id>/reset-mfa/ — administrative MFA removal."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request, user_id: str) -> Response:
        require_superadmin(request)
        target, err = _resolve_target(request, user_id)
        if err:
            return err
        services.admin_reset_mfa(
            actor=request.user,
            target=target,
            ip_address=_client_ip(request),
            user_agent=_user_agent(request),
        )
        return success_response(message="MFA reset. The user may enroll again.")


class AccountSessionListView(APIView):
    """GET /api/v1/auth/users/<id>/sessions/ — list a managed account's live sessions."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, user_id: str) -> Response:
        require_superadmin(request)
        target, err = _resolve_target(request, user_id)
        if err:
            return err
        sessions = get_live_sessions_for_user(target)
        return success_response(data=SessionSerializer(sessions, many=True).data, message="Sessions retrieved.")


class AccountSessionRevokeView(APIView):
    """POST /api/v1/auth/users/<id>/sessions/revoke/ — revoke one or all sessions."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request, user_id: str) -> Response:
        require_superadmin(request)
        target, err = _resolve_target(request, user_id)
        if err:
            return err
        serializer = RevokeTargetSessionsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        session_id = serializer.validated_data.get("session_id")
        try:
            count = services.revoke_target_sessions(
                actor=request.user,
                target=target,
                session_id=str(session_id) if session_id else None,
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        except SessionNotFoundError:
            return error_response(
                ErrorCode.SESSION_NOT_FOUND,
                "Session not found for this user.",
                http_status=status.HTTP_404_NOT_FOUND,
            )
        return success_response(data={"revoked": count}, message="Sessions revoked.")


class AccountEventsView(APIView):
    """GET /api/v1/auth/users/<id>/events/ — review a managed account's auth activity."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, user_id: str) -> Response:
        require_superadmin(request)
        target, err = _resolve_target(request, user_id)
        if err:
            return err
        events = get_events_for_user(target)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(events, request)
        serializer = AuthEventSerializer(page if page is not None else events, many=True)
        if page is not None:
            return paginator.get_paginated_response(serializer.data)
        return success_response(data=serializer.data, message="Events retrieved.")


class OwnSessionListView(APIView):
    """GET /api/v1/auth/sessions/ — list your own live sessions."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        sessions = get_live_sessions_for_user(request.user)
        return success_response(data=SessionSerializer(sessions, many=True).data, message="Sessions retrieved.")


class OwnSessionRevokeView(APIView):
    """POST /api/v1/auth/sessions/revoke/ — revoke one/others/all of your own sessions.

    Clears the refresh cookie only when the calling session was among those
    revoked; revoking other devices leaves this one able to refresh.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Response:
        serializer = RevokeOwnSessionsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        session_id = serializer.validated_data.get("session_id")
        current = getattr(request.user, "auth_session", None)
        try:
            count, current_revoked = services.revoke_own_sessions(
                user=request.user,
                session_id=str(session_id) if session_id else None,
                current_session_id=str(current.id) if current else None,
                others_only=serializer.validated_data.get("others_only", False),
                ip_address=_client_ip(request),
                user_agent=_user_agent(request),
            )
        except SessionNotFoundError:
            return error_response(
                ErrorCode.SESSION_NOT_FOUND,
                "Session not found.",
                http_status=status.HTTP_404_NOT_FOUND,
            )
        response = success_response(data={"revoked": count}, message="Sessions revoked.")
        if current_revoked:
            _clear_refresh_cookie(response)
        return response
