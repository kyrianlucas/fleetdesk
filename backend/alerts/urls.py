from rest_framework.routers import DefaultRouter

from .views import AlertRuleViewSet

router = DefaultRouter()
router.register("alert-rules", AlertRuleViewSet, basename="alertrule")

urlpatterns = router.urls
