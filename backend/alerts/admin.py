from django.contrib import admin

from .models import AlertIncident, AlertRule


@admin.register(AlertRule)
class AlertRuleAdmin(admin.ModelAdmin):
    list_display = ["name", "condition_text", "priority", "auto_resolve", "enabled"]
    list_filter = ["enabled", "metric"]


@admin.register(AlertIncident)
class AlertIncidentAdmin(admin.ModelAdmin):
    list_display = ["rule", "device", "ticket", "opened_at", "cleared_at"]
    list_filter = ["rule"]
    readonly_fields = ["rule", "device", "ticket", "opened_at", "cleared_at"]
