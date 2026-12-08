from django.http import Http404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.rbac import has_site_perm
from apps.people.api.employees import visible_employees
from apps.people.models import Employee, PersonalDataAccessLog
from apps.people.services import sensitive


def remote_addr(request) -> str | None:
    return request.META.get("REMOTE_ADDR") or None


def sensitive_employee(request, pk, perm: str) -> Employee:
    """Fiche visible (404 sinon), puis permission sensible sur son site (403 sinon)."""
    employee = visible_employees(request.user).filter(pk=pk).first()
    if employee is None:
        raise Http404
    if not has_site_perm(request.user, perm, employee.site_id):
        raise PermissionDenied
    return employee


class EmergencyContactSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150, allow_blank=True)
    relationship = serializers.CharField(max_length=50, allow_blank=True, required=False)
    phone = serializers.CharField(max_length=30, allow_blank=True)


class SensitiveDataSerializer(serializers.Serializer):
    emergency_contact = EmergencyContactSerializer(allow_null=True)


class EmployeeSensitiveView(APIView):
    """Données sensibles d'une fiche : chaque consultation et modification sont journalisées."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=SensitiveDataSerializer)
    def get(self, request, pk):
        employee = sensitive_employee(request, pk, "people.view_emergencycontact")
        data = sensitive.read_sensitive(
            employee, viewer=request.user, remote_addr=remote_addr(request)
        )
        return Response(SensitiveDataSerializer(data).data)

    @extend_schema(request=SensitiveDataSerializer, responses=SensitiveDataSerializer)
    def patch(self, request, pk):
        employee = sensitive_employee(request, pk, "people.change_emergencycontact")
        payload = SensitiveDataSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        contact = sensitive.update_emergency_contact(
            employee,
            viewer=request.user,
            remote_addr=remote_addr(request),
            **(payload.validated_data["emergency_contact"] or {}),
        )
        return Response(SensitiveDataSerializer({"emergency_contact": contact}).data)


class AccessLogSerializer(serializers.ModelSerializer):
    viewer_name = serializers.CharField(source="viewer.full_name", read_only=True, allow_null=True)

    class Meta:
        model = PersonalDataAccessLog
        fields = ["id", "viewer_name", "action", "fields", "remote_addr", "at"]


class EmployeeAccessLogView(generics.ListAPIView):
    """Qui a consulté ou modifié les données sensibles de la personne (admin, RH)."""

    serializer_class = AccessLogSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return PersonalDataAccessLog.objects.none()
        employee = sensitive_employee(
            self.request, self.kwargs["pk"], "people.view_personaldataaccesslog"
        )
        return employee.access_logs.select_related("viewer")
