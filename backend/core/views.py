"""
Health check endpoint: GET /api/health/

Monitoring tools (and Docker, and humans) call this to ask "is the server OK?".
It checks the two things the server depends on: the database and Redis.
"""
import redis
from django.conf import settings
from django.db import connection
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


def check_database() -> bool:
    try:
        connection.ensure_connection()
        return True
    except Exception:
        return False


def check_redis() -> bool:
    try:
        client = redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=1)
        return bool(client.ping())
    except Exception:
        return False


class HealthView(APIView):
    permission_classes = [AllowAny]  # must work without logging in
    authentication_classes = []

    def get(self, request):
        checks = {
            "database": "ok" if check_database() else "error",
            "redis": "ok" if check_redis() else "error",
        }
        healthy = all(value == "ok" for value in checks.values())
        body = {"status": "ok" if healthy else "degraded", **checks}
        # 503 = "Service Unavailable", so load balancers know to stop sending traffic.
        return Response(body, status=200 if healthy else 503)
