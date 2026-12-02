from rest_framework import generics, status, viewsets
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .models import User
from .permissions import IsAdminRole, IsTechnician
from .serializers import MeSerializer, UserSerializer


class LoginView(TokenObtainPairView):
    """POST username + password, get back an access token and a refresh token."""

    throttle_scope = "login"  # limits password guessing (see REST_FRAMEWORK settings)


class SafeTokenRefreshSerializer(TokenRefreshSerializer):
    """
    The library looks up the token's user while refreshing. If that user has
    been DELETED (e.g. in the admin site), it crashes with a 500 error. A token
    for a user who doesn't exist is simply an invalid token: answer 401.
    """

    def validate(self, attrs):
        try:
            return super().validate(attrs)
        except User.DoesNotExist as exc:
            raise InvalidToken("The user for this token no longer exists.") from exc


class RefreshView(TokenRefreshView):
    """POST a refresh token, get a new access token (and a new refresh token)."""

    serializer_class = SafeTokenRefreshSerializer


class MeView(generics.RetrieveAPIView):
    """GET /api/auth/me/ - who am I, and what's my role?"""

    serializer_class = MeSerializer

    def get_object(self):
        return self.request.user


class UserViewSet(viewsets.ModelViewSet):
    """
    /api/users/
      - technicians and admins can list users (needed to assign tickets later)
      - only admins can create, edit or deactivate users
    """

    queryset = User.objects.order_by("username")
    serializer_class = UserSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsTechnician()]
        return [IsAdminRole()]

    def destroy(self, request, *args, **kwargs):
        # IT best practice: deactivate accounts instead of deleting them, so
        # ticket history ("who reported this?") stays intact.
        user = self.get_object()
        if user == request.user:
            return Response(
                {"detail": "You cannot deactivate your own account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.is_active = False
        user.save(update_fields=["is_active"])
        return Response(status=status.HTTP_204_NO_CONTENT)
