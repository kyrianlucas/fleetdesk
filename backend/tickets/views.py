"""
/api/tickets/

  End users:    create tickets, see and comment on THEIR OWN tickets
  Technicians:  see all tickets, change status/priority/assignee, internal notes

Tickets are never deleted (they're a record of work done). They get closed.
"""
import uuid

from django.db.models import Q
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from core.pagination import StandardPagination

from . import services
from .models import Ticket
from .serializers import (
    CommentCreateSerializer,
    TicketCommentSerializer,
    TicketCreateSerializer,
    TicketDetailSerializer,
    TicketSerializer,
    TicketUpdateSerializer,
)

ORDERINGS = {
    "newest": "-created_at",
    "oldest": "created_at",
    "sla": "sla_due_at",  # most urgent first
    "priority": "priority",  # p1 < p2 < ... alphabetically, handy
}


class TicketViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    http_method_names = ["get", "post", "patch", "head", "options"]  # no PUT, no DELETE
    pagination_class = StandardPagination  # ?page=2&page_size=50

    def get_queryset(self):
        user = self.request.user
        queryset = Ticket.objects.select_related("requester", "assignee", "device")
        if not user.is_technician:
            # End users only ever see their own tickets. Other tickets give 404,
            # so they can't even find out which ticket numbers exist.
            queryset = queryset.filter(requester=user)
        return self._apply_filters(queryset)

    def _apply_filters(self, queryset):
        """
        ?status=new,open   ?priority=p1   ?open=true
        ?assignee=me | none | <user id>   ?sla=breached   ?ordering=sla
        ?search=printer | FD-00042 | 42   ?device=<device id>
        """
        params = self.request.query_params
        if device := params.get("device"):
            try:
                queryset = queryset.filter(device_id=uuid.UUID(device))
            except ValueError:
                queryset = queryset.none()  # not a valid device id: nothing matches
        if search := params.get("search", "").strip():
            text_match = Q(title__icontains=search) | Q(description__icontains=search)
            # "FD-00042" or "42" also finds ticket 42.
            number = search.upper().removeprefix("FD-").lstrip("0") or "0"
            if number.isdigit():
                text_match |= Q(pk=int(number))
            queryset = queryset.filter(text_match)
        if statuses := params.get("status"):
            queryset = queryset.filter(status__in=statuses.split(","))
        if priority := params.get("priority"):
            queryset = queryset.filter(priority__in=priority.split(","))
        if params.get("open") == "true":
            queryset = queryset.filter(status__in=Ticket.OPEN_STATUSES)
        assignee = params.get("assignee")
        if assignee == "me":
            queryset = queryset.filter(assignee=self.request.user)
        elif assignee == "none":
            queryset = queryset.filter(assignee__isnull=True)
        elif assignee and assignee.isdigit():
            queryset = queryset.filter(assignee_id=int(assignee))
        if params.get("sla") == "breached":
            # On-hold tickets are paused, so they can't be breached right now.
            queryset = queryset.filter(
                status__in=[Ticket.Status.NEW, Ticket.Status.OPEN],
                sla_due_at__lt=timezone.now(),
            )
        return queryset.order_by(ORDERINGS.get(params.get("ordering"), "-created_at"))

    def get_serializer_class(self):
        if self.action == "retrieve":
            return TicketDetailSerializer
        return TicketSerializer

    def _detail(self, ticket, code=status.HTTP_200_OK):
        ticket.refresh_from_db()
        data = TicketDetailSerializer(ticket, context=self.get_serializer_context()).data
        return Response(data, status=code)

    def create(self, request, *args, **kwargs):
        serializer = TicketCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = request.user

        if user.is_technician:
            requester = data.get("requester", user)
            priority = data.get("priority", Ticket.Priority.P3)
        else:
            # End users can't pick a priority or file tickets as someone else.
            # IT decides the priority when it triages the ticket.
            requester, priority = user, Ticket.Priority.P3

        ticket = services.create_ticket(
            title=data["title"],
            description=data["description"],
            category=data["category"],
            device=data.get("device"),
            requester=requester,
            created_by=user,
            priority=priority,
        )
        return self._detail(ticket, status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        if not request.user.is_technician:
            raise PermissionDenied("Only technicians and admins can change tickets.")
        ticket = self.get_object()
        serializer = TicketUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.update_ticket(ticket, actor=request.user, **serializer.validated_data)
        except services.TicketError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return self._detail(ticket)

    @action(detail=True, methods=["get", "post"])
    def comments(self, request, pk=None):
        """GET/POST /api/tickets/<id>/comments/"""
        ticket = self.get_object()  # end users get 404 for tickets that aren't theirs
        is_staff = request.user.is_technician

        if request.method == "GET":
            comments = ticket.comments.select_related("author")
            if not is_staff:
                comments = comments.filter(is_internal=False)
            return Response(TicketCommentSerializer(comments, many=True).data)

        serializer = CommentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            comment = services.add_comment(
                ticket,
                author=request.user,
                body=serializer.validated_data["body"],
                # Only staff can write internal notes.
                internal=serializer.validated_data["is_internal"] and is_staff,
            )
        except services.TicketError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(TicketCommentSerializer(comment).data, status=status.HTTP_201_CREATED)
