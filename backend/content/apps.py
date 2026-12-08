from django.apps import AppConfig


class ContentConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "content"
    verbose_name = "Content"

    def ready(self) -> None:
        # Inventory's listing scopes itself to a collection (?collection=)
        # through this provider, so inventory never imports content
        # (INTEGRATION.md §2; concepts/content.txt).
        from inventory.selectors import register_collection_provider

        from content.selectors import live_collection_product_ids

        register_collection_provider(live_collection_product_ids)
