from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("core.urls")),
    path("api/", include("accounts.urls")),
    path("api/", include("devices.urls")),
    path("api/", include("tickets.urls")),
    path("api/", include("alerts.urls")),
]
