from django.contrib import admin

from backups.models import BackupRun


@admin.register(BackupRun)
class BackupRunAdmin(admin.ModelAdmin):
    """Read-only: runs are written by the API and the run_backups job only."""

    list_display = ("created_at", "status", "requested_by", "file_name", "size_bytes", "file_deleted_at")
    list_filter = ("status",)
    search_fields = ("file_name", "sha256")
    readonly_fields = [field.name for field in BackupRun._meta.fields]

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False
