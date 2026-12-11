"""Thin views for the content app (§6): staff management of pages, collections,
FAQ items, blog posts, home hero slides and home Browse sections; their public reads; and the collection and blog image
streams. Access is the interim §9.3 staff check."""

from __future__ import annotations

import uuid
from typing import Any

from authenticate.authentication import OptionalStaffJWTAuthentication
from core.pagination import StandardPagination
from core.permissions import IsStaff
from core.responses import PublicCacheMixin, error_response, success_response
from django.http import FileResponse
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from content import selectors, services
from content.exceptions import ContentError
from content.models import BlogPost, Collection, FaqItem, HeroSlide, HomeCategorySection, Page
from content.serializers import (
    BlogAdminRowSerializer,
    BlogAdminSerializer,
    BlogCardPublicSerializer,
    BlogListQuerySerializer,
    BlogPostPublicSerializer,
    BlogWriteSerializer,
    CollectionAdminSerializer,
    CollectionCardPublicSerializer,
    CollectionItemCreateSerializer,
    CollectionItemOrderSerializer,
    CollectionItemSerializer,
    CollectionListQuerySerializer,
    CollectionPublicSerializer,
    CollectionWriteSerializer,
    FaqAdminSerializer,
    FaqListQuerySerializer,
    FaqPublicSerializer,
    FaqWriteSerializer,
    HeroSlideAdminSerializer,
    HeroSlideWriteSerializer,
    HomeSectionAdminSerializer,
    HomeSectionWriteSerializer,
    PageAdminRowSerializer,
    PageAdminSerializer,
    PageLinkPublicSerializer,
    PageListQuerySerializer,
    PagePublicSerializer,
    PageWriteSerializer,
)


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
    permission_classes = [IsStaff]

    def get(self, request: Request) -> Response:
        query = PageListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(
            selectors.list_pages_admin(query=query.validated_data.get("q", "")), request
        )
        return paginator.get_paginated_response(PageAdminRowSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        serializer = PageWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            created = services.create_page(actor=request.user, **serializer.validated_data)
        except ContentError as exc:
            return _domain_error(exc)
        return success_response(PageAdminSerializer(created).data, http_status=status.HTTP_201_CREATED)


class PageAdminDetailView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request, pk: str) -> Response:
        return success_response(PageAdminSerializer(_page_or_404(pk)).data)

    def patch(self, request: Request, pk: str) -> Response:
        page = _page_or_404(pk)
        serializer = PageWriteSerializer(page, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            page = services.update_page(actor=request.user, page=page, **serializer.validated_data)
        except ContentError as exc:
            return _domain_error(exc)
        return success_response(PageAdminSerializer(page).data)

    def delete(self, request: Request, pk: str) -> Response:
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
    permission_classes = [IsStaff]

    def get(self, request: Request) -> Response:
        query = CollectionListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(
            selectors.list_collections_admin(query=query.validated_data.get("q", "")), request
        )
        return paginator.get_paginated_response(CollectionAdminSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        serializer = CollectionWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            created = services.create_collection(actor=request.user, **serializer.validated_data)
        except ContentError as exc:
            return _domain_error(exc)
        return _collection_response(created, http_status=status.HTTP_201_CREATED)


class CollectionAdminDetailView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request, pk: str) -> Response:
        return success_response(CollectionAdminSerializer(_collection_or_404(pk)).data)

    def patch(self, request: Request, pk: str) -> Response:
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
        services.delete_collection(actor=request.user, collection=_collection_or_404(pk))
        return success_response(message="Deleted.")


class CollectionItemsAdminView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request, pk: str) -> Response:
        collection = _collection_or_404(pk)
        items = selectors.list_collection_items(collection.pk)
        return success_response(CollectionItemSerializer(items, many=True).data)

    def post(self, request: Request, pk: str) -> Response:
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
    permission_classes = [IsStaff]

    def put(self, request: Request, pk: str) -> Response:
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
    permission_classes = [IsStaff]

    def delete(self, request: Request, pk: str, item_id: str) -> Response:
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
        is_public = bool(collection.is_live)
        is_staff = bool(request.user.is_authenticated and request.user.is_staff)
        if not is_public and not is_staff:
            raise NotFound
        response = FileResponse(stored.open("rb"))
        response["Cache-Control"] = PUBLIC_MEDIA_CACHE_CONTROL if is_public else PREVIEW_MEDIA_CACHE_CONTROL
        return response


# ---------------------------------------------------------------------------
# FAQ
# ---------------------------------------------------------------------------


def _faq_item_or_404(pk: Any) -> FaqItem:
    item = selectors.get_faq_item(_uuid_or_404(pk))
    if item is None:
        raise NotFound
    return item


class FaqAdminView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request) -> Response:
        query = FaqListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(selectors.list_faq_admin(query=query.validated_data.get("q", "")), request)
        return paginator.get_paginated_response(FaqAdminSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        serializer = FaqWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            item = services.create_faq_item(actor=request.user, **serializer.validated_data)
        except ContentError as exc:
            return _domain_error(exc)
        return success_response(FaqAdminSerializer(item).data, http_status=status.HTTP_201_CREATED)


class FaqAdminDetailView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request, pk: str) -> Response:
        return success_response(FaqAdminSerializer(_faq_item_or_404(pk)).data)

    def patch(self, request: Request, pk: str) -> Response:
        item = _faq_item_or_404(pk)
        serializer = FaqWriteSerializer(item, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            item = services.update_faq_item(actor=request.user, item=item, **serializer.validated_data)
        except ContentError as exc:
            return _domain_error(exc)
        return success_response(FaqAdminSerializer(item).data)

    def delete(self, request: Request, pk: str) -> Response:
        services.delete_faq_item(actor=request.user, item=_faq_item_or_404(pk))
        return success_response(message="Deleted.")


class FaqPublicView(_PublicView):
    """Every published FAQ item in display order, unpaginated (at most
    ``FAQ_ITEMS_MAX``)."""

    def get(self, request: Request) -> Response:
        return success_response(FaqPublicSerializer(selectors.list_published_faq(), many=True).data)


# ---------------------------------------------------------------------------
# Blog
# ---------------------------------------------------------------------------


def _blog_post_or_404(pk: Any) -> BlogPost:
    post = selectors.get_blog_post_admin(_uuid_or_404(pk))
    if post is None:
        raise NotFound
    return post


class BlogAdminView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request) -> Response:
        query = BlogListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(
            selectors.list_blog_posts_admin(query=query.validated_data.get("q", "")), request
        )
        return paginator.get_paginated_response(BlogAdminRowSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        serializer = BlogWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            post = services.create_blog_post(actor=request.user, **serializer.validated_data)
        except ContentError as exc:
            return _domain_error(exc)
        return success_response(BlogAdminSerializer(post).data, http_status=status.HTTP_201_CREATED)


class BlogAdminDetailView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request, pk: str) -> Response:
        return success_response(BlogAdminSerializer(_blog_post_or_404(pk)).data)

    def patch(self, request: Request, pk: str) -> Response:
        post = _blog_post_or_404(pk)
        serializer = BlogWriteSerializer(post, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            post = services.update_blog_post(actor=request.user, post=post, **serializer.validated_data)
        except ContentError as exc:
            return _domain_error(exc)
        return success_response(BlogAdminSerializer(post).data)

    def delete(self, request: Request, pk: str) -> Response:
        services.delete_blog_post(actor=request.user, post=_blog_post_or_404(pk))
        return success_response(message="Deleted.")


class BlogListPublicView(_PublicView):
    """Published posts, newest first, paginated, without bodies."""

    def get(self, request: Request) -> Response:
        paginator = StandardPagination()
        page = paginator.paginate_queryset(selectors.list_published_blog_posts(), request)
        return paginator.get_paginated_response(BlogCardPublicSerializer(page, many=True).data)


class BlogPostPublicView(_PublicView):
    def get(self, request: Request, slug: str) -> Response:
        post = selectors.get_published_blog_post(slug.lower())
        if post is None:
            raise NotFound
        return success_response(BlogPostPublicSerializer(post).data)


class BlogCoverFileView(APIView):
    """Streams a post's cover image. Public while the post is published; a staff
    session may preview it otherwise. Any other token is ignored."""

    authentication_classes = [OptionalStaffJWTAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_media"

    def get(self, request: Request, pk: str) -> FileResponse:
        post = selectors.get_blog_post_admin(_uuid_or_404(pk))
        if post is None or not post.cover_image:
            raise NotFound
        is_staff = bool(request.user.is_authenticated and request.user.is_staff)
        if not post.is_published and not is_staff:
            raise NotFound
        response = FileResponse(post.cover_image.open("rb"))
        response["Cache-Control"] = PUBLIC_MEDIA_CACHE_CONTROL if post.is_published else PREVIEW_MEDIA_CACHE_CONTROL
        return response


# ---------------------------------------------------------------------------
# Home hero
# ---------------------------------------------------------------------------


def _hero_slide_or_404(pk: Any) -> HeroSlide:
    slide = selectors.get_hero_slide_admin(_uuid_or_404(pk))
    if slide is None:
        raise NotFound
    return slide


def _hero_response(slide: HeroSlide, *, http_status: int = status.HTTP_200_OK) -> Response:
    """The HeroSlideAdmin of ``slide``, re-read with its product and visibility."""
    return success_response(
        HeroSlideAdminSerializer(selectors.get_hero_slide_admin(slide.pk)).data, http_status=http_status
    )


class HeroSlideAdminView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request) -> Response:
        paginator = StandardPagination()
        page = paginator.paginate_queryset(selectors.list_hero_slides_admin(), request)
        return paginator.get_paginated_response(HeroSlideAdminSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        serializer = HeroSlideWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        try:
            slide = services.create_hero_slide(actor=request.user, product_id=data.pop("product"), **data)
        except ContentError as exc:
            return _domain_error(exc)
        return _hero_response(slide, http_status=status.HTTP_201_CREATED)


class HeroSlideAdminDetailView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request, pk: str) -> Response:
        return success_response(HeroSlideAdminSerializer(_hero_slide_or_404(pk)).data)

    def patch(self, request: Request, pk: str) -> Response:
        slide = _hero_slide_or_404(pk)
        serializer = HeroSlideWriteSerializer(slide, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        try:
            slide = services.update_hero_slide(
                actor=request.user, slide=slide, product_id=data.pop("product", None), **data
            )
        except ContentError as exc:
            return _domain_error(exc)
        return _hero_response(slide)

    def delete(self, request: Request, pk: str) -> Response:
        services.delete_hero_slide(actor=request.user, slide=_hero_slide_or_404(pk))
        return success_response(message="Deleted.")


class HeroPublicView(_PublicView):
    """The live home hero slides with their product cards, unpaginated (at most
    ``HERO_SLIDES_MAX``)."""

    def get(self, request: Request) -> Response:
        return success_response(services.public_hero_slides())


# ---------------------------------------------------------------------------
# Home Browse sections
# ---------------------------------------------------------------------------


def _home_section_or_404(pk: Any) -> HomeCategorySection:
    section = selectors.get_home_section_admin(_uuid_or_404(pk))
    if section is None:
        raise NotFound
    return section


def _home_section_response(section: HomeCategorySection, *, http_status: int = status.HTTP_200_OK) -> Response:
    """The HomeSectionAdmin of ``section``, re-read with its category and visibility."""
    return success_response(
        HomeSectionAdminSerializer(selectors.get_home_section_admin(section.pk)).data, http_status=http_status
    )


class HomeSectionAdminView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request) -> Response:
        paginator = StandardPagination()
        page = paginator.paginate_queryset(selectors.list_home_sections_admin(), request)
        return paginator.get_paginated_response(HomeSectionAdminSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        serializer = HomeSectionWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        try:
            section = services.create_home_section(actor=request.user, category_id=data.pop("category"), **data)
        except ContentError as exc:
            return _domain_error(exc)
        return _home_section_response(section, http_status=status.HTTP_201_CREATED)


class HomeSectionAdminDetailView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request, pk: str) -> Response:
        return success_response(HomeSectionAdminSerializer(_home_section_or_404(pk)).data)

    def patch(self, request: Request, pk: str) -> Response:
        section = _home_section_or_404(pk)
        serializer = HomeSectionWriteSerializer(section, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        try:
            section = services.update_home_section(
                actor=request.user, section=section, category_id=data.pop("category", None), **data
            )
        except ContentError as exc:
            return _domain_error(exc)
        return _home_section_response(section)

    def delete(self, request: Request, pk: str) -> Response:
        services.delete_home_section(actor=request.user, section=_home_section_or_404(pk))
        return success_response(message="Deleted.")


class HomeSectionsPublicView(_PublicView):
    """The home Browse sections with their categories and top products,
    unpaginated (at most ``HOME_SECTIONS_MAX``)."""

    def get(self, request: Request) -> Response:
        return success_response(services.public_home_sections())
