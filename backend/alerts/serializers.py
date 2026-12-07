from rest_framework import serializers

from .models import AlertIncident, AlertRule

MAX_OFFLINE_HOURS = 24 * 30
MAX_SUSTAINED_MINUTES = 24 * 60
MAX_UPDATE_DAYS = 365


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

        if metric in AlertRule.YES_NO_METRICS:
            # "Antivirus turned off" needs no number: it either is, or it isn't.
            if sustained:
                raise serializers.ValidationError(
                    {"sustained_minutes": "Not used for yes/no security rules."}
                )
            attrs["threshold"] = 0
            return attrs
        if threshold is None:
            raise serializers.ValidationError({"threshold": "This rule needs a threshold."})
        if metric == AlertRule.Metric.UPDATES_OVERDUE:
            if not 1 <= threshold <= MAX_UPDATE_DAYS:
                raise serializers.ValidationError(
                    {"threshold": f"Days must be between 1 and {MAX_UPDATE_DAYS}."}
                )
            if sustained:
                raise serializers.ValidationError(
                    {"sustained_minutes": "Not used for update rules (the days already say it)."}
                )
            return attrs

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
