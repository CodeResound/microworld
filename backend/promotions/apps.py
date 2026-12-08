from django.apps import AppConfig


class PromotionsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "promotions"
    verbose_name = "Promotions"

    def ready(self) -> None:
        # Cards, variants, cart lines and orders read a variant's live deal
        # through inventory, which asks the providers registered here. Inventory
        # therefore never imports promotions, which depends on inventory.
        from inventory.selectors import register_deal_provider

        from promotions.selectors import live_deals_for_variants

        register_deal_provider(live_deals_for_variants)
