"""Thin views for the orders app (§6).

Two surfaces: customer cart/checkout/tracking (CustomerJWTAuthentication,
ownership-scoped — another customer's order is indistinguishable from absent)
and staff fulfilment (interim §9 `is_staff` gate). Business logic lives in
``services.py``; queries in ``selectors.py``.
"""

from __future__ import annotations

import uuid
from typing import Any

from core.pagination import StandardPagination
from core.querying import parse_date_window
from core.responses import error_response, success_response
from customers.authentication import CustomerJWTAuthentication
from customers.models import Customer
from customers.selectors import get_address, get_customer_by_id
from inventory.selectors import get_product_by_id, get_variant_by_id
from rest_framework import status
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from orders import selectors, services
from orders.constants import (
    REPORT_DAYS_DEFAULT,
    REPORT_DAYS_MAX,
    REPORT_PRODUCT_IDS_MAX,
    THROTTLE_SCOPE_CHECKOUT,
    TOP_SELLERS_LIMIT_DEFAULT,
    TOP_SELLERS_LIMIT_MAX,
    ErrorCode,
    LogActorType,
    OrderStatus,
    PaymentStatus,
)
from orders.exceptions import CheckoutError, OrdersError
from orders.serializers import (
    AdminPlaceSerializer,
    BrandSalesReportSerializer,
    CartAddSerializer,
    CartItemSerializer,
    CartQuantitySerializer,
    CheckoutSerializer,
    CustomerStatsReportSerializer,
    DeliveryFeeSerializer,
    OrderAdminDetailSerializer,
    OrderAdminRowSerializer,
    OrderDetailSerializer,
    OrderRowSerializer,
    OrdersSummarySerializer,
    PaymentCreateSerializer,
    PaymentRecordSerializer,
    ProductSalesReportSerializer,
    ProductStatsReportSerializer,
    ReasonSerializer,
    StaffNoteSerializer,
    TopSellersReportSerializer,
    TradingReportSerializer,
    TransitionSerializer,
    cart_payload,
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
    if exc.code == ErrorCode.CHECKOUT_EMAIL_UNVERIFIED:
        http = status.HTTP_403_FORBIDDEN
    return error_response(exc.code, exc.message, details=exc.details or None, http_status=http)


# ---------------------------------------------------------------------------
# Customer — cart
# ---------------------------------------------------------------------------


def _cart_data(customer: Any) -> dict[str, Any]:
    cart = selectors.get_cart_with_items(customer)
    return cart_payload(list(cart.items.all()) if cart else [])


class CartView(APIView):
    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        customer = _require_customer(request)
        return success_response(_cart_data(customer))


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
                customer=customer,
                variant=variant,
                quantity=serializer.validated_data["quantity"],
                mode=serializer.validated_data["mode"],
            )
        except OrdersError as exc:
            return _domain_error(exc)
        return success_response(CartItemSerializer(item).data, http_status=status.HTTP_201_CREATED)

    def delete(self, request: Request) -> Response:
        """Empty the cart; returns the (now empty) cart."""
        customer = _require_customer(request)
        services.clear_cart(customer=customer)
        return success_response(_cart_data(customer), message="Cart cleared.")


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
        billing = None
        if serializer.validated_data.get("billing_address"):
            billing = get_address(customer, serializer.validated_data["billing_address"])
            if billing is None:
                return error_response(
                    ErrorCode.CHECKOUT_ADDRESS_INVALID,
                    "Choose a valid billing address from your address book.",
                    details={"billing_address": ["Not in your address book."]},
                )
        try:
            order = services.checkout(
                customer=customer,
                address=address,
                billing_address=billing,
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
        window, errors = parse_date_window(request.query_params)
        order_status = request.query_params.get("status") or None
        if order_status is not None and order_status not in OrderStatus.values:
            errors["status"] = [f"Must be one of: {', '.join(OrderStatus.values)}."]
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(selectors.get_own_orders(customer, status=order_status, **window), request)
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


class MyOrderReorderView(APIView):
    """Put an earlier order's still-orderable lines back in the cart."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def post(self, request: Request, pk: str) -> Response:
        customer = _require_customer(request)
        order = selectors.get_own_order(customer, pk)
        if order is None:
            raise NotFound
        skipped = services.reorder(customer=customer, order=order)
        data = _cart_data(customer)
        data["skipped"] = skipped
        return success_response(data, message="Added to your cart.")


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


# ---------------------------------------------------------------------------
# Staff — sales reports
# ---------------------------------------------------------------------------


def _bounded_int(raw: str | None, *, default: int, maximum: int, errors: dict[str, list[str]], key: str) -> int:
    """A positive integer query param in ``1..maximum``; problems go into ``errors``."""
    if raw in (None, ""):
        return default
    try:
        value = int(raw)
    except ValueError:
        value = 0
    if not 1 <= value <= maximum:
        errors[key] = [f"Must be a whole number from 1 to {maximum}."]
        return default
    return value


def _report_days(request: Request, errors: dict[str, list[str]]) -> int:
    return _bounded_int(
        request.query_params.get("days"),
        default=REPORT_DAYS_DEFAULT,
        maximum=REPORT_DAYS_MAX,
        errors=errors,
        key="days",
    )


class TradingReportView(APIView):
    """GET /api/v1/orders/admin/reports/trading/?days= — daily series, today vs yesterday, by channel."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        errors: dict[str, list[str]] = {}
        days = _report_days(request, errors)
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        return success_response(TradingReportSerializer(selectors.trading_report(days=days)).data)


class TopSellersReportView(APIView):
    """GET /api/v1/orders/admin/reports/top-sellers/?days=&limit= — best-selling variants."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        errors: dict[str, list[str]] = {}
        days = _report_days(request, errors)
        limit = _bounded_int(
            request.query_params.get("limit"),
            default=TOP_SELLERS_LIMIT_DEFAULT,
            maximum=TOP_SELLERS_LIMIT_MAX,
            errors=errors,
            key="limit",
        )
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        return success_response(TopSellersReportSerializer(selectors.top_sellers_report(days=days, limit=limit)).data)


class OrdersSummaryReportView(APIView):
    """GET /api/v1/orders/admin/reports/summary/ — status and payment counts, money owed."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        return success_response(OrdersSummarySerializer(selectors.orders_summary()).data)


class ProductSalesReportView(APIView):
    """GET /api/v1/orders/admin/reports/products/?days=&product=<id>[,<id>…] — per-product sales."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        errors: dict[str, list[str]] = {}
        days = _report_days(request, errors)
        raw_ids = [chunk.strip() for value in request.query_params.getlist("product") for chunk in value.split(",")]
        product_ids: list[uuid.UUID] = []
        for raw in filter(None, raw_ids):
            try:
                if uuid.UUID(raw) not in product_ids:
                    product_ids.append(uuid.UUID(raw))
            except ValueError:
                errors["product"] = ["Must be product ids (UUIDs), repeated or comma-separated."]
                break
        if "product" not in errors and not 1 <= len(product_ids) <= REPORT_PRODUCT_IDS_MAX:
            errors["product"] = [f"Send between 1 and {REPORT_PRODUCT_IDS_MAX} product ids."]
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        report = selectors.product_sales_report(days=days, product_ids=product_ids)
        return success_response(ProductSalesReportSerializer(report).data)


class ProductStatsReportView(APIView):
    """GET /api/v1/orders/admin/reports/products/<id>/ — one product's 14/30-day figures."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        product = get_product_by_id(pk)
        if product is None:
            raise NotFound
        return success_response(
            ProductStatsReportSerializer(selectors.product_stats_report(product_id=product.id)).data
        )


class BrandSalesReportView(APIView):
    """GET /api/v1/orders/admin/reports/brands/?days= — sales per brand."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        errors: dict[str, list[str]] = {}
        days = _report_days(request, errors)
        if errors:
            return error_response("VALIDATION_ERROR", "Invalid input.", details=errors)
        return success_response(BrandSalesReportSerializer(selectors.brand_sales_report(days=days)).data)


class CustomerStatsReportView(APIView):
    """GET /api/v1/orders/admin/reports/customers/<id>/ — a customer's order count, spend, last order."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        customer = get_customer_by_id(pk)
        if customer is None:
            raise NotFound
        return success_response(CustomerStatsReportSerializer(selectors.customer_stats_report(customer=customer)).data)
