"""
Automatic tickets.

An AlertRule is a condition like "disk usage >= 90%" or "no check-in for 24 hours".
When a device matches a rule, FleetDesk opens an AlertIncident and a ticket.

One incident = one ticket. The incident stays "active" until the condition
clears (e.g. someone empties the disk). While it's active, no new tickets are
created for the same rule and device, however many times we check. That's how
we avoid flooding the helpdesk with duplicates.
"""
from django.db import models
from django.db.models import Q

from devices.health import human_duration
from devices.models import Device
from tickets.models import Ticket


class AlertRule(models.Model):
    class Metric(models.TextChoices):
        DISK = "disk_percent", "Disk usage (%)"
        CPU = "cpu_percent", "CPU usage (%)"
        RAM = "ram_percent", "RAM usage (%)"
        OFFLINE = "offline_hours", "Offline for (hours)"
        # Security checks (from the agent, about once an hour):
        ANTIVIRUS_OFF = "antivirus_off", "Antivirus turned off"
        NOT_ENCRYPTED = "not_encrypted", "Disk not encrypted"
        UPDATES_OVERDUE = "days_since_update", "Days since last update"

    PERCENT_METRICS = [Metric.DISK, Metric.CPU, Metric.RAM]
    # Yes/no checks: they have no threshold and no "sustained" time.
    YES_NO_METRICS = [Metric.ANTIVIRUS_OFF, Metric.NOT_ENCRYPTED]

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, help_text="Copied into the ticket: what to check")
    metric = models.CharField(max_length=20, choices=Metric.choices)
    threshold = models.FloatField(
        default=0, help_text="A percentage, hours (offline) or days (updates); unused for yes/no"
    )
    # CPU often spikes for a few seconds (opening a browser, a Windows update).
    # "Sustained" means: only alert if it stayed high the whole time.
    sustained_minutes = models.PositiveIntegerField(
        default=0, help_text="Must stay over the threshold this long (0 = straight away)"
    )
    priority = models.CharField(
        max_length=2, choices=Ticket.Priority.choices, default=Ticket.Priority.P3
    )
    category = models.CharField(
        max_length=10, choices=Ticket.Category.choices, default=Ticket.Category.HARDWARE
    )
    auto_resolve = models.BooleanField(
        default=True, help_text="Resolve the ticket automatically when the problem goes away"
    )
    enabled = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def condition_text(self) -> str:
        """e.g. 'Disk usage >= 90% for 15 minutes' or 'No check-in for 24 hours'."""
        if self.metric == self.Metric.OFFLINE:
            return f"No check-in for {human_duration(int(self.threshold * 3600))}"
        if self.metric in self.YES_NO_METRICS:
            return self.Metric(self.metric).label
        if self.metric == self.Metric.UPDATES_OVERDUE:
            return f"No updates installed for {self.threshold:g}+ days"
        label = self.Metric(self.metric).label.replace(" (%)", "")
        text = f"{label} >= {self.threshold:g}%"
        if self.sustained_minutes:
            text += f" for {human_duration(self.sustained_minutes * 60)}"
        return text


class AlertIncident(models.Model):
    """One occurrence of a rule matching a device, from 'started' to 'cleared'."""

    rule = models.ForeignKey(AlertRule, on_delete=models.CASCADE, related_name="incidents")
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="alert_incidents")
    ticket = models.ForeignKey(
        Ticket, on_delete=models.SET_NULL, null=True, blank=True, related_name="alert_incidents"
    )
    opened_at = models.DateTimeField()
    cleared_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-opened_at"]
        constraints = [
            # The database itself refuses a second ACTIVE incident for the same
            # rule + device: a safety net under the "no duplicates" logic.
            models.UniqueConstraint(
                fields=["rule", "device"],
                condition=Q(cleared_at__isnull=True),
                name="one_active_incident_per_rule_and_device",
            )
        ]

    def __str__(self):
        return f"{self.rule} on {self.device}"

    @property
    def is_active(self) -> bool:
        return self.cleared_at is None
