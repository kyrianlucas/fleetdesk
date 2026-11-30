from rest_framework import serializers

from .models import Device, EnrollmentToken, HealthSnapshot

# --- Agent side ---------------------------------------------------------


class EnrollSerializer(serializers.Serializer):
    """What the agent sends the first time it starts."""

    enrollment_token = serializers.CharField(max_length=200, trim_whitespace=True)
    hostname = serializers.CharField(max_length=255)
    platform = serializers.ChoiceField(choices=Device.Platform.choices)
    os_version = serializers.CharField(max_length=255, required=False, allow_blank=True)
    agent_version = serializers.CharField(max_length=50, required=False, allow_blank=True)


class CheckinSerializer(serializers.ModelSerializer):
    """What the agent sends every 30 seconds."""

    class Meta:
        model = HealthSnapshot
        fields = [
            "collected_at",
            "cpu_percent",
            "ram_percent",
            "ram_total_bytes",
            "disk_percent",
            "disk_total_bytes",
            "uptime_seconds",
            "os_version",
            "logged_in_user",
        ]
        extra_kwargs = {"collected_at": {"required": False}}


# --- Staff side ---------------------------------------------------------


class HealthSnapshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = HealthSnapshot
        fields = [
            "id",
            "collected_at",
            "received_at",
            "cpu_percent",
            "ram_percent",
            "ram_total_bytes",
            "disk_percent",
            "disk_total_bytes",
            "uptime_seconds",
            "os_version",
            "logged_in_user",
        ]
        read_only_fields = fields


class DeviceSerializer(serializers.ModelSerializer):
    latest_snapshot = HealthSnapshotSerializer(read_only=True)

    class Meta:
        model = Device
        # Note: key_hash is deliberately NOT here. Only the short prefix is shown.
        fields = [
            "id",
            "hostname",
            "platform",
            "os_version",
            "agent_version",
            "key_prefix",
            "is_active",
            "enrolled_at",
            "last_seen_at",
            "status",
            "status_reasons",
            "status_changed_at",
            "latest_snapshot",
        ]
        read_only_fields = fields


class EnrollmentTokenSerializer(serializers.ModelSerializer):
    created_by = serializers.SlugRelatedField(slug_field="username", read_only=True)
    is_usable = serializers.BooleanField(read_only=True)
    # Input only: how many days the token should last.
    expires_in_days = serializers.IntegerField(
        write_only=True, min_value=1, max_value=90, default=7
    )

    class Meta:
        model = EnrollmentToken
        fields = [
            "id",
            "name",
            "token_prefix",
            "created_by",
            "created_at",
            "expires_at",
            "expires_in_days",
            "max_uses",
            "use_count",
            "revoked",
            "is_usable",
        ]
        read_only_fields = [
            "id", "token_prefix", "created_by", "created_at", "expires_at", "use_count", "revoked",
        ]
        extra_kwargs = {"max_uses": {"min_value": 1}}
