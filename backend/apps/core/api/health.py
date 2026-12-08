from django.core.cache import cache
from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


def _check_database() -> str:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return "ok"
    except Exception:  # noqa: BLE001 - un point de santé ne doit jamais lever
        return "error"


def _check_cache() -> str:
    try:
        cache.set("health:ping", "pong", timeout=5)
        return "ok" if cache.get("health:ping") == "pong" else "error"
    except Exception:  # noqa: BLE001
        return "error"


class HealthView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(exclude=True)
    def get(self, request):
        checks = {"database": _check_database(), "cache": _check_cache()}
        healthy = all(value == "ok" for value in checks.values())
        return Response(
            {"status": "ok" if healthy else "error", **checks},
            status=200 if healthy else 503,
        )
