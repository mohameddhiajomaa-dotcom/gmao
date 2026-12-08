"""API des EPI, accueils sécurité et intervenants externes (SPEC 9.7, 9.8 ; lot 23.1, E78).

Lecture : les fiches visibles (`visible_employees`) et la permission de lecture du modèle ;
écriture : contrôlée par site dans `people.services.safety`."""

from datetime import timedelta

import django_filters
from django.http import Http404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.models import LookupValue, Site
from apps.core.rbac import has_perm_somewhere, has_site_perm
from apps.people.api.access import visible_employees
from apps.people.models import (
    ContractType,
    Employee,
    ExternalWorkerProfile,
    PpeIssue,
    SafetyInduction,
)
from apps.people.services import safety as services


def _require(user, perm: str) -> None:
    if not has_perm_somewhere(user, perm):
        raise PermissionDenied


# EPI


class PpeIssueSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    ppe_label = serializers.CharField(source="ppe_type.label_fr", read_only=True)
    days_left = serializers.SerializerMethodField()
    is_open = serializers.SerializerMethodField()

    class Meta:
        model = PpeIssue
        fields = [
            "id",
            "employee",
            "employee_name",
            "ppe_type",
            "ppe_label",
            "size",
            "quantity",
            "issued_on",
            "renewal_due_on",
            "returned_on",
            "replaced_by",
            "notes",
            "days_left",
            "is_open",
        ]
        read_only_fields = ["id", "returned_on", "replaced_by"]
        extra_kwargs = {"issued_on": {"required": False}, "renewal_due_on": {"required": False}}

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            fields["employee"].queryset = visible_employees(user)
            fields["ppe_type"].queryset = LookupValue.objects.filter(
                organisation_id=user.organisation_id, domain="ppe"
            )
        if isinstance(self.instance, PpeIssue):
            fields["employee"].read_only = True
            fields["ppe_type"].read_only = True
        return fields

    def get_days_left(self, row) -> int | None:
        if row.renewal_due_on is None or row.returned_on is not None:
            return None
        return (row.renewal_due_on - timezone.localdate()).days

    def get_is_open(self, row) -> bool:
        return row.returned_on is None


class PpeIssueFilter(django_filters.FilterSet):
    open = django_filters.BooleanFilter(method="filter_open")
    due_within = django_filters.NumberFilter(method="filter_due")

    class Meta:
        model = PpeIssue
        fields = ["employee", "ppe_type"]

    def filter_open(self, queryset, name, value):
        if value is None:
            return queryset
        return queryset.filter(returned_on__isnull=value)

    def filter_due(self, queryset, name, value):
        limit = timezone.localdate() + timedelta(days=int(value))
        return queryset.filter(returned_on__isnull=True, renewal_due_on__lte=limit)


class PpeDatesSerializer(serializers.Serializer):
    issued_on = serializers.DateField(required=False, allow_null=True)
    renewal_due_on = serializers.DateField(required=False, allow_null=True)


class PpeIssueViewSet(viewsets.ModelViewSet):
    """Dotations EPI des fiches visibles ; « Renouveler », « Rendre »."""

    permission_classes = [IsAuthenticated]
    serializer_class = PpeIssueSerializer
    filterset_class = PpeIssueFilter
    ordering = ["-issued_on"]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return PpeIssue.objects.none()
        _require(self.request.user, "people.view_ppeissue")
        return PpeIssue.objects.select_related("employee", "ppe_type").filter(
            employee__in=visible_employees(self.request.user)
        )

    def perform_create(self, serializer):
        data = serializer.validated_data
        serializer.instance = services.issue_ppe(
            data["employee"],
            ppe_type=data["ppe_type"],
            actor=self.request.user,
            size=data.get("size", ""),
            quantity=data.get("quantity", 1),
            issued_on=data.get("issued_on"),
            renewal_due_on=data.get("renewal_due_on"),
            notes=data.get("notes", ""),
        )

    def perform_update(self, serializer):
        serializer.instance = services.update_ppe(
            serializer.instance, actor=self.request.user, **serializer.validated_data
        )

    def perform_destroy(self, instance):
        if not has_site_perm(
            self.request.user, "people.delete_ppeissue", instance.employee.site_id
        ):
            raise PermissionDenied
        instance.delete()

    @extend_schema(request=PpeDatesSerializer, responses={201: PpeIssueSerializer})
    @action(detail=True, methods=["post"])
    def renew(self, request, pk=None):
        payload = PpeDatesSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        fresh = services.renew_ppe(
            self.get_object(),
            actor=request.user,
            issued_on=payload.validated_data.get("issued_on"),
            renewal_due_on=payload.validated_data.get("renewal_due_on"),
        )
        return Response(self.get_serializer(fresh).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=PpeIssueSerializer)
    @action(detail=True, methods=["post"], url_path="return")
    def give_back(self, request, pk=None):
        return Response(
            self.get_serializer(services.return_ppe(self.get_object(), actor=request.user)).data
        )


# Accueils sécurité


class SafetyInductionSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    site_code = serializers.CharField(source="site.code", read_only=True)
    conducted_by_name = serializers.CharField(
        source="conducted_by.full_name", read_only=True, allow_null=True
    )
    days_left = serializers.SerializerMethodField()

    class Meta:
        model = SafetyInduction
        fields = [
            "id",
            "employee",
            "employee_name",
            "site",
            "site_code",
            "completed_on",
            "valid_until",
            "conducted_by",
            "conducted_by_name",
            "notes",
            "days_left",
        ]
        read_only_fields = ["id"]
        extra_kwargs = {"valid_until": {"required": False}}

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            fields["employee"].queryset = visible_employees(user)
            fields["conducted_by"].queryset = Employee.objects.filter(
                organisation_id=user.organisation_id
            )
            fields["site"].queryset = Site.objects.filter(organisation_id=user.organisation_id)
        if isinstance(self.instance, SafetyInduction):
            fields["employee"].read_only = True
        return fields

    def get_days_left(self, row) -> int:
        return (row.valid_until - timezone.localdate()).days


class SafetyInductionFilter(django_filters.FilterSet):
    expiring_within = django_filters.NumberFilter(method="filter_within")

    class Meta:
        model = SafetyInduction
        fields = ["employee", "site"]

    def filter_within(self, queryset, name, value):
        return queryset.filter(valid_until__lte=timezone.localdate() + timedelta(days=int(value)))


class SafetyInductionViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = SafetyInductionSerializer
    filterset_class = SafetyInductionFilter
    ordering = ["-completed_on"]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return SafetyInduction.objects.none()
        _require(self.request.user, "people.view_safetyinduction")
        return SafetyInduction.objects.select_related("employee", "site", "conducted_by").filter(
            employee__in=visible_employees(self.request.user)
        )

    def perform_create(self, serializer):
        serializer.instance = services.save_induction(
            SafetyInduction(**serializer.validated_data), actor=self.request.user
        )

    def perform_update(self, serializer):
        row = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(row, field, value)
        serializer.instance = services.save_induction(row, actor=self.request.user)

    def perform_destroy(self, instance):
        if not has_site_perm(
            self.request.user, "people.delete_safetyinduction", instance.employee.site_id
        ):
            raise PermissionDenied
        instance.delete()


# Intervenants externes


class ExternalProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExternalWorkerProfile
        fields = list(services.PROFILE_FIELDS)
        extra_kwargs = {field: {"required": False} for field in services.PROFILE_FIELDS}


def _visible(request, pk) -> Employee:
    employee = visible_employees(request.user).filter(pk=pk).first()
    if employee is None:
        raise Http404
    return employee


class ExternalProfileView(APIView):
    """`/employees/{id}/external-profile/` : plan de prévention, période, badge (sous-traitants)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=ExternalProfileSerializer)
    def get(self, request, pk):
        _require(request.user, "people.view_externalworkerprofile")
        employee = _visible(request, pk)
        profile = ExternalWorkerProfile.objects.filter(employee=employee).first()
        return Response(
            ExternalProfileSerializer(profile or ExternalWorkerProfile(employee=employee)).data
        )

    @extend_schema(request=ExternalProfileSerializer, responses=ExternalProfileSerializer)
    def put(self, request, pk):
        employee = _visible(request, pk)
        payload = ExternalProfileSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        profile = services.save_external_profile(
            employee, actor=request.user, **payload.validated_data
        )
        return Response(ExternalProfileSerializer(profile).data)


class ExternalWorkerSerializer(serializers.Serializer):
    employee = serializers.UUIDField()
    employee_name = serializers.CharField()
    employee_number = serializers.CharField()
    site_code = serializers.CharField()
    status = serializers.CharField()
    induction_valid = serializers.BooleanField()
    induction_valid_until = serializers.DateField(allow_null=True)
    prevention_plan_ref = serializers.CharField()
    prevention_plan_valid_until = serializers.DateField(allow_null=True)
    intervention_start = serializers.DateField(allow_null=True)
    intervention_end = serializers.DateField(allow_null=True)
    access_badge = serializers.CharField()


class ExternalWorkerViewSet(viewsets.ViewSet):
    """Intervenants externes (personnel des prestataires) avec l'état de leur accueil sur leur
    site, de leur plan de prévention et de leur période ; `?company=` pour un tiers."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter("company", OpenApiTypes.UUID)],
        responses=ExternalWorkerSerializer(many=True),
    )
    def list(self, request):
        _require(request.user, "people.view_externalworkerprofile")
        today = timezone.localdate()
        people = (
            visible_employees(request.user)
            .filter(contract_type=ContractType.SUBCONTRACTOR)
            .select_related("site")
            .order_by("last_name", "first_name")
        )
        if request.query_params.get("company"):
            people = people.filter(employer_company_id=request.query_params["company"])
        profiles = {
            row.employee_id: row
            for row in ExternalWorkerProfile.objects.filter(employee__in=people)
        }
        rows = []
        for person in people:
            latest = (
                SafetyInduction.objects.filter(employee=person, site_id=person.site_id)
                .order_by("-valid_until")
                .first()
            )
            profile = profiles.get(person.pk) or ExternalWorkerProfile()
            rows.append(
                {
                    "employee": person.pk,
                    "employee_name": person.full_name,
                    "employee_number": person.employee_number,
                    "site_code": person.site.code,
                    "status": person.status,
                    "induction_valid": services.induction_valid(person, person.site_id, today),
                    "induction_valid_until": latest.valid_until if latest else None,
                    "prevention_plan_ref": profile.prevention_plan_ref,
                    "prevention_plan_valid_until": profile.prevention_plan_valid_until,
                    "intervention_start": profile.intervention_start,
                    "intervention_end": profile.intervention_end,
                    "access_badge": profile.access_badge,
                }
            )
        return Response(ExternalWorkerSerializer(rows, many=True).data)
