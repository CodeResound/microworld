from django.urls import path

from backups import views

app_name = "backups"

urlpatterns = [
    path("admin/runs/", views.BackupRunListView.as_view(), name="admin-runs"),
    path("admin/runs/<str:pk>/", views.BackupRunDetailView.as_view(), name="admin-run-detail"),
]
