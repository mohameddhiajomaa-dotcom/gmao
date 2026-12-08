from uuid import UUID

import django_filters
from django.http import Http404
from django.utils.translation import gettext_lazy as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    extend_schema_field,
    extend_schema_view,
)
from rest_framework import serializers, viewsets
from rest_framework.permissions import IsAuthenticated

from apps.assets.models import AssetClass, AssetClassAttribute
from apps.assets.services import classes as class_services
from apps.assets.services.classes import ancestors
from apps.core.api.base import HasOrganisationPermission, OrganisationScopedViewSet
from apps.core.models import UnitOfMeasure

ATTRIBUTE_CODE = r"^[a-z][a-z0-9_]{0,39}$"


def _organisation_filter(queryset, user, lookup="organisation_id"):
    if user.is_superuser and user.organisation_id is None:
        return queryset
    return queryset.filter(**{lookup: user.organisation_id})


class AssetClassAttributeSerializer(serializers.ModelSerializer):
    code = serializers.RegexField(
        ATTRIBUTE_CODE,
        max_length=40,
        error_messages={
            "invalid": _(
                "Code en minuscules sans accents : lettres, chiffres et « _ », "
                "commençant par une lettre."
            )
        },
    )
    choices = serializers.ListField(
        child=serializers.CharField(max_length=100), required=False, default=list
    )

    class Meta:
        model = AssetClassAttribute
        fields = ["id", "code", "label", "data_type", "unit", "choices", "required", "rank"]
        read_only_fields = ["id"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        units = UnitOfMeasure.objects.none()
        if request is not None and request.user.is_authenticated:
            units = _organisation_filter(UnitOfMeasure.objects.all(), request.user)
        fields["unit"].queryset = units
        return fields


class AssetClassSerializer(serializers.ModelSerializer):
    attributes = AssetClassAttributeSerializer(many=True, read_only=True)
    inherited_attributes = serializers.SerializerMethodField()

    class Meta:
        model = AssetClass
        fields = [
            "id",
            "kind",
            "parent",
            "code",
            "name",
            "description",
            "default_life_value",
            "default_life_unit",
            "attributes",
            "inherited_attributes",
        ]
        read_only_fields = ["id"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        families = AssetClass.objects.none()
        if request is not None and request.user.is_authenticated:
            families = _organisation_filter(AssetClass.objects.all(), request.user)
        fields["parent"].queryset = families
        if self.instance is not None and isinstance(self.instance, AssetClass):
            fields["kind"].read_only = True
            fields["parent"].read_only = True
        return fields

    @extend_schema_field(AssetClassAttributeSerializer(many=True))
    def get_inherited_attributes(self, asset_class: AssetClass) -> list[dict]:
        inherited = [
            attribute for family in ancestors(asset_class) for attribute in family.attributes.all()
        ]
        return AssetClassAttributeSerializer(inherited, many=True, context=self.context).data


class AssetClassFilter(django_filters.FilterSet):
    class Meta:
        model = AssetClass
        fields = ["kind", "parent"]


class AssetClassViewSet(OrganisationScopedViewSet):
    """Familles de machines et types de composants, avec leurs attributs dynamiques."""

    queryset = AssetClass.objects.select_related("parent").prefetch_related("attributes")
    serializer_class = AssetClassSerializer
    permission_map = {
        "list": "assets.view_assetclass",
        "retrieve": "assets.view_assetclass",
        "create": "assets.add_assetclass",
        "update": "assets.change_assetclass",
        "partial_update": "assets.change_assetclass",
        "destroy": "assets.delete_assetclass",
    }
    filterset_class = AssetClassFilter
    search_fields = ["code", "name"]
    ordering_fields = ["code", "name"]
    ordering = ["kind", "code"]

    def perform_create(self, serializer):
        self.get_organisation_id()  # refuse un super-administrateur sans organisation
        serializer.instance = class_services.create_class(
            organisation=self.request.user.organisation,
            user=self.request.user,
            **serializer.validated_data,
        )

    def perform_update(self, serializer):
        changes = {
            field: value
            for field, value in serializer.validated_data.items()
            if field in class_services.EDITABLE_FIELDS
        }
        class_services.update_class(serializer.instance, user=self.request.user, **changes)

    def perform_destroy(self, instance):
        class_services.delete_class(instance, user=self.request.user)


ASSET_CLASS_PK = OpenApiParameter("asset_class_pk", OpenApiTypes.UUID, OpenApiParameter.PATH)


@extend_schema_view(
    list=extend_schema(parameters=[ASSET_CLASS_PK]),
    create=extend_schema(parameters=[ASSET_CLASS_PK]),
    retrieve=extend_schema(parameters=[ASSET_CLASS_PK]),
    update=extend_schema(parameters=[ASSET_CLASS_PK]),
    partial_update=extend_schema(parameters=[ASSET_CLASS_PK]),
    destroy=extend_schema(parameters=[ASSET_CLASS_PK]),
)
class AssetClassAttributeViewSet(viewsets.ModelViewSet):
    """Attributs propres à une famille ; mêmes droits que la famille."""

    serializer_class = AssetClassAttributeSerializer
    permission_classes = [IsAuthenticated, HasOrganisationPermission]
    pagination_class = None

    def get_required_permission(self) -> str:
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return "assets.view_assetclass"
        return "assets.change_assetclass"

    def get_asset_class(self) -> AssetClass:
        if not hasattr(self, "_asset_class"):
            try:
                pk = UUID(str(self.kwargs["asset_class_pk"]))
            except ValueError:
                raise Http404 from None
            families = _organisation_filter(AssetClass.objects.all(), self.request.user)
            asset_class = families.filter(pk=pk).first()
            if asset_class is None:
                raise Http404
            self._asset_class = asset_class
        return self._asset_class

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return AssetClassAttribute.objects.none()
        return AssetClassAttribute.objects.filter(asset_class=self.get_asset_class())

    def perform_create(self, serializer):
        attribute = AssetClassAttribute(
            asset_class=self.get_asset_class(),
            created_by=self.request.user,
            updated_by=self.request.user,
            **serializer.validated_data,
        )
        serializer.instance = class_services.save_attribute(attribute)

    def perform_update(self, serializer):
        attribute = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(attribute, field, value)
        attribute.updated_by = self.request.user
        class_services.save_attribute(attribute)
