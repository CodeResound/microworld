"""Thin views for the orders app (§6).

Two surfaces: customer cart/checkout/tracking (CustomerJWTAuthentication,
ownership-scoped — another customer's order is indistinguishable from absent)
and staff fulfilment (interim §9 `is_staff` gate). Business logic lives in
``services.py``; queries in ``selectors.py``.
"""

from __future__ import annotations

import uuid

from core.pagination import StandardPagination
from core.querying import parse_date_window
from core.responses import error_response, success_response
from customers.authentication import CustomerJWTAuthentication
from customers.models import Customer
from customers.selectors import get_address, get_customer_by_id
from inventory.selectors import get_variant_by_id
from rest_framework import status
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from orders import selectors, services
from orders.constants import (
    THROTTLE_SCOPE_CHECKOUT,
    ErrorCode,
    LogActorType,
    OrderStatus,
    PaymentStatus,
)
from orders.exceptions import CheckoutError, OrdersError
from orders.serializers import (
    AdminPlaceSerializer,
    CartAddSerializer,
    CartItemSerializer,
    CartQuantitySerializer,
    CheckoutSerializer,
    DeliveryFeeSerializer,
    OrderAdminDetailSerializer,
    OrderAdminRowSerializer,
    OrderDetailSerializer,
    OrderRowSerializer,
    PaymentCreateSerializer,
    PaymentRecordSerializer,
    ReasonSerializer,
    StaffNoteSerializer,
    TransitionSerializer,
)


def _require_customer(request: Request) -> Customer:
    if not isinstance(request.user, Customer):
        raise NotAuthenticated("Customer authentication required.")
    return request.user


def _require_staff(request: Request) -> None:
    """Interim access check (§9): fulfilment surfaces are staff-only."""
    if not request.user.is_authenticated:
        raise NotAuthenticated("Authentication required.")
    if not request.user.is_staff:
        raise PermissionDenied("Staff access required.")


def _domain_error(exc: OrdersError) -> Response:
    http = status.HTTP_400_BAD_REQUEST
    if exc.code == ErrorCode.CHECKOUT_STOCK_INSUFFICIENT:
        http = status.HTTP_409_CONFLICT
    if exc.code == ErrorCode.CHECKOUT_PRICE_CHANGED:
        http = status.HTTP_409_CONFLICT
    return error_response(exc.code, exc.message, details=exc.details or None, http_status=http)


# ---------------------------------------------------------------------------
# Customer — cart
# ---------------------------------------------------------------------------


class CartView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        cart = selectors.get_cart_with_items(customer)
        items = list(cart.items.all()) if cart else []
        data = CartItemSerializer(items, many=True).data
        total = sum(item.variant.price * item.quantity for item in items)
        return success_response({"items": data, "total": str(total)})


class CartItemsView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = CartAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        variant = get_variant_by_id(serializer.validated_data["variant"])
        if variant is None:
            raise NotFound
        try:
            item = services.add_cart_item(
                customer=customer, variant=variant, quantity=serializer.validated_data["quantity"]
            )
        except OrdersError as exc:
            return _domain_error(exc)
        return success_response(CartItemSerializer(item).data, http_status=status.HTTP_201_CREATED)


class CartItemDetailView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def patch(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        item = selectors.get_cart_item(customer, pk)
        if item is None:
            raise NotFound
        serializer = CartQuantitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            item = services.update_cart_item(item=item, quantity=serializer.validated_data["quantity"])
        except OrdersError as exc:
            return _domain_error(exc)
        return success_response(CartItemSerializer(item).data)

    def delete(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        item = selectors.get_cart_item(customer, pk)
        if item is None:
            raise NotFound
        services.remove_cart_item(item=item)
        return success_response(message="Removed.")


class CheckoutView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = THROTTLE_SCOPE_CHECKOUT

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = CheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        address = get_address(customer, serializer.validated_data["address"])
        if address is None:
            return error_response(ErrorCode.CHECKOUT_ADDRESS_INVALID, "Choose a valid address from your address book.")
        try:
            order = services.checkout(
                customer=customer,
                address=address,
                customer_note=serializer.validated_data.get("customer_note", ""),
                expected_total=serializer.validated_data.get("expected_total"),
            )
        except CheckoutError as exc:
            return _domain_error(exc)
        return success_response(
            OrderDetailSerializer(selectors.get_own_order(customer, order.id)).data,
            message=f"Order {order.order_number} placed.",
            http_status=status.HTTP_201_CREATED,
        )


# ---------------------------------------------------------------------------
# Customer — orders
# ---------------------------------------------------------------------------


class MyOrdersView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(selectors.get_own_orders(customer), request)
        return paginator.get_paginated_response(OrderRowSerializer(page, many=True).data)


class MyOrderDetailView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        order = selectors.get_own_order(customer, pk)
        if order is None:
            raise NotFound
        return success_response(OrderDetailSerializer(order).data)


class MyOrderCancelView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def post(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        order = selectors.get_own_order(customer, pk)
        if order is None:
            raise NotFound
        reason_serializer = ReasonSerializer(data=request.data)
        reason_serializer.is_valid(raise_exception=True)
        note = reason_serializer.validated_data["reason"]
        try:
            services.transition_order(
                order=order,
                to_status=OrderStatus.CANCELLED,
                actor_type=LogActorType.CUSTOMER,
                actor_label=customer.email,
                note=note,
            )
        except OrdersError as exc:
            return _domain_error(exc)
        return success_response(OrderDetailSerializer(selectors.get_own_order(customer, pk)).data)


class MyOrderReturnView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def post(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        order = selectors.get_own_order(customer, pk)
        if order is None:
            raise NotFound
        reason_serializer = ReasonSerializer(data=request.data)
        reason_serializer.is_valid(raise_exception=True)
        note = reason_serializer.validated_data["reason"]
        try:
            services.transition_order(
                order=order,
                to_status=OrderStatus.RETURN_REQUESTED,
                actor_type=LogActorType.CUSTOMER,
                actor_label=customer.email,
                note=note,
            )
        except OrdersError as exc:
            return _domain_error(exc)
        return success_response(OrderDetailSerializer(selectors.get_own_order(customer, pk)).data)


# ---------------------------------------------------------------------------
# Staff — fulfilment
# ---------------------------------------------------------------------------


class OrderAdminListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        status_param = request.query_params.get("status", "")
        payment_param = request.query_params.get("payment_status", "")
        errors: dict[str, list[str]] = {}
        if status_param and status_param not in OrderStatus.values:
            errors["status"] = [f"Must be one of: {', '.join(OrderStatus.values)}."]
        if payment_param and payment_param not in PaymentStatus.values:
            errors["payment_status"] = [f"Must be one of: {', '.join(PaymentStatus.values)}."]
        line_filters: dict[str, uuid.UUID | None] = {}
        for key in ("variant", "product"):
            raw = request.query_params.get(key)
            line_filters[key] = None
            if raw:
                try:
                    line_filters[key] = uuid.UUID(raw)
                except ValueError:
                    errors[key] = ["Must be a UUID."]
        window, window_errors = parse_date_window(request.query_params)
        errors.update(window_errors)
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        rows = selectors.list_orders_admin(
            status=status_param or None,
            payment_status=payment_param or None,
            query=request.query_params.get("q", "").strip(),
            variant_id=line_filters["variant"],
            product_id=line_filters["product"],
            **window,
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(rows, request)
        return paginator.get_paginated_response(OrderAdminRowSerializer(page, many=True).data)

    def post(self, request: Request) -> Response:
        """Staff-placed order (phone / walk-in)."""
        _require_staff(request)
        serializer = AdminPlaceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        customer = None
        if data.get("customer") is not None:
            customer = get_customer_by_id(data["customer"])
            if customer is None:
                raise NotFound
        items = []
        for line in data["items"]:
            variant = get_variant_by_id(line["variant"])
            if variant is None:
                return error_response(
                    ErrorCode.PLACE_ITEMS_INVALID,
                    "One or more variants do not exist.",
                    details={"variant": [str(line["variant"])]},
                )
            items.append((variant, line["quantity"]))
        try:
            order = services.place_order_for_customer(
                actor=request.user,
                customer=customer,
                items=items,
                shipping_address=data["shipping_address"],
                channel=data["channel"],
                customer_note=data.get("customer_note", ""),
            )
        except OrdersError as exc:
            return _domain_error(exc)
        return success_response(
            OrderAdminDetailSerializer(selectors.get_order_admin(order.id)).data,
            message=f"Order {order.order_number} placed.",
            http_status=status.HTTP_201_CREATED,
        )


class OrderAdminDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        order = selectors.get_order_admin(pk)
        if order is None:
            raise NotFound
        return success_response(OrderAdminDetailSerializer(order).data)

    def patch(self, request: Request, pk: str) -> Response:
        """Set the delivery fee while pending/confirmed (recomputes grand_total)."""
        _require_staff(request)
        order = selectors.get_order_admin(pk)
        if order is None:
            raise NotFound
        serializer = DeliveryFeeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.set_delivery_fee(
                actor=request.user,
                order=order,
                delivery_fee=serializer.validated_data["delivery_fee"],
                note=serializer.validated_data.get("note", ""),
            )
        except OrdersError as exc:
            return _domain_error(exc)
        return success_response(OrderAdminDetailSerializer(selectors.get_order_admin(pk)).data)


class OrderAdminByNumberView(APIView):
    """GET /api/v1/orders/admin/by-number/<order_number>/ — the admin detail, addressed by number."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, order_number: str) -> Response:
        _require_staff(request)
        order = selectors.get_order_admin_by_number(order_number)
        if order is None:
            raise NotFound
        return success_response(OrderAdminDetailSerializer(order).data)


class OrderStaffNoteView(APIView):
    """PATCH /api/v1/orders/admin/<id>/staff-note/ — overwrite the internal staff note."""

    permission_classes = [IsAuthenticated]

    def patch(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        order = selectors.get_order_admin(pk)
        if order is None:
            raise NotFound
        serializer = StaffNoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.set_staff_note(actor=request.user, order=order, staff_note=serializer.validated_data["staff_note"])
        return success_response(OrderAdminDetailSerializer(selectors.get_order_admin(pk)).data)


class OrderTransitionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        order = selectors.get_order_admin(pk)
        if order is None:
            raise NotFound
        serializer = TransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.transition_order(
                order=order,
                to_status=serializer.validated_data["to_status"],
                actor_type=LogActorType.STAFF,
                actor_label=request.user.username,
                actor=request.user,
                note=serializer.validated_data.get("note", ""),
            )
        except OrdersError as exc:
            return _domain_error(exc)
        return success_response(OrderAdminDetailSerializer(selectors.get_order_admin(pk)).data)


class OrderPaymentsView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        order = selectors.get_order_admin(pk)
        if order is None:
            raise NotFound
        serializer = PaymentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        reverses = None
        if data.get("reverses") is not None:
            reverses = selectors.get_payment_on_order(order, data["reverses"])
            if reverses is None:
                return error_response(
                    ErrorCode.PAYMENT_REVERSAL_INVALID,
                    "The payment being reversed is not a payment on this order.",
                    details={"reverses": ["Not a payment on this order."]},
                )
        data["reverses"] = reverses
        try:
            payment = services.record_payment(actor=request.user, order=order, **data)
        except OrdersError as exc:
            return _domain_error(exc)
        return success_response(PaymentRecordSerializer(payment).data, http_status=status.HTTP_201_CREATED)
