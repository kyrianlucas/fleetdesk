from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import CheckinView, DeviceViewSet, EnrollmentTokenViewSet, EnrollView

router = DefaultRouter()
router.register("enrollment-tokens", EnrollmentTokenViewSet, basename="enrollmenttoken")
router.register("devices", DeviceViewSet, basename="device")

urlpatterns = [
    path("agent/enroll/", EnrollView.as_view(), name="agent_enroll"),
    path("agent/checkin/", CheckinView.as_view(), name="agent_checkin"),
    *router.urls,
]
