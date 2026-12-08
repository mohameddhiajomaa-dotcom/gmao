import django_filters
from django.db.models import Count, Q
from django.http import Http404
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.api.base import HasSitePermission, SiteScopedViewSet
from apps.core.api.exports import ExportMixin
from apps.core.models import Company, User
from apps.core.rbac import has_perm_somewhere
from apps.core.services import search
from apps.core.services.exports import ExportColumn
from apps.people.api.absences import EmployeeScheduleMixin, TeamCapacityMixin
from apps.people.api.access import (  # noqa: F401 (réexportés)
    VIEW,
    VIEW_OWN,
    VIEW_TEAM,
    CanReadEmployees,
    can_read_employees,
    visible_employees,
)
from apps.people.api.organisation import organisation_filter
from apps.people.models import ContractType, Department, Employee, JobTitle, Team, Trade
from apps.people.services import availability
from apps.people.services import employees as employee_services
from apps.people.services import teams as team_services
from apps.people.services.rates import standard_cost

READ_ACTIONS = {"list", "retrieve", "history", "export", "schedule", "organisation"}


class EmployeeTradeSerializer(serializers.Serializer):
    trade = serializers.UUIDField(source="trade_id")
    trade_code = serializers.CharField(source="trade.code")
    trade_name = serializers.CharField(source="trade.name")
    is_primary = serializers.BooleanField()


class EmployeeSerializer(serializers.ModelSerializer):
    is_absent = serializers.SerializerMethodField()
    site_code = serializers.CharField(source="site.code", read_only=True)
    full_name = serializers.CharField(read_only=True)
    job_title_name = serializers.CharField(source="job_title.name", read_only=True, allow_null=True)
    department_name = serializers.CharField(
        source="department.name", read_only=True, allow_null=True
    )
    manager_name = serializers.CharField(
        source="manager.full_name", read_only=True, allow_null=True
    )
    team_name = serializers.CharField(source="team.name", read_only=True, allow_null=True)
    user_email = serializers.CharField(source="user.email", read_only=True, allow_null=True)
    employer_company_name = serializers.CharField(
        source="employer_company.name", read_only=True, allow_null=True
    )
    is_external = serializers.BooleanField(read_only=True)
    trades = EmployeeTradeSerializer(many=True, read_only=True)
    trade_ids = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Trade.objects.none(), write_only=True, required=False
    )
    primary_trade = serializers.PrimaryKeyRelatedField(
        queryset=Trade.objects.none(), write_only=True, required=False, allow_null=True
    )
    category = serializers.ChoiceField(
        choices=Employee._meta.get_field("category").choices,
        required=False,
        allow_null=True,
        help_text=gettext_lazy("Vide à la création : catégorie de la fonction."),
    )
    standard_cost = serializers.SerializerMethodField(
        help_text=gettext_lazy(
            "Coût horaire standard du jour (métier principal × catégorie) ; "
            "null sans taux ou sans le droit de lire les coûts horaires."
        )
    )

    class Meta:
        model = Employee
        fields = [
            "id",
            "site",
            "site_code",
            "employee_number",
            "first_name",
            "last_name",
            "full_name",
            "job_title",
            "job_title_name",
            "department",
            "department_name",
            "manager",
            "manager_name",
            "team",
            "team_name",
            "hire_date",
            "contract_type",
            "category",
            "status",
            "status_changed_at",
            "work_phone",
            "work_email",
            "user",
            "user_email",
            "employer_company",
            "employer_company_name",
            "external_ref",
            "is_external",
            "trades",
            "trade_ids",
            "primary_trade",
            "standard_cost",
            "is_absent",
            "anonymized_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "status_changed_at",
            "user",
            "anonymized_at",
            "created_at",
            "updated_at",
        ]
        validators = []  # matricule en double : contrôlé par le service, sur son champ

    def get_is_absent(self, employee: Employee) -> bool:
        """Absent maintenant (calculé, non stocké : lot 13.1)."""
        flag = getattr(employee, "is_absent", None)
        return availability.is_absent(employee) if flag is None else bool(flag)

    @extend_schema_field(serializers.DecimalField(max_digits=14, decimal_places=3, allow_null=True))
    def get_standard_cost(self, employee: Employee) -> str | None:
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not has_perm_somewhere(user, "people.view_laborrate"):
            return None
        cost = standard_cost(employee, timezone.localdate())
        return None if cost is None else f"{cost:.3f}"

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        querysets = {
            "job_title": JobTitle,
            "department": Department,
            "employer_company": Company,
            "trade_ids": Trade,
            "primary_trade": Trade,
        }
        authenticated = user is not None and user.is_authenticated
        for name, model in querysets.items():
            queryset = (
                organisation_filter(model.objects.all(), user)
                if authenticated
                else (model.objects.none())
            )
            field = fields[name]
            (
                field.child_relation if hasattr(field, "child_relation") else field
            ).queryset = queryset
        fields["manager"].queryset = (
            organisation_filter(Employee.objects.all(), user)
            if authenticated
            else Employee.objects.none()
        )
        fields["team"].queryset = (
            Team.objects.filter(site__organisation_id=user.organisation_id)
            if authenticated
            else Team.objects.none()
        )
        if isinstance(self.instance, Employee):
            fields["employee_number"].read_only = True  # le matricule ne change plus
        return fields


class LinkUserSerializer(serializers.Serializer):
    user = serializers.UUIDField(allow_null=True)


class EmployeeFilter(django_filters.FilterSet):
    trade = django_filters.UUIDFilter(field_name="trades__trade")
    external = django_filters.BooleanFilter(method="filter_external")
    absent = django_filters.BooleanFilter(method="filter_absent", label="Absent maintenant")

    class Meta:
        model = Employee
        fields = [
            "site",
            "team",
            "department",
            "job_title",
            "trade",
            "contract_type",
            "category",
            "status",
            "external",
            "absent",
            "manager",
        ]

    def filter_absent(self, queryset, name, value):
        if "is_absent" not in queryset.query.annotations:
            queryset = availability.absent_now(queryset)
        return queryset.filter(is_absent=value)

    def filter_external(self, queryset, name, value):
        external = Q(contract_type=ContractType.SUBCONTRACTOR)
        return queryset.filter(external) if value else queryset.exclude(external)


EMPLOYEE_QUERYSET = Employee.objects.select_related(
    "site", "job_title", "department", "manager", "team", "user", "employer_company"
).prefetch_related("trades__trade")


def export_columns() -> list[ExportColumn]:
    return [
        ExportColumn(_("Matricule"), lambda e: e.employee_number),
        ExportColumn(_("Nom"), lambda e: e.last_name),
        ExportColumn(_("Prénom"), lambda e: e.first_name),
        ExportColumn(_("Site"), lambda e: e.site.code),
        ExportColumn(_("Fonction"), lambda e: e.job_title.name if e.job_title else ""),
        ExportColumn(_("Service"), lambda e: e.department.name if e.department else ""),
        ExportColumn(_("Équipe"), lambda e: e.team.name if e.team else ""),
        ExportColumn(_("Responsable"), lambda e: e.manager.full_name if e.manager else ""),
        ExportColumn(_("Contrat"), lambda e: e.get_contract_type_display()),
        ExportColumn(_("Catégorie"), lambda e: e.get_category_display()),
        ExportColumn(_("Statut"), lambda e: e.get_status_display()),
        ExportColumn(_("Téléphone"), lambda e: e.work_phone),
        ExportColumn(_("E-mail"), lambda e: e.work_email),
        ExportColumn(_("Métiers"), lambda e: [row.trade.code for row in e.trades.all()]),
        ExportColumn(_("Société"), lambda e: e.employer_company.name if e.employer_company else ""),
    ]


class OrgPersonSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    employee_number = serializers.CharField()
    readable = serializers.BooleanField()


class OrgPlaceSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()


class OrgDepartmentSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    head = OrgPersonSerializer(allow_null=True)


class OrgTeamSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    leader = OrgPersonSerializer(allow_null=True)
    members = OrgPersonSerializer(many=True)


class OrgTradeSerializer(serializers.Serializer):
    name = serializers.CharField()
    is_primary = serializers.BooleanField()


class OrgCalendarSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()


class OrgTodaySerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["SHIFT", "OFF", "ABSENT"])
    shift_code = serializers.CharField(allow_null=True)
    start = serializers.TimeField(allow_null=True)
    end = serializers.TimeField(allow_null=True)
    absence_kind = serializers.CharField(allow_null=True)


class EmployeeOrganisationSerializer(serializers.Serializer):
    """Bloc 2.2 : place d'une personne dans l'organisation (sans donnée sensible)."""

    site = OrgPlaceSerializer()
    department = OrgDepartmentSerializer(allow_null=True)
    team = OrgTeamSerializer(allow_null=True)
    manager = OrgPersonSerializer(allow_null=True)
    reports = OrgPersonSerializer(many=True)
    job_title = serializers.CharField(allow_null=True)
    category = serializers.CharField(allow_null=True)
    trades = OrgTradeSerializer(many=True)
    calendar = OrgCalendarSerializer(allow_null=True)
    today = OrgTodaySerializer()


class EmployeeViewSet(EmployeeScheduleMixin, ExportMixin, SiteScopedViewSet):
    """Fiches du personnel ; lecture selon le site, l'équipe dirigée ou sa propre fiche."""

    queryset = EMPLOYEE_QUERYSET
    serializer_class = EmployeeSerializer
    permission_map = {
        "create": "people.add_employee",
        "update": "people.change_employee",
        "partial_update": "people.change_employee",
        "destroy": "people.delete_employee",
        "deactivate": "people.change_employee",
        "reactivate": "people.change_employee",
        "link_user": "people.change_employee",
    }
    filterset_class = EmployeeFilter
    condition_schema = "employees"
    search_fields = ["employee_number", "first_name", "last_name"]
    ordering_fields = ["last_name", "first_name", "employee_number", "hire_date"]
    ordering = ["last_name", "first_name"]
    export_name = "personnel"

    def get_permissions(self):
        if self.action in READ_ACTIONS:
            return [IsAuthenticated(), CanReadEmployees()]
        if self.action == "me":
            return [IsAuthenticated()]
        return [IsAuthenticated(), HasSitePermission()]

    def get_required_permission(self) -> str | None:
        return self.permission_map.get(self.action)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Employee.objects.none()
        if self.action in READ_ACTIONS or self.action == "me":
            return availability.absent_now(
                EMPLOYEE_QUERYSET.filter(pk__in=visible_employees(self.request.user))
            )
        return super().get_queryset()

    def get_export_columns(self) -> list[ExportColumn]:
        return export_columns()

    def perform_create(self, serializer):
        data = dict(serializer.validated_data)
        trades = data.pop("trade_ids", [])
        serializer.instance = employee_services.create_employee(
            actor=self.request.user, trades=trades, **data
        )

    def perform_update(self, serializer):
        data = dict(serializer.validated_data)
        trades = data.pop("trade_ids", None)
        primary = data.pop("primary_trade", None)
        changes = {k: v for k, v in data.items() if k in employee_services.EDITABLE_FIELDS}
        employee_services.update_employee(
            serializer.instance,
            actor=self.request.user,
            trades=trades,
            primary_trade=primary,
            **changes,
        )

    def perform_destroy(self, instance):
        employee_services.delete_employee(instance, actor=self.request.user)

    def _respond(self, employee):
        return Response(self.get_serializer(EMPLOYEE_QUERYSET.get(pk=employee.pk)).data)

    @extend_schema(request=None, responses=EmployeeSerializer)
    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        return self._respond(employee_services.deactivate(self.get_object(), actor=request.user))

    @extend_schema(request=None, responses=EmployeeSerializer)
    @action(detail=True, methods=["post"])
    def reactivate(self, request, pk=None):
        return self._respond(employee_services.reactivate(self.get_object(), actor=request.user))

    @extend_schema(request=LinkUserSerializer, responses=EmployeeSerializer)
    @action(detail=True, methods=["post"], url_path="link-user")
    def link_user(self, request, pk=None):
        if not has_perm_somewhere(request.user, "core.view_user"):
            raise PermissionDenied
        payload = LinkUserSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        account = None
        if payload.validated_data["user"] is not None:
            account = (
                organisation_filter(User.objects.all(), request.user)
                .filter(pk=payload.validated_data["user"])
                .first()
            )
            if account is None:
                raise serializers.ValidationError({"user": [_("Compte inconnu.")]})
        employee = employee_services.link_user(self.get_object(), account, actor=request.user)
        return self._respond(employee)

    @extend_schema(responses=EmployeeOrganisationSerializer)
    @action(detail=True, methods=["get"])
    def organisation(self, request, pk=None):
        """Bloc 2.2 : site, service, équipe, hiérarchie, métiers, calendrier et poste du jour."""
        from apps.people.selectors.organisation import organisation_of

        employee = self.get_object()
        return Response(
            EmployeeOrganisationSerializer(organisation_of(employee, request.user)).data
        )

    @extend_schema(responses=EmployeeSerializer)
    @action(detail=False, methods=["get"])
    def me(self, request):
        """Fiche du personnel liée à l'utilisateur connecté, si son rôle lui permet de la lire
        (404 sinon, ou sans fiche)."""
        employee = self.get_queryset().filter(user=request.user).first()
        if employee is None:
            raise Http404
        return Response(self.get_serializer(employee).data)


class TeamSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True)
    specialty_name = serializers.CharField(source="specialty.name", read_only=True, allow_null=True)
    leader_name = serializers.CharField(source="leader.full_name", read_only=True, allow_null=True)
    member_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Team
        fields = [
            "id",
            "site",
            "site_code",
            "code",
            "name",
            "specialty",
            "specialty_name",
            "leader",
            "leader_name",
            "member_count",
        ]
        read_only_fields = ["id"]
        validators = []

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        authenticated = user is not None and user.is_authenticated
        fields["specialty"].queryset = (
            organisation_filter(Trade.objects.all(), user)
            if authenticated
            else Trade.objects.none()
        )
        fields["leader"].queryset = (
            organisation_filter(Employee.objects.all(), user)
            if authenticated
            else Employee.objects.none()
        )
        return fields


class TeamViewSet(TeamCapacityMixin, SiteScopedViewSet):
    """Équipes d'un site, avec leur spécialité, leur chef et leur effectif."""

    queryset = Team.objects.select_related("site", "specialty", "leader").annotate(
        member_count=Count("members", filter=Q(members__deleted_at__isnull=True))
    )
    serializer_class = TeamSerializer
    permission_map = {
        "list": "people.view_team",
        "retrieve": "people.view_team",
        "create": "people.add_team",
        "update": "people.change_team",
        "partial_update": "people.change_team",
        "destroy": "people.delete_team",
        "capacity": "people.view_team",
    }
    filterset_fields = ["site", "specialty"]
    search_fields = ["code", "name"]
    ordering = ["code"]

    def perform_create(self, serializer):
        serializer.instance = team_services.save_team(
            Team(**serializer.validated_data), actor=self.request.user
        )

    def perform_update(self, serializer):
        team = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(team, field, value)
        team_services.save_team(team, actor=self.request.user)

    def perform_destroy(self, instance):
        team_services.delete_team(instance, actor=self.request.user)


def register_search() -> None:
    search.register(
        search.SearchProvider(
            type="employees",
            label=gettext_lazy("Personnel"),
            permission=VIEW,
            queryset=lambda user: visible_employees(user).select_related("job_title", "site"),
            fields=("employee_number", "first_name", "last_name"),
            to_result=lambda employee: {
                "id": str(employee.id),
                "code": employee.employee_number,
                "label": employee.full_name,
                "sublabel": " · ".join(
                    part
                    for part in (
                        employee.job_title.name if employee.job_title else "",
                        employee.site.code,
                    )
                    if part
                ),
                "link": f"/employees/{employee.id}",
            },
        )
    )
