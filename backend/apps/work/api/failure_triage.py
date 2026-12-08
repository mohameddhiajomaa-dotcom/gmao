"""Bloc 1 : file « Défaillances à classer » (responsable maintenance et méthodes)."""

from rest_framework import generics, serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated

from apps.core.rbac import has_perm_somewhere
from apps.work.models import FailureCode, WorkOrder
from apps.work.services import failure_triage


class ToClassifyRowSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True)
    target_code = serializers.SerializerMethodField()
    failure_class_label = serializers.SerializerMethodField()
    symptom_label = serializers.CharField(
        source="symptom.label_fr", read_only=True, allow_null=True
    )

    class Meta:
        model = WorkOrder
        fields = [
            "id",
            "code",
            "title",
            "site_code",
            "asset",
            "target_code",
            "failure_class",
            "failure_class_label",
            "failure_observed",
            "symptom_label",
            "base_state",
            "actual_end",
        ]
        read_only_fields = fields

    def get_target_code(self, row: WorkOrder) -> str:
        target = row.asset or row.location
        return target.code if target is not None else ""

    def get_failure_class_label(self, row: WorkOrder) -> str:
        return row.failure_class.label_fr if row.failure_class_id else ""


class ClassifySerializer(serializers.Serializer):
    failure_problem = serializers.PrimaryKeyRelatedField(queryset=FailureCode.objects.all())
    failure_cause = serializers.PrimaryKeyRelatedField(queryset=FailureCode.objects.all())
    failure_remedy = serializers.PrimaryKeyRelatedField(queryset=FailureCode.objects.all())
    add_synonym = serializers.BooleanField(required=False, default=True)


class ToClassifyView(generics.ListAPIView):
    """Correctifs « Autre — à classer » des sites où l'on classe les défaillances."""

    serializer_class = ToClassifyRowSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return WorkOrder.objects.none()
        if not has_perm_somewhere(self.request.user, failure_triage.PERM):
            raise PermissionDenied
        return failure_triage.to_classify(self.request.user)
