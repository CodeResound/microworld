"""Django admin registrations for the company app (§13)."""

from django.contrib import admin

from company.models import BusinessHour, Company


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "phone_primary", "contact_email", "updated_at")

    def has_add_permission(self, request) -> bool:  # singleton — created by the service
        return not Company.objects.exists()

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(BusinessHour)
class BusinessHourAdmin(admin.ModelAdmin):
    list_display = ("weekday", "opens_at", "closes_at", "is_closed")
