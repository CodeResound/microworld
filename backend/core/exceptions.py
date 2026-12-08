import logging
import traceback

from django.core.exceptions import SuspiciousOperation
from rest_framework import status
from rest_framework.exceptions import (
    AuthenticationFailed,
    MethodNotAllowed,
    NotAcceptable,
    NotAuthenticated,
    NotFound,
    ParseError,
    PermissionDenied,
    Throttled,
    UnsupportedMediaType,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from core.constants import ErrorCode

logger = logging.getLogger(__name__)

_EXCEPTION_MAP: dict[type, tuple[str, int]] = {
    NotAuthenticated: (ErrorCode.AUTHENTICATION_REQUIRED, status.HTTP_401_UNAUTHORIZED),
    AuthenticationFailed: (ErrorCode.AUTHENTICATION_FAILED, status.HTTP_401_UNAUTHORIZED),
    PermissionDenied: (ErrorCode.PERMISSION_DENIED, status.HTTP_403_FORBIDDEN),
    NotFound: (ErrorCode.NOT_FOUND, status.HTTP_404_NOT_FOUND),
    MethodNotAllowed: (ErrorCode.METHOD_NOT_ALLOWED, status.HTTP_405_METHOD_NOT_ALLOWED),
    Throttled: (ErrorCode.RATE_LIMIT_EXCEEDED, status.HTTP_429_TOO_MANY_REQUESTS),
}

# DRF exceptions whose own message describes the parser's internals or echoes
# client input (``JSON parse error - Expecting value: line 1 column 1``,
# ``Unsupported media type "<whatever was sent>"``): each gets a named code and a
# fixed message instead. Before 2026-09-27 these fell through to the
# undocumented code ``ERROR`` with DRF's text.
_FIXED_MESSAGE_MAP: dict[type, tuple[str, int, str]] = {
    ParseError: (ErrorCode.MALFORMED_REQUEST, status.HTTP_400_BAD_REQUEST, "The request body could not be parsed."),
    UnsupportedMediaType: (
        ErrorCode.UNSUPPORTED_MEDIA_TYPE,
        status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        "Unsupported media type.",
    ),
    NotAcceptable: (
        ErrorCode.NOT_ACCEPTABLE,
        status.HTTP_406_NOT_ACCEPTABLE,
        "The requested response format is not available.",
    ),
}


def _error_response(
    code: str,
    message: str,
    details: dict | list,
    http_status: int,
    headers: dict[str, str] | None = None,
) -> Response:
    return Response(
        {
            "success": False,
            "error": {
                "code": code,
                "message": message,
                "details": details,
            },
            "meta": {},
        },
        status=http_status,
        headers=headers or None,
    )


def _protocol_headers(exc: Exception) -> dict[str, str]:
    """The headers the HTTP spec attaches to a rejection, not the body.

    DRF's own handler builds these and this module replaces its response with a
    standard-envelope one, so without re-deriving them they are silently lost:
    ``WWW-Authenticate`` on a 401 (RFC 7235 requires it on every 401) and
    ``Retry-After`` on a 429 (without it a throttled client can only guess, and
    guessing wrong is what turns a rate limit into a retry storm).

    Read off the exception rather than off DRF's response so the two can never
    disagree — it is the same source DRF reads.
    """
    headers: dict[str, str] = {}
    auth_header = getattr(exc, "auth_header", None)
    if auth_header:
        headers["WWW-Authenticate"] = auth_header
    wait = getattr(exc, "wait", None)
    if wait:
        headers["Retry-After"] = f"{int(wait)}"
    return headers


def _auth_failure_details(exc: Exception) -> dict:
    """Name why a token was refused (``session_revoked``, ``session_stale``, ...).

    Additive: the code stays ``AUTHENTICATION_FAILED``. A client can tell "you
    were signed out elsewhere" from "your account was blocked" without parsing
    the message. Only the specific reasons the authenticators raise are shown.
    """
    if not isinstance(exc, AuthenticationFailed):
        return {}
    detail = getattr(exc, "detail", None)
    if isinstance(detail, dict):  # simplejwt carries {"detail": <message>, "code": <reason>}
        reason = str(detail.get("code", ""))
    else:
        codes = exc.get_codes()
        reason = codes if isinstance(codes, str) else ""
    if reason and reason != AuthenticationFailed.default_code:
        return {"reason": reason}
    return {}


def _log_unhandled(exc: Exception) -> None:
    """Log an unhandled exception by type and stack frames, never by its message.

    An exception's text can carry personal data: a PostgreSQL ``IntegrityError``
    repeats the conflicting row (``DETAIL: Key (email)=(...) already exists``),
    and a ``ValueError`` often repeats the input. ``logger.exception`` would
    write that text twice, in the traceback's last line and in any ``extra``.
    The frames say where it failed, the type says what; together they are
    enough to reproduce it from the request id (§17).
    """
    name = type(exc).__name__
    frames = "".join(traceback.format_tb(exc.__traceback__)).rstrip()
    logger.error(
        "Unhandled server error: %s (message omitted)\nTraceback (most recent call last):\n%s",
        name,
        frames,
        extra={"exception_type": name},
    )


def global_exception_handler(exc: Exception, context: dict) -> Response:
    response = drf_exception_handler(exc, context)

    if response is None and isinstance(exc, SuspiciousOperation):
        # DRF parses a body lazily, inside the view, so Django's own upload
        # guards (DATA_UPLOAD_MAX_NUMBER_FILES: one file per request;
        # DATA_UPLOAD_MAX_MEMORY_SIZE; DATA_UPLOAD_MAX_NUMBER_FIELDS) raise here
        # rather than before routing. They are the client's fault: the same 400
        # BAD_REQUEST Django's own handler gives outside DRF, never a 500.
        logger.warning("Request refused: %s", type(exc).__name__, extra={"exception_type": type(exc).__name__})
        return _error_response(
            code=ErrorCode.BAD_REQUEST,
            message="Bad request.",
            details={},
            http_status=status.HTTP_400_BAD_REQUEST,
        )

    if response is None:
        _log_unhandled(exc)
        return _error_response(
            code=ErrorCode.INTERNAL_SERVER_ERROR,
            message="An unexpected error occurred.",
            details={},
            http_status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    if isinstance(exc, ValidationError):
        return _error_response(
            code=ErrorCode.VALIDATION_ERROR,
            message="Validation failed.",
            details=exc.detail,
            http_status=status.HTTP_400_BAD_REQUEST,
        )

    for exc_class, (code, http_status, message) in _FIXED_MESSAGE_MAP.items():
        if isinstance(exc, exc_class):
            return _error_response(
                code=getattr(exc, "error_code", None) or code,
                message=message,
                details={},
                http_status=http_status,
                headers=_protocol_headers(exc),
            )

    for exc_class, (code, http_status) in _EXCEPTION_MAP.items():
        if isinstance(exc, exc_class):
            # An app may raise a subclass naming its own documented
            # `APP_RESOURCE_REASON` code: authenticate's credential gates are
            # raised by the authenticator, before any view can translate them.
            code = getattr(exc, "error_code", None) or code
            detail = exc.detail if hasattr(exc, "detail") else str(exc)
            if isinstance(detail, dict) and "detail" in detail:
                detail = detail["detail"]  # simplejwt's shape; show the sentence, not the dict
            message = detail if isinstance(detail, str) else str(detail)
            return _error_response(
                code=code,
                message=message,
                details=_auth_failure_details(exc),
                http_status=http_status,
                headers=_protocol_headers(exc),
            )

    return _error_response(
        code="ERROR",
        message=str(getattr(exc, "detail", exc)),
        details={},
        http_status=response.status_code,
        headers=_protocol_headers(exc),
    )
