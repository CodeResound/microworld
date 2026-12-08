"""Thin views for the company app (§6): public profile/hours, staff updates,
public media streaming. Singleton — no create/list/delete endpoints exist."""

from __future__ import annotations

from typing import Any

from core.responses import PublicCacheMixin, error_response, success_response
from django.http import FileResponse
from rest_framework import status
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from company import selectors, services
from company.constants import DEFAULT_COMPANY_NAME, MEDIA_FIELDS
from company.exceptions import CompanyError
from company.models import Company
from company.serializers import (
    BusinessHourSerializer,
    BusinessHourWriteSerializer,
    CompanyAdminSerializer,
    CompanyPublicSerializer,
)


def _require_staff(request: Request) -> None:
    """Interim access check (§9): company writes are staff-only."""
    if not request.user.is_authenticated:
        raise NotAuthenticated("Authentication required.")
    if not request.user.is_staff:
        raise PermissionDenied("Staff access required.")


class CompanyPublicView(PublicCacheMixin, APIView):
    """PUBLIC. The storefront's about/contact payload: profile + hours + open_now (NPT)."""

    authentication_classes: list = []  # public: a sent token is ignored, never refused
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_read"

    def get(self, request: Request) -> Response:
        # Read path: never create the row (a public GET must not write).
        company = selectors.get_company()
        if company is None:
            # Before the first save the storefront still gets every field,
            # empty, from an unsaved instance (never written).
            data = dict(CompanyPublicSerializer(Company(name=DEFAULT_COMPANY_NAME)).data)
            data["hours"] = []
            data["is_open_now"] = None
            return success_response(data)
        data = CompanyPublicSerializer(company).data
        data["hours"] = BusinessHourSerializer(selectors.get_business_hours(), many=True).data
        data["is_open_now"] = selectors.is_open_now()
        return success_response(data)


def _admin_payload(company: Company) -> dict[str, Any]:
    """The admin profile plus the weekly hours, so settings need no public (IP-throttled) read."""
    data = dict(CompanyAdminSerializer(company).data)
    data["hours"] = BusinessHourSerializer(selectors.get_business_hours(), many=True).data
    return data


class CompanyAdminView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        return success_response(_admin_payload(services.get_or_create_company()))

    def patch(self, request: Request) -> Response:
        _require_staff(request)
        serializer = CompanyAdminSerializer(services.get_or_create_company(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        company = services.update_company(actor=request.user, **serializer.validated_data)
        return success_response(_admin_payload(company))


class BusinessHoursAdminView(APIView):
    permission_classes = [IsAuthenticated]

    def put(self, request: Request) -> Response:
        _require_staff(request)
        serializer = BusinessHourWriteSerializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        try:
            hours = services.set_business_hours(actor=request.user, rows=serializer.validated_data)
        except CompanyError as exc:
            return error_response(exc.code, exc.message, http_status=status.HTTP_400_BAD_REQUEST)
        return success_response(BusinessHourSerializer(hours, many=True).data)


class CompanyMediaView(APIView):
    """PUBLIC. Streams one profile image (logo_light / logo_dark / hero_image)."""

    authentication_classes: list = []  # public: a sent token is ignored, never refused
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_read"

    def get(self, request: Request, field: str) -> FileResponse:
        if field not in MEDIA_FIELDS:
            raise NotFound
        company = selectors.get_company()
        stored = getattr(company, field, None) if company is not None else None
        if not stored:
            raise NotFound
        response = FileResponse(stored.open("rb"))
        response["Cache-Control"] = "public, max-age=86400"
        return response
