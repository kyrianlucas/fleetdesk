from rest_framework import serializers

from .models import AlertIncident, AlertRule

MAX_OFFLINE_HOURS = 24 * 30
MAX_SUSTAINED_MINUTES = 24 * 60


class AlertRuleSerializer(serializers.ModelSerializer):
    condition_text = serializers.CharField(read_only=True)
    active_incidents = serializers.SerializerMethodField()

    class Meta:
        model = AlertRule
        fields = [
            "id",
            "name",
            "description",
            "metric",
            "threshold",
            "sustained_minutes",
            "condition_text",
            "priority",
            "category",
            "auto_resolve",
            "enabled",
            "active_incidents",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def get_active_incidents(self, rule) -> int:
        return rule.incidents.filter(cleared_at__isnull=True).count()

    def validate(self, attrs):
        metric = attrs.get("metric", getattr(self.instance, "metric", None))
        threshold = attrs.get("threshold", getattr(self.instance, "threshold", None))
        sustained = attrs.get("sustained_minutes", getattr(self.instance, "sustained_minutes", 0))

        if metric == AlertRule.Metric.OFFLINE:
            if threshold is not None and not 0 < threshold <= MAX_OFFLINE_HOURS:
                raise serializers.ValidationError(
                    {"threshold": f"Offline hours must be between 0 and {MAX_OFFLINE_HOURS}."}
                )
            if sustained:
                raise serializers.ValidationError(
                    {"sustained_minutes": "Not used for offline rules (the hours already say it)."}
                )
        elif threshold is not None and not 0 < threshold <= 100:
            raise serializers.ValidationError(
                {"threshold": "A percentage must be between 0 and 100."}
            )
        if sustained > MAX_SUSTAINED_MINUTES:
            raise serializers.ValidationError(
                {"sustained_minutes": f"At most {MAX_SUSTAINED_MINUTES} minutes."}
            )
        return attrs


class AlertIncidentSerializer(serializers.ModelSerializer):
    device_hostname = serializers.CharField(source="device.hostname", read_only=True)
    ticket_reference = serializers.CharField(source="ticket.reference", default=None)

    class Meta:
        model = AlertIncident
        fields = ["id", "device", "device_hostname", "ticket", "ticket_reference",
                  "opened_at", "cleared_at"]
