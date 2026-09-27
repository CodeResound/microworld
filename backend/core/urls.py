from django.contrib import admin
from django.urls import include, path

from core.views import health, ready

# /admin/ is OTP-gated: core.apps.CoreConfig.ready() swaps admin.site to
# django_otp's OTPAdminSite (2026-08-17 security audit, S3).
urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health, name="health"),
    path("ready/", ready, name="ready"),
    path("api/v1/", include("core.api_urls", namespace="v1")),
]

# JSON error pages in the standard envelope (§7) for what never reaches a DRF view:
# unrouted URLs and exceptions outside DRF. Applied by Django only when DEBUG=False.
handler404 = "core.views.not_found"
handler500 = "core.views.server_error"
