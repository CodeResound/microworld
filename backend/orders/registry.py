"""Core Policy Engine endpoint declarations for the orders app (§35).

Run ``python manage.py sync_policy_registry`` after editing, then
``python manage.py validate_policy_engine``.
"""

from typing import Any

_SHOPPING = {"category_key": "customer_shopping", "category_display_name": "Customer Shopping"}
_FULFILMENT = {"category_key": "order_fulfilment", "category_display_name": "Order Fulfilment"}
_REPORTING = {"category_key": "sales_reporting", "category_display_name": "Sales Reporting"}
_STOREFRONT = {"category_key": "storefront", "category_display_name": "Public Storefront"}
_REPORTS_REASON = (
    "Admin-portal requests 2.1-2.6 and 4.5 (ROADMAP.md §16): the Today board, product/brand lists and the "
    "customer record needed sales figures the API did not produce. Revenue follows the owner's rule "
    "(line totals of orders not cancelled/returned, by NPT placement day). Additive read."
)


def _entry(
    *,
    model_key: str,
    model_display_name: str,
    endpoint_key: str,
    action: str,
    operation_type: str,
    display_name: str,
    description: str,
    http_method: str,
    route_pattern: str,
    view: str,
    risk_level: str,
    category: dict[str, str],
    requires: str | None = None,
    version: str = "1.0.0",
    change_summary: str = "Initial registration (orders rebuild).",
    change_reason: str = (
        "First registration of the rebuilt orders app per concepts/orders.txt; "
        "no prior consumers, no compatibility impact (§22)."
    ),
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "app_key": "orders",
        "app_display_name": "Orders",
        "model_key": model_key,
        "model_display_name": model_display_name,
        "endpoint_key": endpoint_key,
        "permission_key": f"orders.{model_key}.{action}",
        "operation_type": operation_type,
        "display_name": display_name,
        "description": description,
        "http_method": http_method,
        "route_pattern": route_pattern,
        "view_import_path": f"orders.views.{view}",
        "risk_level": risk_level,
        "version": version,
        "is_internal": False,
        "change_summary": change_summary,
        "change_reason": change_reason,
        **category,
    }
    if requires:
        entry["dependencies"] = [
            {
                "target_permission_key": requires,
                "direction": "forward",
                "dependency_type": "requires",
                "enforcement_mode": "strict",
                "reason": f"Meaningful only for a caller who can already use {requires}.",
            }
        ]
    else:
        entry["is_dependency_root"] = True
        entry["dependencies"] = []
    return entry


POLICY_ENDPOINTS: list[dict[str, Any]] = [
    # ------------------------------------------------------------ customer cart
    _entry(
        model_key="cart",
        model_display_name="Cart",
        endpoint_key="cart-view",
        action="read",
        operation_type="read",
        display_name="My Cart",
        description="The calling customer's cart with live prices and availability.",
        http_method="GET",
        route_pattern="/api/v1/orders/cart/",
        view="CartView",
        risk_level="low",
        category=_SHOPPING,
    ),
    _entry(
        model_key="cart_item",
        model_display_name="Cart Item",
        endpoint_key="cart-item-add",
        action="create",
        operation_type="create",
        display_name="Add to Cart",
        description="Adds an orderable variant (or sets its quantity, 1–20).",
        http_method="POST",
        route_pattern="/api/v1/orders/cart/items/",
        view="CartItemsView",
        risk_level="low",
        category=_SHOPPING,
        requires="orders.cart.read",
    ),
    _entry(
        model_key="cart_item",
        model_display_name="Cart Item",
        endpoint_key="cart-item-update",
        action="update",
        operation_type="update",
        display_name="Update Cart Quantity",
        description="Sets an own cart line's quantity.",
        http_method="PATCH",
        route_pattern="/api/v1/orders/cart/items/<pk>/",
        view="CartItemDetailView",
        risk_level="low",
        category=_SHOPPING,
        requires="orders.cart.read",
    ),
    _entry(
        model_key="cart_item",
        model_display_name="Cart Item",
        endpoint_key="cart-item-remove",
        action="delete",
        operation_type="delete",
        display_name="Remove from Cart",
        description="Removes an own cart line.",
        http_method="DELETE",
        route_pattern="/api/v1/orders/cart/items/<pk>/",
        view="CartItemDetailView",
        risk_level="low",
        category=_SHOPPING,
        requires="orders.cart.read",
    ),
    _entry(
        model_key="order",
        model_display_name="Order",
        endpoint_key="checkout",
        action="checkout",
        operation_type="create",
        display_name="Checkout",
        description=(
            "Turns the cart into an order: snapshots prices/address, consumes stock "
            "(oversell aborts), clears the cart, logs order_placed activity."
        ),
        http_method="POST",
        route_pattern="/api/v1/orders/checkout/",
        view="CheckoutView",
        risk_level="high",
        category=_SHOPPING,
        requires="orders.cart.read",
        version="1.1.0",
        change_summary=(
            "Refuses a customer whose email is not verified: ORDERS_CHECKOUT_EMAIL_UNVERIFIED (403), "
            "checked before the cart is read."
        ),
        change_reason=(
            "Email and recovery track Phase 3 (ROADMAP.md §17; concepts/orders.txt, revision 2026-09-26): "
            "order mail must reach the customer, so checkout needs a verified email. Owner decision."
        ),
    ),
    # ------------------------------------------------------------ customer orders
    _entry(
        model_key="order",
        model_display_name="Order",
        endpoint_key="my-orders",
        action="list_own",
        operation_type="list",
        display_name="My Orders",
        description="The calling customer's orders, paginated, newest first.",
        http_method="GET",
        route_pattern="/api/v1/orders/mine/",
        view="MyOrdersView",
        risk_level="low",
        category=_SHOPPING,
    ),
    _entry(
        model_key="order",
        model_display_name="Order",
        endpoint_key="my-order-detail",
        action="read_own",
        operation_type="read",
        display_name="My Order Detail",
        description="One own order: items, tracking timeline, payment summary.",
        http_method="GET",
        route_pattern="/api/v1/orders/mine/<pk>/",
        view="MyOrderDetailView",
        risk_level="low",
        category=_SHOPPING,
        requires="orders.order.list_own",
    ),
    _entry(
        model_key="order",
        model_display_name="Order",
        endpoint_key="my-order-cancel",
        action="cancel",
        operation_type="custom",
        display_name="Cancel My Order",
        description="Customer cancel while pending/confirmed; restores stock; logged.",
        http_method="POST",
        route_pattern="/api/v1/orders/mine/<pk>/cancel/",
        view="MyOrderCancelView",
        risk_level="medium",
        category=_SHOPPING,
        requires="orders.order.read_own",
    ),
    _entry(
        model_key="order",
        model_display_name="Order",
        endpoint_key="my-order-return",
        action="request_return",
        operation_type="custom",
        display_name="Request Return",
        description="Customer return request while delivered; logged.",
        http_method="POST",
        route_pattern="/api/v1/orders/mine/<pk>/return/",
        view="MyOrderReturnView",
        risk_level="medium",
        category=_SHOPPING,
        requires="orders.order.read_own",
    ),
    # ------------------------------------------------------------ staff fulfilment
    _entry(
        model_key="order",
        model_display_name="Order",
        endpoint_key="admin-list",
        action="list",
        operation_type="list",
        display_name="Order Queue (Admin)",
        description="Paginated queue: ?status= tabs, ?payment_status=, search (?q=).",
        http_method="GET",
        route_pattern="/api/v1/orders/admin/",
        view="OrderAdminListView",
        risk_level="medium",
        category=_FULFILMENT,
    ),
    _entry(
        model_key="order",
        model_display_name="Order",
        endpoint_key="admin-place",
        action="place",
        operation_type="create",
        display_name="Place Order for Customer",
        description="Staff-placed phone/walk-in order with an inline shipping address; audited.",
        http_method="POST",
        route_pattern="/api/v1/orders/admin/",
        view="OrderAdminListView",
        risk_level="high",
        category=_FULFILMENT,
        requires="orders.order.list",
    ),
    _entry(
        model_key="order",
        model_display_name="Order",
        endpoint_key="admin-detail",
        action="read",
        operation_type="read",
        display_name="Order Detail (Admin)",
        description="Full order: items, timeline, payments, staff internals.",
        http_method="GET",
        route_pattern="/api/v1/orders/admin/<pk>/",
        view="OrderAdminDetailView",
        risk_level="medium",
        category=_FULFILMENT,
        requires="orders.order.list",
    ),
    _entry(
        model_key="order",
        model_display_name="Order",
        endpoint_key="admin-by-number",
        action="read_by_number",
        operation_type="read",
        display_name="Order Detail by Number (Admin)",
        description="The admin order detail addressed by its order number (e.g. MW-2026-000042), case-insensitive.",
        http_method="GET",
        route_pattern="/api/v1/orders/admin/by-number/<order_number>/",
        view="OrderAdminByNumberView",
        risk_level="medium",
        category=_FULFILMENT,
        requires="orders.order.list",
        change_summary="Initial registration of the order-number lookup.",
        change_reason=(
            "Admin-portal request 4.1 (ROADMAP.md §16): every link in the portal carries the order number, "
            "and opening one cost a search plus an exact match. Additive."
        ),
    ),
    _entry(
        model_key="order",
        model_display_name="Order",
        endpoint_key="admin-staff-note",
        action="set_staff_note",
        operation_type="update",
        display_name="Set Staff Note",
        description="Overwrites the order's internal staff note at any status; audited with old and new text.",
        http_method="PATCH",
        route_pattern="/api/v1/orders/admin/<pk>/staff-note/",
        view="OrderStaffNoteView",
        risk_level="low",
        category=_FULFILMENT,
        requires="orders.order.read",
        change_summary="Initial registration of the staff-note write.",
        change_reason=(
            "Admin-portal request 4.3 (ROADMAP.md §16): only Django admin could write staff_note. A separate "
            "endpoint keeps it out of orders.order.set_fee. Additive."
        ),
    ),
    _entry(
        model_key="order",
        model_display_name="Order",
        endpoint_key="admin-fee",
        action="set_fee",
        operation_type="update",
        display_name="Set Delivery Fee",
        description="Sets the delivery fee while pending/confirmed; recomputes the total; logged + audited.",
        http_method="PATCH",
        route_pattern="/api/v1/orders/admin/<pk>/",
        view="OrderAdminDetailView",
        risk_level="medium",
        category=_FULFILMENT,
        requires="orders.order.read",
    ),
    _entry(
        model_key="order",
        model_display_name="Order",
        endpoint_key="admin-transition",
        action="transition",
        operation_type="custom",
        display_name="Transition Order",
        description=(
            "Drives the status machine (whitelist-enforced): confirm/process/ship/deliver/"
            "cancel/return; cancelled and returned restore stock; logged + audited."
        ),
        http_method="POST",
        route_pattern="/api/v1/orders/admin/<pk>/transition/",
        view="OrderTransitionView",
        risk_level="high",
        category=_FULFILMENT,
        requires="orders.order.read",
    ),
    _entry(
        model_key="payment_record",
        model_display_name="Payment Record",
        endpoint_key="admin-payment-record",
        action="create",
        operation_type="create",
        display_name="Record Payment Fact",
        description="Appends a staff-entered payment fact (negative = refund); payment_status re-derives; audited.",
        http_method="POST",
        route_pattern="/api/v1/orders/admin/<pk>/payments/",
        view="OrderPaymentsView",
        risk_level="high",
        category=_FULFILMENT,
        requires="orders.order.read",
    ),
    _entry(
        model_key="cart",
        model_display_name="Cart",
        endpoint_key="cart-clear",
        action="clear",
        operation_type="delete",
        display_name="Clear My Cart",
        description="Removes every line of the calling customer's cart; returns the empty cart.",
        http_method="DELETE",
        route_pattern="/api/v1/orders/cart/items/",
        view="CartItemsView",
        risk_level="low",
        category=_SHOPPING,
        requires="orders.cart.read",
        change_summary="Initial registration of clear-cart.",
        change_reason=(
            "Storefront requests Phase 4 (ROADMAP.md §18, request 4.6): only per-line delete existed. "
            "Additive; no compatibility impact (§22)."
        ),
    ),
    _entry(
        model_key="order",
        model_display_name="Order",
        endpoint_key="my-order-reorder",
        action="reorder",
        operation_type="custom",
        display_name="Reorder",
        description=(
            "Adds an own order's still-orderable lines to the cart (quantities added, capped at 20); "
            "reports the lines left out."
        ),
        http_method="POST",
        route_pattern="/api/v1/orders/mine/<pk>/reorder/",
        view="MyOrderReorderView",
        risk_level="low",
        category=_SHOPPING,
        requires="orders.order.read_own",
        change_summary="Initial registration of reorder.",
        change_reason=(
            "Storefront requests Phase 4 (ROADMAP.md §18, request 5.7): rebuilding a cart needed a product lookup per line. "
            "Additive; no compatibility impact (§22)."
        ),
    ),
]


def _report(
    action: str, display_name: str, description: str, route: str, view: str, risk: str = "low"
) -> dict[str, Any]:
    return _entry(
        model_key="report",
        model_display_name="Sales Report",
        endpoint_key=f"report-{action.replace('_', '-')}",
        action=action,
        operation_type="read",
        display_name=display_name,
        description=description,
        http_method="GET",
        route_pattern=f"/api/v1/orders/admin/reports/{route}",
        view=view,
        risk_level=risk,
        category=_REPORTING,
        requires="orders.order.list",
        change_summary=f"Initial registration of the {display_name.lower()}.",
        change_reason=_REPORTS_REASON,
    )


POLICY_ENDPOINTS += [
    _report(
        "trading",
        "Trading Report",
        "Per-day revenue/orders/units for the last N NPT days, today vs yesterday (with stock at risk and "
        "product views), and orders by channel.",
        "trading/",
        "TradingReportView",
    ),
    _report(
        "top_sellers",
        "Top Sellers Report",
        "Best-selling variants in the window by units, then revenue.",
        "top-sellers/",
        "TopSellersReportView",
    ),
    _report(
        "summary",
        "Orders Summary",
        "Order counts per status and per payment status, and the money owed on open unpaid/partial orders.",
        "summary/",
        "OrdersSummaryReportView",
    ),
    _report(
        "product_sales",
        "Product Sales Report",
        "Units and revenue in the window for up to 100 requested products.",
        "products/",
        "ProductSalesReportView",
    ),
    _report(
        "product_stats",
        "Product Sales Stats",
        "One product's units and revenue over 14 and 30 days, and when it last sold.",
        "products/<pk>/",
        "ProductStatsReportView",
    ),
    _report(
        "brand_sales",
        "Brand Sales Report",
        "Units and revenue per brand in the window.",
        "brands/",
        "BrandSalesReportView",
    ),
    _report(
        "customer_stats",
        "Customer Spend Stats",
        "One customer's order count, total spent and last order.",
        "customers/<pk>/",
        "CustomerStatsReportView",
        risk="medium",
    ),
]


# --- Order lifecycle email and the Phase 4 gaps (ROADMAP.md §17) -------------
_P4_REASON = (
    "Email and recovery track Phase 4 (ROADMAP.md §17; concepts/orders.txt and "
    "concepts/notifications.txt, revision 2026-09-26): the customer is emailed at each step of their "
    "order and each payment or refund; 'my orders' gains date filters; checkout may capture a billing "
    "address. Additive; no response field removed."
)
_P4_REVISIONS: dict[str, tuple[str, str]] = {
    "orders.order.checkout": (
        "1.2.0",
        "Accepts an optional billing_address (an address-book id); emails the customer an order "
        "confirmation. Still refuses an unverified email (1.1.0).",
    ),
    "orders.order.place": (
        "1.1.0",
        "Emails the customer an order confirmation (not for a walk-in sale with no customer).",
    ),
    "orders.order.list_own": ("1.1.0", "Adds ?date_from=, ?date_to= and ?fiscal_year= on placement time."),
    "orders.order.cancel": ("1.1.0", "Emails the customer that the order was cancelled."),
    "orders.order.request_return": ("1.1.0", "Emails the customer that the return request was received."),
    "orders.order.transition": (
        "1.1.0",
        "Emails the customer on confirmed, shipped, delivered, cancelled, returned (return approved) "
        "and return_requested → delivered (return declined).",
    ),
    "orders.payment_record.create": (
        "1.1.0",
        "Emails the customer a receipt, or a refund notice for a negative amount.",
    ),
}
for _decl in POLICY_ENDPOINTS:
    if _decl["permission_key"] in _P4_REVISIONS:
        _version, _summary = _P4_REVISIONS[_decl["permission_key"]]
        _decl.update(version=_version, change_summary=_summary, change_reason=_P4_REASON)

# Phase 6 of the email and recovery track (ROADMAP.md §17): the trading report's
# two figures that had no history now read inventory's daily tables.
_P6_REASON = (
    "Email and recovery track Phase 6 (ROADMAP.md §17; closes the ROADMAP.md §16.3 deferrals): "
    "yesterday's stock at risk had no history and product views counted signed-in shoppers only. "
    "Same fields and types; yesterday.stock_at_risk is now a number whenever a snapshot exists."
)
for _decl in POLICY_ENDPOINTS:
    if _decl["permission_key"] == "orders.report.trading":
        _decl.update(
            version="1.1.0",
            change_summary=(
                "yesterday.stock_at_risk reads inventory's daily closing snapshot (null only when none "
                "was taken); product_views counts every product-page open, signed in or not."
            ),
            change_reason=_P6_REASON,
        )

# Storefront requests Phase 1 (ROADMAP.md §18): contract fixes the storefront reported.
_SF1_REASON = 'Storefront requests Phase 1 (ROADMAP.md §18): the empty cart total was "0" instead of a two-place decimal, and the customer timeline exposed staff usernames. actor_label changes value for staff steps only (documented under CHANGELOG Changed; nothing is released yet).'
_SF1_REVISIONS: dict[str, tuple[str, str]] = {
    "orders.cart.read": (
        "1.1.0",
        'An empty cart\'s total is "0.00", like every other money field.',
    ),
    "orders.order.read_own": (
        "1.1.0",
        'A staff step\'s actor_label in the timeline reads "Store" instead of the staff username; customer and system steps are unchanged. The staff order detail still shows the username.',
    ),
}
for _decl in POLICY_ENDPOINTS:
    if _decl["permission_key"] in _SF1_REVISIONS:
        _version, _summary = _SF1_REVISIONS[_decl["permission_key"]]
        _decl.update(version=_version, change_summary=_summary, change_reason=_SF1_REASON)

# Storefront requests Phase 4 (ROADMAP.md §18): cart and my orders.
_SF4_REASON = (
    "Storefront requests Phase 4 (ROADMAP.md §18, requests 4.3–4.7, 5.3, 5.4, 5.5): cart lines had no picture, "
    "one availability flag for three causes and no orderable total; add-to-cart could only set; order lines could "
    "not link to their product; a delivery-fee change sent no email. Additive (§22)."
)
_SF4_REVISIONS: dict[str, tuple[str, str]] = {
    "orders.cart.read": (
        "1.2.0",
        "Lines gain category_slug, primary_image, unavailable_reason (inactive | unpublished | insufficient_stock) and "
        "available_quantity (only on a line asking for more than is in stock); the cart gains orderable_total.",
    ),
    "orders.cart_item.create": (
        "1.1.0",
        "Optional mode: set (default) or increment; the line gains the new cart-line fields.",
    ),
    "orders.cart_item.update": ("1.1.0", "The line gains the new cart-line fields."),
    "orders.order.list_own": ("1.2.0", "?status=<order status> narrows the list."),
    "orders.order.read_own": ("1.2.0", "Items in the returned order gain product_slug and primary_image (read live)."),
    "orders.order.read": ("1.1.0", "Items in the returned order gain product_slug and primary_image (read live)."),
    "orders.order.read_by_number": (
        "1.1.0",
        "Items in the returned order gain product_slug and primary_image (read live).",
    ),
    "orders.order.checkout": ("1.3.0", "Items in the returned order gain product_slug and primary_image (read live)."),
    "orders.order.cancel": ("1.2.0", "Items in the returned order gain product_slug and primary_image (read live)."),
    "orders.order.request_return": (
        "1.2.0",
        "Items in the returned order gain product_slug and primary_image (read live).",
    ),
    "orders.order.place": ("1.2.0", "Items in the returned order gain product_slug and primary_image (read live)."),
    "orders.order.set_staff_note": (
        "1.1.0",
        "Items in the returned order gain product_slug and primary_image (read live).",
    ),
    "orders.order.transition": (
        "1.2.0",
        "Items in the returned order gain product_slug and primary_image (read live).",
    ),
    "orders.order.set_fee": (
        "1.1.0",
        "A change of amount emails the customer the new total. Items in the returned order gain product_slug and primary_image (read live).",
    ),
}
for _decl in POLICY_ENDPOINTS:
    if _decl["permission_key"] in _SF4_REVISIONS:
        _version, _summary = _SF4_REVISIONS[_decl["permission_key"]]
        _decl.update(version=_version, change_summary=_summary, change_reason=_SF4_REASON)

# Remaining 2026-09-27 audit fixes.
_AUDIT_REST_REASON = "Remaining 2026-09-27 audit fixes (owner-approved, incl. owner decisions: 7-day return window, required expected_total, refund cap, revert-link lifetime). Globally, recorded once here: malformed bodies answer MALFORMED_REQUEST, unsupported media UNSUPPORTED_MEDIA_TYPE, unacceptable Accept NOT_ACCEPTABLE (were the undocumented code ERROR); ?fiscal_year= must name consecutive years. Pre-release, taken in place on /api/v1/."
_AUDIT_REST_REVISIONS: dict[str, tuple[str, str]] = {
    "orders.order.checkout": (
        "2.0.0",
        "expected_total is required; only the ordered cart lines are removed; the storefront orderability rule applies; an account blocked or deleted mid-request answers ORDERS_PLACE_CUSTOMER_INACTIVE.",
    ),
    "orders.order.request_return": ("1.3.0", "Only within 7 days of delivery (ORDERS_RETURN_WINDOW_CLOSED)."),
    "orders.payment_record.create": (
        "1.2.0",
        "An unlinked refund cannot exceed the net paid; a cancelled or returned order takes no positive payment (ORDERS_PAYMENT_AMOUNT_INVALID).",
    ),
    "orders.order.place": (
        "1.3.0",
        "A blocked or deleted customer answers ORDERS_PLACE_CUSTOMER_INACTIVE; the storefront orderability rule applies.",
    ),
    "orders.cart_item.create": (
        "1.2.0",
        "The storefront orderability rule applies; ORDERS_CART_ITEM_UNAVAILABLE carries details.sku.",
    ),
    "orders.cart_item.update": ("1.1.1", "A line removed by a concurrent checkout answers NOT_FOUND (was a 500)."),
    "orders.cart.read": (
        "1.2.1",
        "unavailable_reason 'unpublished' also covers an inactive brand, category or department.",
    ),
    "orders.order.reorder": ("1.0.1", "The storefront orderability rule applies; runs under the cart lock."),
    "orders.order.list": (
        "1.0.1",
        "Query parameters validated by a serializer (message text only); payment_status indexed.",
    ),
    "orders.order.list_own": (
        "1.2.1",
        "Query parameters validated by a serializer (message text only); fiscal_year must name consecutive years.",
    ),
    "orders.report.trading": ("1.1.1", "Query parameters validated by a serializer (message text only)."),
    "orders.report.top_sellers": ("1.0.1", "Query parameters validated by a serializer (message text only)."),
    "orders.report.product_sales": ("1.0.1", "Query parameters validated by a serializer (message text only)."),
    "orders.report.brand_sales": ("1.0.1", "Query parameters validated by a serializer (message text only)."),
    "orders.report.summary": ("1.0.1", "Owed total computed set-based; same figures."),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _AUDIT_REST_REVISIONS:
        _version, _summary = _AUDIT_REST_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_AUDIT_REST_REASON)


# Storefront requests, round 2, Phase 2 (ROADMAP.md §19): ORD-5 and INV-7.
POLICY_ENDPOINTS += [
    _entry(
        model_key="order",
        model_display_name="Order",
        endpoint_key="my-order-by-number",
        action="read_own_by_number",
        operation_type="read",
        display_name="My Order by Number",
        description=(
            "One own order addressed by its order number (e.g. MW-2026-000042), case-insensitive; "
            "another customer's number is NOT_FOUND."
        ),
        http_method="GET",
        route_pattern="/api/v1/orders/mine/by-number/<order_number>/",
        view="MyOrderByNumberView",
        risk_level="low",
        category=_SHOPPING,
        requires="orders.order.list_own",
        change_summary="Initial registration of the customer order-number lookup.",
        change_reason=(
            "Storefront request ORD-5 (ROADMAP.md §19): order emails and the confirmation page carry the "
            "order number, and opening one cost a list search. Ownership-scoped like mine/<id>/. Additive."
        ),
    ),
    _entry(
        model_key="bestseller",
        model_display_name="Bestseller",
        endpoint_key="public-bestsellers",
        action="list",
        operation_type="list",
        display_name="Storefront Bestsellers",
        description=(
            "PUBLIC. The storefront products that sold the most units in the last N Nepal-time days, as "
            "inventory ProductCards, best first. No sales figure is returned."
        ),
        http_method="GET",
        route_pattern="/api/v1/orders/public/bestsellers/",
        view="BestsellersPublicView",
        risk_level="low",
        category=_STOREFRONT,
        change_summary="Initial registration of the public bestsellers strip.",
        change_reason=(
            "Storefront request INV-7 (ROADMAP.md §19): the home page needs a units-sold ranking, which "
            "ordering=popular (page views, owner decision §18.1) does not give. Ranks by the §16.1 sales rule, "
            "storefront-visible products only, cards only. Additive; the first public endpoint in orders."
        ),
    ),
]

# Promotions Phase 2 (ROADMAP.md §20, PRO-2): coupons on the cart.
_PROMO2_REASON = (
    "Promotions Phase 2 (ROADMAP.md §20, PRO-2; owner decisions 2026-12-08: a coupon skips deal-priced lines, "
    "reports count revenue net of coupons): a shopper applies a coupon code to the cart; checkout charges it, "
    "spreads the discount over the eligible lines and records the use with the promotions module; cancelling gives "
    "the use back. Additive in shape (§22): every new field defaults to no coupon."
)
POLICY_ENDPOINTS += [
    _entry(
        model_key="cart",
        model_display_name="Cart",
        endpoint_key="cart-coupon-apply",
        action="apply_coupon",
        operation_type="custom",
        display_name="Apply Coupon to My Cart",
        description=(
            "Puts a coupon code on the calling customer's cart when it applies now; refused with the reason's own "
            "PROMOTIONS_COUPON_* code otherwise. Returns the cart with the discount and payable_total."
        ),
        http_method="POST",
        route_pattern="/api/v1/orders/cart/coupon/",
        view="CartCouponView",
        risk_level="medium",
        category=_SHOPPING,
        requires="orders.cart.read",
        change_summary="Initial registration of apply-coupon.",
        change_reason=_PROMO2_REASON,
    ),
    _entry(
        model_key="cart",
        model_display_name="Cart",
        endpoint_key="cart-coupon-remove",
        action="remove_coupon",
        operation_type="custom",
        display_name="Remove Coupon from My Cart",
        description="Takes the coupon code off the calling customer's cart; returns the cart.",
        http_method="DELETE",
        route_pattern="/api/v1/orders/cart/coupon/",
        view="CartCouponView",
        risk_level="low",
        category=_SHOPPING,
        requires="orders.cart.read",
        change_summary="Initial registration of remove-coupon.",
        change_reason=_PROMO2_REASON,
    ),
]

# Promotions Phase 1 (ROADMAP.md §20, PRO-1): deal prices are charged.
_PROMO1_REASON = (
    "Promotions Phase 1 (ROADMAP.md §20, PRO-1; owner decision 2026-12-08): while a campaign is live, the cart, "
    "checkout and staff-placed orders charge its deal price, and order lines snapshot the regular price and the "
    "campaign. Additive in shape (§22); unit_price on a cart line now means the price charged, which equals the "
    "regular price whenever no deal is live."
)
_CART_LINE = (
    "Each line's unit_price and line_total are at the price charged now (the live deal price where one applies); "
    "new regular_price and deal (the Deal shape, or null)."
)
_ORDER_LINE = "Each order line gains regular_unit_price, campaign_name and campaign_code (the deal snapshot)."
_PROMO1_REVISIONS: dict[str, tuple[str, str]] = {
    "orders.cart.read": ("1.3.0", _CART_LINE + " total and orderable_total are at those prices."),
    "orders.cart_item.create": ("1.3.0", _CART_LINE),
    "orders.cart_item.update": ("1.2.0", _CART_LINE),
    "orders.order.checkout": (
        "2.1.0",
        "Charges live deal prices; expected_total is the cart's orderable_total at those prices. " + _ORDER_LINE,
    ),
    "orders.order.place": ("1.4.0", "Charges live deal prices. " + _ORDER_LINE),
    "orders.order.read_own": ("1.3.0", _ORDER_LINE),
    "orders.order.read_own_by_number": ("1.1.0", _ORDER_LINE),
    "orders.order.cancel": ("1.3.0", _ORDER_LINE),
    "orders.order.request_return": ("1.4.0", _ORDER_LINE),
    "orders.order.read": ("1.2.0", _ORDER_LINE),
    "orders.order.read_by_number": ("1.2.0", _ORDER_LINE),
    "orders.order.set_fee": ("1.2.0", _ORDER_LINE),
    "orders.order.set_staff_note": ("1.2.0", _ORDER_LINE),
    "orders.order.transition": ("1.3.0", _ORDER_LINE),
    "orders.bestseller.list": ("1.1.0", "Each ProductCard carries deal (inventory, additive)."),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _PROMO1_REVISIONS:
        _version, _summary = _PROMO1_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_PROMO1_REASON)

# Promotions Phase 2 revisions (after Phase 1's, so these are the live versions).
_CART_COUPON = (
    "The cart gains coupon (code, is_applicable, reason, message, amount_needed, or null), discount and payable_total."
)
_ORDER_COUPON = "Order detail gains coupon_code and discount_amount; each line gains discount_amount (its share)."
_NET = "Revenue is net of coupons: each line's line_total less its share of the coupon discount."
_PROMO2_REVISIONS: dict[str, tuple[str, str]] = {
    "orders.cart.read": ("1.4.0", _CART_COUPON),
    "orders.cart.clear": ("1.1.0", _CART_COUPON),
    "orders.order.reorder": ("1.1.0", _CART_COUPON),
    "orders.order.checkout": (
        "2.2.0",
        "Charges the cart's coupon when it applies (evaluated with the coupon locked) and records its use; "
        "expected_total is the cart's payable_total. " + _ORDER_COUPON,
    ),
    "orders.order.place": ("1.5.0", "Staff orders take no coupon. " + _ORDER_COUPON),
    "orders.order.read_own": ("1.4.0", _ORDER_COUPON),
    "orders.order.read_own_by_number": ("1.2.0", _ORDER_COUPON),
    "orders.order.cancel": ("1.4.0", "Cancelling gives a coupon use back (a reversing redemption). " + _ORDER_COUPON),
    "orders.order.request_return": ("1.5.0", _ORDER_COUPON),
    "orders.order.read": ("1.3.0", _ORDER_COUPON),
    "orders.order.read_by_number": ("1.3.0", _ORDER_COUPON),
    "orders.order.set_fee": ("1.3.0", "grand_total = subtotal - discount_amount + delivery_fee. " + _ORDER_COUPON),
    "orders.order.set_staff_note": ("1.3.0", _ORDER_COUPON),
    "orders.order.transition": (
        "1.4.0",
        "Moving to cancelled gives a coupon use back (a reversing redemption); a return keeps it. " + _ORDER_COUPON,
    ),
    "orders.report.trading": ("1.2.0", _NET + " Series points and day figures gain discount."),
    "orders.report.top_sellers": ("1.1.0", _NET),
    "orders.report.product_sales": ("1.1.0", _NET),
    "orders.report.product_stats": ("1.1.0", _NET),
    "orders.report.brand_sales": ("1.1.0", _NET),
    "orders.report.customer_stats": ("1.1.0", _NET + " total_spent is net of coupons."),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _PROMO2_REVISIONS:
        _version, _summary = _PROMO2_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_PROMO2_REASON)

# WhatsApp MVP, Phase 1 (ROADMAP.md §21): the return window shrinks.
_WA1_REASON = "Owner decision 2026-12-08 (ROADMAP.md §21.1): a shopper may request a return only within 3 days of delivery (was 7). No shape change."
_WA1_REVISIONS: dict[str, tuple[str, str]] = {
    "orders.order.request_return": ("1.6.0", "Only within 3 days of delivery (ORDERS_RETURN_WINDOW_CLOSED); was 7."),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _WA1_REVISIONS:
        _version, _summary = _WA1_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_WA1_REASON)

# WhatsApp MVP follow-ups (ROADMAP.md §3.13 items 3 and 4, owner decisions 2026-12-09).
_WA9_REASON = (
    "Owner decisions 2026-12-09 (ROADMAP.md §3.13). set_fee: a fee change is not a status transition, so it "
    "leaves the customer timeline (shipped in v0.4.0; this revision records it). transition: to_status is a "
    "choice list like every other status parameter."
)
_WA9_REVISIONS: dict[str, tuple[str, str]] = {
    "orders.order.set_fee": (
        "1.4.0",
        "Writes no timeline row (was a row whose from_status equalled to_status); the order_fee_set audit event "
        "carries the old and new fee and the note. No shape change.",
    ),
    "orders.order.transition": (
        "2.0.0",
        "to_status is a ChoiceField: an unknown status answers 400 VALIDATION_ERROR with details.to_status "
        "(was ORDERS_ORDER_TRANSITION_INVALID). A real status that is not an edge from the current one is still "
        "ORDERS_ORDER_TRANSITION_INVALID. Breaking: a changed error code (CLAUDE.md §29).",
    ),
}
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] in _WA9_REVISIONS:
        _version, _summary = _WA9_REVISIONS[_rev_entry["permission_key"]]
        _rev_entry.update(version=_version, change_summary=_summary, change_reason=_WA9_REASON)

# Owner decision 2026-12-12 (ROADMAP.md §3.13 item 4): no breaking change before v1.0.0. The 2.0.0
# revision never reached a release; this one restores the v0.4.0 contract (registry records are append-only).
_WA10_REASON = (
    "Owner decision 2026-12-12 (ROADMAP.md §3.13 item 4): the release must carry no breaking change, so "
    "the unreleased 2.0.0 error-code change is withdrawn before v1.0.0."
)
for _rev_entry in POLICY_ENDPOINTS:
    if _rev_entry["permission_key"] == "orders.order.transition":
        _rev_entry.update(
            version="2.1.0",
            change_summary=(
                "to_status is a CharField again: an unknown status answers 400 ORDERS_ORDER_TRANSITION_INVALID "
                "(the status machine's whitelist), as in v0.4.0; a missing or blank one is VALIDATION_ERROR. "
                "Withdraws the unreleased 2.0.0 change, so the released contract is unchanged."
            ),
            change_reason=_WA10_REASON,
        )
