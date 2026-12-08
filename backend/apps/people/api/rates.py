from uuid import UUID

import django_filters
from django.http import Http404
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated

from apps.core.api.base import OrganisationScopedViewSet
from apps.core.api.exports import ExportMixin
from apps.core.models import Organisation
from apps.core.rbac import has_site_perm
from apps.core.services.exports import ExportColumn
from apps.people.api.employees import visible_employees
from apps.people.api.organisation import organisation_filter
from apps.people.models import AccessAction, Employee, EmployeeRate, LaborRate, Trade
from apps.people.services import rates, sensitive


class LaborRateSerializer(serializers.ModelSerializer):
    trade_code = serializers.CharField(source="trade.code", read_only=True)
    trade_name = serializers.CharField(source="trade.name", read_only=True)
    is_current = serializers.BooleanField(read_only=True)

    class Meta:
        model = LaborRate
        fields = [
            "id",
            "trade",
            "trade_code",
            "trade_name",
            "category",
            "hourly_cost",
            "valid_from",
            "valid_to",
            "source",
            "external_ref",
            "is_current",
        ]
        read_only_fields = ["id", "valid_to"]
        validators = []  # périodes contrôlées par le service, sur `valid_from`

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        fields["trade"].queryset = (
            organisation_filter(Trade.objects.all(), user)
            if user is not None and user.is_authenticated
            else Trade.objects.none()
        )
        if isinstance(self.instance, LaborRate):
            for name in ("trade", "category", "valid_from"):  # une période ne se déplace pas
                fields[name].read_only = True
        return fields


class LaborRateFilter(django_filters.FilterSet):
    on = django_filters.DateFilter(method="filter_on", label="En vigueur à la date")
    current = django_filters.BooleanFilter(method="filter_current", label="En vigueur")

    class Meta:
        model = LaborRate
        fields = ["trade", "category", "source"]

    def filter_on(self, queryset, name, value):
        return rates.covering(queryset, value)

    def filter_current(self, queryset, name, value):
        current = rates.covering(queryset, timezone.localdate())
        return current if value else queryset.exclude(pk__in=current.values("pk"))


def _permissions(model: str) -> dict[str, str]:
    view = f"people.view_{model}"
    change = f"people.change_{model}"
    return {
        "list": view,
        "retrieve": view,
        "create": f"people.add_{model}",
        "update": change,
        "partial_update": change,
        "destroy": f"people.delete_{model}",
    }


class LaborRateViewSet(ExportMixin, OrganisationScopedViewSet):
    """Coûts horaires standard par métier et catégorie, datés et sourcés (D25)."""

    queryset = LaborRate.objects.select_related("trade")
    serializer_class = LaborRateSerializer
    permission_map = _permissions("laborrate")
    filterset_class = LaborRateFilter
    ordering = ["trade__code", "category", "-valid_from"]
    export_name = "couts-horaires"

    def get_export_columns(self) -> list[ExportColumn]:
        return [
            ExportColumn(_("Métier"), lambda rate: rate.trade.code),
            ExportColumn(_("Catégorie"), lambda rate: rate.get_category_display()),
            ExportColumn(_("Coût horaire"), lambda rate: f"{rate.hourly_cost:.3f}"),
            ExportColumn(_("Date d'effet"), lambda rate: rate.valid_from),
            ExportColumn(_("Fin"), lambda rate: rate.valid_to),
            ExportColumn(_("Source"), lambda rate: rate.get_source_display()),
            ExportColumn(_("Référence externe"), lambda rate: rate.external_ref),
        ]

    def perform_create(self, serializer):
        serializer.instance = rates.add_labor_rate(
            organisation=Organisation.objects.get(pk=self.get_organisation_id()),
            actor=self.request.user,
            **serializer.validated_data,
        )

    def perform_update(self, serializer):
        rates.update_labor_rate(
            serializer.instance, actor=self.request.user, **serializer.validated_data
        )

    def perform_destroy(self, instance):
        rates.delete_labor_rate(instance, actor=self.request.user)


class EmployeeRateSerializer(serializers.ModelSerializer):
    is_current = serializers.BooleanField(read_only=True)

    class Meta:
        model = EmployeeRate
        fields = [
            "id",
            "hourly_cost",
            "valid_from",
            "valid_to",
            "source",
            "external_ref",
            "is_current",
        ]
        read_only_fields = ["id", "valid_to"]
        validators = []

    def get_fields(self):
        fields = super().get_fields()
        if isinstance(self.instance, EmployeeRate):
            fields["valid_from"].read_only = True
        return fields


EMPLOYEE_PK = OpenApiParameter("employee_pk", OpenApiTypes.UUID, OpenApiParameter.PATH)
WRITE = {"POST": "add", "PUT": "change", "PATCH": "change", "DELETE": "delete"}


@extend_schema(parameters=[EMPLOYEE_PK])
class EmployeeRateViewSet(viewsets.ModelViewSet):
    """Taux individuels d'une personne : administrateur seulement, sur le site de la fiche."""

    serializer_class = EmployeeRateSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not getattr(self, "swagger_fake_view", False):
            self.get_employee()  # droits vérifiés avant la validation des données

    def get_employee(self) -> Employee:
        if not hasattr(self, "_employee"):
            try:
                pk = UUID(str(self.kwargs["employee_pk"]))
            except ValueError:
                raise Http404 from None
            user = self.request.user
            employee = visible_employees(user).filter(pk=pk).first()
            if employee is None:
                raise Http404
            method = self.request.method
            action = "view" if method in SAFE_METHODS else WRITE[method]
            if not has_site_perm(user, f"people.{action}_employeerate", employee.site_id):
                raise PermissionDenied
            self._employee = employee
        return self._employee

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return EmployeeRate.objects.none()
        return self.get_employee().rates.all()

    def _log(self, action: str) -> None:
        sensitive.log_access(
            viewer=self.request.user,
            employee=self.get_employee(),
            action=action,
            fields=["hourly_rate"],
            remote_addr=self.request.META.get("REMOTE_ADDR"),
        )

    def list(self, request, *args, **kwargs):
        self._log(AccessAction.VIEW)
        return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        response = super().retrieve(request, *args, **kwargs)  # 404 avant journal (défaut 47)
        self._log(AccessAction.VIEW)
        return response

    def perform_create(self, serializer):
        serializer.instance = rates.add_employee_rate(
            self.get_employee(), actor=self.request.user, **serializer.validated_data
        )
        self._log(AccessAction.UPDATE)

    def perform_update(self, serializer):
        rates.update_employee_rate(
            serializer.instance, actor=self.request.user, **serializer.validated_data
        )
        self._log(AccessAction.UPDATE)

    def perform_destroy(self, instance):
        rates.delete_employee_rate(instance, actor=self.request.user)
        self._log(AccessAction.UPDATE)
