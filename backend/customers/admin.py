"""Django admin registrations for the customers app (§13).

Sessions and activity are read-only; the admin can never author ledger-like
rows or touch password hashes.
"""

from django.contrib import admin

from customers.models import ActivityEvent, Address, Customer, CustomerSession, Review, TrustedDevice, WishlistItem


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("email", "name", "phone", "is_active", "last_login_at", "created_at")
    search_fields = ("email", "name", "phone")
    list_filter = ("is_active", "newsletter_opt_in", "marketing_opt_in")
    # Email, verification and the lock fields change only through the services,
    # which send the links, notices and audit entries. Editing them here would
    # hand an account to whoever typed an address, with no trace (§13).
    readonly_fields = (
        "password",
        "email",
        "email_verified_at",
        "pending_email",
        "is_active",
        "deleted_at",
        "failed_login_count",
        "lockout_until",
        "otp_failures",
        "otp_failures_since",
        "password_changed_at",
        "last_login_at",
    )


@admin.register(CustomerSession)
class CustomerSessionAdmin(admin.ModelAdmin):
    list_display = ("customer", "device_id", "is_active", "last_used_at", "revoked_reason")
    search_fields = ("customer__email", "device_id")
    list_filter = ("is_active",)
    readonly_fields = [field.name for field in CustomerSession._meta.fields]

    def has_add_permission(self, request) -> bool:
        return False


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ("customer", "label", "city", "is_default_shipping", "is_default_billing")
    search_fields = ("customer__email", "label", "city")


@admin.register(WishlistItem)
class WishlistItemAdmin(admin.ModelAdmin):
    list_display = ("customer", "product", "created_at")
    search_fields = ("customer__email", "product__name")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("customer", "product", "rating", "status", "is_edited", "created_at")
    search_fields = ("customer__email", "product__name")
    list_filter = ("status", "rating")
    readonly_fields = ("customer", "product", "moderated_by", "moderated_at")


@admin.register(ActivityEvent)
class ActivityEventAdmin(admin.ModelAdmin):
    list_display = ("customer", "event_type", "product", "created_at")
    search_fields = ("customer__email",)
    list_filter = ("event_type",)
    readonly_fields = [field.name for field in ActivityEvent._meta.fields]

    def has_add_permission(self, request) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(TrustedDevice)
class TrustedDeviceAdmin(admin.ModelAdmin):
    """Read-only; the secret is stored only as a hash and never shown."""

    list_display = ("customer", "device_id", "device_name", "last_seen_at", "trusted_until")
    search_fields = ("customer__email", "device_id")
    exclude = ("secret_hash",)
    readonly_fields = ("customer", "device_id", "device_name", "last_seen_at", "trusted_until")

    def has_add_permission(self, request) -> bool:
        return False
