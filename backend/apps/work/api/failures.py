from uuid import UUID

import django_filters
from django.utils.translation import get_language
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.assets.models import Asset, AssetClass
from apps.core.api.base import OrganisationScopedViewSet
from apps.work.api.workflow import work_permissions
from apps.work.models import FailureCode
from apps.work.services import failures


class FailureCodeSerializer(serializers.ModelSerializer):
    label = serializers.SerializerMethodField()
    children_count = serializers.SerializerMethodField()

    synonyms = serializers.ListField(child=serializers.CharField(max_length=150), required=False)

    class Meta:
        model = FailureCode
        fields = [
            "id",
            "parent",
            "level",
            "code",
            "label_fr",
            "label_en",
            "label",
            "asset_classes",
            "is_active",
            "synonyms",
            "children_count",
        ]
        read_only_fields = ["id", "level"]
        validators = []

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:  # génération du schéma
            fields["parent"].queryset = FailureCode.objects.none()
            fields["asset_classes"].child_relation.queryset = AssetClass.objects.none()
        else:
            fields["parent"].queryset = FailureCode.objects.filter(
                organisation_id=user.organisation_id
            )
            fields["asset_classes"].child_relation.queryset = AssetClass.objects.filter(
                organisation_id=user.organisation_id
            )
        if isinstance(self.instance, FailureCode):
            fields["parent"].read_only = True  # un code ne change pas de place dans l'arbre
        return fields

    def get_label(self, code: FailureCode) -> str:
        return code.label_for(get_language())

    def get_children_count(self, code: FailureCode) -> int:
        return code.children.filter(deleted_at__isnull=True).count()


class FailureTreeNodeSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    label = serializers.CharField()
    level = serializers.CharField()
    synonyms = serializers.ListField(child=serializers.CharField())
    children = serializers.ListField(child=serializers.DictField())


class FailureCodeFilter(django_filters.FilterSet):
    active = django_filters.BooleanFilter(field_name="is_active")

    class Meta:
        model = FailureCode
        fields = ["level", "parent"]


class FailureCodeViewSet(OrganisationScopedViewSet):
    """Codes de défaillance de l'organisation ; `tree/?asset=` : l'arbre pour une machine."""

    queryset = FailureCode.objects.select_related("parent").prefetch_related("asset_classes")
    serializer_class = FailureCodeSerializer
    permission_map = {**work_permissions("failurecode"), "tree": "work.view_failurecode"}
    filterset_class = FailureCodeFilter
    search_fields = ["code", "label_fr", "label_en"]
    ordering = ["code"]

    def perform_create(self, serializer):
        data = dict(serializer.validated_data)
        families = data.pop("asset_classes", None)
        synonyms = data.pop("synonyms", None)
        code = FailureCode(organisation_id=self.get_organisation_id(), **data)
        serializer.instance = failures.save_failure_code(
            code, user=self.request.user, asset_classes=families, synonyms=synonyms
        )

    def perform_update(self, serializer):
        data = dict(serializer.validated_data)
        families = data.pop("asset_classes", None)
        synonyms = data.pop("synonyms", None)
        code = serializer.instance
        for field, value in data.items():
            setattr(code, field, value)
        serializer.instance = failures.save_failure_code(
            code, user=self.request.user, asset_classes=families, synonyms=synonyms
        )

    def perform_destroy(self, instance):
        failures.delete_failure_code(instance, user=self.request.user)

    @extend_schema(
        parameters=[OpenApiParameter("asset", OpenApiTypes.UUID, required=False)],
        responses=FailureTreeNodeSerializer(many=True),
    )
    @action(detail=False, methods=["get"], pagination_class=None)
    def tree(self, request):
        organisation_id = self.get_organisation_id()
        asset = None
        try:
            asset_id = UUID(request.query_params.get("asset") or "")
        except ValueError:
            asset_id = None
        if asset_id is not None:
            asset = Asset.all_objects.filter(
                pk=asset_id, site__organisation_id=organisation_id
            ).first()
        from apps.core.models import Organisation

        organisation = Organisation.objects.get(pk=organisation_id)
        return Response(failures.tree_for(organisation, asset=asset))
