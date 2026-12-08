"""Thin views for the notifications app (§6): the staff delivery log and test email.

Every endpoint is staff-only (the interim §9 ``is_staff`` gate). The test email
is superadmin-only (``core.permissions.require_superadmin``). No endpoint ever
returns an email body.
"""

from __future__ import annotations

from core.network import client_ip
from core.pagination import StandardPagination
from core.permissions import require_superadmin
from core.querying import parse_date_window
from core.responses import error_response, success_response
from rest_framework import status
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from notifications import selectors, services
from notifications.constants import THROTTLE_SCOPE_UNSUBSCRIBE, EmailCategory, EmailStatus
from notifications.exceptions import NotificationsError
from notifications.serializers import (
    AnnouncementCreateSerializer,
    AnnouncementSerializer,
    OutboundEmailDetailSerializer,
    OutboundEmailRowSerializer,
)


def _require_staff(request: Request) -> None:
    if not request.user.is_authenticated:
        raise NotAuthenticated("Authentication required.")
    if not request.user.is_staff:
        raise PermissionDenied("Staff access required.")


def _get_or_404(pk: str):
    email = selectors.get_email(pk)
    if email is None:
        raise NotFound
    return email


class EmailLogView(APIView):
    """GET /api/v1/notifications/admin/emails/ — the delivery log (staff)."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        params = request.query_params
        errors: dict[str, list[str]] = {}
        status_param = params.get("status") or None
        if status_param and status_param not in EmailStatus.values:
            errors["status"] = [f"Must be one of: {', '.join(EmailStatus.values)}."]
        category = params.get("category") or None
        if category and category not in EmailCategory.values:
            errors["category"] = [f"Must be one of: {', '.join(EmailCategory.values)}."]
        window, window_errors = parse_date_window(params)
        errors.update(window_errors)
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        rows = selectors.list_emails(
            status=status_param,
            category=category,
            template_key=params.get("template") or None,
            recipient=params.get("recipient", "").strip(),
            **window,
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        return paginator.get_paginated_response(OutboundEmailRowSerializer(page, many=True).data)


class EmailDetailView(APIView):
    """GET /api/v1/notifications/admin/emails/<id>/ — one message and its attempts (staff)."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        return success_response(OutboundEmailDetailSerializer(_get_or_404(pk)).data)


class EmailRetryView(APIView):
    """POST /api/v1/notifications/admin/emails/<id>/retry/ — requeue a failed message (staff)."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        email = _get_or_404(pk)
        try:
            services.retry_email(actor=request.user, email=email)
        except NotificationsError as exc:
            return error_response(exc.code, exc.message, http_status=status.HTTP_409_CONFLICT)
        return success_response(OutboundEmailDetailSerializer(selectors.get_email(pk)).data, message="Requeued.")


class TestEmailView(APIView):
    """POST /api/v1/notifications/admin/test-email/ — queue a test to your own address (superadmin)."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Response:
        require_superadmin(request)
        try:
            email = services.send_test_email(actor=request.user)
        except NotificationsError as exc:
            return error_response(exc.code, exc.message, http_status=status.HTTP_400_BAD_REQUEST)
        return success_response(
            OutboundEmailRowSerializer(email).data,
            message="Test email queued.",
            http_status=status.HTTP_202_ACCEPTED,
        )


def _get_announcement_or_404(pk: str):
    announcement = selectors.get_announcement(pk)
    if announcement is None:
        raise NotFound
    return announcement


class AnnouncementListCreateView(APIView):
    """GET/POST /api/v1/notifications/admin/announcements/ — list, or announce products (staff)."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        paginator = StandardPagination()
        page = selectors.attach_delivery_counts(
            list(paginator.paginate_queryset(selectors.list_announcements(), request))
        )
        return paginator.get_paginated_response(AnnouncementSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        _require_staff(request)
        serializer = AnnouncementCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            announcement = services.create_announcement(actor=request.user, **serializer.validated_data)
        except NotificationsError as exc:
            return error_response(exc.code, exc.message, details=exc.details or None)
        return success_response(
            AnnouncementSerializer(selectors.get_announcement(announcement.pk)).data,
            message="Announcement queued.",
            http_status=status.HTTP_201_CREATED,
        )


class AnnouncementDetailView(APIView):
    """GET /api/v1/notifications/admin/announcements/<id>/ — one announcement and its progress (staff)."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        return success_response(AnnouncementSerializer(_get_announcement_or_404(pk)).data)


class AnnouncementCancelView(APIView):
    """POST /api/v1/notifications/admin/announcements/<id>/cancel/ — stop it (staff)."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        announcement = _get_announcement_or_404(pk)
        try:
            services.cancel_announcement(actor=request.user, announcement=announcement)
        except NotificationsError as exc:
            return error_response(exc.code, exc.message, http_status=status.HTTP_409_CONFLICT)
        return success_response(AnnouncementSerializer(selectors.get_announcement(pk)).data, message="Cancelled.")


class UnsubscribeView(APIView):
    """GET/POST /api/v1/notifications/unsubscribe/<token>/ — PUBLIC one-click unsubscribe.

    GET only describes (mail scanners prefetch links; opening one must change
    nothing). POST unsubscribes: the storefront's confirm button, or a mail
    provider's RFC 8058 one-click ``List-Unsubscribe=One-Click`` form post. The
    answer is the same whether or not the token names a live, subscribed
    customer; only a forged or damaged token is refused.
    """

    authentication_classes: list = []
    permission_classes = [AllowAny]
    parser_classes = [JSONParser, FormParser, MultiPartParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_UNSUBSCRIBE

    def get(self, request: Request, token: str) -> Response:
        try:
            services.read_unsubscribe_token(token)
        except NotificationsError as exc:
            return error_response(exc.code, exc.message)
        return success_response(
            {"list": "newsletter"},
            message="Confirm to stop receiving product announcements. Order and account emails continue.",
        )

    def post(self, request: Request, token: str) -> Response:
        try:
            services.unsubscribe(token=token, ip_address=client_ip(request))
        except NotificationsError as exc:
            return error_response(exc.code, exc.message)
        return success_response({"list": "newsletter"}, message="You will no longer receive product announcements.")
