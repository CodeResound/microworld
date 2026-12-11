from django.urls import path

from promotions import views

app_name = "promotions"

urlpatterns = [
    path("admin/campaigns/", views.CampaignAdminView.as_view(), name="admin-campaigns"),
    path("admin/campaigns/<str:pk>/", views.CampaignAdminDetailView.as_view(), name="admin-campaign-detail"),
    path("admin/campaigns/<str:pk>/items/", views.CampaignItemAdminView.as_view(), name="admin-campaign-items"),
    path(
        "admin/campaigns/<str:pk>/items/<str:item_pk>/",
        views.CampaignItemAdminDetailView.as_view(),
        name="admin-campaign-item-detail",
    ),
    path("admin/coupons/", views.CouponAdminView.as_view(), name="admin-coupons"),
    path("admin/coupons/<str:pk>/", views.CouponAdminDetailView.as_view(), name="admin-coupon-detail"),
    path(
        "admin/coupons/<str:pk>/redemptions/",
        views.CouponRedemptionAdminView.as_view(),
        name="admin-coupon-redemptions",
    ),
    path("campaigns/<str:pk>/image/", views.CampaignImageFileView.as_view(), name="campaign-image"),
    path("public/campaigns/", views.LiveCampaignListPublicView.as_view(), name="public-campaigns"),
    path(
        "public/campaigns/<str:code>/products/",
        views.LiveCampaignProductsPublicView.as_view(),
        name="public-campaign-products",
    ),
]
