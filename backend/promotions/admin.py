from django.contrib import admin

from promotions.models import Campaign, CampaignItem


class CampaignItemInline(admin.TabularInline):
    model = CampaignItem
    extra = 0
    raw_id_fields = ["variant"]
    readonly_fields = ["created_at"]


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    """Read-only: writes go through the API so the window, price and overlap rules hold."""

    list_display = ["code", "name", "starts_at", "ends_at", "is_published"]
    list_filter = ["is_published"]
    search_fields = ["code", "name"]
    inlines = [CampaignItemInline]

    def has_add_permission(self, request) -> bool:  # noqa: ANN001
        return False

    def has_change_permission(self, request, obj=None) -> bool:  # noqa: ANN001
        return False

    def has_delete_permission(self, request, obj=None) -> bool:  # noqa: ANN001
        return False
