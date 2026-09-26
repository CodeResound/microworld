from django.apps import AppConfig


class OrdersConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "orders"
    verbose_name = "Orders"

    def ready(self) -> None:
        # A customer cannot delete their account while an order is open or money
        # is owed either way. customers asks through this guard, so it never
        # imports orders (which already depends on customers).
        from customers.services import register_deletion_guard, register_purchase_checker

        from orders.selectors import customers_with_delivered_product, open_order_numbers_for_customer

        register_deletion_guard(open_order_numbers_for_customer)
        # The public review list's "verified buyer" flag, by the same inversion.
        register_purchase_checker(customers_with_delivered_product)
