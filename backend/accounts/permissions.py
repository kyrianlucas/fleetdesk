"""
Reusable role checks for API views.

Usage in a view:  permission_classes = [IsTechnician]
"""
from rest_framework.permissions import BasePermission


class IsTechnician(BasePermission):
    """Technicians and admins."""

    message = "Technician or admin role required."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_technician)


class IsAdminRole(BasePermission):
    """Admins only."""

    message = "Admin role required."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_admin_role)
