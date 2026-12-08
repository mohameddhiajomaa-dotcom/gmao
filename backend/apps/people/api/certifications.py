"""API des habilitations, de l'aptitude médicale et du mode de contrôle (lot 14.2)."""

from datetime import timedelta

import django_filters
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.base import OrganisationScopedViewSet
from apps.core.models import Organisation
from apps.core.rbac import has_perm_somewhere, has_site_perm
from apps.people.api.access import CanReadEmployees, visible_employees
from apps.people.api.sensitive import remote_addr, sensitive_employee
from apps.people.models import (
    Certification,
    CertificationType,
    Employee,
    FitnessStatus,
    MedicalFitness,
    SafetyInduction,
)
from apps.people.services import certifications as services


class CertificationTypeSerializer(serializers.ModelSerializer):
    alert_days = serializers.ListField(child=serializers.IntegerField(), required=False)

    class Meta:
        model = CertificationType
        fields = [
            "id",
            "code",
            "name",
            "category",
            "standard_ref",
            "validity_months",
            "alert_days",
        ]
        read_only_fields = ["id"]
        validators = []


class ControlSerializer(serializers.Serializer):
    mode = serializers.ChoiceField(choices=["BLOCK", "WARN"])


class CertificationTypeViewSet(OrganisationScopedViewSet):
    """Types d'habilitation (référentiel de l'organisation) ; mode de contrôle de la règle 13."""

    queryset = CertificationType.objects.all()
    serializer_class = CertificationTypeSerializer
    filterset_fields = ["category"]
    search_fields = ["code", "name"]
    ordering = ["category", "code"]

    def get_required_permission(self) -> str | None:
        if self.action == "control":
            if self.request.method == "GET":
                return "people.view_certificationtype"
            return "people.change_certificationtype"
        return {
            "list": "people.view_certificationtype",
            "retrieve": "people.view_certificationtype",
            "history": "people.view_certificationtype",
            "create": "people.add_certificationtype",
            "defaults": "people.add_certificationtype",
            "update": "people.change_certificationtype",
            "partial_update": "people.change_certificationtype",
            "destroy": "people.delete_certificationtype",
        }.get(self.action)

    def _organisation(self) -> Organisation:
        return Organisation.objects.get(pk=self.get_organisation_id())

    def perform_create(self, serializer):
        serializer.instance = services.save_type(
            CertificationType(organisation=self._organisation(), **serializer.validated_data),
            actor=self.request.user,
        )

    def perform_update(self, serializer):
        row = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(row, field, value)
        services.save_type(row, actor=self.request.user)

    def perform_destroy(self, instance):
        instance.delete(user=self.request.user)

    @extend_schema(request=None, responses=CertificationTypeSerializer(many=True))
    @action(detail=False, methods=["post"])
    def defaults(self, request):
        """Crée les types de base absents (NF C 18-510, CACES, hauteur, ATEX, SST, feu)."""
        rows = services.default_types(self._organisation(), actor=request.user)
        return Response(
            CertificationTypeSerializer(rows, many=True).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=ControlSerializer, responses=ControlSerializer)
    @action(detail=False, methods=["get", "put"], pagination_class=None)
    def control(self, request):
        """Règle 13 : `BLOCK` (affectation refusée sauf forçage motivé) ou `WARN`."""
        organisation = self._organisation()
        if request.method == "PUT":
            payload = ControlSerializer(data=request.data)
            payload.is_valid(raise_exception=True)
            organisation.settings = {
                **(organisation.settings or {}),
                "certification_control": payload.validated_data["mode"],
            }
            organisation.save(update_fields=["settings"])
        mode = (organisation.settings or {}).get("certification_control", "BLOCK")
        return Response({"mode": mode})


class CertificationSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    type_code = serializers.CharField(source="certification_type.code", read_only=True)
    type_name = serializers.CharField(source="certification_type.name", read_only=True)
    days_left = serializers.SerializerMethodField()

    class Meta:
        model = Certification
        fields = [
            "id",
            "employee",
            "employee_name",
            "certification_type",
            "type_code",
            "type_name",
            "number",
            "obtained_on",
            "expires_on",
            "issuing_body",
            "days_left",
        ]
        read_only_fields = ["id"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        authenticated = user is not None and user.is_authenticated
        fields["employee"].queryset = (
            visible_employees(user) if authenticated else Employee.objects.none()
        )
        organisation_id = getattr(user, "organisation_id", None)
        fields["certification_type"].queryset = CertificationType.objects.filter(
            organisation_id=organisation_id
        )
        if isinstance(self.instance, Certification):
            fields["employee"].read_only = True
        return fields

    def get_days_left(self, row: Certification) -> int | None:
        if row.expires_on is None:
            return None
        return (row.expires_on - timezone.localdate()).days


class CertificationFilter(django_filters.FilterSet):
    expiring_within = django_filters.NumberFilter(
        method="filter_within", label="Expire sous N jours"
    )
    expired = django_filters.BooleanFilter(method="filter_expired", label="Expirée")

    class Meta:
        model = Certification
        fields = ["employee", "certification_type"]

    def filter_within(self, queryset, name, value):
        limit = timezone.localdate() + timedelta(days=int(value))
        return queryset.filter(expires_on__isnull=False, expires_on__lte=limit)

    def filter_expired(self, queryset, name, value):
        today = timezone.localdate()
        if value:
            return queryset.filter(expires_on__lt=today)
        return queryset.exclude(expires_on__lt=today)


class RenewalSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["CERTIFICATION", "MEDICAL_FITNESS", "INDUCTION"])
    id = serializers.UUIDField()
    employee = serializers.UUIDField()
    employee_name = serializers.CharField()
    label = serializers.CharField()
    expires_on = serializers.DateField()
    days_left = serializers.IntegerField()


class CertificationViewSet(viewsets.ModelViewSet):
    """Habilitations des personnes visibles ; écriture : responsable maintenance et RH."""

    permission_classes = [IsAuthenticated, CanReadEmployees]
    serializer_class = CertificationSerializer
    filterset_class = CertificationFilter
    ordering = ["expires_on"]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Certification.objects.none()
        return Certification.objects.select_related("employee", "certification_type").filter(
            employee__in=visible_employees(self.request.user)
        )

    def perform_create(self, serializer):
        serializer.instance = services.save_certification(
            Certification(**serializer.validated_data), actor=self.request.user
        )

    def perform_update(self, serializer):
        row = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(row, field, value)
        services.save_certification(row, actor=self.request.user)

    def perform_destroy(self, instance):
        services.delete_certification(instance, actor=self.request.user)

    @extend_schema(
        parameters=[
            OpenApiParameter("within", OpenApiTypes.INT, description="Jours (60)"),
            OpenApiParameter("export", str, enum=["xlsx", "csv"], description="Export (RH)"),
        ],
        responses=RenewalSerializer(many=True),
    )
    @action(detail=False, methods=["get"], pagination_class=None)
    def renewals(self, request):
        """Habilitations et aptitudes à renouveler (expirées comprises), par échéance."""
        within = int(request.query_params.get("within") or 60)
        today = timezone.localdate()
        limit = today + timedelta(days=within)
        people = visible_employees(request.user).filter(status="ACTIVE")
        rows = []
        for row in self.get_queryset().filter(
            employee__in=people, expires_on__isnull=False, expires_on__lte=limit
        ):
            rows.append(
                {
                    "kind": "CERTIFICATION",
                    "id": row.pk,
                    "employee": row.employee_id,
                    "employee_name": row.employee.full_name,
                    "label": row.certification_type.code,
                    "expires_on": row.expires_on,
                    "days_left": (row.expires_on - today).days,
                }
            )
        fitness = MedicalFitness.objects.filter(
            employee__in=people, valid_until__isnull=False, valid_until__lte=limit
        ).select_related("employee")
        for row in fitness:
            if not has_site_perm(request.user, "people.view_medicalfitness", row.employee.site_id):
                continue
            rows.append(
                {
                    "kind": "MEDICAL_FITNESS",
                    "id": row.pk,
                    "employee": row.employee_id,
                    "employee_name": row.employee.full_name,
                    "label": _("Aptitude médicale"),
                    "expires_on": row.valid_until,
                    "days_left": (row.valid_until - today).days,
                }
            )
        # Lot 23.1 : accueils sécurité (le plus récent de chaque personne et de chaque site).
        if has_perm_somewhere(request.user, "people.view_safetyinduction"):
            latest: dict = {}
            for row in SafetyInduction.objects.filter(employee__in=people).select_related(
                "employee", "site"
            ):
                key = (row.employee_id, row.site_id)
                if key not in latest or row.valid_until > latest[key].valid_until:
                    latest[key] = row
            for row in latest.values():
                if row.valid_until > limit:
                    continue
                rows.append(
                    {
                        "kind": "INDUCTION",
                        "id": row.pk,
                        "employee": row.employee_id,
                        "employee_name": row.employee.full_name,
                        "label": _("Accueil sécurité %(site)s") % {"site": row.site.code},
                        "expires_on": row.valid_until,
                        "days_left": (row.valid_until - today).days,
                    }
                )
        rows.sort(key=lambda row: (row["expires_on"], row["employee_name"]))
        file_format = request.query_params.get("export")
        if file_format in ("xlsx", "csv"):
            return self._export(rows, file_format)
        return Response(RenewalSerializer(rows, many=True).data)

    def _export(self, rows, file_format):
        from django.http import HttpResponse

        from apps.core.services.exports import ExportColumn, render

        kinds = {
            "CERTIFICATION": _("Habilitation"),
            "MEDICAL_FITNESS": _("Aptitude médicale"),
            "INDUCTION": _("Accueil sécurité"),
        }
        columns = [
            ExportColumn(_("Personne"), lambda row: row["employee_name"]),
            ExportColumn(_("Nature"), lambda row: kinds[row["kind"]]),
            ExportColumn(_("Libellé"), lambda row: row["label"]),
            ExportColumn(_("Expire le"), lambda row: row["expires_on"]),
            ExportColumn(_("Jours restants"), lambda row: row["days_left"]),
        ]
        content = render(rows, columns, file_format=file_format, sheet=_("À renouveler"))
        types = {
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "csv": "text/csv; charset=utf-8",
        }
        response = HttpResponse(content, content_type=types[file_format])
        response["Content-Disposition"] = f'attachment; filename="a-renouveler.{file_format}"'
        return response


class MedicalFitnessSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=FitnessStatus.choices, allow_null=True)
    valid_until = serializers.DateField(allow_null=True, required=False)


class MedicalFitnessView(APIView):
    """`/employees/{id}/medical-fitness/` : statut et validité seulement ; accès journalisé."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=MedicalFitnessSerializer)
    def get(self, request, pk):
        employee = sensitive_employee(request, pk, "people.view_medicalfitness")
        data = services.read_fitness(
            employee, viewer=request.user, remote_addr=remote_addr(request)
        )
        return Response(MedicalFitnessSerializer(data).data)

    @extend_schema(request=MedicalFitnessSerializer, responses=MedicalFitnessSerializer)
    def put(self, request, pk):
        employee = sensitive_employee(request, pk, "people.change_medicalfitness")
        payload = MedicalFitnessSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        row = services.set_fitness(
            employee,
            status=payload.validated_data["status"],
            valid_until=payload.validated_data.get("valid_until"),
            viewer=request.user,
            remote_addr=remote_addr(request),
        )
        data = {
            "status": row.status if row else None,
            "valid_until": row.valid_until if row else None,
        }
        return Response(MedicalFitnessSerializer(data).data)
