from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.core.models import UnitOfMeasure
from apps.work.api.nested import WorkOrderChildViewSet
from apps.work.models import WorkOrderTask
from apps.work.permissions import can_execute
from apps.work.services import tasks as services

RESULT_FIELDS = {"result", "measured_value", "comment"}


class WorkOrderTaskSerializer(serializers.ModelSerializer):
    unit_code = serializers.CharField(source="unit.code", read_only=True, allow_null=True)
    done_by_name = serializers.CharField(
        source="done_by.full_name", read_only=True, allow_null=True
    )
    is_out_of_range = serializers.BooleanField(read_only=True)
    asset_code = serializers.CharField(source="asset.code", read_only=True, allow_null=True)

    class Meta:
        model = WorkOrderTask
        fields = [
            "id",
            "sequence",
            "description",
            "asset_code",
            "result_type",
            "unit",
            "unit_code",
            "expected_min",
            "expected_max",
            "result",
            "measured_value",
            "comment",
            "done_by_name",
            "done_at",
            "is_out_of_range",
        ]
        read_only_fields = ["id", "sequence", "done_at"]

    def get_fields(self):
        fields = super().get_fields()
        work_order = self.context.get("work_order")
        fields["unit"].queryset = (
            UnitOfMeasure.objects.filter(organisation_id=work_order.organisation_id)
            if work_order is not None
            else UnitOfMeasure.objects.none()
        )
        return fields


class ReorderSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.UUIDField())


class WorkOrderTaskViewSet(WorkOrderChildViewSet):
    """Checklist d'un OT : la définir (qui modifie ou exécute l'OT) ; saisir les résultats
    (qui l'exécute), en « En cours »."""

    serializer_class = WorkOrderTaskSerializer
    related_name = "tasks"

    def perform_create(self, serializer):
        data = {
            key: value
            for key, value in serializer.validated_data.items()
            if key in services.DEFINITION_FIELDS
        }
        serializer.instance = services.add_task(
            self.get_work_order(), user=self.request.user, **data
        )

    def perform_update(self, serializer):
        data = serializer.validated_data
        task = serializer.instance
        definition = {k: v for k, v in data.items() if k in services.DEFINITION_FIELDS}
        if definition:
            task = services.update_task(task, user=self.request.user, **definition)
        if RESULT_FIELDS & set(self.request.data):
            if not can_execute(self.request.user, self.get_work_order()):
                raise PermissionDenied
            task = services.record_result(
                task,
                user=self.request.user,
                result=data.get("result") or None,
                measured_value=data.get("measured_value"),
                comment=data.get("comment", ""),
            )
        serializer.instance = task

    def perform_destroy(self, instance):
        services.delete_task(instance, user=self.request.user)

    @extend_schema(request=ReorderSerializer, responses=WorkOrderTaskSerializer(many=True))
    @action(detail=False, methods=["post"])
    def reorder(self, request, work_order_pk=None):
        payload = ReorderSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        work_order = self.get_work_order()
        services.reorder_tasks(work_order, payload.validated_data["ids"], user=request.user)
        return Response(self.get_serializer(work_order.tasks.all(), many=True).data)

    @extend_schema(request=None, responses=WorkOrderTaskSerializer)
    @action(detail=True, methods=["post"])
    def clear(self, request, work_order_pk=None, pk=None):
        if not can_execute(request.user, self.get_work_order()):
            raise PermissionDenied
        task = services.clear_result(self.get_object(), user=request.user)
        return Response(self.get_serializer(task).data)
