"""URL routes for the notifications app (mounted at /api/v1/notifications/)."""

from django.urls import path

from notifications import views

app_name = "notifications"

urlpatterns = [
    path("admin/emails/", views.EmailLogView.as_view(), name="email-list"),
    path("admin/emails/<uuid:pk>/", views.EmailDetailView.as_view(), name="email-detail"),
    path("admin/emails/<uuid:pk>/retry/", views.EmailRetryView.as_view(), name="email-retry"),
    path("admin/test-email/", views.TestEmailView.as_view(), name="test-email"),
]
