from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.permissions import IsAdminRole, IsTechnician

from .models import AlertRule
from .serializers import AlertIncidentSerializer, AlertRuleSerializer


class AlertRuleViewSet(viewsets.ModelViewSet):
    """
    /api/alert-rules/
      technicians: see the rules and their incidents
      admins:      create, change, switch off or delete rules
    """

    queryset = AlertRule.objects.all()
    serializer_class = AlertRuleSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve", "incidents"):
            return [IsTechnician()]
        return [IsAdminRole()]

    @action(detail=True, methods=["get"])
    def incidents(self, request, pk=None):
        """GET /api/alert-rules/<id>/incidents/ - the latest 100 times this rule fired."""
        rule = self.get_object()
        recent = rule.incidents.select_related("device", "ticket")[:100]
        return Response(AlertIncidentSerializer(recent, many=True).data)
