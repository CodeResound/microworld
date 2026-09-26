"""Thin views for the customers app (§6).

Three surfaces: public account endpoints (register/login/refresh — no auth,
scoped throttles), customer self-service (CustomerJWTAuthentication; every
query ownership-scoped so another customer's record is indistinguishable from
absent), and staff admin oversight (interim §9 `is_staff` gate). Business
logic lives in ``services.py``; queries in ``selectors.py``.
"""

from __future__ import annotations

import uuid
from typing import Any

from core.pagination import StandardPagination
from core.responses import error_response, success_response
from inventory.constants import ProductStatus
from inventory.selectors import get_product_by_id
from rest_framework import status
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from customers import selectors, services
from customers.authentication import CustomerJWTAuthentication
from customers.constants import (
    REVIEW_STATUS_ALL,
    THROTTLE_SCOPE_ACTIVITY,
    THROTTLE_SCOPE_LOGIN,
    THROTTLE_SCOPE_REFRESH,
    THROTTLE_SCOPE_REGISTER,
    ErrorCode,
    ReviewStatus,
)
from customers.exceptions import AuthError, CustomersError
from customers.models import Customer
from customers.serializers import (
    ActivityEventAdminSerializer,
    ActivityTrackSerializer,
    AddressSerializer,
    BlockSerializer,
    ChangePasswordSerializer,
    CustomerAdminDetailSerializer,
    CustomerAdminListSerializer,
    LoginSerializer,
    ModerateSerializer,
    ProfileSerializer,
    RecentlyViewedSerializer,
    RefreshSerializer,
    RegisterSerializer,
    ReviewModerationSerializer,
    ReviewOwnSerializer,
    ReviewPublicSerializer,
    ReviewWriteSerializer,
    WishlistItemSerializer,
)


def _require_customer(request: Request) -> Customer:
    if not isinstance(request.user, Customer):
        raise NotAuthenticated("Customer authentication required.")
    return request.user


def _require_staff(request: Request) -> None:
    """Interim access check (§9): admin oversight is staff-only."""
    if not request.user.is_authenticated:
        raise NotAuthenticated("Authentication required.")
    if not request.user.is_staff:
        raise PermissionDenied("Staff access required.")


def _domain_error(exc: CustomersError) -> Response:
    http = status.HTTP_400_BAD_REQUEST
    if isinstance(exc, AuthError):
        http = status.HTTP_401_UNAUTHORIZED
        if exc.code == ErrorCode.ACCOUNT_LOCKED:
            http = status.HTTP_429_TOO_MANY_REQUESTS
        if exc.code in (ErrorCode.PASSWORD_WEAK, ErrorCode.PASSWORD_INCORRECT):
            http = status.HTTP_400_BAD_REQUEST
    return error_response(exc.code, exc.message, http_status=http)


def _client_meta(request: Request) -> dict[str, Any]:
    return {
        "ip_address": request.META.get("REMOTE_ADDR"),
        "user_agent": request.META.get("HTTP_USER_AGENT", ""),
    }


# ---------------------------------------------------------------------------
# Public account endpoints
# ---------------------------------------------------------------------------


class RegisterView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_REGISTER

    def post(self, request: Request) -> Response:
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            customer = services.register_customer(**serializer.validated_data)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(
            ProfileSerializer(customer).data,
            message="Account created. Please log in.",
            http_status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_LOGIN

    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            customer, _session, access, refresh = services.login_customer(
                **serializer.validated_data, **_client_meta(request)
            )
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(
            {
                "access": access,
                "refresh": refresh,
                "customer": ProfileSerializer(customer).data,
            },
            message="Logged in.",
        )


class RefreshView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_REFRESH

    def post(self, request: Request) -> Response:
        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            _customer, _session, access, refresh = services.refresh_customer_session(
                raw_refresh=serializer.validated_data["refresh"]
            )
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response({"access": access, "refresh": refresh})


class LogoutView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        _require_customer(request)
        session = selectors.get_session_by_id(str(request.auth.get("csid", "")))
        if session is not None:
            services.logout_customer(session=session)
        return success_response(message="Logged out.")


# ---------------------------------------------------------------------------
# Customer self-service
# ---------------------------------------------------------------------------


class MeView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        return success_response(ProfileSerializer(customer).data)

    def patch(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = ProfileSerializer(customer, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        services.update_profile(customer=customer, **serializer.validated_data)
        return success_response(ProfileSerializer(customer).data)


class PasswordChangeView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.change_password(customer=customer, **serializer.validated_data)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(message="Password changed. Please log in again.")


class AddressView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        return success_response(AddressSerializer(selectors.get_addresses(customer), many=True).data)

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = AddressSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            address = services.create_address(customer=customer, **serializer.validated_data)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(AddressSerializer(address).data, http_status=status.HTTP_201_CREATED)


class AddressDetailView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def patch(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        address = selectors.get_address(customer, pk)
        if address is None:
            raise NotFound
        serializer = AddressSerializer(address, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        address = services.update_address(customer=customer, address=address, **serializer.validated_data)
        return success_response(AddressSerializer(address).data)

    def delete(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        address = selectors.get_address(customer, pk)
        if address is None:
            raise NotFound
        services.delete_address(address=address)
        return success_response(message="Deleted.")


class WishlistView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        return success_response(WishlistItemSerializer(selectors.get_wishlist(customer), many=True).data)

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        product_id = request.data.get("product")
        try:
            uuid.UUID(str(product_id))
        except (ValueError, TypeError):
            return error_response("VALIDATION_ERROR", "Invalid input.", details={"product": ["Must be a product id."]})
        product = get_product_by_id(product_id)
        if product is None:
            raise NotFound
        try:
            item = services.add_to_wishlist(customer=customer, product=product)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(WishlistItemSerializer(item).data, http_status=status.HTTP_201_CREATED)


class WishlistDetailView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def delete(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        item = selectors.get_wishlist_item(customer, pk)
        if item is None:
            raise NotFound
        services.remove_from_wishlist(customer=customer, item=item)
        return success_response(message="Removed.")


class MyReviewsView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        return success_response(ReviewOwnSerializer(selectors.get_own_reviews(customer), many=True).data)

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        product_id = request.data.get("product")
        try:
            uuid.UUID(str(product_id))
        except (ValueError, TypeError):
            return error_response("VALIDATION_ERROR", "Invalid input.", details={"product": ["Must be a product id."]})
        product = get_product_by_id(product_id)
        if product is None:
            raise NotFound
        serializer = ReviewWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            review = services.submit_review(customer=customer, product=product, **serializer.validated_data)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(ReviewOwnSerializer(review).data, http_status=status.HTTP_201_CREATED)


class MyReviewDetailView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def patch(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        review = selectors.get_own_review(customer, pk)
        if review is None:
            raise NotFound
        serializer = ReviewWriteSerializer(review, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        review = services.edit_review(customer=customer, review=review, **serializer.validated_data)
        return success_response(ReviewOwnSerializer(review).data)

    def delete(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        review = selectors.get_own_review(customer, pk)
        if review is None:
            raise NotFound
        services.delete_review(review=review)
        return success_response(message="Deleted.")


class ActivityTrackView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_ACTIVITY

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = ActivityTrackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        product = None
        if data.get("product"):
            product = get_product_by_id(data["product"])
            # Only storefront-visible products are trackable — a draft/archived id
            # is indistinguishable from absent, so recently-viewed can never
            # surface a card the storefront 404s.
            if product is None or product.status != ProductStatus.PUBLISHED:
                raise NotFound
        services.log_activity(
            customer=customer,
            event_type=data["event_type"],
            product=product,
            search_query=data.get("search_query", ""),
        )
        return success_response(message="Recorded.", http_status=status.HTTP_201_CREATED)


class RecentlyViewedView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        return success_response(RecentlyViewedSerializer(selectors.get_recently_viewed(customer), many=True).data)


# ---------------------------------------------------------------------------
# Public reviews
# ---------------------------------------------------------------------------


class ProductReviewsPublicView(APIView):
    """Published reviews of one product + the derived rating aggregate in meta."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_read"

    def get(self, request: Request) -> Response:
        product_id = request.query_params.get("product", "")
        try:
            uuid.UUID(product_id)
        except (ValueError, TypeError):
            return error_response("VALIDATION_ERROR", "Invalid input.", details={"product": ["Must be a product id."]})
        rows = selectors.get_published_reviews_for_product(product_id)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        response = paginator.get_paginated_response(ReviewPublicSerializer(page, many=True).data)
        response.data["meta"]["rating"] = selectors.get_rating_aggregate(product_id)
        return response


# ---------------------------------------------------------------------------
# Admin oversight
# ---------------------------------------------------------------------------


class CustomerAdminListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        status_param = request.query_params.get("status", "")
        if status_param not in ("", "active", "blocked"):
            return error_response(
                "VALIDATION_ERROR",
                "Invalid input.",
                details={"status": ["Must be 'active' or 'blocked' (omit for all)."]},
            )
        rows = selectors.search_customers(
            request.query_params.get("q", "").strip(),
            include_blocked=status_param != "active",
        )
        if status_param == "blocked":
            rows = rows.filter(is_active=False)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        return paginator.get_paginated_response(CustomerAdminListSerializer(page, many=True).data)


class CustomerAdminDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        customer = selectors.get_customer_by_id(pk)
        if customer is None:
            raise NotFound
        return success_response(CustomerAdminDetailSerializer(customer).data)


class CustomerBlockView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        customer = selectors.get_customer_by_id(pk)
        if customer is None:
            raise NotFound
        serializer = BlockSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.block_customer(actor=request.user, customer=customer, **serializer.validated_data)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(CustomerAdminDetailSerializer(customer).data)


class CustomerRestoreView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        customer = selectors.get_customer_by_id(pk)
        if customer is None:
            raise NotFound
        try:
            services.restore_customer(
                actor=request.user, customer=customer, reason=str(request.data.get("reason", ""))
            )
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(CustomerAdminDetailSerializer(customer).data)


class CustomerActivityAdminView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        customer = selectors.get_customer_by_id(pk)
        if customer is None:
            raise NotFound
        rows = selectors.get_activity_for_customer(customer)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        return paginator.get_paginated_response(ActivityEventAdminSerializer(page, many=True).data)


class ReviewModerationQueueView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        errors: dict[str, list[str]] = {}
        status_param = request.query_params.get("status", ReviewStatus.PENDING)
        if status_param != REVIEW_STATUS_ALL and status_param not in ReviewStatus.values:
            errors["status"] = [f"Must be one of: {', '.join([*ReviewStatus.values, REVIEW_STATUS_ALL])}."]
        customer_id = None
        if request.query_params.get("customer"):
            try:
                customer_id = uuid.UUID(request.query_params["customer"])
            except ValueError:
                errors["customer"] = ["Must be a UUID."]
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        rows = selectors.get_moderation_queue(
            None if status_param == REVIEW_STATUS_ALL else status_param, customer_id=customer_id
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        return paginator.get_paginated_response(ReviewModerationSerializer(page, many=True).data)


class ReviewModerateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        review = selectors.get_review_by_id(pk)
        if review is None:
            raise NotFound
        serializer = ModerateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            review = services.moderate_review(actor=request.user, review=review, **serializer.validated_data)
        except CustomersError as exc:
            return _domain_error(exc)
        return success_response(ReviewModerationSerializer(review).data)
