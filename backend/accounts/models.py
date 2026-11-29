"""
FleetDesk's user model.

We extend Django's built-in user (username, password, email, ...) with one
extra field: `role`. Everything about "who may do what" is based on it.
"""
from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.db import models


class UserManager(DjangoUserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # `manage.py createsuperuser` should produce a FleetDesk admin.
        extra_fields.setdefault("role", self.model.Role.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        END_USER = "end_user", "End user"  # teachers/staff: submit and follow their tickets
        TECHNICIAN = "technician", "Technician"  # IT staff: work on tickets and devices
        ADMIN = "admin", "Admin"  # IT lead: everything, including managing users

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.END_USER)

    objects = UserManager()

    @property
    def is_admin_role(self) -> bool:
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_technician(self) -> bool:
        """True for technicians AND admins (admins can do everything a tech can)."""
        return self.role == self.Role.TECHNICIAN or self.is_admin_role

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"
