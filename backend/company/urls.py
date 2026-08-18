"""URL routes for the company app (mounted at /api/v1/company/)."""

from django.urls import path

from company import views

app_name = "company"

urlpatterns = [
    path("public/profile/", views.CompanyPublicView.as_view(), name="public-profile"),
    path("admin/profile/", views.CompanyAdminView.as_view(), name="admin-profile"),
    path("admin/hours/", views.BusinessHoursAdminView.as_view(), name="admin-hours"),
    path("media/<str:field>/", views.CompanyMediaView.as_view(), name="media"),
]
