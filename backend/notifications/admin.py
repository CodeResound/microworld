"""Django admin for the notifications app (§13). Read-only: the outbox is written by code."""

from django.contrib import admin

from notifications.models import Announcement, DeliveryAttempt, OutboundEmail, RecoveryRequest


class DeliveryAttemptInline(admin.TabularInline):
    model = DeliveryAttempt
    extra = 0
    readonly_fields = ["attempt_number", "outcome", "detail", "created_at"]
    can_delete = False


@admin.register(OutboundEmail)
class OutboundEmailAdmin(admin.ModelAdmin):
    list_display = ("template_key", "category", "to_email", "status", "attempts", "created_at")
    list_filter = ("status", "category")
    search_fields = ("to_email", "template_key", "idempotency_key")
    # Bodies stay out of the admin: they are customer PII, and staff read metadata.
    exclude = ("body_text", "body_html")
    readonly_fields = [
        field.name for field in OutboundEmail._meta.fields if field.name not in ("body_text", "body_html")
    ]
    inlines = [DeliveryAttemptInline]

    def has_add_permission(self, request) -> bool:
        return False


@admin.register(RecoveryRequest)
class RecoveryRequestAdmin(admin.ModelAdmin):
    list_display = ("kind", "status", "ip_address", "created_at", "resolved_at")
    list_filter = ("kind", "status")
    # The plain identifier is never shown; only its keyed hash.
    exclude = ("identifier",)
    readonly_fields = ["kind", "identifier_hmac", "ip_address", "status", "resolved_at", "created_at"]

    def has_add_permission(self, request) -> bool:
        return False


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    """Read-only; announcements are created and cancelled through the API (audited)."""

    list_display = ("subject", "status", "audience_size", "queued_count", "created_by", "created_at")
    list_filter = ("status",)
    readonly_fields = [field.name for field in Announcement._meta.fields]

    def has_add_permission(self, request) -> bool:
        return False
