"""
Helpdesk tickets.

A ticket's life:   New -> Open -> (On hold) -> Resolved -> Closed
                                      ^__________|  (reopen)

The rules for changing a ticket live in services.py, not here, so that the
API, the admin site and Phase 6's automatic tickets all follow the same rules.
"""
from django.conf import settings
from django.db import models
from django.utils import timezone

from devices.models import Device

from . import sla


class Ticket(models.Model):
    class Priority(models.TextChoices):
        P1 = "p1", "P1 - Critical"  # e.g. whole lab down, exam starting
        P2 = "p2", "P2 - High"
        P3 = "p3", "P3 - Normal"
        P4 = "p4", "P4 - Low"  # e.g. "please install this font"

    class Status(models.TextChoices):
        NEW = "new", "New"  # nobody has looked at it yet
        OPEN = "open", "Open"  # a technician is on it
        ON_HOLD = "on_hold", "On hold"  # waiting for the user: SLA clock paused
        RESOLVED = "resolved", "Resolved"  # fixed, user can still reopen
        CLOSED = "closed", "Closed"  # final, read-only

    class Category(models.TextChoices):
        HARDWARE = "hardware", "Hardware"
        SOFTWARE = "software", "Software"
        NETWORK = "network", "Network"
        ACCOUNT = "account", "Account / login"
        SECURITY = "security", "Security"
        OTHER = "other", "Other"

    class Source(models.TextChoices):
        USER = "user", "Submitted by a person"
        AUTOMATIC = "automatic", "Created by a monitoring rule"

    OPEN_STATUSES = [Status.NEW, Status.OPEN, Status.ON_HOLD]

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW)
    priority = models.CharField(max_length=2, choices=Priority.choices, default=Priority.P3)
    category = models.CharField(max_length=10, choices=Category.choices, default=Category.OTHER)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.USER)

    # null for automatic tickets: nobody "asked" for them.
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="requested_tickets",
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_tickets",
    )
    device = models.ForeignKey(
        Device, on_delete=models.SET_NULL, null=True, blank=True, related_name="tickets"
    )
    # A frozen copy of the device's health when the ticket was created.
    # The live device keeps changing; this shows what the user was dealing with.
    device_snapshot = models.JSONField(null=True, blank=True)

    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    # SLA (Service Level Agreement): the promise "we'll fix P1s within 4 hours".
    sla_due_at = models.DateTimeField()
    sla_paused_at = models.DateTimeField(null=True, blank=True)
    sla_paused_seconds = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "sla_due_at"])]

    def __str__(self):
        return f"{self.reference} {self.title}"

    @property
    def reference(self) -> str:
        """A friendly ticket number, e.g. FD-00042."""
        return f"FD-{self.pk:05d}" if self.pk else "FD-new"

    @property
    def is_open(self) -> bool:
        return self.status in self.OPEN_STATUSES

    def sla_status(self, now=None) -> dict:
        return sla.describe(self, now)


class TicketComment(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    body = models.TextField()
    # Internal notes are only visible to IT staff ("user deleted System32 again").
    is_internal = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["created_at"]


class TicketEvent(models.Model):
    """History: who changed what, and when. Useful for audits and handovers."""

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="events")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    field = models.CharField(max_length=20)  # "created", "status", "assignee", ...
    old_value = models.CharField(max_length=255, blank=True)
    new_value = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["created_at", "id"]
