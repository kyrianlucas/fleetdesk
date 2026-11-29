from django.contrib import admin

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
    list_display = ["hostname", "platform", "os_version", "last_seen_at", "is_active"]
    list_filter = ["platform", "is_active"]
    search_fields = ["hostname"]
    readonly_fields = [
        "id", "key_prefix", "enrolled_via", "enrolled_at", "last_seen_at", "latest_snapshot",
    ]
    exclude = ["key_hash"]

    def has_add_permission(self, request):
        return False  # devices join through agent enrollment


@admin.register(HealthSnapshot)
class HealthSnapshotAdmin(admin.ModelAdmin):
    list_display = ["device", "collected_at", "cpu_percent", "ram_percent", "disk_percent"]
    list_filter = ["device"]
