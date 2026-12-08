"""URL routes for the orders app (mounted at /api/v1/orders/)."""

from django.urls import path

from orders import views

app_name = "orders"

urlpatterns = [
    # Customer — cart & checkout
    path("cart/", views.CartView.as_view(), name="cart"),
    path("cart/items/", views.CartItemsView.as_view(), name="cart-items"),
    path("cart/coupon/", views.CartCouponView.as_view(), name="cart-coupon"),
    path("cart/items/<uuid:pk>/", views.CartItemDetailView.as_view(), name="cart-item-detail"),
    path("checkout/", views.CheckoutView.as_view(), name="checkout"),
    # Customer — my orders
    path("mine/", views.MyOrdersView.as_view(), name="my-orders"),
    path("mine/<uuid:pk>/", views.MyOrderDetailView.as_view(), name="my-order-detail"),
    path("mine/by-number/<str:order_number>/", views.MyOrderByNumberView.as_view(), name="my-order-by-number"),
    path("mine/<uuid:pk>/cancel/", views.MyOrderCancelView.as_view(), name="my-order-cancel"),
    path("mine/<uuid:pk>/reorder/", views.MyOrderReorderView.as_view(), name="my-order-reorder"),
    path("mine/<uuid:pk>/return/", views.MyOrderReturnView.as_view(), name="my-order-return"),
    # Public — storefront
    path("public/bestsellers/", views.BestsellersPublicView.as_view(), name="public-bestsellers"),
    # Staff — fulfilment
    path("admin/", views.OrderAdminListView.as_view(), name="admin-list"),
    path(
        "admin/by-number/<str:order_number>/",
        views.OrderAdminByNumberView.as_view(),
        name="admin-by-number",
    ),
    path("admin/<uuid:pk>/", views.OrderAdminDetailView.as_view(), name="admin-detail"),
    path("admin/<uuid:pk>/staff-note/", views.OrderStaffNoteView.as_view(), name="admin-staff-note"),
    path("admin/<uuid:pk>/transition/", views.OrderTransitionView.as_view(), name="admin-transition"),
    path("admin/<uuid:pk>/payments/", views.OrderPaymentsView.as_view(), name="admin-payments"),
    # Staff — sales reports
    path("admin/reports/trading/", views.TradingReportView.as_view(), name="report-trading"),
    path("admin/reports/top-sellers/", views.TopSellersReportView.as_view(), name="report-top-sellers"),
    path("admin/reports/summary/", views.OrdersSummaryReportView.as_view(), name="report-summary"),
    path("admin/reports/products/", views.ProductSalesReportView.as_view(), name="report-products"),
    path("admin/reports/products/<uuid:pk>/", views.ProductStatsReportView.as_view(), name="report-product-stats"),
    path("admin/reports/brands/", views.BrandSalesReportView.as_view(), name="report-brands"),
    path("admin/reports/customers/<uuid:pk>/", views.CustomerStatsReportView.as_view(), name="report-customer-stats"),
]
