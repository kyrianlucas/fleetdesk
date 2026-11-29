"""
ASGI entry point. ASGI lets one server handle both normal HTTP requests and
long-lived WebSocket connections (used later for the live dashboard).
"""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django_asgi_app = get_asgi_application()  # must load Django before importing Channels bits

from channels.auth import AuthMiddlewareStack  # noqa: E402
from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402

websocket_urlpatterns = []  # WebSocket routes are added in Phase 4

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": AuthMiddlewareStack(URLRouter(websocket_urlpatterns)),
    }
)
