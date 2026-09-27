"""Django admin registrations for the orders app (§13). Ledger-like rows are read-only.

An order is read-only here in full: every change to it goes through
``orders.services`` (totals, payment status, the timeline, the audit and stock
all follow from those paths), and none of them can run from an admin form.
"""

from django.contrib import admin

from orders.models import Cart, CartItem, Order, OrderCounter, OrderItem, OrderStatusLog, PaymentRecord


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    readonly_fields = [field.name for field in OrderItem._meta.fields]

    def has_add_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("order_number", "customer", "status", "payment_status", "grand_total", "channel", "created_at")
    search_fields = ("order_number", "customer__email", "customer__name")
    list_filter = ("status", "payment_status", "channel")
    # Every field, including delivery_fee, channel and both notes: the fee
    # recomputes grand_total and payment_status and emails the customer, and the
    # staff note is audited — only the services do that.
    readonly_fields = [field.name for field in Order._meta.fields]
    inlines = [OrderItemInline]

    def has_add_permission(self, request) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(OrderStatusLog)
class OrderStatusLogAdmin(admin.ModelAdmin):
    list_display = ("order", "from_status", "to_status", "actor_type", "actor_label", "created_at")
    search_fields = ("order__order_number",)
    list_filter = ("to_status", "actor_type")
    readonly_fields = [field.name for field in OrderStatusLog._meta.fields]

    def has_add_permission(self, request) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(PaymentRecord)
class PaymentRecordAdmin(admin.ModelAdmin):
    list_display = ("order", "amount", "method", "reference", "recorded_by", "created_at")
    search_fields = ("order__order_number", "reference")
    list_filter = ("method",)
    readonly_fields = [field.name for field in PaymentRecord._meta.fields]

    def has_add_permission(self, request) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ("customer", "updated_at")
    search_fields = ("customer__email",)


@admin.register(CartItem)
class CartItemAdmin(admin.ModelAdmin):
    list_display = ("cart", "variant", "quantity")
    search_fields = ("cart__customer__email", "variant__sku")


@admin.register(OrderCounter)
class OrderCounterAdmin(admin.ModelAdmin):
    list_display = ("year", "last_value")
    readonly_fields = ("year", "last_value")

    def has_add_permission(self, request) -> bool:
        return False
