from django.urls import include, path

app_name = "v1"

urlpatterns: list = [
    path("policy/", include("core.policy_engine.urls", namespace="policy")),
    path("auth/", include("authenticate.urls", namespace="auth")),
    path("audit/", include("audit.urls", namespace="audit")),
    path("inventory/", include("inventory.urls", namespace="inventory")),
    path("customers/", include("customers.urls", namespace="customers")),
    path("orders/", include("orders.urls", namespace="orders")),
    path("company/", include("company.urls", namespace="company")),
    path("notifications/", include("notifications.urls", namespace="notifications")),
    path("promotions/", include("promotions.urls", namespace="promotions")),
    path("content/", include("content.urls", namespace="content")),
    path("backups/", include("backups.urls", namespace="backups")),
]
