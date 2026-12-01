from django.contrib import admin
from django.http import HttpResponse

from .labels import render_label_sheet
from .models import Device, EnrollmentToken, HealthSnapshot


@admin.register(EnrollmentToken)
class EnrollmentTokenAdmin(admin.ModelAdmin):
    list_display = ["name", "token_prefix", "use_count", "max_uses", "expires_at", "revoked"]
    list_filter = ["revoked"]
    readonly_fields = ["token_prefix", "use_count", "created_by", "created_at"]
    exclude = ["token_hash"]

    def has_add_permission(self, request):
        return False  # create tokens through the API, which shows the secret once


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ["hostname", "asset_tag", "location", "assigned_to", "status", "is_active"]
    list_filter = ["platform", "is_active", "status", "location"]
    search_fields = ["hostname", "serial_number", "asset_tag"]
    readonly_fields = [
        "id", "key_prefix", "enrolled_via", "enrolled_at", "last_seen_at", "latest_snapshot",
        "status", "status_reasons", "status_changed_at",
    ]
    exclude = ["key_hash"]
    actions = ["print_qr_labels"]

    def has_add_permission(self, request):
        return False  # devices join through agent enrollment

    @admin.action(description="Print QR labels for the selected devices")
    def print_qr_labels(self, request, queryset):
        return HttpResponse(render_label_sheet(queryset.order_by("location", "hostname")))


@admin.register(HealthSnapshot)
class HealthSnapshotAdmin(admin.ModelAdmin):
    list_display = ["device", "collected_at", "cpu_percent", "ram_percent", "disk_percent"]
    list_filter = ["device"]
