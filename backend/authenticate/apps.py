from django.apps import AppConfig


class AuthenticateConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "authenticate"
    verbose_name = "Authenticate"

    def ready(self) -> None:
        # Staff security mail: the notifications worker calls these renderers at
        # send time, and they mint the one-time links (ROADMAP.md §17).
        from authenticate import email_handlers

        email_handlers.register()
