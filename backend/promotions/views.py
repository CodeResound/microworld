"""Thin views for the promotions app (§6): staff campaign management and the
public live-campaign reads. Access is the interim §9.3 staff check."""

from __future__ import annotations

import uuid
from typing import Any

from authenticate.authentication import OptionalStaffJWTAuthentication
from core.pagination import StandardPagination
from core.permissions import IsStaff
from core.responses import PublicCacheMixin, error_response, success_response
from django.http import FileResponse
from django.utils import timezone
from inventory.services import published_product_cards
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from promotions import selectors, services
from promotions.constants import CampaignState
from promotions.exceptions import PromotionsError
from promotions.models import Campaign, CampaignItem, Coupon
from promotions.serializers import (
    CampaignAdminSerializer,
    CampaignItemCreateSerializer,
    CampaignItemSerializer,
    CampaignItemUpdateSerializer,
    CampaignListQuerySerializer,
    CampaignPublicSerializer,
    CampaignWriteSerializer,
    CouponAdminSerializer,
    CouponListQuerySerializer,
    CouponRedemptionSerializer,
    CouponWriteSerializer,
)


def _domain_error(exc: PromotionsError) -> Response:
    return error_response(exc.code, exc.message, details=exc.details or None, http_status=exc.http_status)


def _uuid_or_404(pk: Any) -> uuid.UUID:
    try:
        return uuid.UUID(str(pk))
    except (TypeError, ValueError) as exc:
        raise NotFound from exc


def _campaign_or_404(pk: Any) -> Campaign:
    campaign = selectors.get_campaign_admin(_uuid_or_404(pk))
    if campaign is None:
        raise NotFound
    return campaign


def _item_or_404(campaign: Campaign, pk: Any) -> CampaignItem:
    item = selectors.get_campaign_item(campaign, _uuid_or_404(pk))
    if item is None:
        raise NotFound
    return item


def _campaign_payload(pk: Any) -> dict[str, Any]:
    """Re-read through the selector so writes answer with the list's item count."""
    return CampaignAdminSerializer(selectors.get_campaign_admin(pk)).data


class CampaignAdminView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request) -> Response:
        query = CampaignListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        rows = selectors.list_campaigns_admin(
            state=query.validated_data.get("state"),
            query=query.validated_data.get("q", ""),
            at=timezone.now(),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        return paginator.get_paginated_response(CampaignAdminSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        serializer = CampaignWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            campaign = services.create_campaign(actor=request.user, **serializer.validated_data)
        except PromotionsError as exc:
            return _domain_error(exc)
        return success_response(_campaign_payload(campaign.pk), http_status=status.HTTP_201_CREATED)


class CampaignAdminDetailView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request, pk: str) -> Response:
        return success_response(CampaignAdminSerializer(_campaign_or_404(pk)).data)

    def patch(self, request: Request, pk: str) -> Response:
        campaign = _campaign_or_404(pk)
        serializer = CampaignWriteSerializer(campaign, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            campaign = services.update_campaign(actor=request.user, campaign=campaign, **serializer.validated_data)
        except PromotionsError as exc:
            return _domain_error(exc)
        return success_response(_campaign_payload(campaign.pk))

    def delete(self, request: Request, pk: str) -> Response:
        campaign = _campaign_or_404(pk)
        try:
            services.delete_campaign(actor=request.user, campaign=campaign)
        except PromotionsError as exc:
            return _domain_error(exc)
        return success_response(message="Deleted.")


class CampaignItemAdminView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request, pk: str) -> Response:
        campaign = _campaign_or_404(pk)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(selectors.list_campaign_items(campaign), request)
        return paginator.get_paginated_response(CampaignItemSerializer(page, many=True).data)

    def post(self, request: Request, pk: str) -> Response:
        campaign = _campaign_or_404(pk)
        serializer = CampaignItemCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            item = services.add_campaign_item(
                actor=request.user,
                campaign=campaign,
                variant_id=serializer.validated_data["variant"],
                deal_price=serializer.validated_data["deal_price"],
            )
        except PromotionsError as exc:
            return _domain_error(exc)
        return success_response(
            CampaignItemSerializer(selectors.get_campaign_item(campaign, item.pk)).data,
            http_status=status.HTTP_201_CREATED,
        )


class CampaignItemAdminDetailView(APIView):
    permission_classes = [IsStaff]

    def patch(self, request: Request, pk: str, item_pk: str) -> Response:
        campaign = _campaign_or_404(pk)
        item = _item_or_404(campaign, item_pk)
        serializer = CampaignItemUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            item = services.update_campaign_item(
                actor=request.user, item=item, deal_price=serializer.validated_data["deal_price"]
            )
        except PromotionsError as exc:
            return _domain_error(exc)
        return success_response(CampaignItemSerializer(selectors.get_campaign_item(campaign, item.pk)).data)

    def delete(self, request: Request, pk: str, item_pk: str) -> Response:
        campaign = _campaign_or_404(pk)
        item = _item_or_404(campaign, item_pk)
        try:
            services.remove_campaign_item(actor=request.user, item=item)
        except PromotionsError as exc:
            return _domain_error(exc)
        return success_response(message="Removed.")


class _PublicView(PublicCacheMixin, APIView):
    authentication_classes: list = []  # public: a sent token is ignored, never refused
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_read"


class LiveCampaignListPublicView(_PublicView):
    """PUBLIC. The live campaigns, soonest-ending first (the home deals strip)."""

    def get(self, request: Request) -> Response:
        rows = selectors.list_live_campaigns(timezone.now())
        return success_response(CampaignPublicSerializer(rows, many=True).data)


class LiveCampaignProductsPublicView(_PublicView):
    """PUBLIC. A live campaign's storefront-visible products, as inventory ProductCards."""

    def get(self, request: Request, code: str) -> Response:
        campaign = selectors.get_live_campaign_by_code(code, timezone.now())
        if campaign is None:
            raise NotFound
        paginator = StandardPagination()
        page = paginator.paginate_queryset(selectors.live_campaign_product_ids(campaign), request)
        return paginator.get_paginated_response(published_product_cards(list(page)))


# ---------------------------------------------------------------------------
# Staff — coupons
# ---------------------------------------------------------------------------


def _coupon_or_404(pk: Any) -> Coupon:
    coupon = selectors.get_coupon_admin(_uuid_or_404(pk))
    if coupon is None:
        raise NotFound
    return coupon


def _coupon_payload(pk: Any) -> dict[str, Any]:
    """Re-read through the selector so writes answer with the usage figures."""
    return CouponAdminSerializer(selectors.get_coupon_admin(pk)).data


class CouponAdminView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request) -> Response:
        query = CouponListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        rows = selectors.list_coupons_admin(
            state=query.validated_data.get("state"),
            query=query.validated_data.get("q", ""),
            at=timezone.now(),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        return paginator.get_paginated_response(CouponAdminSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        serializer = CouponWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            coupon = services.create_coupon(actor=request.user, **serializer.validated_data)
        except PromotionsError as exc:
            return _domain_error(exc)
        return success_response(_coupon_payload(coupon.pk), http_status=status.HTTP_201_CREATED)


class CouponAdminDetailView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request, pk: str) -> Response:
        return success_response(CouponAdminSerializer(_coupon_or_404(pk)).data)

    def patch(self, request: Request, pk: str) -> Response:
        coupon = _coupon_or_404(pk)
        serializer = CouponWriteSerializer(coupon, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            coupon = services.update_coupon(actor=request.user, coupon=coupon, **serializer.validated_data)
        except PromotionsError as exc:
            return _domain_error(exc)
        return success_response(_coupon_payload(coupon.pk))

    def delete(self, request: Request, pk: str) -> Response:
        coupon = _coupon_or_404(pk)
        try:
            services.delete_coupon(actor=request.user, coupon=coupon)
        except PromotionsError as exc:
            return _domain_error(exc)
        return success_response(message="Deleted.")


class CouponRedemptionAdminView(APIView):
    permission_classes = [IsStaff]

    def get(self, request: Request, pk: str) -> Response:
        coupon = _coupon_or_404(pk)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(selectors.list_coupon_redemptions(coupon), request)
        return paginator.get_paginated_response(CouponRedemptionSerializer(page, many=True).data)


# ---------------------------------------------------------------------------
# Campaign image stream
# ---------------------------------------------------------------------------

# Matches the other storefront image streams (content, inventory): a public
# image is cacheable for a day (its URL is versioned); a staff preview is not.
PUBLIC_MEDIA_CACHE_CONTROL = "public, max-age=86400"
PREVIEW_MEDIA_CACHE_CONTROL = "private, no-store"


class CampaignImageFileView(APIView):
    """Streams a campaign's image. Public while the campaign is live; a staff
    session may preview it otherwise. Any other token is ignored."""

    authentication_classes = [OptionalStaffJWTAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_media"

    def get(self, request: Request, pk: str) -> FileResponse:
        campaign = selectors.get_campaign(_uuid_or_404(pk))
        if campaign is None or not campaign.image:
            raise NotFound
        is_live = selectors.campaign_state(campaign, timezone.now()) == CampaignState.LIVE
        is_staff = bool(request.user.is_authenticated and request.user.is_staff)
        if not is_live and not is_staff:
            raise NotFound
        response = FileResponse(campaign.image.open("rb"))
        response["Cache-Control"] = PUBLIC_MEDIA_CACHE_CONTROL if is_live else PREVIEW_MEDIA_CACHE_CONTROL
        return response
