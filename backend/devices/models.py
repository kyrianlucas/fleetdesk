"""
Devices and their health reports.

How a computer joins FleetDesk:
  1. An admin creates an EnrollmentToken (e.g. "Library laptops, valid 7 days").
  2. The agent on a new computer sends that token ONCE to /api/agent/enroll/.
  3. The server creates a Device and returns a brand-new, unique device key.
  4. From then on the agent proves who it is with that device key on every check-in.

If one device is stolen, an admin revokes just that device's key.
Every other device keeps working.
"""
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from . import health
from .keys import DEVICE_PREFIX, ENROLLMENT_PREFIX, display_prefix, generate_key, hash_key

PERCENT = [MinValueValidator(0), MaxValueValidator(100)]


class EnrollmentToken(models.Model):
    name = models.CharField(max_length=100, help_text="What it's for, e.g. 'Library laptops'")
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    token_prefix = models.CharField(max_length=16, editable=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    max_uses = models.PositiveIntegerField(
        null=True, blank=True, help_text="Leave empty for unlimited devices"
    )
    use_count = models.PositiveIntegerField(default=0)
    revoked = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.token_prefix}…)"

    @classmethod
    def create_token(cls, *, name, created_by=None, expires_in=timedelta(days=7), max_uses=None):
        """Create a token. Returns (token, raw_token). The raw value is only available NOW."""
        raw = generate_key(ENROLLMENT_PREFIX)
        token = cls.objects.create(
            name=name,
            token_hash=hash_key(raw),
            token_prefix=display_prefix(raw),
            created_by=created_by,
            expires_at=timezone.now() + expires_in,
            max_uses=max_uses,
        )
        return token, raw

    @property
    def is_usable(self) -> bool:
        if self.revoked or timezone.now() >= self.expires_at:
            return False
        return self.max_uses is None or self.use_count < self.max_uses


class Device(models.Model):
    class Platform(models.TextChoices):
        WINDOWS = "windows", "Windows"
        MACOS = "macos", "macOS"
        LINUX = "linux", "Linux"

    class Status(models.TextChoices):
        GREEN = health.GREEN, "Healthy"
        YELLOW = health.YELLOW, "Warning"
        RED = health.RED, "Critical / offline"

    # A random UUID instead of 1, 2, 3...: device URLs (and QR codes later) can't be guessed.
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    hostname = models.CharField(max_length=255)
    platform = models.CharField(max_length=20, choices=Platform.choices)
    os_version = models.CharField(max_length=255, blank=True)
    agent_version = models.CharField(max_length=50, blank=True)

    key_hash = models.CharField(max_length=64, unique=True, editable=False)
    key_prefix = models.CharField(max_length=16, editable=False)
    is_active = models.BooleanField(default=True, help_text="Untick to revoke the device's key")

    enrolled_via = models.ForeignKey(
        EnrollmentToken, on_delete=models.SET_NULL, null=True, blank=True, related_name="devices"
    )
    enrolled_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    # Shortcut to the newest report, so the dashboard doesn't have to search for it.
    latest_snapshot = models.ForeignKey(
        "HealthSnapshot", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    # Saved (not just calculated on the fly) so we can filter and count by colour,
    # and spot the moment a device CHANGES colour (Phase 6 auto-tickets use that).
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.RED, db_index=True
    )
    status_reasons = models.JSONField(default=list, blank=True)
    status_changed_at = models.DateTimeField(null=True, blank=True)

    # --- Asset management (inventory) -----------------------------------
    # The agent fills in manufacturer / model / serial when it enrolls.
    # IT staff fill in the rest (and can correct anything).
    manufacturer = models.CharField(max_length=100, blank=True)
    hardware_model = models.CharField(max_length=100, blank=True)
    serial_number = models.CharField(max_length=100, blank=True)
    asset_tag = models.CharField(
        max_length=50, blank=True, help_text="The school's own inventory number, e.g. SD-00123"
    )
    location = models.CharField(max_length=100, blank=True, help_text="e.g. 'Library' or 'Room 12'")
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_devices",
    )
    purchase_date = models.DateField(null=True, blank=True)
    warranty_expires = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    # --- Security checks (sent by the agent about once an hour) ------------
    # True/False, or empty (None) = "couldn't check" (e.g. not possible on this OS).
    # Kept on the device (latest answer), not on every health report: they change rarely.
    antivirus_enabled = models.BooleanField(null=True, blank=True)
    antivirus_up_to_date = models.BooleanField(null=True, blank=True)
    firewall_enabled = models.BooleanField(null=True, blank=True)
    disk_encrypted = models.BooleanField(null=True, blank=True)
    reboot_pending = models.BooleanField(null=True, blank=True)
    days_since_update = models.PositiveIntegerField(null=True, blank=True)
    security_checked_at = models.DateTimeField(null=True, blank=True)

    SECURITY_FIELDS = (
        "antivirus_enabled",
        "antivirus_up_to_date",
        "firewall_enabled",
        "disk_encrypted",
        "reboot_pending",
        "days_since_update",
    )

    class Meta:
        ordering = ["hostname"]
        constraints = [
            # Two devices can't share a serial number or asset tag, but many can
            # have none (blank) yet.
            models.UniqueConstraint(
                fields=["serial_number"],
                condition=~models.Q(serial_number=""),
                name="unique_serial_number_when_set",
            ),
            models.UniqueConstraint(
                fields=["asset_tag"],
                condition=~models.Q(asset_tag=""),
                name="unique_asset_tag_when_set",
            ),
        ]

    @property
    def page_url(self) -> str:
        """The web page for this device. This is what its QR code label opens."""
        return f"{settings.FRONTEND_URL.rstrip('/')}/devices/{self.pk}"

    def __str__(self):
        return self.hostname

    @classmethod
    def create_with_key(cls, **fields):
        """Create a device. Returns (device, raw_device_key). The raw key is only available NOW."""
        raw = generate_key(DEVICE_PREFIX)
        device = cls.objects.create(
            key_hash=hash_key(raw), key_prefix=display_prefix(raw), **fields
        )
        return device, raw

    def record_checkin(self, snapshot: "HealthSnapshot", security: dict | None = None):
        now = timezone.now()
        self.last_seen_at = now
        self.latest_snapshot = snapshot
        update = ["last_seen_at", "latest_snapshot"]
        if snapshot.os_version:
            self.os_version = snapshot.os_version
            update.append("os_version")
        if security is not None:
            # A check the agent didn't answer becomes None ("unknown").
            for field in self.SECURITY_FIELDS:
                setattr(self, field, security.get(field))
            self.security_checked_at = now
            update += [*self.SECURITY_FIELDS, "security_checked_at"]
        self._apply_status(now, update)
        self.save(update_fields=update)

    @property
    def security(self) -> dict | None:
        """The latest security answers, or None if the agent never sent any."""
        if self.security_checked_at is None:
            return None
        return {field: getattr(self, field) for field in self.SECURITY_FIELDS}

    def refresh_status(self, now=None) -> bool:
        """Re-check the colour (e.g. to notice it went offline). True if anything changed."""
        update = []
        if self._apply_status(now or timezone.now(), update):
            self.save(update_fields=update)
            return True
        return False

    def _apply_status(self, now, update_fields: list) -> bool:
        status, reasons = health.evaluate(
            last_seen_at=self.last_seen_at, snapshot=self.latest_snapshot, now=now,
            security=self.security,
        )
        changed = False
        if status != self.status:
            self.status = status
            self.status_changed_at = now
            update_fields += ["status", "status_changed_at"]
            changed = True
        if reasons != self.status_reasons:
            self.status_reasons = reasons
            update_fields.append("status_reasons")
            changed = True
        return changed


class HealthSnapshot(models.Model):
    """One health report from an agent (sent every 30 seconds)."""

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="snapshots")
    collected_at = models.DateTimeField(default=timezone.now, help_text="When the agent measured")
    received_at = models.DateTimeField(auto_now_add=True, help_text="When the server got it")

    cpu_percent = models.FloatField(validators=PERCENT)
    ram_percent = models.FloatField(validators=PERCENT)
    ram_total_bytes = models.BigIntegerField(validators=[MinValueValidator(0)])
    disk_percent = models.FloatField(validators=PERCENT)
    disk_total_bytes = models.BigIntegerField(validators=[MinValueValidator(0)])
    uptime_seconds = models.BigIntegerField(validators=[MinValueValidator(0)])
    os_version = models.CharField(max_length=255, blank=True)
    logged_in_user = models.CharField(max_length=150, blank=True)

    class Meta:
        ordering = ["-collected_at"]
        indexes = [
            models.Index(fields=["device", "-collected_at"]),
            # Alert rules look at "what arrived in the last N minutes" by SERVER time
            # (agents' clocks can be wrong).
            models.Index(fields=["device", "-received_at"]),
            # The hourly clean-up looks for "older than 30 days" across ALL devices.
            models.Index(fields=["received_at"]),
        ]

    def __str__(self):
        return f"{self.device} @ {self.collected_at:%Y-%m-%d %H:%M:%S}"
