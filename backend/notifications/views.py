"""Thin views for the notifications app (§6): the staff delivery log and test email.

Every endpoint is staff-only (the interim §9 ``is_staff`` gate). The test email
is superadmin-only (``core.permissions.require_superadmin``). No endpoint ever
returns an email body.
"""

from __future__ import annotations

from core.pagination import StandardPagination
from core.permissions import require_superadmin
from core.querying import parse_date_window
from core.responses import error_response, success_response
from rest_framework import status
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from notifications import selectors, services
from notifications.constants import EmailCategory, EmailStatus
from notifications.exceptions import NotificationsError
from notifications.serializers import OutboundEmailDetailSerializer, OutboundEmailRowSerializer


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
