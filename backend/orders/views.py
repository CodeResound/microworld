"""Thin views for the orders app (§6).

Two surfaces: customer cart/checkout/tracking (CustomerJWTAuthentication,
ownership-scoped — another customer's order is indistinguishable from absent)
and staff fulfilment (interim §9 `is_staff` gate). Business logic lives in
``services.py``; queries in ``selectors.py``.
"""

from __future__ import annotations

from typing import Any

from core.pagination import StandardPagination
from core.responses import PublicCacheMixin, error_response, success_response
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
from orders.constants import THROTTLE_SCOPE_CHECKOUT, ErrorCode, LogActorType, OrderStatus
from orders.exceptions import CartItemGoneError, OrdersError
from orders.serializers import (
    AdminOrderQuerySerializer,
    AdminPlaceSerializer,
    BestsellersQuerySerializer,
    BrandSalesReportSerializer,
    CartAddSerializer,
    CartItemSerializer,
    CartQuantitySerializer,
    CheckoutSerializer,
    CouponApplySerializer,
    CustomerStatsReportSerializer,
    DeliveryFeeSerializer,
    MyOrdersQuerySerializer,
    OrderAdminDetailSerializer,
    OrderAdminRowSerializer,
    OrderDetailSerializer,
    OrderRowSerializer,
    OrdersSummarySerializer,
    PaymentCreateSerializer,
    PaymentRecordSerializer,
    ProductSalesQuerySerializer,
    ProductSalesReportSerializer,
    ProductStatsReportSerializer,
    ReasonSerializer,
    ReportDaysQuerySerializer,
    StaffNoteSerializer,
    TopSellersQuerySerializer,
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
    if cart is None:
        return cart_payload([])
    return cart_payload(list(cart.items.all()), coupon_code=cart.coupon_code, customer_id=customer.id)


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
        # Re-read through the selector: the line's availability needs its annotation.
        item = selectors.get_cart_item(customer, item.id)
        return success_response(CartItemSerializer(item).data, http_status=status.HTTP_201_CREATED)

    def delete(self, request: Request) -> Response:
        """Empty the cart; returns the (now empty) cart."""
        customer = _require_customer(request)
        services.clear_cart(customer=customer)
        return success_response(_cart_data(customer), message="Cart cleared.")


class CartCouponView(APIView):
    """Apply a coupon code to the cart, or take it off; both answer with the cart."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        customer = _require_customer(request)
        serializer = CouponApplySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.apply_coupon(customer=customer, code=serializer.validated_data["code"])
        except OrdersError as exc:
            return _domain_error(exc)
        return success_response(_cart_data(customer), message="Code applied.")

    def delete(self, request: Request) -> Response:
        customer = _require_customer(request)
        services.remove_coupon(customer=customer)
        return success_response(_cart_data(customer), message="Code removed.")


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
        except CartItemGoneError as exc:
            # Checkout in another tab ordered and removed the line meanwhile.
            raise NotFound from exc
        except OrdersError as exc:
            return _domain_error(exc)
        return success_response(CartItemSerializer(selectors.get_cart_item(customer, item.id)).data)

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
                expected_total=serializer.validated_data["expected_total"],
            )
        except OrdersError as exc:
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
        query = MyOrdersQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(selectors.get_own_orders(customer, **query.validated_data), request)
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


class MyOrderByNumberView(APIView):
    """GET /api/v1/orders/mine/by-number/<order_number>/ — one own order, addressed by its number."""

    authentication_classes = [CustomerJWTAuthentication]
    permission_classes = [AllowAny]

    def get(self, request: Request, order_number: str) -> Response:
        customer = _require_customer(request)
        order = selectors.get_own_order_by_number(customer, order_number)
        if order is None:
            raise NotFound
        return success_response(OrderDetailSerializer(order).data)


class BestsellersPublicView(PublicCacheMixin, APIView):
    """GET /api/v1/orders/public/bestsellers/?days=&limit= — the storefront's bestseller cards."""

    authentication_classes: list = []  # public: a sent token is ignored, never refused
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "storefront_read"

    def get(self, request: Request) -> Response:
        query = BestsellersQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        return success_response(services.public_bestseller_cards(**query.validated_data))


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
        query = AdminOrderQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        params = dict(query.validated_data)
        rows = selectors.list_orders_admin(
            query=params.pop("q"),
            variant_id=params.pop("variant"),
            product_id=params.pop("product"),
            **params,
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


class TradingReportView(APIView):
    """GET /api/v1/orders/admin/reports/trading/?days= — daily series, today vs yesterday, by channel."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        query = ReportDaysQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        return success_response(TradingReportSerializer(selectors.trading_report(**query.validated_data)).data)


class TopSellersReportView(APIView):
    """GET /api/v1/orders/admin/reports/top-sellers/?days=&limit= — best-selling variants."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        _require_staff(request)
        query = TopSellersQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        return success_response(TopSellersReportSerializer(selectors.top_sellers_report(**query.validated_data)).data)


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
        query = ProductSalesQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        report = selectors.product_sales_report(**query.validated_data)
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
        query = ReportDaysQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        return success_response(BrandSalesReportSerializer(selectors.brand_sales_report(**query.validated_data)).data)


class CustomerStatsReportView(APIView):
    """GET /api/v1/orders/admin/reports/customers/<id>/ — a customer's order count, spend, last order."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, pk: str) -> Response:
        _require_staff(request)
        customer = get_customer_by_id(pk)
        if customer is None:
            raise NotFound
        return success_response(CustomerStatsReportSerializer(selectors.customer_stats_report(customer=customer)).data)
