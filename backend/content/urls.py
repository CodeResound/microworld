from django.urls import path

from content import views

app_name = "content"

urlpatterns = [
    path("admin/pages/", views.PageAdminView.as_view(), name="admin-pages"),
    path("admin/pages/<str:pk>/", views.PageAdminDetailView.as_view(), name="admin-page-detail"),
    path("public/pages/", views.PageListPublicView.as_view(), name="public-pages"),
    path("public/pages/<str:slug>/", views.PagePublicView.as_view(), name="public-page-detail"),
]
