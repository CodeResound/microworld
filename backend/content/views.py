"""Thin views for the content app (§6): staff page and collection management,
the public page and collection reads, and the collection image stream. Access
is the interim §9.3 staff check."""

from __future__ import annotations

import uuid
from typing import Any

from authenticate.authentication import OptionalStaffJWTAuthentication
from core.pagination import StandardPagination
from core.responses import PublicCacheMixin, error_response, success_response
from django.http import FileResponse
from rest_framework import status
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from content import selectors, services
from content.exceptions import ContentError
from content.models import Collection, Page
from content.serializers import (
    CollectionAdminSerializer,
    CollectionCardPublicSerializer,
    CollectionItemCreateSerializer,
    CollectionItemOrderSerializer,
    CollectionItemSerializer,
    CollectionListQuerySerializer,
    CollectionPublicSerializer,
    CollectionWriteSerializer,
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


def _uuid_or_404(pk: Any) -> uuid.UUID:
    try:
        return uuid.UUID(str(pk))
    except (TypeError, ValueError) as exc:
        raise NotFound from exc


def _page_or_404(pk: Any) -> Page:
    page = selectors.get_page_admin(_uuid_or_404(pk))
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


# Public media: the same per-IP bucket and cache headers as inventory's image
# streams (a page of cards loads many images).
PUBLIC_MEDIA_CACHE_CONTROL = "public, max-age=86400"
PREVIEW_MEDIA_CACHE_CONTROL = "private, no-store"
_IMAGE_KINDS = {"header": "header_image", "card": "card_image"}


def _collection_or_404(pk: Any) -> Collection:
    collection = selectors.get_collection_admin(_uuid_or_404(pk))
    if collection is None:
        raise NotFound
    return collection


def _collection_response(collection: Collection, *, http_status: int = status.HTTP_200_OK) -> Response:
    """The CollectionAdmin of ``collection``, re-read with its counts."""
    fresh = selectors.get_collection_admin(collection.pk)
    return success_response(CollectionAdminSerializer(fresh).data, http_status=http_status)


class CollectionAdminView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        query = CollectionListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(
            selectors.list_collections_admin(query=query.validated_data.get("q", "")), request
        )
        return paginator.get_paginated_response(CollectionAdminSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        _require_staff(request)
        serializer = CollectionWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            created = services.create_collection(actor=request.user, **serializer.validated_data)
        except ContentError as exc:
            return _domain_error(exc)
        return _collection_response(created, http_status=status.HTTP_201_CREATED)


class CollectionAdminDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        return success_response(CollectionAdminSerializer(_collection_or_404(pk)).data)

    def patch(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        collection = _collection_or_404(pk)
        serializer = CollectionWriteSerializer(collection, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            collection = services.update_collection(
                actor=request.user, collection=collection, **serializer.validated_data
            )
        except ContentError as exc:
            return _domain_error(exc)
        return _collection_response(collection)

    def delete(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        services.delete_collection(actor=request.user, collection=_collection_or_404(pk))
        return success_response(message="Deleted.")


class CollectionItemsAdminView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        collection = _collection_or_404(pk)
        items = selectors.list_collection_items(collection.pk)
        return success_response(CollectionItemSerializer(items, many=True).data)

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        collection = _collection_or_404(pk)
        serializer = CollectionItemCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            item = services.add_collection_item(
                actor=request.user, collection=collection, product_id=serializer.validated_data["product"]
            )
        except ContentError as exc:
            return _domain_error(exc)
        created = selectors.get_collection_item_annotated(item.pk)
        return success_response(CollectionItemSerializer(created).data, http_status=status.HTTP_201_CREATED)


class CollectionItemsOrderAdminView(APIView):
    permission_classes = [IsAuthenticated]

    def put(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        collection = _collection_or_404(pk)
        serializer = CollectionItemOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.reorder_collection_items(
                actor=request.user, collection=collection, item_ids=serializer.validated_data["items"]
            )
        except ContentError as exc:
            return _domain_error(exc)
        items = selectors.list_collection_items(collection.pk)
        return success_response(CollectionItemSerializer(items, many=True).data)


class CollectionItemAdminDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request: Request, pk: str, item_id: str) -> Response:
        _require_staff(request)
        collection = _collection_or_404(pk)
        try:
            services.remove_collection_item(actor=request.user, collection=collection, item_id=_uuid_or_404(item_id))
        except ContentError as exc:
            return _domain_error(exc)
        return success_response(message="Removed.")


class CollectionListPublicView(_PublicView):
    """The live collections with at least one visible product: the home cards."""

    def get(self, request: Request) -> Response:
        return success_response(CollectionCardPublicSerializer(selectors.list_live_collections(), many=True).data)


class CollectionPublicView(_PublicView):
    """A live collection's page header. Its grid is inventory's listing with
    ``?collection=<slug>``."""

    def get(self, request: Request, slug: str) -> Response:
        collection = selectors.get_live_collection(slug.lower())
        if collection is None:
            raise NotFound
        return success_response(CollectionPublicSerializer(collection).data)


class CollectionImageFileView(APIView):
    """Streams a collection's header or card image. Public while the collection
    is live; a staff session may preview it otherwise. Any other token is
    ignored."""

    authentication_classes = [OptionalStaffJWTAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_media"

    def get(self, request: Request, pk: str, kind: str) -> FileResponse:
        field = _IMAGE_KINDS.get(kind)
        if field is None:
            raise NotFound
        collection = selectors.get_collection_for_media(_uuid_or_404(pk))
        stored = getattr(collection, field, None) if collection is not None else None
        if not stored:
            raise NotFound
        is_public = selectors.is_collection_live(collection)
        is_staff = bool(request.user.is_authenticated and request.user.is_staff)
        if not is_public and not is_staff:
            raise NotFound
        response = FileResponse(stored.open("rb"))
        response["Cache-Control"] = PUBLIC_MEDIA_CACHE_CONTROL if is_public else PREVIEW_MEDIA_CACHE_CONTROL
        return response
