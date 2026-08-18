"""URL routes for the customers app (mounted at /api/v1/customers/)."""

from django.urls import path

from customers import views

app_name = "customers"

urlpatterns = [
    # Public account endpoints
    path("register/", views.RegisterView.as_view(), name="register"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("refresh/", views.RefreshView.as_view(), name="refresh"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    # Customer self-service
    path("me/", views.MeView.as_view(), name="me"),
    path("me/password/", views.PasswordChangeView.as_view(), name="password-change"),
    path("me/addresses/", views.AddressView.as_view(), name="address-list"),
    path("me/addresses/<uuid:pk>/", views.AddressDetailView.as_view(), name="address-detail"),
    path("me/wishlist/", views.WishlistView.as_view(), name="wishlist"),
    path("me/wishlist/<uuid:pk>/", views.WishlistDetailView.as_view(), name="wishlist-detail"),
    path("me/reviews/", views.MyReviewsView.as_view(), name="my-reviews"),
    path("me/reviews/<uuid:pk>/", views.MyReviewDetailView.as_view(), name="my-review-detail"),
    path("me/activity/", views.ActivityTrackView.as_view(), name="activity-track"),
    path("me/recently-viewed/", views.RecentlyViewedView.as_view(), name="recently-viewed"),
    # Public storefront reviews
    path("public/reviews/", views.ProductReviewsPublicView.as_view(), name="public-reviews"),
    # Admin oversight
    path("admin/", views.CustomerAdminListView.as_view(), name="admin-list"),
    path("admin/<uuid:pk>/", views.CustomerAdminDetailView.as_view(), name="admin-detail"),
    path("admin/<uuid:pk>/block/", views.CustomerBlockView.as_view(), name="admin-block"),
    path("admin/<uuid:pk>/restore/", views.CustomerRestoreView.as_view(), name="admin-restore"),
    path("admin/<uuid:pk>/activity/", views.CustomerActivityAdminView.as_view(), name="admin-activity"),
    path("admin/reviews/", views.ReviewModerationQueueView.as_view(), name="moderation-queue"),
    path("admin/reviews/<uuid:pk>/moderate/", views.ReviewModerateView.as_view(), name="moderate"),
]
