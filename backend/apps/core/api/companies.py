import re
from collections.abc import Callable

import django_filters
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from django.utils.translation import gettext as _
from django_countries.serializers import CountryFieldMixin
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.api.base import HasOrganisationPermission, OrganisationScopedViewSet
from apps.core.api.exports import ExportMixin
from apps.core.models import Company, CompanyContact, CompanyStatus, CompanyType
from apps.core.services import companies as company_services
from apps.core.services.exports import ExportColumn

CODE_PATTERN = re.compile(r"[A-Z0-9][A-Z0-9_-]{0,29}")


class CompanySerializer(CountryFieldMixin, serializers.ModelSerializer):
    code = serializers.CharField(max_length=30, required=False, allow_blank=True)
    types = serializers.ListField(
        child=serializers.ChoiceField(choices=CompanyType.choices), allow_empty=True
    )

    class Meta:
        model = Company
        fields = [
            "id",
            "code",
            "name",
            "types",
            "tax_id",
            "country",
            "is_import",
            "address",
            "phone",
            "email",
            "website",
            "status",
            "status_reason",
            "payment_terms",
            "currency",
            "incoterm",
            "min_order_amount",
            "shipping_fee",
            "manufacturing_days",
            "transport_days",
            "customs_days",
            "total_lead_time_days",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "is_import",
            "status",
            "status_reason",
            "total_lead_time_days",
            "created_at",
            "updated_at",
        ]

    def validate_types(self, value: list[str]) -> list[str]:
        value = list(dict.fromkeys(value))
        if not value:
            raise serializers.ValidationError(_("Choisissez au moins un type."))
        return value

    def validate_code(self, value: str) -> str:
        value = value.strip().upper()
        if not value:
            return value
        if not CODE_PATTERN.fullmatch(value):
            raise serializers.ValidationError(
                _("Lettres majuscules, chiffres, « - » et « _ » uniquement.")
            )
        organisation_id = self.context["request"].user.organisation_id
        others = Company.objects.filter(organisation_id=organisation_id, code=value)
        if self.instance is not None:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError(_("Un tiers avec ce code existe déjà."))
        return value

    def validate_currency(self, value: str) -> str:
        value = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", value):
            raise serializers.ValidationError(
                _("Code de devise à trois lettres attendu (ex. TND).")
            )
        return value

    def update(self, instance, validated_data):
        if validated_data.get("code") == "":
            validated_data.pop("code")
        return company_services.update_company(instance, validated_data)


class BlockSerializer(serializers.Serializer):
    reason = serializers.CharField(
        error_messages={
            "required": _("Indiquez le motif du blocage."),
            "blank": _("Indiquez le motif du blocage."),
        }
    )


class CompanyFilter(django_filters.FilterSet):
    types = django_filters.ChoiceFilter(choices=CompanyType.choices, method="filter_types")

    class Meta:
        model = Company
        fields = ["types", "status", "country", "is_import"]

    def filter_types(self, queryset, name, value):
        return queryset.filter(types__contains=[value])


# Machines liées à un tiers : fournies par l'app `assets` (core n'importe pas les apps métier).
CompanyMachinesProvider = Callable[[object, Company], list[dict]]
_company_machines: list[CompanyMachinesProvider] = []


def register_company_machines(provider: CompanyMachinesProvider) -> None:
    if provider not in _company_machines:
        _company_machines.append(provider)


class CompanyMachineSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    node_type = serializers.CharField()
    site_code = serializers.CharField()
    status = serializers.CharField()
    roles = serializers.ListField(child=serializers.CharField())


class CompanyViewSet(ExportMixin, OrganisationScopedViewSet):
    export_name = "companies"

    def get_export_columns(self) -> list[ExportColumn]:
        return [
            ExportColumn(_("Code"), lambda c: c.code),
            ExportColumn(_("Raison sociale"), lambda c: c.name),
            ExportColumn(_("Types"), lambda c: [CompanyType(t).label for t in c.types]),
            ExportColumn(_("Pays"), lambda c: c.country.name),
            ExportColumn(_("Import"), lambda c: c.is_import),
            ExportColumn(_("Statut"), lambda c: c.get_status_display()),
            ExportColumn(_("Motif du statut"), lambda c: c.status_reason),
            ExportColumn(_("Téléphone"), lambda c: c.phone),
            ExportColumn(_("Adresse e-mail"), lambda c: c.email),
            ExportColumn(_("Délai total (j)"), lambda c: c.total_lead_time_days),
        ]

    """Tiers de l'organisation et leur statut (agréé, en évaluation, bloqué)."""

    queryset = Company.objects.all()
    serializer_class = CompanySerializer
    permission_map = {
        "list": "core.view_company",
        "retrieve": "core.view_company",
        "create": "core.add_company",
        "update": "core.change_company",
        "partial_update": "core.change_company",
        "approve": "core.change_company",
        "start_evaluation": "core.change_company",
        "block": "core.change_company",
        "destroy": "core.delete_company",
        "machines": "core.view_company",
    }
    filterset_class = CompanyFilter
    search_fields = ["code", "name", "tax_id"]
    ordering_fields = ["code", "name"]
    ordering = ["name"]

    def perform_create(self, serializer):
        self.get_organisation_id()  # refuse un super-administrateur sans organisation
        data = {
            **serializer.validated_data,
            "created_by": self.request.user,
            "updated_by": self.request.user,
        }
        serializer.instance = company_services.create_company(
            organisation=self.request.user.organisation, data=data
        )

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    def _status(self, status_value: str, reason: str = ""):
        company = company_services.change_status(self.get_object(), status_value, reason=reason)
        return Response(self.get_serializer(company).data)

    @extend_schema(request=None, responses=CompanySerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._status(CompanyStatus.APPROVED)

    @extend_schema(request=None, responses=CompanySerializer)
    @action(detail=True, methods=["post"], url_path="start-evaluation")
    def start_evaluation(self, request, pk=None):
        return self._status(CompanyStatus.UNDER_EVALUATION)

    @extend_schema(request=BlockSerializer, responses=CompanySerializer)
    @action(detail=True, methods=["post"])
    def block(self, request, pk=None):
        serializer = BlockSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self._status(CompanyStatus.BLOCKED, serializer.validated_data["reason"])

    @extend_schema(responses=CompanyMachineSerializer(many=True))
    @action(detail=True, methods=["get"])
    def machines(self, request, pk=None):
        """Machines et composants liés au tiers (constructeur, intégrateur, SAV…)."""
        company = self.get_object()
        rows = [row for provider in _company_machines for row in provider(request.user, company)]
        page = self.paginate_queryset(rows)
        return self.get_paginated_response(CompanyMachineSerializer(page, many=True).data)


class CompanyContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = CompanyContact
        fields = ["id", "full_name", "role", "phone", "mobile", "email", "is_primary"]
        read_only_fields = ["id"]


COMPANY_PK = OpenApiParameter("company_pk", OpenApiTypes.UUID, OpenApiParameter.PATH)


@extend_schema_view(
    list=extend_schema(parameters=[COMPANY_PK]),
    create=extend_schema(parameters=[COMPANY_PK]),
    retrieve=extend_schema(parameters=[COMPANY_PK]),
    update=extend_schema(parameters=[COMPANY_PK]),
    partial_update=extend_schema(parameters=[COMPANY_PK]),
    destroy=extend_schema(parameters=[COMPANY_PK]),
)
class CompanyContactViewSet(viewsets.ModelViewSet):
    """Contacts d'un tiers ; mêmes droits que le tiers (lecture, modification)."""

    serializer_class = CompanyContactSerializer
    permission_classes = [IsAuthenticated, HasOrganisationPermission]

    def get_required_permission(self) -> str:
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return "core.view_company"
        return "core.change_company"

    def get_company(self) -> Company:
        if not hasattr(self, "_company"):
            companies = Company.objects.all()
            user = self.request.user
            if not (user.is_superuser and user.organisation_id is None):
                companies = companies.filter(organisation_id=user.organisation_id)
            try:
                company = companies.filter(pk=self.kwargs["company_pk"]).first()
            except (ValueError, DjangoValidationError):
                company = None  # identifiant mal formé : même réponse qu'un tiers inconnu
            if company is None:
                raise Http404
            self._company = company
        return self._company

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return CompanyContact.objects.none()
        return CompanyContact.objects.filter(company=self.get_company())

    def perform_create(self, serializer):
        contact = CompanyContact(
            company=self.get_company(),
            created_by=self.request.user,
            updated_by=self.request.user,
            **serializer.validated_data,
        )
        serializer.instance = company_services.save_contact(contact)

    def perform_update(self, serializer):
        contact = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(contact, field, value)
        contact.updated_by = self.request.user
        company_services.save_contact(contact)
