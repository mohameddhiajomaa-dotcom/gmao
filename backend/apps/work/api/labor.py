from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from rest_framework.response import Response

from apps.people.models import Employee, Trade
from apps.work.api.nested import WorkOrderChildViewSet
from apps.work.models import TimeEntry, WorkOrderAssignment
from apps.work.permissions import can_assign, can_execute
from apps.work.services import cost_visibility
from apps.work.services import labor as services


def _labor_visible(serializer, work_order) -> bool:
    user = getattr(serializer.context.get("request"), "user", None)
    return user is not None and cost_visibility.can_see_labor(user, [work_order.site_id])


def _organisation_rows(serializer, model):
    work_order = serializer.context.get("work_order")
    if work_order is None:  # génération du schéma
        return model.objects.none()
    return model.objects.filter(organisation_id=work_order.organisation_id)


class WorkOrderAssignmentSerializer(serializers.ModelSerializer):
    trade_name = serializers.CharField(source="trade.name", read_only=True)
    employee_name = serializers.CharField(
        source="employee.full_name", read_only=True, allow_null=True
    )
    planned_cost = serializers.SerializerMethodField()
    warnings = serializers.SerializerMethodField()
    checks = serializers.ListField(child=serializers.CharField(), read_only=True)
    override_reason = serializers.CharField(required=False, allow_blank=True)
    overridden_by_name = serializers.CharField(
        source="overridden_by.full_name", read_only=True, allow_null=True
    )

    class Meta:
        model = WorkOrderAssignment
        fields = [
            "id",
            "trade",
            "trade_name",
            "employee",
            "employee_name",
            "planned_hours",
            "headcount",
            "scheduled_start",
            "scheduled_end",
            "to_reassign",
            "to_reassign_reason",
            "check_result",
            "checks",
            "override_reason",
            "overridden_by_name",
            "planned_cost",
            "warnings",
        ]
        read_only_fields = ["id", "to_reassign", "to_reassign_reason", "check_result", "checks"]

    def get_fields(self):
        fields = super().get_fields()
        fields["trade"].queryset = _organisation_rows(self, Trade)
        fields["employee"].queryset = _organisation_rows(self, Employee)
        return fields

    @extend_schema_field(serializers.DecimalField(max_digits=14, decimal_places=3, allow_null=True))
    def get_planned_cost(self, assignment: WorkOrderAssignment) -> str | None:
        if not _labor_visible(self, assignment.work_order):
            return None
        cost = services.planned_cost(assignment)
        return None if cost is None else f"{cost:.3f}"

    def get_warnings(self, assignment: WorkOrderAssignment) -> list[str]:
        return self.context.get("warnings", {}).get(assignment.pk, [])


class WorkOrderAssignmentViewSet(WorkOrderChildViewSet):
    """Main d'œuvre prévue ; le chef d'équipe réaffecte sur les OT de son équipe."""

    serializer_class = WorkOrderAssignmentSerializer
    related_name = "assignments"

    def can_write(self, work_order) -> bool:
        return can_assign(self.request.user, work_order)

    def get_queryset(self):
        return super().get_queryset().select_related("trade", "employee")

    def _save(self, assignment, status, override_reason=""):
        assignment, warnings = services.save_assignment(
            assignment, user=self.request.user, override_reason=override_reason
        )
        context = self.get_serializer_context()
        context["warnings"] = {assignment.pk: warnings}
        return Response(
            WorkOrderAssignmentSerializer(assignment, context=context).data, status=status
        )

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        reason = data.pop("override_reason", "")
        assignment = WorkOrderAssignment(work_order=self.get_work_order(), **data)
        return self._save(assignment, 201, reason)

    def partial_update(self, request, *args, **kwargs):
        assignment = self.get_object()
        serializer = self.get_serializer(assignment, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        reason = data.pop("override_reason", "")
        for field, value in data.items():
            setattr(assignment, field, value)
        return self._save(assignment, 200, reason)

    def perform_destroy(self, instance):
        services.delete_assignment(instance, user=self.request.user)


class TimeEntrySerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    is_running = serializers.BooleanField(read_only=True)

    class Meta:
        model = TimeEntry
        fields = [
            "id",
            "employee",
            "employee_name",
            "started_at",
            "ended_at",
            "hours",
            "hourly_rate",
            "cost",
            "rate_basis",
            "origin",
            "comment",
            "is_running",
        ]
        read_only_fields = ["id", "ended_at", "hourly_rate", "cost", "rate_basis", "origin"]

    def get_fields(self):
        fields = super().get_fields()
        fields["employee"].queryset = _organisation_rows(self, Employee)
        if isinstance(self.instance, TimeEntry):
            fields["employee"].read_only = True
        return fields

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if not _labor_visible(self, instance.work_order):
            data["hourly_rate"] = data["cost"] = None
        return data


class TimeEntryViewSet(WorkOrderChildViewSet):
    """Pointages d'un OT : saisie manuelle ; le chronomètre passe par l'OT (`timer/`)."""

    serializer_class = TimeEntrySerializer
    related_name = "time_entries"

    def can_write(self, work_order) -> bool:
        return can_execute(self.request.user, work_order)

    def get_queryset(self):
        return super().get_queryset().select_related("employee")

    def perform_create(self, serializer):
        data = serializer.validated_data
        serializer.instance = services.add_time_entry(
            self.get_work_order(),
            user=self.request.user,
            employee=data["employee"],
            started_at=data.get("started_at"),
            hours=data.get("hours"),
            comment=data.get("comment", ""),
        )

    def perform_update(self, serializer):
        changes = {
            key: value
            for key, value in serializer.validated_data.items()
            if key in services.EDITABLE_ENTRY_FIELDS
        }
        serializer.instance = services.update_time_entry(
            serializer.instance, user=self.request.user, **changes
        )

    def perform_destroy(self, instance):
        services.delete_time_entry(instance, user=self.request.user)


class TimerSerializer(serializers.Serializer):
    employee = serializers.UUIDField(required=False, allow_null=True)
