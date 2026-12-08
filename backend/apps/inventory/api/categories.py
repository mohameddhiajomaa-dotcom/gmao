from uuid import UUID

import django_filters
from django.db.models import F
from django.db.models.functions import Coalesce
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
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.api.base import (
    HasOrganisationPermission,
    HasSitePermission,
    OrganisationScopedViewSet,
)
from apps.core.models import UnitOfMeasure
from apps.inventory.models import ItemCategory, ItemCategoryAttribute
from apps.inventory.services import categories as category_services
from apps.inventory.services import designation

# Les cotes d'un roulement s'écrivent d, D, B : majuscules permises (contrairement aux machines).
ATTRIBUTE_CODE = r"^[A-Za-z][A-Za-z0-9_]{0,39}$"
VIEW = "inventory.view_itemcategory"
CHANGE = "inventory.change_itemcategory"


def organisation_filter(queryset, user, lookup="organisation_id"):
    if user.is_superuser and user.organisation_id is None:
        return queryset
    return queryset.filter(**{lookup: user.organisation_id})


class ItemCategoryAttributeSerializer(serializers.ModelSerializer):
    code = serializers.RegexField(
        ATTRIBUTE_CODE,
        max_length=40,
        error_messages={
            "invalid": _(
                "Code sans accents ni espaces : lettres, chiffres et « _ », "
                "commençant par une lettre."
            )
        },
    )
    choices = serializers.ListField(
        child=serializers.CharField(max_length=100), required=False, default=list
    )

    class Meta:
        model = ItemCategoryAttribute
        fields = [
            "id",
            "code",
            "label",
            "data_type",
            "unit",
            "choices",
            "required",
            "rank",
            "in_designation",
        ]
        read_only_fields = ["id"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        units = UnitOfMeasure.objects.none()
        if request is not None and request.user.is_authenticated:
            units = organisation_filter(UnitOfMeasure.objects.all(), request.user)
        fields["unit"].queryset = units
        return fields


def item_counts(organisation_id) -> dict:
    """Articles actifs par sous-famille, et par famille avec ses sous-familles (bloc 5.3, E66)."""
    from django.db.models import Count

    from apps.inventory.models import Item

    counts: dict = {}
    rows = (
        Item.objects.filter(organisation_id=organisation_id, deleted_at__isnull=True)
        .values("category_id", "category__parent_id")
        .annotate(total=Count("id"))
    )
    for row in rows:
        counts[row["category_id"]] = counts.get(row["category_id"], 0) + row["total"]
        if row["category__parent_id"]:
            parent = row["category__parent_id"]
            counts[parent] = counts.get(parent, 0) + row["total"]
    return counts


class ItemCategorySerializer(serializers.ModelSerializer):
    full_code = serializers.CharField(read_only=True)
    attributes = ItemCategoryAttributeSerializer(many=True, read_only=True)
    inherited_attributes = serializers.SerializerMethodField()
    items_count = serializers.SerializerMethodField()

    class Meta:
        model = ItemCategory
        fields = [
            "id",
            "parent",
            "code",
            "full_code",
            "name",
            "technical_family",
            "designation_template",
            "attributes",
            "inherited_attributes",
            "items_count",
        ]
        read_only_fields = ["id"]

    def get_items_count(self, category) -> int:
        counts = self.context.get("item_counts")
        if counts is None:
            counts = self.context["item_counts"] = item_counts(category.organisation_id)
        return counts.get(category.pk, 0)

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        families = ItemCategory.objects.none()
        if request is not None and request.user.is_authenticated:
            families = organisation_filter(
                ItemCategory.objects.filter(parent__isnull=True), request.user
            )
        fields["parent"].queryset = families
        if self.instance is not None and isinstance(self.instance, ItemCategory):
            fields["code"].read_only = True
            fields["parent"].read_only = True
        return fields

    @extend_schema_field(ItemCategoryAttributeSerializer(many=True))
    def get_inherited_attributes(self, category: ItemCategory) -> list[dict]:
        inherited = category.parent.attributes.all() if category.parent_id else []
        return ItemCategoryAttributeSerializer(inherited, many=True, context=self.context).data


class DesignationPreviewSerializer(serializers.Serializer):
    attributes = serializers.DictField(required=False, default=dict)


class DesignationSerializer(serializers.Serializer):
    designation = serializers.CharField()


class ItemCategoryFilter(django_filters.FilterSet):
    is_family = django_filters.BooleanFilter(field_name="parent", lookup_expr="isnull")

    class Meta:
        model = ItemCategory
        fields = ["parent", "technical_family", "is_family"]


class ItemCategoryViewSet(OrganisationScopedViewSet):
    """Familles et sous-familles d'articles, leurs caractéristiques et leur gabarit."""

    # Ordre de l'arbre : chaque famille suivie de ses sous-familles.
    queryset = (
        ItemCategory.objects.select_related("parent")
        .prefetch_related("attributes", "parent__attributes")
        .order_by(Coalesce("parent__code", "code"), F("parent").asc(nulls_first=True), "code")
    )
    serializer_class = ItemCategorySerializer
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "designation_preview": VIEW,
        "create": "inventory.add_itemcategory",
        "update": CHANGE,
        "partial_update": CHANGE,
        "destroy": "inventory.delete_itemcategory",
    }
    filterset_class = ItemCategoryFilter
    search_fields = ["code", "name", "parent__code"]

    def perform_create(self, serializer):
        self.get_organisation_id()  # refuse un super-administrateur sans organisation
        serializer.instance = category_services.create_category(
            organisation=self.request.user.organisation,
            user=self.request.user,
            **serializer.validated_data,
        )

    def perform_update(self, serializer):
        changes = {
            field: value
            for field, value in serializer.validated_data.items()
            if field in category_services.EDITABLE_FIELDS
        }
        category_services.update_category(serializer.instance, user=self.request.user, **changes)

    def perform_destroy(self, instance):
        category_services.delete_category(instance, user=self.request.user)

    # Un aperçu ne modifie rien : lecture, même pour un rôle limité à un site.
    @extend_schema(request=DesignationPreviewSerializer, responses=DesignationSerializer)
    @action(
        detail=True,
        methods=["post"],
        url_path="designation-preview",
        permission_classes=[IsAuthenticated, HasSitePermission],
    )
    def designation_preview(self, request, pk=None):
        category = self.get_object()
        payload = DesignationPreviewSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        text = designation.preview(category, payload.validated_data["attributes"])
        return Response({"designation": text})


CATEGORY_PK = OpenApiParameter("category_pk", OpenApiTypes.UUID, OpenApiParameter.PATH)


@extend_schema_view(
    list=extend_schema(parameters=[CATEGORY_PK]),
    create=extend_schema(parameters=[CATEGORY_PK]),
    retrieve=extend_schema(parameters=[CATEGORY_PK]),
    update=extend_schema(parameters=[CATEGORY_PK]),
    partial_update=extend_schema(parameters=[CATEGORY_PK]),
    destroy=extend_schema(parameters=[CATEGORY_PK]),
)
class ItemCategoryAttributeViewSet(viewsets.ModelViewSet):
    """Caractéristiques propres à une famille ou sous-famille ; mêmes droits que la famille."""

    serializer_class = ItemCategoryAttributeSerializer
    permission_classes = [IsAuthenticated, HasOrganisationPermission]
    pagination_class = None

    def get_required_permission(self) -> str:
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return VIEW
        return CHANGE

    def get_category(self) -> ItemCategory:
        if not hasattr(self, "_category"):
            try:
                pk = UUID(str(self.kwargs["category_pk"]))
            except ValueError:
                raise Http404 from None
            found = organisation_filter(ItemCategory.objects.all(), self.request.user)
            category = found.filter(pk=pk).first()
            if category is None:
                raise Http404
            self._category = category
        return self._category

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ItemCategoryAttribute.objects.none()
        return ItemCategoryAttribute.objects.filter(category=self.get_category())

    def perform_create(self, serializer):
        attribute = ItemCategoryAttribute(
            category=self.get_category(),
            created_by=self.request.user,
            updated_by=self.request.user,
            **serializer.validated_data,
        )
        serializer.instance = category_services.save_attribute(attribute)

    def perform_update(self, serializer):
        attribute = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(attribute, field, value)
        attribute.updated_by = self.request.user
        category_services.save_attribute(attribute)
