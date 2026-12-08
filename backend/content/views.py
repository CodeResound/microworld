"""Thin views for the content app (§6): staff page management and the public
page reads. Access is the interim §9.3 staff check."""

from __future__ import annotations

import uuid
from typing import Any

from core.pagination import StandardPagination
from core.responses import PublicCacheMixin, error_response, success_response
from rest_framework import status
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from content import selectors, services
from content.exceptions import ContentError
from content.models import Page
from content.serializers import (
    PageAdminRowSerializer,
    PageAdminSerializer,
    PageLinkPublicSerializer,
    PageListQuerySerializer,
    PagePublicSerializer,
    PageWriteSerializer,
)


def _require_staff(request: Request) -> None:
    """Interim access check (§9.3): content management is staff-only."""
    if not request.user.is_authenticated:
        raise NotAuthenticated("Authentication required.")
    if not request.user.is_staff:
        raise PermissionDenied("Staff access required.")


def _domain_error(exc: ContentError) -> Response:
    return error_response(exc.code, exc.message, details=exc.details or None, http_status=exc.http_status)


def _page_or_404(pk: Any) -> Page:
    try:
        page_id = uuid.UUID(str(pk))
    except (TypeError, ValueError) as exc:
        raise NotFound from exc
    page = selectors.get_page_admin(page_id)
    if page is None:
        raise NotFound
    return page


class PageAdminView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        query = PageListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(
            selectors.list_pages_admin(query=query.validated_data.get("q", "")), request
        )
        return paginator.get_paginated_response(PageAdminRowSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        _require_staff(request)
        serializer = PageWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            created = services.create_page(actor=request.user, **serializer.validated_data)
        except ContentError as exc:
            return _domain_error(exc)
        return success_response(PageAdminSerializer(created).data, http_status=status.HTTP_201_CREATED)


class PageAdminDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        return success_response(PageAdminSerializer(_page_or_404(pk)).data)

    def patch(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        page = _page_or_404(pk)
        serializer = PageWriteSerializer(page, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            page = services.update_page(actor=request.user, page=page, **serializer.validated_data)
        except ContentError as exc:
            return _domain_error(exc)
        return success_response(PageAdminSerializer(page).data)

    def delete(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        services.delete_page(actor=request.user, page=_page_or_404(pk))
        return success_response(message="Deleted.")


class _PublicView(PublicCacheMixin, APIView):
    authentication_classes: list = []  # public: a sent token is ignored, never refused
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_read"


class PageListPublicView(_PublicView):
    """The published pages' slugs and titles, for the storefront footer."""

    def get(self, request: Request) -> Response:
        return success_response(PageLinkPublicSerializer(selectors.list_published_pages(), many=True).data)


class PagePublicView(_PublicView):
    def get(self, request: Request, slug: str) -> Response:
        page = selectors.get_published_page(slug.lower())
        if page is None:
            raise NotFound
        return success_response(PagePublicSerializer(page).data)
