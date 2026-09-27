from django.apps import AppConfig


class CustomersConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "customers"
    verbose_name = "Customers"

    def ready(self) -> None:
        # Customer security mail: the notifications worker calls these renderers
        # at send time, and they create the one-time links and codes (ROADMAP.md §17).
        # Also registers the newsletter audience the announcement fan-out and the
        # one-click unsubscribe read through (notifications.handlers).
        from customers import email_handlers

        email_handlers.register()
