from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.work.api.nested import WorkOrderChildViewSet
from apps.work.models import LotoStep, WorkPermit
from apps.work.services import safety as services


class WorkPermitSerializer(serializers.ModelSerializer):
    issued_by_name = serializers.CharField(
        source="issued_by.full_name", read_only=True, allow_null=True
    )
    is_valid_now = serializers.BooleanField(read_only=True)

    class Meta:
        model = WorkPermit
        fields = [
            "id",
            "permit_type",
            "number",
            "status",
            "issued_by_name",
            "issued_at",
            "valid_from",
            "valid_to",
            "conditions",
            "is_valid_now",
        ]
        read_only_fields = ["id", "status", "issued_at"]


class LotoStepSerializer(serializers.ModelSerializer):
    done_by_name = serializers.CharField(
        source="done_by.full_name", read_only=True, allow_null=True
    )
    verified_by_name = serializers.CharField(
        source="verified_by.full_name", read_only=True, allow_null=True
    )
    # Lot 19.1 : point du plan d'usine (lecture), pour « Voir sur le plan ».
    safety_point_code = serializers.CharField(
        source="safety_point.code", read_only=True, allow_null=True, default=None
    )
    floor_plan = serializers.UUIDField(
        source="safety_point.floor_plan_id", read_only=True, allow_null=True, default=None
    )

    class Meta:
        model = LotoStep
        fields = [
            "id",
            "phase",
            "sequence",
            "isolation_point",
            "energy_type",
            "instruction",
            "done_by_name",
            "done_at",
            "verified_by_name",
            "verified_at",
            "safety_point",
            "safety_point_code",
            "floor_plan",
        ]
        read_only_fields = ["id", "sequence", "done_at", "verified_at", "safety_point"]

    def get_fields(self):
        fields = super().get_fields()
        if isinstance(self.instance, LotoStep):
            fields["phase"].read_only = True
        return fields


class _SafetyViewSet(WorkOrderChildViewSet):
    save = staticmethod(lambda row, *, user: row)
    remove = staticmethod(lambda row, *, user: None)

    def perform_create(self, serializer):
        model = serializer.Meta.model
        row = model(work_order=self.get_work_order(), **serializer.validated_data)
        serializer.instance = self.save(row, user=self.request.user)

    def perform_update(self, serializer):
        row = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(row, field, value)
        serializer.instance = self.save(row, user=self.request.user)

    def perform_destroy(self, instance):
        self.remove(instance, user=self.request.user)


class WorkPermitViewSet(_SafetyViewSet):
    """Permis de travail ; « Délivrer » exige `work.issue_workpermit` sur le site."""

    serializer_class = WorkPermitSerializer
    related_name = "permits"
    save = staticmethod(services.save_permit)
    remove = staticmethod(services.delete_permit)

    def get_queryset(self):
        return super().get_queryset().select_related("issued_by")

    @extend_schema(request=None, responses=WorkPermitSerializer)
    @action(detail=True, methods=["post"])
    def issue(self, request, work_order_pk=None, pk=None):
        permit = services.issue_permit(self.get_object(), user=request.user)
        return Response(self.get_serializer(permit).data)

    @extend_schema(request=None, responses=WorkPermitSerializer)
    @action(detail=True, methods=["post"])
    def close(self, request, work_order_pk=None, pk=None):
        permit = services.close_permit(self.get_object(), user=request.user)
        return Response(self.get_serializer(permit).data)

    def can_write(self, work_order) -> bool:
        if self.action == "issue":  # contrôlé par le service (droit de délivrer)
            return True
        return super().can_write(work_order)


class LotoStepViewSet(_SafetyViewSet):
    """Étapes de consignation et de déconsignation."""

    serializer_class = LotoStepSerializer
    related_name = "loto_steps"
    save = staticmethod(services.save_loto_step)
    remove = staticmethod(services.delete_loto_step)

    def get_queryset(self):
        return super().get_queryset().select_related("done_by", "verified_by")

    @extend_schema(request=None, responses=LotoStepSerializer)
    @action(detail=True, methods=["post"])
    def complete(self, request, work_order_pk=None, pk=None):
        step = services.complete_loto_step(self.get_object(), user=request.user)
        return Response(self.get_serializer(step).data)

    @extend_schema(request=None, responses=LotoStepSerializer)
    @action(detail=True, methods=["post"])
    def verify(self, request, work_order_pk=None, pk=None):
        step = services.verify_loto_step(self.get_object(), user=request.user)
        return Response(self.get_serializer(step).data)
