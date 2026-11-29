from datetime import timedelta

from django.conf import settings
from django.db import transaction
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdminRole, IsTechnician

from .authentication import DeviceKeyAuthentication, DeviceRateThrottle, IsDevice
from .keys import hash_key
from .models import Device, EnrollmentToken
from .serializers import (
    CheckinSerializer,
    DeviceSerializer,
    EnrollmentTokenSerializer,
    EnrollSerializer,
    HealthSnapshotSerializer,
)

# =======================================================================
# Endpoints the AGENT calls
# =======================================================================


class EnrollView(APIView):
    """
    POST /api/agent/enroll/
    Trade an enrollment token for a permanent, unique device key.
    """

    authentication_classes = []  # the enrollment token in the body IS the proof
    permission_classes = [AllowAny]
    throttle_scope = "agent_enroll"  # slows down anyone guessing tokens

    def post(self, request):
        serializer = EnrollSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        with transaction.atomic():
            # select_for_update locks the token row, so two agents enrolling at the
            # same moment can't both squeeze past a "max uses" limit.
            token = (
                EnrollmentToken.objects.select_for_update()
                .filter(token_hash=hash_key(data["enrollment_token"]))
                .first()
            )
            if token is None or not token.is_usable:
                return Response(
                    {"detail": "Invalid, expired or used-up enrollment token."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            token.use_count += 1
            token.save(update_fields=["use_count"])

            device, raw_key = Device.create_with_key(
                hostname=data["hostname"],
                platform=data["platform"],
                os_version=data.get("os_version", ""),
                agent_version=data.get("agent_version", ""),
                enrolled_via=token,
            )

        return Response(
            {
                "device_id": str(device.id),
                "device_key": raw_key,  # shown once, the agent must save it
                "checkin_interval_seconds": settings.AGENT_CHECKIN_INTERVAL_SECONDS,
            },
            status=status.HTTP_201_CREATED,
        )


class CheckinView(APIView):
    """
    POST /api/agent/checkin/   (header: Authorization: Device <device_key>)
    Store one health report.
    """

    authentication_classes = [DeviceKeyAuthentication]
    permission_classes = [IsDevice]
    throttle_classes = [DeviceRateThrottle]

    def post(self, request):
        device = request.auth
        serializer = CheckinSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        snapshot = serializer.save(device=device)
        device.record_checkin(snapshot)
        return Response(
            {"status": "ok", "checkin_interval_seconds": settings.AGENT_CHECKIN_INTERVAL_SECONDS},
            status=status.HTTP_201_CREATED,
        )


# =======================================================================
# Endpoints STAFF call (logged in with JWT)
# =======================================================================


class EnrollmentTokenViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """/api/enrollment-tokens/ - admins only."""

    queryset = EnrollmentToken.objects.select_related("created_by")
    serializer_class = EnrollmentTokenSerializer
    permission_classes = [IsAdminRole]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token, raw = EnrollmentToken.create_token(
            name=serializer.validated_data["name"],
            created_by=request.user,
            expires_in=timedelta(days=serializer.validated_data["expires_in_days"]),
            max_uses=serializer.validated_data.get("max_uses"),
        )
        body = self.get_serializer(token).data
        body["token"] = raw  # the ONLY time the full token is ever shown
        return Response(body, status=status.HTTP_201_CREATED)

    def destroy(self, request, *args, **kwargs):
        # Revoke rather than delete, so we keep a record of which token enrolled which device.
        token = self.get_object()
        token.revoked = True
        token.save(update_fields=["revoked"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class DeviceViewSet(viewsets.ReadOnlyModelViewSet):
    """/api/devices/ - technicians and admins."""

    queryset = Device.objects.select_related("latest_snapshot")
    serializer_class = DeviceSerializer
    permission_classes = [IsTechnician]

    @action(detail=True, methods=["get"])
    def snapshots(self, request, pk=None):
        """GET /api/devices/<id>/snapshots/ - the latest 100 health reports."""
        device = self.get_object()
        recent = device.snapshots.all()[:100]
        return Response(HealthSnapshotSerializer(recent, many=True).data)

    @action(detail=True, methods=["post"], permission_classes=[IsAdminRole])
    def revoke(self, request, pk=None):
        """POST /api/devices/<id>/revoke/ - e.g. the laptop was stolen."""
        device = self.get_object()
        device.is_active = False
        device.save(update_fields=["is_active"])
        return Response(self.get_serializer(device).data)
