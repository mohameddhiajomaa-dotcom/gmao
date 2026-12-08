from uuid import UUID

import django_filters
from django.db.models import Count, Q
from django.http import Http404
from django.utils.translation import gettext_lazy
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.assets.api.assets import AssetSerializer
from apps.assets.api.template_serializers import MachineTemplateSerializer
from apps.assets.models import AssetClass, MachineTemplate, TemplateBomLine, TemplateNode
from apps.assets.services import templates as template_services
from apps.core.api.base import (
    HasOrganisationPermission,
    HasSitePermission,
    OrganisationScopedViewSet,
    scope_queryset,
)
from apps.core.models import Company, Site
from apps.core.rbac import has_perm_somewhere, writable_sites
from apps.inventory.models import Item
from apps.locations.models import Location

VIEW = "assets.view_machinetemplate"
CHANGE = "assets.change_machinetemplate"


def _organisation_filter(queryset, user, lookup="organisation_id"):
    if user.is_superuser and user.organisation_id is None:
        return queryset
    return queryset.filter(**{lookup: user.organisation_id})


class InstantiateSerializer(serializers.Serializer):
    site = serializers.PrimaryKeyRelatedField(queryset=Site.objects.none())
    location = serializers.PrimaryKeyRelatedField(
        queryset=Location.objects.none(), allow_null=True, required=False
    )
    code = serializers.CharField(max_length=40)
    name = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    serial_number = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )
    manufacture_year = serializers.IntegerField(required=False, allow_null=True)
    commissioning_date = serializers.DateField(required=False, allow_null=True)
    purchase_date = serializers.DateField(required=False, allow_null=True)
    attributes = serializers.DictField(child=serializers.JSONField(), required=False, default=dict)


class TemplateFilter(django_filters.FilterSet):
    code = django_filters.CharFilter(
        method="filter_code", help_text=gettext_lazy("Code exact (toutes les versions).")
    )

    class Meta:
        model = MachineTemplate
        fields = ["status", "asset_class"]

    def filter_code(self, queryset, name, value):
        return queryset.filter(code__iexact=value.strip())


class MachineTemplateViewSet(OrganisationScopedViewSet):
    """Modèles de machine : brouillon, activation, versions, création de machines (lot 3.2)."""

    serializer_class = MachineTemplateSerializer
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "versions": VIEW,
        "create": "assets.add_machinetemplate",
        "new_version": "assets.add_machinetemplate",
        "update": CHANGE,
        "partial_update": CHANGE,
        "activate": CHANGE,
        "destroy": "assets.delete_machinetemplate",
        # Créer une machine : droit de création sur le site choisi (vérifié par le champ site).
        "instantiate": "assets.add_asset",
    }
    filterset_class = TemplateFilter
    search_fields = ["code", "name"]
    ordering_fields = ["code", "name", "version"]
    ordering = ["code", "-version"]

    def get_permissions(self):
        if self.action == "instantiate":
            return [IsAuthenticated(), HasSitePermission()]
        return super().get_permissions()

    def get_queryset(self):
        self.queryset = MachineTemplate.objects.select_related(
            "asset_class", "manufacturer"
        ).annotate(
            sub_assembly_count=Count(
                "nodes", filter=Q(nodes__node_type="SUB_ASSEMBLY"), distinct=True
            ),
            component_count=Count("nodes", filter=Q(nodes__node_type="COMPONENT"), distinct=True),
            machine_count=Count("assets", filter=Q(assets__deleted_at__isnull=True), distinct=True),
        )
        return super().get_queryset()

    def perform_create(self, serializer):
        self.get_organisation_id()  # refuse un super-administrateur sans organisation
        serializer.instance = template_services.create_template(
            organisation=self.request.user.organisation,
            user=self.request.user,
            **serializer.validated_data,
        )

    def perform_update(self, serializer):
        changes = {
            field: value
            for field, value in serializer.validated_data.items()
            if field in template_services.TEMPLATE_FIELDS
        }
        serializer.instance = template_services.update_template(
            serializer.instance, user=self.request.user, **changes
        )

    def perform_destroy(self, instance):
        template_services.delete_template(instance, user=self.request.user)

    def _respond(self, template, status=200):
        return Response(self.get_serializer(template).data, status=status)

    @extend_schema(request=None, responses=MachineTemplateSerializer)
    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        """Rend cette version active ; la version active précédente devient obsolète."""
        return self._respond(template_services.activate(self.get_object(), user=request.user))

    @extend_schema(request=None, responses={201: MachineTemplateSerializer})
    @action(detail=True, methods=["post"], url_path="new-version")
    def new_version(self, request, pk=None):
        """Nouveau brouillon (version suivante), copié de cette version avec ses nœuds."""
        template = template_services.new_version(self.get_object(), user=request.user)
        return self._respond(template, status=201)

    @extend_schema(request=InstantiateSerializer, responses={201: AssetSerializer})
    @action(detail=True, methods=["post"])
    def instantiate(self, request, pk=None):
        """Crée une machine complète (arbre compris) depuis ce modèle actif, en une transaction."""
        if not has_perm_somewhere(request.user, VIEW):
            raise PermissionDenied
        template = self.get_object()
        payload = InstantiateSerializer(data=request.data)
        payload.fields["site"].queryset = writable_sites(request.user, "assets.add_asset")
        payload.fields["location"].queryset = scope_queryset(
            Location.objects.all(), request.user, "locations.view_location"
        )
        payload.is_valid(raise_exception=True)
        machine = template_services.instantiate(
            template, user=request.user, **payload.validated_data
        )
        return Response(
            AssetSerializer(machine, context=self.get_serializer_context()).data, status=201
        )

    @extend_schema(responses=MachineTemplateSerializer(many=True))
    @action(detail=True, methods=["get"], pagination_class=None)
    def versions(self, request, pk=None):
        """Toutes les versions du même code, de la plus récente à la plus ancienne."""
        template = self.get_object()
        rows = self.get_queryset().filter(code__iexact=template.code).order_by("-version")
        return Response(self.get_serializer(rows, many=True).data)


class TemplateNodeSerializer(serializers.ModelSerializer):
    asset_class_name = serializers.CharField(
        source="asset_class.name", read_only=True, allow_null=True
    )
    spare_item_code = serializers.CharField(
        source="spare_item.code", read_only=True, allow_null=True
    )
    spare_item_name = serializers.CharField(
        source="spare_item.name", read_only=True, allow_null=True
    )
    attributes = serializers.DictField(child=serializers.JSONField(), required=False)

    class Meta:
        model = TemplateNode
        fields = [
            "id",
            "parent",
            "sequence",
            "code_suffix",
            "name",
            "node_type",
            "asset_class",
            "asset_class_name",
            "manufacturer",
            "manufacturer_ref",
            "expected_life_value",
            "expected_life_unit",
            "spare_item",
            "spare_item_code",
            "spare_item_name",
            "attributes",
        ]
        read_only_fields = ["id"]
        validators = []  # suffixe en double : contrôlé par le service, sur son champ

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        template = self.context.get("template")
        if user is not None and user.is_authenticated and template is not None:
            fields["parent"].queryset = TemplateNode.objects.filter(template=template)
            fields["asset_class"].queryset = _organisation_filter(
                AssetClass.objects.filter(kind="COMPONENT_TYPE"), user
            )
            fields["manufacturer"].queryset = _organisation_filter(Company.objects.all(), user)
            fields["spare_item"].queryset = _organisation_filter(Item.objects.all(), user)
        else:
            for name, model in (
                ("parent", TemplateNode),
                ("asset_class", AssetClass),
                ("manufacturer", Company),
                ("spare_item", Item),
            ):
                fields[name].queryset = model.objects.none()
        return fields


TEMPLATE_PK = OpenApiParameter("template_pk", OpenApiTypes.UUID, OpenApiParameter.PATH)


@extend_schema_view(
    list=extend_schema(parameters=[TEMPLATE_PK]),
    create=extend_schema(parameters=[TEMPLATE_PK]),
    retrieve=extend_schema(parameters=[TEMPLATE_PK]),
    update=extend_schema(parameters=[TEMPLATE_PK]),
    partial_update=extend_schema(parameters=[TEMPLATE_PK]),
    destroy=extend_schema(parameters=[TEMPLATE_PK]),
)
class TemplateNodeViewSet(viewsets.ModelViewSet):
    """Arbre d'un modèle (liste à plat, ordre de l'arbre) ; mêmes droits que le modèle."""

    serializer_class = TemplateNodeSerializer
    permission_classes = [IsAuthenticated, HasOrganisationPermission]
    pagination_class = None

    def get_required_permission(self) -> str:
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return VIEW
        return CHANGE

    def get_template(self) -> MachineTemplate:
        if not hasattr(self, "_template"):
            try:
                pk = UUID(str(self.kwargs["template_pk"]))
            except ValueError:
                raise Http404 from None
            template = _organisation_filter(MachineTemplate.objects.all(), self.request.user)
            template = template.filter(pk=pk).first()
            if template is None:
                raise Http404
            self._template = template
        return self._template

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if not getattr(self, "swagger_fake_view", False) and "template_pk" in self.kwargs:
            context["template"] = self.get_template()
        return context

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TemplateNode.objects.none()
        return TemplateNode.objects.filter(template=self.get_template()).select_related(
            "asset_class"
        )

    def list(self, request, *args, **kwargs):
        nodes = template_services.tree_order(self.get_template())
        return Response(self.get_serializer(nodes, many=True).data)

    def perform_create(self, serializer):
        data = dict(serializer.validated_data)
        parent = data.pop("parent", None)
        serializer.instance = template_services.add_node(
            self.get_template(), parent=parent, user=self.request.user, **data
        )

    def perform_update(self, serializer):
        serializer.instance = template_services.update_node(
            serializer.instance, user=self.request.user, **serializer.validated_data
        )

    def perform_destroy(self, instance):
        template_services.delete_node(instance)


class TemplateBomLineSerializer(serializers.ModelSerializer):
    node_suffix = serializers.CharField(source="node.code_suffix", read_only=True, allow_null=True)
    item_code = serializers.CharField(source="item.code", read_only=True)
    item_name = serializers.CharField(source="item.name", read_only=True)

    class Meta:
        model = TemplateBomLine
        fields = [
            "id",
            "node",
            "node_suffix",
            "item",
            "item_code",
            "item_name",
            "installed_quantity",
            "position_ref",
        ]
        read_only_fields = ["id"]
        validators = []  # doublon contrôlé par le service, sur le champ « item »

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        template = self.context.get("template")
        if user is not None and user.is_authenticated and template is not None:
            fields["node"].queryset = TemplateNode.objects.filter(template=template)
            fields["item"].queryset = _organisation_filter(Item.objects.all(), user)
        else:
            fields["node"].queryset = TemplateNode.objects.none()
            fields["item"].queryset = Item.objects.none()
        return fields


@extend_schema_view(
    list=extend_schema(parameters=[TEMPLATE_PK]),
    create=extend_schema(parameters=[TEMPLATE_PK]),
    retrieve=extend_schema(parameters=[TEMPLATE_PK]),
    update=extend_schema(parameters=[TEMPLATE_PK]),
    partial_update=extend_schema(parameters=[TEMPLATE_PK]),
    destroy=extend_schema(parameters=[TEMPLATE_PK]),
)
class TemplateBomLineViewSet(TemplateNodeViewSet):
    """Nomenclature d'un modèle (niveau machine ou nœud) ; brouillon seulement en écriture."""

    serializer_class = TemplateBomLineSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TemplateBomLine.objects.none()
        return TemplateBomLine.objects.filter(template=self.get_template()).select_related(
            "node", "item"
        )

    def retrieve(self, request, *args, **kwargs):
        if not has_perm_somewhere(request.user, "inventory.view_item"):  # audit, défaut 37
            raise PermissionDenied
        return super().retrieve(request, *args, **kwargs)

    def list(self, request, *args, **kwargs):
        if not has_perm_somewhere(request.user, "inventory.view_item"):
            raise PermissionDenied
        rows = self.get_queryset().order_by("node__sequence", "position_ref", "created_at")
        return Response(self.get_serializer(rows, many=True).data)

    def perform_create(self, serializer):
        serializer.instance = template_services.add_bom_line(
            self.get_template(), user=self.request.user, **serializer.validated_data
        )

    def perform_update(self, serializer):
        serializer.instance = template_services.update_bom_line(
            serializer.instance, user=self.request.user, **serializer.validated_data
        )

    def perform_destroy(self, instance):
        template_services.delete_bom_line(instance)
