from rest_framework import serializers

from accounts.models import User
from accounts.serializers import UserSummarySerializer
from devices.models import Device

from .models import Ticket, TicketComment, TicketEvent
from .services import TRANSITIONS

# --- Reading ------------------------------------------------------------


class TicketSerializer(serializers.ModelSerializer):
    """The ticket as shown in lists."""

    reference = serializers.CharField(read_only=True)
    requester = UserSummarySerializer(read_only=True)
    assignee = UserSummarySerializer(read_only=True)
    device_hostname = serializers.CharField(source="device.hostname", read_only=True, default=None)
    sla = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = [
            "id",
            "reference",
            "title",
            "status",
            "priority",
            "category",
            "source",
            "requester",
            "assignee",
            "device",
            "device_hostname",
            "created_at",
            "updated_at",
            "resolved_at",
            "closed_at",
            "sla",
        ]
        read_only_fields = fields

    def get_sla(self, ticket):
        return ticket.sla_status()


class TicketCommentSerializer(serializers.ModelSerializer):
    author = UserSummarySerializer(read_only=True)

    class Meta:
        model = TicketComment
        fields = ["id", "author", "body", "is_internal", "created_at"]
        read_only_fields = ["id", "author", "created_at"]


class TicketEventSerializer(serializers.ModelSerializer):
    actor = serializers.CharField(source="actor.username", default=None, read_only=True)

    class Meta:
        model = TicketEvent
        fields = ["field", "old_value", "new_value", "actor", "created_at"]


class TicketDetailSerializer(TicketSerializer):
    """One ticket with everything: description, health snapshot, comments, history."""

    comments = serializers.SerializerMethodField()
    events = TicketEventSerializer(many=True, read_only=True)
    # Which statuses this ticket may move to next. The web app shows exactly
    # these, so the status rules live in ONE place (services.TRANSITIONS).
    allowed_statuses = serializers.SerializerMethodField()

    class Meta(TicketSerializer.Meta):
        fields = [*TicketSerializer.Meta.fields, "description", "device_snapshot",
                  "comments", "events", "allowed_statuses"]
        read_only_fields = fields

    def get_allowed_statuses(self, ticket):
        order = list(Ticket.Status.values)
        return sorted(TRANSITIONS[ticket.status], key=order.index)

    def get_comments(self, ticket):
        comments = ticket.comments.select_related("author")
        user = self.context["request"].user
        if not user.is_technician:
            comments = comments.filter(is_internal=False)  # staff-only notes stay hidden
        return TicketCommentSerializer(comments, many=True).data


# --- Writing ------------------------------------------------------------


class TicketCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    category = serializers.ChoiceField(choices=Ticket.Category.choices, default="other")
    device = serializers.PrimaryKeyRelatedField(
        queryset=Device.objects.filter(is_active=True), required=False, allow_null=True
    )
    # Only technicians may set these (e.g. logging a phone call for a teacher).
    # For end users the view ignores them.
    priority = serializers.ChoiceField(choices=Ticket.Priority.choices, required=False)
    requester = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True), required=False
    )


class TicketUpdateSerializer(serializers.Serializer):
    """Staff-only changes. Every field is optional (PATCH)."""

    title = serializers.CharField(max_length=200, required=False)
    status = serializers.ChoiceField(choices=Ticket.Status.choices, required=False)
    priority = serializers.ChoiceField(choices=Ticket.Priority.choices, required=False)
    category = serializers.ChoiceField(choices=Ticket.Category.choices, required=False)
    assignee = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), required=False, allow_null=True
    )
    device = serializers.PrimaryKeyRelatedField(
        queryset=Device.objects.filter(is_active=True), required=False, allow_null=True
    )


class CommentCreateSerializer(serializers.Serializer):
    body = serializers.CharField()
    is_internal = serializers.BooleanField(default=False)
