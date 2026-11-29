"""
How agents prove who they are.

Every agent request carries a header like:
    Authorization: Device fdd_Xy7...
We hash the key and look for an active device with that hash.
"""
from django.contrib.auth.models import AnonymousUser
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission
from rest_framework.throttling import SimpleRateThrottle

from .keys import hash_key
from .models import Device


class DeviceKeyAuthentication(BaseAuthentication):
    keyword = b"device"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != self.keyword:
            return None  # no device header: let DRF report "not authenticated"
        if len(parts) != 2:
            raise AuthenticationFailed("Invalid device key header.")
        try:
            raw_key = parts[1].decode("ascii")
        except UnicodeDecodeError as exc:
            raise AuthenticationFailed("Invalid device key header.") from exc

        device = Device.objects.filter(key_hash=hash_key(raw_key), is_active=True).first()
        if device is None:
            # Same message for "unknown" and "revoked", so attackers learn nothing.
            raise AuthenticationFailed("Invalid or revoked device key.")

        # A device is not a person, so there's no user. The Device goes in `request.auth`.
        return (AnonymousUser(), device)

    def authenticate_header(self, request):
        return "Device"  # makes DRF answer 401 (not 403) when the key is missing


class IsDevice(BasePermission):
    message = "A valid device key is required."

    def has_permission(self, request, view):
        return isinstance(request.auth, Device)


class DeviceRateThrottle(SimpleRateThrottle):
    """Limit check-ins per device (not per IP: a whole school may share one IP)."""

    scope = "agent_checkin"

    def get_cache_key(self, request, view):
        if isinstance(request.auth, Device):
            return self.cache_format % {"scope": self.scope, "ident": request.auth.pk}
        return None
