from django.conf import settings
from rest_framework import serializers

from accounts.models import User
from accounts.serializers import UserSummarySerializer

from .models import Device, EnrollmentToken, HealthSnapshot

# --- Agent side ---------------------------------------------------------


class EnrollSerializer(serializers.Serializer):
    """What the agent sends the first time it starts."""

    enrollment_token = serializers.CharField(max_length=200, trim_whitespace=True)
    hostname = serializers.CharField(max_length=255)
    platform = serializers.ChoiceField(choices=Device.Platform.choices)
    os_version = serializers.CharField(max_length=255, required=False, allow_blank=True)
    agent_version = serializers.CharField(max_length=50, required=False, allow_blank=True)
    # Hardware facts (sent by agent 0.2+; older agents simply leave them out).
    manufacturer = serializers.CharField(max_length=100, required=False, allow_blank=True)
    hardware_model = serializers.CharField(max_length=100, required=False, allow_blank=True)
    serial_number = serializers.CharField(max_length=100, required=False, allow_blank=True)


class SecurityReportSerializer(serializers.Serializer):
    """The agent's security checks. Every value may be null = "couldn't check"."""

    antivirus_enabled = serializers.BooleanField(allow_null=True, required=False, default=None)
    antivirus_up_to_date = serializers.BooleanField(allow_null=True, required=False, default=None)
    firewall_enabled = serializers.BooleanField(allow_null=True, required=False, default=None)
    disk_encrypted = serializers.BooleanField(allow_null=True, required=False, default=None)
    reboot_pending = serializers.BooleanField(allow_null=True, required=False, default=None)
    days_since_update = serializers.IntegerField(
        allow_null=True, required=False, default=None, min_value=0, max_value=36500
    )
    # The agent also sends when it checked; the server uses its own clock instead.
    checked_at = serializers.CharField(required=False, write_only=True)


class CheckinSerializer(serializers.ModelSerializer):
    """What the agent sends every 30 seconds."""

    # Optional: agents before 0.3 don't send it, and newer ones re-check hourly.
    security = SecurityReportSerializer(required=False)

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
            "security",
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


ASSET_FIELDS = [
    "manufacturer",
    "hardware_model",
    "serial_number",
    "asset_tag",
    "location",
    "assigned_to",
    "purchase_date",
    "warranty_expires",
    "notes",
]


class DeviceSerializer(serializers.ModelSerializer):
    latest_snapshot = HealthSnapshotSerializer(read_only=True)
    assigned_to = UserSummarySerializer(read_only=True)
    page_url = serializers.CharField(read_only=True)
    security = serializers.SerializerMethodField()

    def get_security(self, device):
        """The latest security checks (null if the agent never sent any)."""
        if device.security is None:
            return None
        return {
            **device.security,
            "checked_at": device.security_checked_at,
            # The web app needs the threshold to know when "days since update" is too many.
            "update_max_days": settings.HEALTH_THRESHOLDS["update_max_days"],
        }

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
            "security",
            *ASSET_FIELDS,
            "page_url",
        ]
        read_only_fields = fields


class AssetUpdateSerializer(serializers.ModelSerializer):
    """What IT staff can edit on a device: only the inventory details."""

    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True), allow_null=True, required=False
    )

    class Meta:
        model = Device
        fields = ASSET_FIELDS
        # DRF would add a generic "already exists" check from the database
        # constraint. Ours (below) also says WHICH device has it.
        extra_kwargs = {"serial_number": {"validators": []}, "asset_tag": {"validators": []}}

    def _unique_when_set(self, field, value):
        value = value.strip()
        if value:
            clash = Device.objects.filter(**{field: value}).exclude(pk=self.instance.pk).first()
            if clash:
                raise serializers.ValidationError(f"Already used by {clash.hostname}.")
        return value

    def validate_serial_number(self, value):
        return self._unique_when_set("serial_number", value)

    def validate_asset_tag(self, value):
        return self._unique_when_set("asset_tag", value)

    def validate(self, attrs):
        purchased = attrs.get("purchase_date", self.instance.purchase_date)
        warranty = attrs.get("warranty_expires", self.instance.warranty_expires)
        if purchased and warranty and warranty < purchased:
            raise serializers.ValidationError(
                {"warranty_expires": "Warranty can't end before the purchase date."}
            )
        return attrs


class DeviceScanSerializer(serializers.ModelSerializer):
    """
    The little bit ANY logged-in user may see after scanning a device's QR label:
    enough to say "report a problem with LIB-PC-07 in the Library", nothing more
    (no health data, no user names, no serial numbers).
    """

    class Meta:
        model = Device
        fields = ["id", "hostname", "asset_tag", "location", "platform"]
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
