"""Export et anonymisation des données d'une personne (lot 24.3, SPEC 9.12, E79)."""

import json

from django.http import Http404, HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.people.api.access import visible_employees
from apps.work.services import privacy


def _employee(request, pk):
    employee = (
        visible_employees(request.user)
        .select_related("site", "job_title", "department", "team", "manager", "user")
        .filter(pk=pk)
        .first()
    )
    if employee is None:
        raise Http404
    return employee


class EmployeeExportView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="v1_employees_personal_data_export",
        responses={(200, "application/json"): OpenApiTypes.BINARY},
    )
    def get(self, request, pk):
        employee = _employee(request, pk)
        data = privacy.export(
            employee, viewer=request.user, remote_addr=request.META.get("REMOTE_ADDR")
        )
        response = HttpResponse(
            json.dumps(data, ensure_ascii=False, indent=2), content_type="application/json"
        )
        response["Content-Disposition"] = (
            f'attachment; filename="donnees-{employee.employee_number}.json"'
        )
        return response


class AnonymizeSerializer(serializers.Serializer):
    confirmation = serializers.CharField(allow_blank=True)


class AnonymizedSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    employee_number = serializers.CharField()
    full_name = serializers.CharField()
    anonymized_at = serializers.DateTimeField()


class EmployeeAnonymizeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=AnonymizeSerializer, responses=AnonymizedSerializer)
    def post(self, request, pk):
        payload = AnonymizeSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        employee = privacy.anonymize(
            _employee(request, pk),
            actor=request.user,
            confirmation=payload.validated_data["confirmation"],
            remote_addr=request.META.get("REMOTE_ADDR"),
        )
        return Response(
            {
                "id": employee.pk,
                "employee_number": employee.employee_number,
                "full_name": employee.full_name,
                "anonymized_at": employee.anonymized_at,
            }
        )
