from django.db import OperationalError, connection
from django.http import HttpRequest, JsonResponse
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from core import __version__
from core.constants import ErrorCode


@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([])
def health(request: Request) -> Response:
    # The running version (§41.2), so a deployer can confirm which release is live.
    return Response({"status": "ok", "version": __version__}, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([])
def ready(request: Request) -> Response:
    try:
        connection.ensure_connection()
    except OperationalError:
        return Response({"status": "not ready"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({"status": "ready"}, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Django-level error handlers (named by core/urls.py as handler400/403/404/500)
# ---------------------------------------------------------------------------
#
# ``core.exceptions.global_exception_handler`` only sees exceptions raised inside
# a DRF view. An unrouted URL, a request Django refuses before routing (a Host
# not in ALLOWED_HOSTS, any other ``SuspiciousOperation``), Django's own
# ``PermissionDenied`` and an exception from middleware or a non-DRF view reach
# Django's own handlers instead, which rendered HTML pages. These return the
# same standard error envelope (§7) the DRF handler builds — same codes, messages,
# empty ``details`` and ``meta`` — so a client never has to parse HTML. Django
# applies them only when DEBUG is False. Plain ``JsonResponse`` rather than a DRF
# ``Response``: they run outside DRF's rendering, and a 500 handler must not be
# able to fail itself. Django has already logged the exception by the time
# ``server_error`` runs; the body never carries it, and the 400 and 403 bodies
# never carry the exception message either (a disallowed Host would otherwise be
# echoed back).


def _django_error(code: str, message: str, http_status: int) -> JsonResponse:
    return JsonResponse(
        {"success": False, "error": {"code": code, "message": message, "details": {}}, "meta": {}},
        status=http_status,
    )


def bad_request(request: HttpRequest, exception: Exception | None = None) -> JsonResponse:
    return _django_error(ErrorCode.BAD_REQUEST, "Bad request.", status.HTTP_400_BAD_REQUEST)


def permission_denied(request: HttpRequest, exception: Exception | None = None) -> JsonResponse:
    return _django_error(ErrorCode.PERMISSION_DENIED, "Permission denied.", status.HTTP_403_FORBIDDEN)


def not_found(request: HttpRequest, exception: Exception | None = None) -> JsonResponse:
    return _django_error(ErrorCode.NOT_FOUND, "Not found.", status.HTTP_404_NOT_FOUND)


def server_error(request: HttpRequest) -> JsonResponse:
    return _django_error(
        ErrorCode.INTERNAL_SERVER_ERROR, "An unexpected error occurred.", status.HTTP_500_INTERNAL_SERVER_ERROR
    )
