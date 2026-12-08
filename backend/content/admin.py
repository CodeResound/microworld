"""Django admin for the content app: read-only inspection (§13). Writes go
through the API, which refuses HTML and writes the audit trail."""

from django.contrib import admin

from content.models import Page


@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    list_display = ["title", "slug", "is_published", "last_updated_at"]
    list_filter = ["is_published"]
    search_fields = ["title", "slug"]
    readonly_fields = [field.name for field in Page._meta.fields]

    def has_add_permission(self, request) -> bool:  # noqa: ANN001
        return False

    def has_change_permission(self, request, obj=None) -> bool:  # noqa: ANN001
        return False

    def has_delete_permission(self, request, obj=None) -> bool:  # noqa: ANN001
        return False
