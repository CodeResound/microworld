"""URL routes for the notifications app (mounted at /api/v1/notifications/)."""

from django.urls import path

from notifications import views

app_name = "notifications"

urlpatterns = [
    path("admin/emails/", views.EmailLogView.as_view(), name="email-list"),
    path("admin/emails/<uuid:pk>/", views.EmailDetailView.as_view(), name="email-detail"),
    path("admin/emails/<uuid:pk>/retry/", views.EmailRetryView.as_view(), name="email-retry"),
    path("admin/test-email/", views.TestEmailView.as_view(), name="test-email"),
    path("admin/announcements/", views.AnnouncementListCreateView.as_view(), name="announcement-list"),
    path("admin/announcements/<uuid:pk>/", views.AnnouncementDetailView.as_view(), name="announcement-detail"),
    path("admin/announcements/<uuid:pk>/cancel/", views.AnnouncementCancelView.as_view(), name="announcement-cancel"),
    # Public, token-addressed (RFC 8058 one-click)
    path("unsubscribe/<str:token>/", views.UnsubscribeView.as_view(), name="unsubscribe"),
]
