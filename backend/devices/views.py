import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdminRole, IsTechnician
from core.pagination import StandardPagination

from .authentication import DeviceKeyAuthentication, DeviceRateThrottle, IsDevice
from .keys import hash_key
from .labels import qr_svg, render_label_sheet
from .models import Device, EnrollmentToken
from .realtime import broadcast_device
from .serializers import (
    AssetUpdateSerializer,
    CheckinSerializer,
    DeviceScanSerializer,
    DeviceSerializer,
    EnrollmentTokenSerializer,
    EnrollSerializer,
    HealthSnapshotSerializer,
)

MAX_CHART_POINTS = 150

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

            serial, notes = data.get("serial_number", "").strip(), ""
            if serial and (clash := Device.objects.filter(serial_number=serial).first()):
                # Same serial already in FleetDesk: probably a re-installed computer.
                # We don't silently merge the two (that could undo an admin's
                # "revoke"), we just flag it for a human to look at.
                notes = (f"Agent reported serial {serial}, which already belongs to "
                         f"{clash.hostname} ({clash.pk}). Possibly re-enrolled.")
                serial = ""

            device, raw_key = Device.create_with_key(
                hostname=data["hostname"],
                platform=data["platform"],
                os_version=data.get("os_version", ""),
                agent_version=data.get("agent_version", ""),
                manufacturer=data.get("manufacturer", ""),
                hardware_model=data.get("hardware_model", ""),
                serial_number=serial,
                notes=notes,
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
        # Security answers belong to the device, not to this one health report.
        security = serializer.validated_data.pop("security", None)
        if security is not None:
            security.pop("checked_at", None)
        snapshot = serializer.save(device=device)
        device.record_checkin(snapshot, security=security)
        # on_commit: only announce it once it's really saved in the database.
        transaction.on_commit(lambda: broadcast_device(device))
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


class DeviceViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """
    /api/devices/ - technicians and admins (list, view, edit asset details).

    Filters:
      ?status=red          active devices with that colour
      ?location=Library    exact location (case-insensitive)
      ?assigned_to=me | none | <user id>
      ?search=LIB          hostname, serial number or asset tag contains...
      ?warranty=expiring   warranty ends within 90 days (or already ended)
      ?active=true|false   only active / only revoked devices
    Lists come in pages: ?page=2&page_size=50 (see core/pagination.py).
    """

    http_method_names = ["get", "post", "patch", "head", "options"]
    pagination_class = StandardPagination  # ?page=2&page_size=50 (the dashboard uses the WebSocket)
    # Technicians by default. Single actions loosen (scan, mine) or tighten
    # (revoke) this with their own permission_classes.
    permission_classes = [IsTechnician]

    def get_serializer_class(self):
        if self.action in ("update", "partial_update"):
            return AssetUpdateSerializer
        return DeviceSerializer

    def get_queryset(self):
        queryset = Device.objects.select_related("latest_snapshot", "assigned_to")
        if self.action != "list":
            return queryset
        params = self.request.query_params
        wanted = params.get("status")
        if wanted in Device.Status.values:
            queryset = queryset.filter(status=wanted, is_active=True)
        if location := params.get("location"):
            queryset = queryset.filter(location__iexact=location)
        assigned = params.get("assigned_to")
        if assigned == "me":
            queryset = queryset.filter(assigned_to=self.request.user)
        elif assigned == "none":
            queryset = queryset.filter(assigned_to__isnull=True)
        elif assigned and assigned.isdigit():
            queryset = queryset.filter(assigned_to_id=int(assigned))
        if search := params.get("search", "").strip():
            queryset = queryset.filter(
                Q(hostname__icontains=search)
                | Q(serial_number__icontains=search)
                | Q(asset_tag__icontains=search)
            )
        if params.get("warranty") == "expiring":
            soon = timezone.localdate() + timedelta(days=90)
            queryset = queryset.filter(warranty_expires__lte=soon).order_by("warranty_expires")
        if params.get("active") in ("true", "false"):
            queryset = queryset.filter(is_active=params["active"] == "true")
        return queryset

    def update(self, request, *args, **kwargs):
        response = super().update(request, *args, **kwargs)
        device = self.get_object()
        transaction.on_commit(lambda: broadcast_device(device))
        # Answer with the full device, not just the fields that were edited.
        return Response(DeviceSerializer(device, context=self.get_serializer_context()).data,
                        status=response.status_code)

    @action(detail=False, methods=["get"], permission_classes=[IsAuthenticated])
    def mine(self, request):
        """GET /api/devices/mine/ - the devices assigned to me (any logged-in user)."""
        devices = Device.objects.filter(assigned_to=request.user, is_active=True)
        return Response(DeviceScanSerializer(devices, many=True).data)

    @action(detail=True, methods=["get"], permission_classes=[IsAuthenticated])
    def scan(self, request, pk=None):
        """
        GET /api/devices/<id>/scan/ - what you see after scanning a QR label.
        Staff get the full device; everyone else gets just enough to report a problem.
        """
        device = get_object_or_404(Device, pk=pk, is_active=True)
        if request.user.is_technician:
            return Response(DeviceSerializer(device).data)
        return Response(DeviceScanSerializer(device).data)

    @action(detail=True, methods=["get"])
    def qr(self, request, pk=None):
        """GET /api/devices/<id>/qr/ - the QR code as an SVG image."""
        device = self.get_object()
        return HttpResponse(qr_svg(device), content_type="image/svg+xml")

    @action(detail=False, methods=["get"])
    def labels(self, request):
        """
        GET /api/devices/labels/?ids=<uuid>,<uuid>   (or ?location=Library)
        A printable HTML sheet of QR code labels.
        """
        queryset = Device.objects.filter(is_active=True)
        if ids := request.query_params.get("ids"):
            try:
                wanted = [uuid.UUID(part.strip()) for part in ids.split(",") if part.strip()]
            except ValueError:
                return Response({"ids": "Not a valid list of device ids."}, status=400)
            queryset = queryset.filter(pk__in=wanted)
        elif location := request.query_params.get("location"):
            queryset = queryset.filter(location__iexact=location)
        return HttpResponse(render_label_sheet(queryset.order_by("location", "hostname")))

    @action(detail=False, methods=["get"])
    def summary(self, request):
        """GET /api/devices/summary/ - how many devices are green / yellow / red."""
        counts = dict(
            Device.objects.filter(is_active=True)
            .values_list("status")
            .annotate(n=Count("id"))
            .order_by()
        )
        body = {status_value: counts.get(status_value, 0) for status_value in Device.Status.values}
        body["total"] = sum(body.values())
        return Response(body)

    @action(detail=True, methods=["get"])
    def snapshots(self, request, pk=None):
        """
        GET /api/devices/<id>/snapshots/            the latest 100 health reports
        GET /api/devices/<id>/snapshots/?hours=24   the last 24 hours (1-168), thinned
            out to at most 150 points: a day at 30s is 2,880 reports, far more
            than a small chart can show, so we keep every n-th one.
        """
        device = self.get_object()
        hours = request.query_params.get("hours")
        if hours is None:
            return Response(HealthSnapshotSerializer(device.snapshots.all()[:100], many=True).data)
        if not hours.isdigit() or not 1 <= int(hours) <= 168:
            return Response({"hours": "Must be a whole number from 1 to 168."}, status=400)

        since = timezone.now() - timedelta(hours=int(hours))
        rows = list(device.snapshots.filter(received_at__gte=since).order_by("-received_at"))
        step = max(1, -(-len(rows) // MAX_CHART_POINTS))  # ceiling division
        return Response(HealthSnapshotSerializer(rows[::step], many=True).data)

    @action(detail=True, methods=["post"], permission_classes=[IsAdminRole])
    def revoke(self, request, pk=None):
        """POST /api/devices/<id>/revoke/ - e.g. the laptop was stolen."""
        device = self.get_object()
        device.is_active = False
        device.save(update_fields=["is_active"])
        transaction.on_commit(lambda: broadcast_device(device))  # dashboards drop it
        return Response(self.get_serializer(device).data)
