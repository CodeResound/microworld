"""URL routes for the customers app (mounted at /api/v1/customers/)."""

from django.urls import path

from customers import views

app_name = "customers"

urlpatterns = [
    # Public account endpoints
    path("register/", views.RegisterView.as_view(), name="register"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("login/verify/", views.LoginVerifyView.as_view(), name="login-verify"),
    path("login/resend/", views.LoginResendView.as_view(), name="login-resend"),
    path("refresh/", views.RefreshView.as_view(), name="refresh"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    # Emailed links and recovery (public; ROADMAP.md §17)
    path("verify-email/", views.VerifyEmailView.as_view(), name="verify-email"),
    path("password/reset/", views.PasswordResetView.as_view(), name="password-reset"),
    path("password/reset/confirm/", views.PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
    path("email/revert/", views.EmailRevertView.as_view(), name="email-revert"),
    # Customer self-service
    path("me/", views.MeView.as_view(), name="me"),
    path("me/password/", views.PasswordChangeView.as_view(), name="password-change"),
    path("me/verify-email/resend/", views.VerifyEmailResendView.as_view(), name="verify-email-resend"),
    path("me/email/", views.EmailChangeView.as_view(), name="email-change"),
    path("me/stock-alerts/", views.StockAlertListView.as_view(), name="stock-alert-list"),
    path("me/stock-alerts/<uuid:pk>/", views.StockAlertDetailView.as_view(), name="stock-alert-detail"),
    path("me/sessions/", views.SessionListView.as_view(), name="session-list"),
    path("me/sessions/revoke-others/", views.SessionRevokeOthersView.as_view(), name="session-revoke-others"),
    path("me/sessions/<uuid:pk>/", views.SessionDetailView.as_view(), name="session-detail"),
    path("me/devices/", views.TrustedDeviceListView.as_view(), name="device-list"),
    path("me/devices/<uuid:pk>/", views.TrustedDeviceDetailView.as_view(), name="device-detail"),
    path("me/security/otp/", views.OtpSettingView.as_view(), name="otp-setting"),
    path("me/security/otp/confirm/", views.OtpSettingConfirmView.as_view(), name="otp-setting-confirm"),
    path("me/delete/", views.DeleteAccountView.as_view(), name="delete-account"),
    path("me/delete/confirm/", views.DeleteAccountConfirmView.as_view(), name="delete-account-confirm"),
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
    path("admin/<uuid:pk>/wishlist/", views.CustomerWishlistAdminView.as_view(), name="admin-wishlist"),
    path("admin/reviews/", views.ReviewModerationQueueView.as_view(), name="moderation-queue"),
    path("admin/reviews/<uuid:pk>/moderate/", views.ReviewModerateView.as_view(), name="moderate"),
]
