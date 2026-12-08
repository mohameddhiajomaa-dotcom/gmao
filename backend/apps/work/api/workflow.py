import django_filters
from django.utils.translation import get_language
from rest_framework import serializers

from apps.core.api.base import OrganisationScopedViewSet
from apps.work.models import WorkOrderStatus, WorkOrderTransition
from apps.work.services import workflow


def work_permissions(model: str) -> dict[str, str]:
    view = f"work.view_{model}"
    change = f"work.change_{model}"
    return {
        "list": view,
        "retrieve": view,
        "create": f"work.add_{model}",
        "update": change,
        "partial_update": change,
        "destroy": f"work.delete_{model}",
    }


def _organisation_statuses(serializer) -> object:
    request = serializer.context.get("request")
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:  # génération du schéma
        return WorkOrderStatus.objects.none()
    if user.is_superuser and user.organisation_id is None:
        return WorkOrderStatus.objects.all()
    return WorkOrderStatus.objects.filter(organisation_id=user.organisation_id)


class WorkOrderStatusSerializer(serializers.ModelSerializer):
    label = serializers.SerializerMethodField()

    class Meta:
        model = WorkOrderStatus
        fields = [
            "id",
            "code",
            "label_fr",
            "label_en",
            "label",
            "base_state",
            "color",
            "rank",
            "is_initial",
            "is_active",
        ]
        read_only_fields = ["id"]
        validators = []  # doublons contrôlés par le service, sur leur champ

    def get_fields(self):
        fields = super().get_fields()
        if isinstance(self.instance, WorkOrderStatus):
            fields["base_state"].read_only = True  # les règles s'y attachent (D4)
        return fields

    def get_label(self, status: WorkOrderStatus) -> str:
        return status.label_for(get_language())


class WorkOrderTransitionSerializer(serializers.ModelSerializer):
    required_permission = serializers.ChoiceField(choices=workflow.TRANSITION_PERMISSIONS)

    class Meta:
        model = WorkOrderTransition
        fields = [
            "id",
            "from_status",
            "to_status",
            "required_permission",
            "comment_required",
            "wo_type_categories",
        ]
        read_only_fields = ["id"]
        validators = []

    def get_fields(self):
        fields = super().get_fields()
        statuses = _organisation_statuses(self)
        fields["from_status"].queryset = statuses
        fields["to_status"].queryset = statuses
        return fields


class _WorkflowViewSet(OrganisationScopedViewSet):
    save = staticmethod(lambda instance, *, user=None: instance)

    def perform_create(self, serializer):
        instance = serializer.Meta.model(
            organisation_id=self.get_organisation_id(), **serializer.validated_data
        )
        serializer.instance = self.save(instance, user=self.request.user)

    def perform_update(self, serializer):
        instance = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(instance, field, value)
        self.save(instance, user=self.request.user)


class WorkOrderStatusViewSet(_WorkflowViewSet):
    """Statuts des OT : libellé, couleur, ordre ; chacun rattaché à un état système (D4)."""

    queryset = WorkOrderStatus.objects.all()
    serializer_class = WorkOrderStatusSerializer
    permission_map = work_permissions("workorderstatus")
    filterset_fields = ["base_state", "is_active"]
    ordering = ["rank", "label_fr"]
    save = staticmethod(workflow.save_status)

    def perform_destroy(self, instance):
        workflow.delete_status(instance, user=self.request.user)


class WorkOrderTransitionFilter(django_filters.FilterSet):
    class Meta:
        model = WorkOrderTransition
        fields = ["from_status", "to_status"]


class WorkOrderTransitionViewSet(_WorkflowViewSet):
    """Transitions autorisées entre statuts, avec la permission exigée."""

    queryset = WorkOrderTransition.objects.select_related("from_status", "to_status")
    serializer_class = WorkOrderTransitionSerializer
    permission_map = work_permissions("workordertransition")
    filterset_class = WorkOrderTransitionFilter
    ordering = ["from_status__rank", "to_status__rank"]
    save = staticmethod(workflow.save_transition)
