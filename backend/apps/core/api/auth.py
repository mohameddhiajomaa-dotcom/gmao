from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import update_last_login
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, NotAuthenticated, PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.api.serializers import (
    AccessTokenSerializer,
    LoginResponseSerializer,
    LoginSerializer,
    MeSerializer,
)
from apps.core.models import User


class LoginRateThrottle(SimpleRateThrottle):
    """5 essais par minute pour un couple (adresse IP, e-mail)."""

    scope = "login"

    def get_cache_key(self, request, view):
        email = str(request.data.get("email", "")).strip().lower()
        return self.cache_format % {
            "scope": self.scope,
            "ident": f"{self.get_ident(request)}:{email}",
        }


def _set_refresh_cookie(response: Response, token: str) -> None:
    cfg = settings.REFRESH_COOKIE
    response.set_cookie(
        cfg["name"],
        token,
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        httponly=True,
        secure=cfg["secure"],
        samesite=cfg["samesite"],
        path=cfg["path"],
    )


def _clear_refresh_cookie(response: Response) -> None:
    cfg = settings.REFRESH_COOKIE
    response.delete_cookie(cfg["name"], path=cfg["path"], samesite=cfg["samesite"])


def _origin_is_allowed(request) -> bool:
    origin = request.headers.get("Origin")
    if not origin:
        return True
    allowed = set(settings.CORS_ALLOWED_ORIGINS) | set(settings.CSRF_TRUSTED_ORIGINS)
    allowed.add(f"{request.scheme}://{request.get_host()}")
    return origin in allowed


class PublicAuthView(APIView):
    """Vue appelée sans jeton d'accès, dont les refus restent des 401."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get_authenticate_header(self, request) -> str:
        # Sans authentificateur, DRF transformerait les 401 en 403.
        return 'Bearer realm="api"'


class LoginView(PublicAuthView):
    throttle_classes = [LoginRateThrottle]

    @extend_schema(request=LoginSerializer, responses=LoginResponseSerializer)
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request,
            email=serializer.validated_data["email"].lower(),
            password=serializer.validated_data["password"],
        )
        if user is None:
            raise AuthenticationFailed(_("Identifiants invalides."))
        refresh = RefreshToken.for_user(user)
        update_last_login(None, user)
        response = Response({"access": str(refresh.access_token), "user": MeSerializer(user).data})
        _set_refresh_cookie(response, str(refresh))
        return response


class RefreshView(PublicAuthView):
    @extend_schema(request=None, responses=AccessTokenSerializer)
    def post(self, request):
        if not _origin_is_allowed(request):
            raise PermissionDenied(_("Origine de la requête non autorisée."))
        raw = request.COOKIES.get(settings.REFRESH_COOKIE["name"])
        if not raw:
            raise NotAuthenticated(_("Session expirée. Reconnectez-vous."))
        try:
            old = RefreshToken(raw)
        except TokenError as exc:
            raise AuthenticationFailed(_("Session expirée. Reconnectez-vous.")) from exc
        user = User.objects.filter(pk=old.get(api_settings.USER_ID_CLAIM), is_active=True).first()
        if user is None:
            raise AuthenticationFailed(_("Session expirée. Reconnectez-vous."))
        old.blacklist()
        new = RefreshToken.for_user(user)
        response = Response({"access": str(new.access_token)})
        _set_refresh_cookie(response, str(new))
        return response


class LogoutView(PublicAuthView):
    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        raw = request.COOKIES.get(settings.REFRESH_COOKIE["name"])
        if raw:
            try:
                RefreshToken(raw).blacklist()
            except TokenError:
                pass
        response = Response(status=status.HTTP_204_NO_CONTENT)
        _clear_refresh_cookie(response)
        return response
