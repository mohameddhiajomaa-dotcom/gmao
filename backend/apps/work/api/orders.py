from decimal import Decimal
from uuid import UUID

import django_filters
from django.db.models import (
    Count,
    DecimalField,
    F,
    OuterRef,
    Prefetch,
    Q,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import get_language, gettext_lazy
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.assets.api.assets import MachineRefSerializer
from apps.assets.models import Asset
from apps.core.api.base import SiteScopedViewSet
from apps.core.api.exports import ExportMixin
from apps.core.models import LookupValue
from apps.core.services.exports import ExportColumn
from apps.locations.models import Location
from apps.people.models import Employee, Team
from apps.work.api.closure import (
    ClosureCheckSerializer,
    ClosureSerializer,
    SignatureSerializer,
)
from apps.work.api.components import ComponentReplacementMixin
from apps.work.api.failure_triage import ClassifySerializer
from apps.work.api.labor import TimeEntrySerializer, TimerSerializer
from apps.work.api.requirements import RequirementsMixin
from apps.work.api.resources import CostsSerializer, DowntimeSerializer
from apps.work.models import (
    OPEN_STATES,
    TimeEntry,
    WorkOrder,
    WorkOrderAssignment,
    WorkOrderStatus,
    WorkRequest,
)
from apps.work.permissions import can_assign, can_change, can_execute, employee_of
from apps.work.services import closure as closure_services
from apps.work.services import cost_visibility, labor, workflow
from apps.work.services import costs as cost_services
from apps.work.services import orders as services
from apps.work.services import pdf as pdf_services

QUERYSET = (
    WorkOrder.objects.select_related(
        "site",
        "wo_type",
        "asset",
        "asset__location",
        "cost_center",
        "location",
        "parent",
        "status",
        "team",
        "lead_employee",
        "symptom",
        "pm_plan",
        "failure_class",
        "failure_problem",
        "failure_cause",
        "failure_remedy",
    )
    # Lignes de liste sans requête par OT (audit, défaut 51).
    .prefetch_related(
        "ppe",
        "loto_steps",
        Prefetch(
            "work_requests",
            queryset=WorkRequest.objects.order_by("requested_at"),
            to_attr="origin_requests",
        ),
        Prefetch(
            "time_entries",
            queryset=TimeEntry.objects.filter(ended_at__isnull=True).select_related("employee"),
            to_attr="running_entries",
        ),
    )
).annotate(
    children_count=Count("children", filter=Q(children__deleted_at__isnull=True), distinct=True),
    tasks_total=Count("tasks", distinct=True),
    tasks_done=Count("tasks", filter=~Q(tasks__result=""), distinct=True),
    actual_hours=Coalesce(
        Subquery(
            TimeEntry.objects.filter(work_order=OuterRef("pk"), ended_at__isnull=False)
            .values("work_order")
            .annotate(total=Sum("hours"))
            .values("total")
        ),
        Value(Decimal("0")),
        output_field=DecimalField(max_digits=9, decimal_places=2),
    ),
    planned_hours=Coalesce(
        Subquery(
            WorkOrderAssignment.objects.filter(work_order=OuterRef("pk"))
            .values("work_order")
            .annotate(total=Sum(F("planned_hours") * F("headcount")))
            .values("total")
        ),
        Value(Decimal("0")),
        output_field=DecimalField(max_digits=9, decimal_places=2),
    ),
)


class StatusRefSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    label = serializers.CharField()
    base_state = serializers.CharField()
    color = serializers.CharField()


class PpeRefSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    label = serializers.CharField()


class LotoDoneSerializer(serializers.Serializer):
    lock = serializers.CharField()
    unlock = serializers.CharField()


def status_ref(status: WorkOrderStatus) -> dict:
    return {
        "id": status.pk,
        "code": status.code,
        "label": status.label_for(get_language()),
        "base_state": status.base_state,
        "color": status.color,
    }


def _scoped(serializer, queryset, lookup):
    request = serializer.context.get("request")
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:  # génération du schéma
        return queryset.none()
    if user.is_superuser and user.organisation_id is None:
        return queryset
    return queryset.filter(**{lookup: user.organisation_id})


class WorkOrderSerializer(serializers.ModelSerializer):
    pm_plan_code = serializers.CharField(source="pm_plan.code", read_only=True, allow_null=True)
    symptom_label = serializers.CharField(
        source="symptom.label_fr", read_only=True, allow_null=True
    )
    site_code = serializers.CharField(source="site.code", read_only=True)
    wo_type_label = serializers.SerializerMethodField()
    wo_type_category = serializers.CharField(source="wo_type.system_category", read_only=True)
    asset_code = serializers.CharField(source="asset.code", read_only=True, allow_null=True)
    cost_center_code = serializers.CharField(
        source="cost_center.code", read_only=True, allow_null=True
    )
    asset_name = serializers.CharField(source="asset.name", read_only=True, allow_null=True)
    machine = serializers.SerializerMethodField()
    location_name = serializers.CharField(source="location.name", read_only=True, allow_null=True)
    location_path = serializers.SerializerMethodField()
    parent_code = serializers.CharField(source="parent.code", read_only=True, allow_null=True)
    children_count = serializers.IntegerField(read_only=True, default=0)
    tasks_done = serializers.IntegerField(read_only=True, default=0)
    tasks_total = serializers.IntegerField(read_only=True, default=0)
    actual_hours = serializers.DecimalField(
        max_digits=9, decimal_places=2, read_only=True, default=Decimal("0")
    )
    planned_hours = serializers.DecimalField(
        max_digits=9, decimal_places=2, read_only=True, default=Decimal("0")
    )
    running_timers = serializers.SerializerMethodField()
    employee_hours = serializers.DecimalField(
        max_digits=9, decimal_places=2, read_only=True, required=False, allow_null=True
    )
    status = serializers.SerializerMethodField()
    team_name = serializers.CharField(source="team.name", read_only=True, allow_null=True)
    lead_employee_name = serializers.CharField(
        source="lead_employee.full_name", read_only=True, allow_null=True
    )
    downtime_hours = serializers.SerializerMethodField()
    ppe = serializers.SerializerMethodField()
    ppe_ids = serializers.PrimaryKeyRelatedField(
        source="ppe",
        many=True,
        required=False,
        write_only=True,
        queryset=LookupValue.objects.none(),
    )
    loto_done = serializers.SerializerMethodField()
    failure_class_label = serializers.SerializerMethodField()
    failure_problem_label = serializers.SerializerMethodField()
    failure_cause_label = serializers.SerializerMethodField()
    failure_remedy_label = serializers.SerializerMethodField()
    failed_component_code = serializers.CharField(
        source="failed_component.code", read_only=True, allow_null=True
    )
    signature_url = serializers.SerializerMethodField()
    downtime_cost_per_hour = serializers.SerializerMethodField()
    work_request = serializers.SerializerMethodField()
    # Montants de main-d'œuvre (E56) : `null` sans `work.view_labor_cost` sur le site de l'OT.
    estimated_cost = serializers.DecimalField(
        max_digits=14, decimal_places=3, read_only=True, allow_null=True
    )
    labor_cost = serializers.DecimalField(
        max_digits=14, decimal_places=3, read_only=True, allow_null=True
    )
    total_cost = serializers.DecimalField(
        max_digits=14, decimal_places=3, read_only=True, allow_null=True
    )
    labor_cost_visible = serializers.SerializerMethodField()
    work_request_code = serializers.SerializerMethodField()
    can_change = serializers.SerializerMethodField()
    can_execute = serializers.SerializerMethodField()
    can_assign = serializers.SerializerMethodField()
    version = serializers.IntegerField(
        min_value=1,
        required=False,
        help_text=gettext_lazy("Obligatoire en modification : version lue avant de modifier."),
    )

    class Meta:
        model = WorkOrder
        fields = [
            "id",
            "site",
            "site_code",
            "code",
            "title",
            "description",
            "wo_type",
            "wo_type_label",
            "wo_type_category",
            "priority",
            "asset",
            "asset_code",
            "asset_name",
            "machine",
            "location",
            "location_name",
            "location_path",
            "parent",
            "parent_code",
            "children_count",
            "tasks_done",
            "tasks_total",
            "actual_hours",
            "planned_hours",
            "running_timers",
            "employee_hours",
            "status",
            "base_state",
            "team",
            "team_name",
            "lead_employee",
            "lead_employee_name",
            "planned_start",
            "planned_end",
            "due_date",
            "pm_plan",
            "pm_plan_code",
            "pm_due_date",
            "estimated_hours",
            "actual_start",
            "actual_end",
            "production_stopped",
            "symptom",
            "symptom_label",
            "failure_to_classify",
            "failure_observed",
            "downtime_start",
            "downtime_end",
            "downtime_hours",
            "requires_loto",
            "requires_permit",
            "ppe",
            "ppe_ids",
            "loto_done",
            "failure_class",
            "failure_class_label",
            "failure_problem",
            "failure_problem_label",
            "failure_cause",
            "failure_cause_label",
            "failure_remedy",
            "failure_remedy_label",
            "failed_component",
            "failed_component_code",
            "completion_report",
            "signed_by_name",
            "signed_at",
            "signature_url",
            "downtime_cost_per_hour",
            "estimated_cost",
            "labor_cost",
            "parts_cost",
            "service_cost",
            "total_cost",
            "production_loss",
            "labor_cost_incomplete",
            "labor_cost_visible",
            "safety_from_machine",
            "cost_center",
            "cost_center_code",
            "work_request",
            "work_request_code",
            "can_change",
            "can_execute",
            "can_assign",
            "version",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "safety_from_machine",
            "cost_center",
            "symptom",
            "failure_to_classify",
            "failure_observed",
            "pm_plan",
            "pm_due_date",
            "id",
            "site",
            "code",
            "base_state",
            "actual_start",
            "actual_end",
            "estimated_cost",
            "labor_cost",
            "parts_cost",
            "service_cost",
            "total_cost",
            "production_loss",
            "labor_cost_incomplete",
            "failure_class",
            "failure_problem",
            "failure_cause",
            "failure_remedy",
            "failed_component",
            "completion_report",
            "signed_by_name",
            "signed_at",
            "created_at",
            "updated_at",
        ]

    def get_fields(self):
        fields = super().get_fields()
        fields["wo_type"].queryset = _scoped(
            self, LookupValue.objects.filter(domain="wo_type"), "organisation_id"
        )
        fields["asset"].queryset = _scoped(self, Asset.objects.all(), "site__organisation_id")
        fields["location"].queryset = _scoped(self, Location.objects.all(), "site__organisation_id")
        fields["parent"].queryset = _scoped(self, WorkOrder.objects.all(), "organisation_id")
        fields["ppe_ids"].child_relation.queryset = _scoped(
            self, LookupValue.objects.filter(domain="ppe"), "organisation_id"
        )
        fields["team"].queryset = _scoped(self, Team.objects.all(), "site__organisation_id")
        fields["lead_employee"].queryset = _scoped(self, Employee.objects.all(), "organisation_id")
        return fields

    def validate(self, attrs):
        if self.instance is not None and "version" not in attrs:
            raise serializers.ValidationError({"version": [_("Ce champ est obligatoire.")]})
        return attrs

    def _user(self):
        return getattr(self.context.get("request"), "user", None)

    def get_labor_cost_visible(self, wo: WorkOrder) -> bool:
        user = self._user()
        return bool(user) and cost_visibility.can_see_labor(user, [wo.site_id])

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if not data.get("labor_cost_visible", True):
            for field in cost_visibility.LABOR_FIELDS:
                data[field] = None
        return data

    def get_wo_type_label(self, wo: WorkOrder) -> str:
        language = get_language() or "fr"
        if language.startswith("en") and wo.wo_type.label_en:
            return wo.wo_type.label_en
        return wo.wo_type.label_fr

    def _machine(self, wo: WorkOrder):
        """Machine racine de l'actif, mise en cache pour toute la liste (audit, défaut 51)."""
        if wo.asset_id is None:
            return None
        if not wo.asset.ancestor_ids:
            return wo.asset
        cache = self.context.setdefault("_machines", {})
        root = wo.asset.ancestor_ids[0]
        if root not in cache:
            cache[root] = Asset.all_objects.select_related("location").get(pk=root)
        return cache[root]

    @extend_schema_field(MachineRefSerializer(allow_null=True))
    def get_machine(self, wo: WorkOrder) -> dict | None:
        machine = self._machine(wo)
        if machine is None:
            return None
        return {"id": machine.pk, "code": machine.code, "name": machine.name}

    def get_location_path(self, wo: WorkOrder) -> list[str]:
        location = wo.location
        if location is None:
            machine = self._machine(wo)
            location = machine.location if machine is not None else None
        if location is None:
            return []
        cache = self.context.setdefault("_locations", {})
        missing = [pk for pk in location.ancestor_ids if pk not in cache]
        if missing:
            cache.update(Location.all_objects.in_bulk(missing))
        return [cache[pk].name for pk in location.ancestor_ids if pk in cache] + [location.name]

    @extend_schema_field(StatusRefSerializer)
    def get_status(self, wo: WorkOrder) -> dict:
        return status_ref(wo.status)

    def get_downtime_hours(self, wo: WorkOrder) -> float | None:
        hours = wo.downtime_hours
        return None if hours is None else round(hours, 2)

    @extend_schema_field(serializers.DecimalField(max_digits=14, decimal_places=3, allow_null=True))
    def get_downtime_cost_per_hour(self, wo: WorkOrder) -> str | None:
        machine = self._machine(wo)
        cost = machine.downtime_cost_per_hour if machine is not None else None
        return None if cost is None else f"{cost:.3f}"

    def _origin(self, wo: WorkOrder):
        rows = getattr(wo, "origin_requests", None)
        if rows is not None:
            return rows[0] if rows else None
        return wo.work_requests.order_by("requested_at").first()

    @extend_schema_field(serializers.UUIDField(allow_null=True))
    def get_work_request(self, wo: WorkOrder):
        origin = self._origin(wo)
        return origin.pk if origin else None

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_work_request_code(self, wo: WorkOrder):
        origin = self._origin(wo)
        return origin.code if origin else None

    @extend_schema_field(PpeRefSerializer(many=True))
    def get_ppe(self, wo: WorkOrder) -> list[dict]:
        language = get_language() or "fr"
        return [
            {
                "id": row.pk,
                "label": row.label_en
                if language.startswith("en") and row.label_en
                else row.label_fr,
            }
            for row in wo.ppe.all()
        ]

    @extend_schema_field(LotoDoneSerializer)
    def get_loto_done(self, wo: WorkOrder) -> dict:
        counts = {"LOCK": [0, 0], "UNLOCK": [0, 0]}
        for step in wo.loto_steps.all():
            counts[step.phase][1] += 1
            counts[step.phase][0] += step.done_at is not None
        return {
            "lock": f"{counts['LOCK'][0]}/{counts['LOCK'][1]}",
            "unlock": f"{counts['UNLOCK'][0]}/{counts['UNLOCK'][1]}",
        }

    def _code_label(self, code) -> str | None:
        if code is None:
            return None
        return f"{code.code} · {code.label_for(get_language())}"

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_failure_class_label(self, wo: WorkOrder) -> str | None:
        return self._code_label(wo.failure_class)

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_failure_problem_label(self, wo: WorkOrder) -> str | None:
        return self._code_label(wo.failure_problem)

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_failure_cause_label(self, wo: WorkOrder) -> str | None:
        return self._code_label(wo.failure_cause)

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_failure_remedy_label(self, wo: WorkOrder) -> str | None:
        code = wo.failure_remedy
        return None if code is None else code.label_for(get_language())

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_signature_url(self, wo: WorkOrder) -> str | None:
        if wo.signature_document_id is None:
            return None
        return f"/api/v1/documents/{wo.signature_document_id}/download/"

    def get_running_timers(self, wo: WorkOrder) -> list[str]:
        running = getattr(wo, "running_entries", None)
        if running is None:
            running = wo.time_entries.filter(ended_at__isnull=True).select_related("employee")
        return [entry.employee.full_name for entry in running]

    def get_can_change(self, wo: WorkOrder) -> bool:
        user = self._user()
        return bool(user) and not wo.is_locked and can_change(user, wo)

    def get_can_execute(self, wo: WorkOrder) -> bool:
        user = self._user()
        return bool(user) and not wo.is_locked and can_execute(user, wo)

    def get_can_assign(self, wo: WorkOrder) -> bool:
        user = self._user()
        return bool(user) and not wo.is_locked and can_assign(user, wo)


class TransitionRowSerializer(serializers.Serializer):
    to_status = serializers.UUIDField()
    code = serializers.CharField()
    label = serializers.CharField()
    base_state = serializers.CharField()
    color = serializers.CharField()
    comment_required = serializers.BooleanField()
    missing = serializers.ListField(child=serializers.CharField())


class TransitionRequestSerializer(serializers.Serializer):
    to_status = serializers.UUIDField()
    comment = serializers.CharField(allow_blank=True, required=False, default="")


class StatusHistorySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    from_status_label = serializers.CharField(allow_null=True)
    to_status_label = serializers.CharField()
    to_base_state = serializers.CharField()
    color = serializers.CharField()
    changed_by_name = serializers.CharField(allow_null=True)
    changed_at = serializers.DateTimeField()
    comment = serializers.CharField()


class ScheduleChangeSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    changed_at = serializers.DateTimeField()
    changed_by_name = serializers.CharField()
    from_employee_name = serializers.CharField()
    to_employee_name = serializers.CharField()
    from_team_name = serializers.CharField()
    to_team_name = serializers.CharField()
    from_start = serializers.DateTimeField(allow_null=True)
    to_start = serializers.DateTimeField(allow_null=True)
    due_date = serializers.DateField(allow_null=True)
    out_of_week = serializers.BooleanField()
    team_changed = serializers.BooleanField()
    reason = serializers.CharField()


class MultipleCharFilter(django_filters.BaseInFilter, django_filters.CharFilter):
    pass


class WorkOrderFilter(django_filters.FilterSet):
    base_state = MultipleCharFilter(field_name="base_state", label="États système (séparés par ,)")
    wo_type_category = django_filters.CharFilter(field_name="wo_type__system_category")
    asset = django_filters.UUIDFilter(method="filter_asset", label="Machine (et ses composants)")
    location = django_filters.UUIDFilter(
        method="filter_location", label="Emplacement (et ses descendants)"
    )
    employee = django_filters.UUIDFilter(method="filter_employee", label="Personne de l'OT")
    mine = django_filters.BooleanFilter(method="filter_mine", label="Mes OT")
    open = django_filters.BooleanFilter(method="filter_open", label="Ouverts")
    overdue = django_filters.BooleanFilter(method="filter_overdue", label="En retard")

    class Meta:
        model = WorkOrder
        fields = ["site", "status", "wo_type", "priority", "team", "lead_employee", "parent"]

    def filter_asset(self, queryset, name, value):
        asset = Asset.all_objects.filter(pk=value).first()
        if asset is None:
            return queryset.none()
        return queryset.filter(asset__path__startswith=asset.path)

    def filter_location(self, queryset, name, value):
        location = Location.all_objects.filter(pk=value).first()
        if location is None:
            return queryset.none()
        return queryset.filter(
            Q(location__path__startswith=location.path)
            | Q(asset__location__path__startswith=location.path)
        )

    @staticmethod
    def involving(employee_id) -> Q:
        """Responsable de l'OT, intervenant prévu ou personne qui y a pointé."""
        return (
            Q(lead_employee_id=employee_id)
            | Q(assignments__employee_id=employee_id)
            | Q(time_entries__employee_id=employee_id)
        )

    def filter_employee(self, queryset, name, value):
        return queryset.filter(self.involving(value)).distinct()

    def filter_mine(self, queryset, name, value):
        employee = employee_of(self.request.user)
        if employee is None:
            return queryset.none() if value else queryset
        mine = self.involving(employee.pk)
        return (queryset.filter(mine) if value else queryset.exclude(mine)).distinct()

    def filter_open(self, queryset, name, value):
        return (
            queryset.filter(base_state__in=OPEN_STATES)
            if value
            else queryset.exclude(base_state__in=OPEN_STATES)
        )

    def filter_overdue(self, queryset, name, value):
        late = Q(due_date__lt=timezone.now(), base_state__in=OPEN_STATES)
        return queryset.filter(late) if value else queryset.exclude(late)


class WorkOrderViewSet(
    RequirementsMixin, ComponentReplacementMixin, ExportMixin, SiteScopedViewSet
):
    """Ordres de travail : lecture par site ; exécution selon l'OT (E32)."""

    queryset = QUERYSET
    serializer_class = WorkOrderSerializer
    permission_map = {
        "classify_failure": "work.view_workorder",  # le service exige change_failurecode
        "list": "work.view_workorder",
        "retrieve": "work.view_workorder",
        "transitions": "work.view_workorder",
        "transition": "work.view_workorder",
        "timer_start": "work.view_workorder",
        "timer_stop": "work.view_workorder",
        "costs": "work.view_workorder",
        "downtime": "work.view_workorder",
        "closure": "work.view_workorder",
        "sign": "work.view_workorder",
        "closure_check": "work.view_workorder",
        "pdf": "work.view_workorder",
        "status_history": "work.view_workorder",
        "schedule_changes": "work.view_workorder",
        "replace_component": "work.view_workorder",  # puis can_replace
        "requirements": "work.view_workorder",  # PUT : can_change
        "replacements": "work.view_workorder",
        "replaceable_components": "work.view_workorder",
        "create": "work.add_workorder",
        "update": "work.change_workorder",
        "partial_update": "work.change_workorder",
        "destroy": "work.delete_workorder",
    }
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    filterset_class = WorkOrderFilter
    condition_schema = "work_orders"
    search_fields = ["code", "title"]
    ordering_fields = ["created_at", "priority", "due_date", "code", "planned_start"]
    ordering = ["-created_at"]
    export_name = "ordres-de-travail"

    def get_export_columns(self) -> list[ExportColumn]:
        def target(wo):
            return wo.asset.code if wo.asset_id else (wo.location.code if wo.location_id else "")

        return [
            ExportColumn(_("Code"), lambda wo: wo.code),
            ExportColumn(_("Titre"), lambda wo: wo.title),
            ExportColumn(_("Type"), lambda wo: wo.wo_type.label_fr),
            ExportColumn(_("Priorité"), lambda wo: wo.priority),
            ExportColumn(_("Statut"), lambda wo: wo.status.label_fr),
            ExportColumn(_("Site"), lambda wo: wo.site.code),
            ExportColumn(_("Cible"), target),
            ExportColumn(_("Équipe"), lambda wo: wo.team.name if wo.team_id else ""),
            ExportColumn(
                _("Responsable"),
                lambda wo: wo.lead_employee.full_name if wo.lead_employee_id else "",
            ),
            ExportColumn(_("Début prévu"), lambda wo: wo.planned_start),
            ExportColumn(_("Échéance"), lambda wo: wo.due_date),
            ExportColumn(_("Début réel"), lambda wo: wo.actual_start),
            ExportColumn(_("Fin réelle"), lambda wo: wo.actual_end),
            ExportColumn(
                _("Arrêt (h)"),
                lambda wo: None if wo.downtime_hours is None else round(wo.downtime_hours, 2),
            ),
            ExportColumn(
                _("Coût total"),
                lambda wo: (
                    f"{wo.total_cost:.3f}"
                    if cost_visibility.can_see_labor(self.request.user, [wo.site_id])
                    else ""
                ),
            ),
        ]

    def get_queryset(self):
        rows = super().get_queryset()
        employee = self.request.query_params.get("employee") if self.request else None
        if employee and self.action in {"list", "export"}:
            try:
                employee_id = UUID(employee)
            except ValueError:
                return rows
            rows = rows.annotate(
                employee_hours=Subquery(
                    TimeEntry.objects.filter(
                        work_order=OuterRef("pk"),
                        employee_id=employee_id,
                        ended_at__isnull=False,
                    )
                    .values("work_order")
                    .annotate(total=Sum("hours"))
                    .values("total")
                )
            )
        return rows

    def _respond(self, wo, status=200):
        return Response(self.get_serializer(QUERYSET.get(pk=wo.pk)).data, status=status)

    def perform_create(self, serializer):
        data = dict(serializer.validated_data)
        data.pop("version", None)
        serializer.instance = services.create_work_order(user=self.request.user, **data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return self._respond(serializer.instance, status=201)

    def perform_update(self, serializer):
        data = dict(serializer.validated_data)
        version = data.pop("version")
        changes = {key: value for key, value in data.items() if key in services.EDITABLE_FIELDS}
        serializer.instance = services.update_work_order(
            serializer.instance, expected_version=version, user=self.request.user, **changes
        )

    def update(self, request, *args, **kwargs):
        kwargs["partial"] = True
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return self._respond(serializer.instance)

    def perform_destroy(self, instance):
        services.delete_work_order(instance, user=self.request.user)

    @extend_schema(responses=TransitionRowSerializer(many=True))
    @action(detail=True, methods=["get"], pagination_class=None)
    def transitions(self, request, pk=None):
        wo = self.get_object()
        if wo.is_locked:
            return Response([])
        rows = []
        for row in workflow.available_transitions(wo, request.user):
            ref = status_ref(row["to_status"])
            rows.append(
                {
                    "to_status": ref["id"],
                    "code": ref["code"],
                    "label": ref["label"],
                    "base_state": ref["base_state"],
                    "color": ref["color"],
                    "comment_required": row["comment_required"],
                    "missing": row["missing"],
                }
            )
        return Response(TransitionRowSerializer(rows, many=True).data)

    @extend_schema(request=TransitionRequestSerializer, responses=WorkOrderSerializer)
    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        wo = self.get_object()
        payload = TransitionRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        target = WorkOrderStatus.objects.filter(
            organisation_id=wo.organisation_id, pk=payload.validated_data["to_status"]
        ).first()
        if target is None:
            raise serializers.ValidationError({"to_status": [_("Statut inconnu.")]})
        wo = workflow.apply_transition(
            wo, to_status=target, user=request.user, comment=payload.validated_data["comment"]
        )
        return self._respond(wo)

    @extend_schema(responses=StatusHistorySerializer(many=True))
    @action(detail=True, methods=["get"], url_path="status-history", pagination_class=None)
    def status_history(self, request, pk=None):
        wo = self.get_object()
        language = get_language()
        rows = [
            {
                "id": row.pk,
                "from_status_label": row.from_status.label_for(language)
                if row.from_status_id
                else None,
                "to_status_label": row.to_status.label_for(language),
                "to_base_state": row.to_status.base_state,
                "color": row.to_status.color,
                "changed_by_name": row.changed_by.full_name if row.changed_by_id else None,
                "changed_at": row.changed_at,
                "comment": row.comment,
            }
            for row in wo.status_history.select_related("from_status", "to_status", "changed_by")
        ]
        return Response(StatusHistorySerializer(rows, many=True).data)

    @extend_schema(responses=ScheduleChangeSerializer(many=True))
    @action(detail=True, methods=["get"], url_path="schedule-changes", pagination_class=None)
    def schedule_changes(self, request, pk=None):
        """Déplacements du planning confirmés (bloc 6.2) : hors semaine d'échéance, équipe."""
        wo = self.get_object()
        rows = [
            {
                "id": row.pk,
                "changed_at": row.changed_at,
                "changed_by_name": row.changed_by.full_name if row.changed_by_id else "",
                "from_employee_name": row.from_employee.full_name if row.from_employee_id else "",
                "to_employee_name": row.to_employee.full_name if row.to_employee_id else "",
                "from_team_name": row.from_team.name if row.from_team_id else "",
                "to_team_name": row.to_team.name if row.to_team_id else "",
                "from_start": row.from_start,
                "to_start": row.to_start,
                "due_date": row.due_date,
                "out_of_week": row.out_of_week,
                "team_changed": row.team_changed,
                "reason": row.reason,
            }
            for row in wo.schedule_changes.select_related(
                "changed_by", "from_employee", "to_employee", "from_team", "to_team"
            )
        ]
        return Response(ScheduleChangeSerializer(rows, many=True).data)

    def _timer(self, request, start: bool):
        wo = self.get_object()
        if not can_execute(request.user, wo):
            raise PermissionDenied
        payload = TimerSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        employee = None
        employee_id = payload.validated_data.get("employee")
        if employee_id is not None:
            employee = Employee.objects.filter(
                pk=employee_id, organisation_id=wo.organisation_id
            ).first()
            if employee is None:
                raise serializers.ValidationError({"employee": [_("Personne inconnue.")]})
        run = labor.start_timer if start else labor.stop_timer
        entry = run(wo, user=request.user, employee=employee)
        data = TimeEntrySerializer(entry, context={"work_order": wo}).data
        return Response(data, status=201 if start else 200)

    @extend_schema(request=TimerSerializer, responses={201: TimeEntrySerializer})
    @action(detail=True, methods=["post"], url_path="timer/start")
    def timer_start(self, request, pk=None):
        return self._timer(request, start=True)

    @extend_schema(request=TimerSerializer, responses=TimeEntrySerializer)
    @action(detail=True, methods=["post"], url_path="timer/stop")
    def timer_stop(self, request, pk=None):
        return self._timer(request, start=False)

    @extend_schema(responses=CostsSerializer)
    @action(detail=True, methods=["get"], pagination_class=None)
    def costs(self, request, pk=None):
        work_order = self.get_object()
        summary = cost_services.summary(work_order)
        visible = cost_visibility.can_see_labor(request.user, [work_order.site_id])
        if not visible:
            summary["planned"] = cost_visibility.mask_block(summary["planned"])
            summary["actual"] = cost_visibility.mask_block(summary["actual"])
        return Response(CostsSerializer({**summary, "labor_cost_visible": visible}).data)

    @extend_schema(request=DowntimeSerializer, responses=WorkOrderSerializer)
    @action(detail=True, methods=["patch"])
    def downtime(self, request, pk=None):
        wo = self.get_object()
        if not (can_change(request.user, wo) or can_execute(request.user, wo)):
            raise PermissionDenied
        payload = DowntimeSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        wo = services.update_downtime(
            wo,
            user=request.user,
            production_stopped=data["production_stopped"],
            downtime_start=data.get("downtime_start"),
            downtime_end=data.get("downtime_end"),
        )
        return self._respond(wo)

    def _can_close_out(self, request, wo) -> None:
        if not (can_change(request.user, wo) or can_execute(request.user, wo)):
            raise PermissionDenied

    @extend_schema(request=ClosureSerializer, responses=WorkOrderSerializer)
    @action(detail=True, methods=["patch"])
    def closure(self, request, pk=None):
        wo = self.get_object()
        self._can_close_out(request, wo)
        payload = ClosureSerializer(data=request.data, context={"work_order": wo})
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        version = data.pop("version")
        wo, cleared = closure_services.save_closure(
            wo, user=request.user, expected_version=version, **data
        )
        response = self._respond(wo)
        response["X-Signature-Cleared"] = "1" if cleared else "0"
        return response

    @extend_schema(request=ClassifySerializer, responses=WorkOrderSerializer)
    @action(detail=True, methods=["post"], url_path="classify-failure")
    def classify_failure(self, request, pk=None):
        """Bloc 1 : classe une défaillance « à classer » (même clôturée)."""
        from django.core.exceptions import ValidationError as DjangoValidationError
        from rest_framework.exceptions import ValidationError

        from apps.work.services import failure_triage

        wo = self.get_object()
        payload = ClassifySerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        try:
            wo = failure_triage.classify(
                wo,
                user=request.user,
                problem=data["failure_problem"],
                cause=data["failure_cause"],
                remedy=data["failure_remedy"],
                add_synonym=data["add_synonym"],
            )
        except DjangoValidationError as error:
            raise ValidationError(error.message_dict) from None
        return self._respond(wo)

    @extend_schema(request=SignatureSerializer, responses=WorkOrderSerializer)
    @action(detail=True, methods=["post"])
    def sign(self, request, pk=None):
        wo = self.get_object()
        self._can_close_out(request, wo)
        payload = SignatureSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        wo = closure_services.sign(
            wo,
            user=request.user,
            name=payload.validated_data["name"],
            image=payload.validated_data["image"],
        )
        return self._respond(wo)

    @extend_schema(responses=ClosureCheckSerializer(many=True))
    @action(detail=True, methods=["get"], url_path="closure-check", pagination_class=None)
    def closure_check(self, request, pk=None):
        rows = closure_services.closure_check(self.get_object())
        return Response(ClosureCheckSerializer(rows, many=True).data)

    @extend_schema(responses={(200, "application/pdf"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"], pagination_class=None)
    def pdf(self, request, pk=None):
        wo = self.get_object()
        language = (get_language() or "fr")[:2]
        content = pdf_services.work_order_pdf(wo, language=language)
        response = HttpResponse(content, content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="{wo.code}.pdf"'
        return response
